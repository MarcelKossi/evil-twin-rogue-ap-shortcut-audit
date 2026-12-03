"""Stage S8 - confirmatory statistics, as planned in the journal on 2026-11-22.

One p-value and one verdict per confirmatory hypothesis, Holm over {H1c, H2a, H2b, H3a, H3b, H4}
(m = 6, alpha = 0.05), effect sizes, the ARS-without-U sensitivity analysis, and descriptive
block-bootstrap intervals.
  Units (deviation 11): one configuration, its value the mean over seeds (and over the 5 blocks
  in-domain). H1c and H2a: model family, block bootstrap on the seed-0 predictions of
  scripts/19_rv5_prediction_dump.py (chunks of 1,000 contiguous frames within each test block,
  2,000 replicates, seed 0, redraw when a block draw holds no attack frame).
  "At least 3 of 5 families": p = min(1, 3 x p3), a family counting only if its point drop reaches
  the threshold and its 95% CI excludes 0. Several parts or captures: the largest p.
  Before computing, the script reproduces the seed-level values already reported by S4, S5, S6
  and S7 from their run files, and the seed-0 PR-AUCs from the saved scores.
Weighted average precision with the bootstrap counts as weights gives the same value as average
precision on the resampled frames (checked on the first replicate).

Usage (from the repository root):
    python scripts/24_s8_statistics.py
Output: results/S8_statistics.json, results/S8_bootstrap.csv
"""

from __future__ import annotations

import importlib.util
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr, wilcoxon
from sklearn.metrics import average_precision_score

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.modeling import GRIDS  # noqa: E402
from src.utils import ROOT, load_paths, run_metadata, sha256_file, write_result  # noqa: E402


def _load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


s5 = _load("s5", "13_s5_transfer.py")
s7 = _load("s7", "15_s7_smote.py")
rv5 = _load("rv5", "19_rv5_prediction_dump.py")
RES = ROOT / "results"
FILES = {k: RES / v for k, v in {"S3": "S3_runs.csv", "S4": "S4_runs.csv", "S5": "S5_runs.csv", "S7": "S7_runs.csv",
                                  "S4j": "S4_reliance.json", "S5j": "S5_transfer.json", "S6j": "S6_rules.json",
                                  "S7j": "S7_smote.json", "RV5": "RV5_predictions.json", "RV6": "RV6_clean_alarms.json"}.items()}
CAPTURES = ("rogue_ap", "evil_twin")
ATTRIBUTED = ("LR", "DT", "RF", "XGB")
B, CHUNK, SEED, ALPHA = 2_000, 1_000, 0, 0.05
HYPOTHESES = ("H1c", "H2a", "H2b", "H3a", "H3b", "H4")


def r6(v):
    return None if v is None or not np.isfinite(v) else round(float(v), 6)


# ---------------------------------------------------------------- statistics helpers
def wilcoxon_greater(d: np.ndarray) -> dict:
    """One-sided Wilcoxon (H1: d > 0), zero differences dropped; effect sizes."""
    d = np.asarray(d, float)
    nz = d[d != 0]
    out = {"pairs": int(len(d)), "zero_pairs": int((d == 0).sum()), "median_difference": r6(np.median(d)) if len(d) else None}
    if len(nz) == 0:
        out.update({"p": 1.0, "method": "all differences zero", "rank_biserial": 0.0})
    else:
        res = wilcoxon(nz, alternative="greater", zero_method="wilcox")
        ranks = pd.Series(np.abs(nz)).rank().to_numpy()
        wp, wm = ranks[nz > 0].sum(), ranks[nz < 0].sum()
        out.update({"p": float(res.pvalue), "method": "exact" if len(nz) <= 50 and not np.any(np.diff(np.sort(np.abs(nz))) == 0)
                    else "normal or exact with ties (scipy default)", "rank_biserial": r6((wp - wm) / (wp + wm))})
    rng = np.random.default_rng(SEED)
    boot = [np.median(rng.choice(d, len(d))) for _ in range(B)] if len(d) else [np.nan]
    out["median_difference_ci95"] = [r6(x) for x in np.percentile(boot, [2.5, 97.5])]
    return out


def holm(p: dict) -> dict:
    order = sorted(p, key=lambda k: p[k])
    adj, run = {}, 0.0
    for j, k in enumerate(order, start=1):
        run = max(run, min(1.0, (len(p) + 1 - j) * p[k]))
        adj[k] = run
    return adj


# ---------------------------------------------------------------- weighted AP and block bootstrap
class Sorted:
    """Scores sorted once; average precision for any row weights (ties handled as in sklearn)."""

    def __init__(self, y: np.ndarray, s: np.ndarray):
        o = np.argsort(-s, kind="mergesort")
        self.o, self.y = o.astype(np.int32), y[o].astype(np.float64)
        ss = s[o]
        self.last = np.r_[np.flatnonzero(ss[1:] != ss[:-1]), len(ss) - 1]

    def ap(self, w: np.ndarray | None = None) -> float:
        ws = np.ones(len(self.o)) if w is None else w[self.o]
        tp = np.cumsum(ws * self.y)[self.last]
        tot = np.cumsum(ws)[self.last]
        if tp[-1] <= 0 or tot[-1] - tp[-1] <= 0:
            return np.nan
        prec = np.where(tot > 0, tp / np.where(tot > 0, tot, 1), 0.0)
        rec = tp / tp[-1]
        return float(np.sum(np.diff(np.r_[0.0, rec]) * prec))


def draws(y_blocks: list[np.ndarray], rng: np.random.Generator) -> tuple[list[np.ndarray], int]:
    """Chunk counts per block for B replicates; redraw a block when its draw has no attack frame."""
    out, redraws = [], 0
    for y in y_blocks:
        cid = np.arange(len(y)) // CHUNK
        n = cid[-1] + 1
        att = np.bincount(cid, weights=y, minlength=n)
        counts = np.empty((B, n), np.int16)
        for b in range(B):
            while True:
                c = np.bincount(rng.integers(0, n, n), minlength=n)
                if (c * att).sum() > 0:
                    break
                redraws += 1
            counts[b] = c
        out.append(counts)
    return out, redraws


def boot_ap(y_blocks, s_blocks, counts, masks=None) -> np.ndarray:
    """(B + 1, n_blocks): row 0 = point value, then the replicates; masks restrict each block to sub-task rows."""
    res = np.full((B + 1, len(y_blocks)), np.nan)
    for k, (y, s, c) in enumerate(zip(y_blocks, s_blocks, counts)):
        cid = np.arange(len(y)) // CHUNK
        m = np.ones(len(y), bool) if masks is None else masks[k]
        if m.sum() == 0 or y[m].sum() == 0:
            continue
        srt = Sorted(y[m], s[m])
        cm = cid[m]
        res[0, k] = srt.ap()
        for b in range(B):
            res[b + 1, k] = srt.ap(c[b][cm].astype(np.float64))
    return res


def ci(x: np.ndarray) -> list:
    x = x[np.isfinite(x)]
    return [r6(v) for v in np.percentile(x, [2.5, 97.5])] if len(x) else [None, None]


# ---------------------------------------------------------------- reproduction of the stored seed-level values
def reproduce(s4: pd.DataFrame) -> dict:
    out = {}
    j4 = json.loads(FILES["S4j"].read_text(encoding="utf-8"))["results"]
    for cap in CAPTURES:
        b, r = s4[(s4.capture == cap) & (s4.protocol == "blocked")], s4[(s4.capture == cap) & (s4.protocol == "random")]
        bm = b.groupby(["model", "feature_set", "seed"])["pr_auc"].mean()
        rm = r.set_index(["model", "feature_set", "seed"])["pr_auc"]
        pair = pd.concat([rm.rename("r"), bm.rename("b")], axis=1).dropna()
        d = (pair["r"] - pair["b"]).to_numpy()
        p = float(wilcoxon(d, alternative="greater").pvalue)
        out[f"S4 H2b PR-AUC {cap}"] = abs(p - j4[cap]["H2b"]["pr_auc"]["wilcoxon_p_one_sided"]) <= 1e-12
    s5df = pd.read_csv(FILES["S5"])
    sm = s5.summarise(s5df)
    j5 = json.loads(FILES["S5j"].read_text(encoding="utf-8"))["results"]
    out["S5 H3a rho"] = abs(sm["H3a"]["spearman_rho"] - j5["H3a"]["spearman_rho"]) <= 1e-12
    out["S5 H3b F-sem p"] = abs(sm["H3b_f_sem_part"]["wilcoxon_p_one_sided"] - j5["H3b_f_sem_part"]["wilcoxon_p_one_sided"]) <= 1e-12
    s7df = pd.concat([pd.read_csv(FILES["S7"]), s7.weighting_rows()], ignore_index=True)
    sm7 = s7.summarise(s7df)["H4"]
    j7 = json.loads(FILES["S7j"].read_text(encoding="utf-8"))["results"]["H4"]
    out["S7 H4 p"] = abs(sm7["p_for_holm"] - j7["p_for_holm"]) <= 1e-12
    return out


# ---------------------------------------------------------------- confirmatory hypotheses
def three_of_five(fam: dict, thr: float) -> dict:
    ps = []
    for v in fam.values():
        v["qualifies"] = bool(v["drop"] is not None and v["drop"] >= thr and v["ci95"][0] is not None and v["ci95"][0] > 0)
        ps.append(v["p_family"] if v["qualifies"] else 1.0)
    p3 = sorted(ps)[2]
    return {"families": fam, "qualifying": int(sum(v["qualifies"] for v in fam.values())), "p3": p3, "p": min(1.0, 3 * p3)}


def ablation(cap: str, boots: dict, full: str, reduced: str, thr: float) -> dict:
    fam = {}
    for m in GRIDS:
        a, r = boots[(cap, full, m)], boots[(cap, reduced, m)]
        drop = 1 - np.nanmean(r, axis=1) / np.nanmean(a, axis=1)
        fam[m] = {"drop": r6(drop[0]), "ci95": ci(drop[1:]),
                  "p_family": float((1 + np.sum(drop[1:] <= 0)) / (B + 1))}
    return three_of_five(fam, thr)


def h2b(s4: pd.DataFrame, cap: str, shares_col: str = "share_A") -> dict:
    b, r = s4[(s4.capture == cap) & (s4.protocol == "blocked")], s4[(s4.capture == cap) & (s4.protocol == "random")]
    bm = b.groupby(["model", "feature_set"])[["pr_auc", "share_S", "share_A", "share_C", "share_U"]].mean()
    rm = r.groupby(["model", "feature_set"])[["pr_auc", "share_S", "share_A", "share_C", "share_U"]].mean()
    for t in (bm, rm):
        t["ars_no_u"] = t["share_A"] / (t["share_S"] + t["share_A"] + t["share_C"])
    pr = pd.concat([rm["pr_auc"].rename("r"), bm["pr_auc"].rename("b")], axis=1).dropna()
    keep = [(m, fs) for m in ATTRIBUTED for fs in ("F-all", "F-chatz")]
    ar = pd.concat([rm[shares_col].rename("r"), bm[shares_col].rename("b")], axis=1).loc[keep].dropna()
    return {"pr_auc": {**wilcoxon_greater((pr["r"] - pr["b"]).to_numpy()), "mean_random": r6(pr["r"].mean()),
                       "mean_blocked": r6(pr["b"].mean())},
            "ars": {**wilcoxon_greater((ar["r"] - ar["b"]).to_numpy()), "column": shares_col,
                    "mean_random": r6(ar["r"].mean()), "mean_blocked": r6(ar["b"].mean())}}


def median_ars(s4: pd.DataFrame, cap: str) -> dict:
    b = s4[(s4.capture == cap) & (s4.protocol == "blocked") & (s4.feature_set == "F-all") & s4.model.isin(ATTRIBUTED)]
    sh = b.groupby("model")[["share_S", "share_A", "share_C", "share_U"]].mean()
    no_u = sh["share_A"] / (sh["share_S"] + sh["share_A"] + sh["share_C"])
    return {"median_ars": r6(sh["share_A"].median()), "median_ars_without_u": r6(no_u.median())}


def h3(s5df: pd.DataFrame) -> dict:
    sm = s5.summarise(s5df)
    cfg = pd.DataFrame(sm["configurations"]).T
    cfg.index = pd.MultiIndex.from_tuples([tuple(k.split(" | ")) for k in cfg.index], names=["direction", "feature_set", "model"])
    h = cfg.dropna(subset=["ars", "G"]).reset_index()
    rho = float(spearmanr(h["ars"], h["G"]).statistic)
    rng, boot, families = np.random.default_rng(0), [], h["model"].unique()
    for _ in range(B):
        pick = pd.concat([h[h["model"] == m] for m in rng.choice(families, len(families), replace=True)])
        if pick["ars"].nunique() > 1 and pick["G"].nunique() > 1:
            boot.append(spearmanr(pick["ars"], pick["G"]).statistic)
    boot = np.array(boot)
    h3a = {"configurations": int(len(h)), "rho": r6(rho), "ci95": [r6(v) for v in np.percentile(boot, [2.5, 97.5])],
           "replicates_used": int(len(boot)), "p": float((1 + np.sum(boot <= 0)) / (len(boot) + 1))}
    pair = cfg["G"].unstack("feature_set")[["F-sem", "F-all"]].dropna()
    fsem = {**wilcoxon_greater((pair["F-all"] - pair["F-sem"]).to_numpy()),
            "median_G_f_sem": r6(pair["F-sem"].median()), "median_G_f_all": r6(pair["F-all"].median())}
    s6 = json.loads(FILES["S6j"].read_text(encoding="utf-8"))["results"]
    target = {"AWID3->AWID2": "awid2", "AWID2->AWID3": "awid3_evil_twin"}
    rr = [(s6[target[k[0]]]["pr_auc"], v) for k, v in cfg["pr_auc"].items() if k[1] == "F-all"]
    rl, ml = np.array(rr).T
    rule = {**wilcoxon_greater(rl - ml), "note": "exploratory part (deviation 9)"}
    return {"H3a": h3a, "H3b": {"f_sem_part": fsem, "rule_part": rule, "p": max(fsem["p"], rule["p"])}}


def h4() -> dict:
    df = pd.concat([pd.read_csv(FILES["S7"]), s7.weighting_rows()], ignore_index=True)
    ind = df[df["part"] == "in"].groupby(["where", "model", "arm"])[["pr_auc", "ars"]].mean()
    tr = df[df["part"] == "transfer"]
    t2t = tr[tr["kind"] == "t2t"].groupby(["where", "model", "arm", "seed"])["pr_auc"].mean()
    s2t = tr[tr["kind"] == "s2t"].set_index(["where", "model", "arm", "seed"])["pr_auc"]
    g = (1 - s2t / t2t).dropna().groupby(level=["where", "model", "arm"]).mean()
    pi = ind["pr_auc"].unstack("arm")[["smote", "weighting"]].dropna()
    pa = ind["ars"].unstack("arm")[["smote", "weighting"]].dropna()
    pg = g.unstack("arm")[["smote", "weighting"]].dropna()
    dg = (pg["smote"] - pg["weighting"]).to_numpy()
    rng = np.random.default_rng(0)
    boot = [rng.choice(dg, len(dg)).mean() for _ in range(B)]
    lo, hi = np.percentile(boot, [2.5, 97.5])
    i, iii = wilcoxon_greater((pi["smote"] - pi["weighting"]).to_numpy()), wilcoxon_greater((pa["smote"] - pa["weighting"]).to_numpy())
    ii = {"values": int(len(dg)), "mean_dG": r6(dg.mean()), "ci95": [r6(lo), r6(hi)], "holds": bool(dg.mean() >= 0 or lo <= 0 <= hi)}
    return {"i": i, "ii": ii, "iii": iii, "p": max(i["p"], iii["p"]),
            "note": "with 4 pairs the smallest one-sided exact p is 1/16 = 0.0625 (journal, 2026-11-22)"}


# ---------------------------------------------------------------- descriptive block-bootstrap intervals
def descriptive(cap: str, dump: Path, boots: dict, counts, y_blocks, ix, rng) -> tuple[list, dict]:
    rows = []
    pos = [np.flatnonzero(ix["window_block"] == k) for k in range(5)]
    t, st = ix["window_type"], ix["window_subtype"]
    masks = {"ET-B": [(t[p] == 0) & np.isin(st[p], [5, 8]) for p in pos], "ET-D": [t[p] == 2 for p in pos]}
    clean = ix["clean_rows"]
    ccid = np.arange(len(clean)) // CHUNK
    nc = ccid[-1] + 1
    ccounts = np.stack([np.bincount(rng.integers(0, nc, nc), minlength=nc) for _ in range(B)])
    for fs, m in rv5.BLOCKED:
        s_blocks = [np.load(rv5.dump_path(dump, "blocked", fs, m, k))["test_scores"] for k in range(5)]
        row = {"capture": cap, "protocol": "blocked", "feature_set": fs, "model": m}
        a = boots.get((cap, fs, m))
        if a is None:
            a = boot_ap(y_blocks, s_blocks, counts)
        mean = np.nanmean(a, axis=1)
        row.update({"pr_auc": r6(mean[0]), "pr_auc_ci95": ci(mean[1:])})
        for name, mk in masks.items():
            sub = boot_ap(y_blocks, s_blocks, counts, mk)
            if np.isfinite(sub[0]).any():
                ms = np.nanmean(sub, axis=1)
                row.update({f"pr_auc_{name}": r6(ms[0]), f"pr_auc_{name}_ci95": ci(ms[1:])})
        fpr = []
        for k in range(5):
            z = np.load(rv5.dump_path(dump, "blocked", fs, m, k))
            al = (z["clean_scores"] >= float(z["threshold"])).astype(np.float64)
            per_chunk = np.bincount(ccid, weights=al, minlength=nc)
            size = np.bincount(ccid, minlength=nc)
            fpr.append(np.r_[al.mean(), (ccounts @ per_chunk) / (ccounts @ size)])
        f = np.mean(fpr, axis=0)
        row.update({"clean_fpr": r6(f[0]), "clean_fpr_ci95": ci(f[1:])})
        rows.append(row)
    # random vs blocked per block, on the random-test frames of each block
    rnd = ix["random_rows"]
    rpos = np.searchsorted(ix["window_rows"], rnd)
    rblock = ix["window_block"][rpos]
    gaps = {}
    for fs, m in rv5.RANDOM:
        sr = np.load(rv5.dump_path(dump, "random", fs, m, -1))["test_scores"]
        sb = np.concatenate([np.load(rv5.dump_path(dump, "blocked", fs, m, k))["test_scores"] for k in range(5)])[rpos]
        per = []
        for k in range(5):
            sel = rblock == k
            local = rpos[sel] - pos[k][0]                      # position within block k
            y = y_blocks[k][local]
            if y.sum() == 0:
                per.append({"d": None, "ci95": [None, None]})
                continue
            cm = local // CHUNK
            a1, a2 = Sorted(y, sr[sel]), Sorted(y, sb[sel])
            d = [a1.ap() - a2.ap()] + [a1.ap(counts[k][b][cm].astype(float)) - a2.ap(counts[k][b][cm].astype(float))
                                       for b in range(B)]
            d = np.array(d)
            per.append({"d": r6(d[0]), "ci95": ci(d[1:])})
        gaps[f"{fs} {m}"] = per
    return rows, gaps


def main() -> None:
    t0 = time.time()
    paths = load_paths()
    s4 = pd.read_csv(FILES["S4"])
    rep = reproduce(s4)
    print(f"[S8] stored seed-level values reproduced: {rep}", flush=True)
    rv5j = json.loads(FILES["RV5"].read_text(encoding="utf-8"))
    rng = np.random.default_rng(SEED)
    boots, desc_rows, gaps, redraws, check = {}, [], {}, {}, {}
    for cap in CAPTURES:
        dump = paths["interim_dir"] / "rv5" / cap
        for f in dump.glob("*.npz"):
            key = f"{cap}/{f.name}"
            if key in rv5j["dump_sha256"] and sha256_file(f) != rv5j["dump_sha256"][key]:
                raise RuntimeError(f"{f.name}: SHA-256 differs from RV5_predictions.json")
        ix = dict(np.load(dump / "index.npz"))
        y_all = np.load(paths["interim_dir"] / f"awid3_{cap}_y.npy")[ix["window_rows"]]
        y_blocks = [y_all[ix["window_block"] == k].astype(np.float64) for k in range(5)]
        counts, redraws[cap] = draws(y_blocks, rng)
        for fs in ("F-all", "F-noFV", "F-noA"):
            for m in GRIDS:
                s_blocks = [np.load(rv5.dump_path(dump, "blocked", fs, m, k))["test_scores"] for k in range(5)]
                boots[(cap, fs, m)] = boot_ap(y_blocks, s_blocks, counts)
                ref = [average_precision_score(y, s) for y, s in zip(y_blocks, s_blocks)]
                check[f"{cap} {fs} {m}"] = float(np.max(np.abs(boots[(cap, fs, m)][0] - ref)))
        # weighted AP = AP on the resampled frames, first replicate, one model
        k0 = 0
        cid = np.arange(len(y_blocks[k0])) // CHUNK
        rows = np.repeat(np.arange(len(cid)), counts[k0][0][cid])
        s0 = np.load(rv5.dump_path(dump, "blocked", "F-all", "XGB", k0))["test_scores"]
        check[f"{cap} weighted = resampled"] = abs(average_precision_score(y_blocks[k0][rows], s0[rows])
                                                    - boots[(cap, "F-all", "XGB")][1, k0])
        print(f"[S8] {cap}: ablation bootstraps done ({time.time() - t0:.0f} s)", flush=True)
        dr, gp = descriptive(cap, dump, boots, counts, y_blocks, ix, rng)
        desc_rows += dr
        gaps[cap] = gp
        print(f"[S8] {cap}: descriptive intervals done ({time.time() - t0:.0f} s)", flush=True)
    if max(check.values()) > 1e-9:
        raise RuntimeError(f"weighted AP check failed: {check}")
    res = {"H1c": {cap: ablation(cap, boots, "F-all", "F-noFV", 0.20) for cap in CAPTURES},
           "H2a": {cap: {**ablation(cap, boots, "F-all", "F-noA", 0.10), **median_ars(s4, cap)} for cap in CAPTURES},
           "H2b": {cap: h2b(s4, cap) for cap in CAPTURES}}
    res["H1c"]["p"] = max(res["H1c"][c]["p"] for c in CAPTURES)
    res["H2a"]["p"] = max(res["H2a"][c]["p"] for c in CAPTURES)
    res["H2b"]["p"] = max(res["H2b"][c][part]["p"] for c in CAPTURES for part in ("pr_auc", "ars"))
    res.update(h3(pd.read_csv(FILES["S5"])))
    res["H4"] = h4()
    p = {h: float(res[h]["p"]) for h in HYPOTHESES}
    adj = holm(p)
    verdict = {}
    for h in HYPOTHESES:
        if h == "H1c":
            thresholds = all(res[h][c]["qualifying"] >= 3 for c in CAPTURES)
        elif h == "H2a":
            thresholds = all(res[h][c]["qualifying"] >= 3 and res[h][c]["median_ars"] >= 0.25 for c in CAPTURES)
        elif h == "H3a":
            thresholds = res[h]["rho"] > 0 and res[h]["ci95"][0] > 0
        elif h == "H4":
            thresholds = res[h]["ii"]["holds"]
        else:
            thresholds = True
        verdict[h] = {"p": r6(p[h]), "p_holm": r6(adj[h]), "thresholds_hold": bool(thresholds),
                      "verdict": "supported" if adj[h] < ALPHA and thresholds else "not supported"}
    # sensitivity: ARS without U (S4 only; S5 and S7 store the A share alone)
    sens = {"H2a_median_ars_without_u": {c: res["H2a"][c]["median_ars_without_u"] for c in CAPTURES},
            "H2b_ars_part_without_u": {c: h2b(s4, c, "ars_no_u")["ars"] for c in CAPTURES},
            "not_available": "H3a and H4 (iii): S5 and S7 store the A share only"}
    out = {"reproduced_seed_level_values": rep, "weighted_ap_checks_max_abs_diff": r6(max(check.values())),
           "bootstrap": {"replicates": B, "chunk_frames": CHUNK, "seed": SEED, "redraws": redraws},
           "hypotheses": res, "holm": verdict, "sensitivity_ars_without_u": sens,
           "random_vs_blocked_per_block": gaps}
    pd.DataFrame(desc_rows).to_csv(RES / "S8_bootstrap.csv", index=False)
    inputs = {p.name: sha256_file(p) for p in FILES.values()}
    path = write_result("S8_statistics", out, run_metadata("scripts/24_s8_statistics.py", inputs_sha256=inputs))
    print(f"[S8] done -> {path} ({time.time() - t0:.0f} s)", flush=True)
    for h, v in verdict.items():
        print(f"  {h}: p = {v['p']:.4g}, Holm p = {v['p_holm']:.4g}, thresholds {v['thresholds_hold']} -> {v['verdict']}", flush=True)


if __name__ == "__main__":
    main()
