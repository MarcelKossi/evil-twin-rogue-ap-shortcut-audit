"""Exploratory (plan item 7 of 2026-11-22; journal 2026-12-02) - F-sem+: semantic fields plus
802.11 consistency features computed per network.

Part 1 (cached in data/interim/rv9_*_derived.npy): for each announcement (beacon or probe response),
in frame order, from the frames seen before it in the same capture:
  d.mfpc                 the MFPC bit of the RSN element (missing when the frame carries none);
  d.profile_change_ssid  1 if the security profile (MFPC value, or no RSN element) differs from the
                         first one announced for the same SSID, else 0;
  d.tsf_regress          1 if the TSF timestamp is lower than the previous one from the same BSSID;
  d.seq_gap              sequence-number gap to the previous announcement of the same BSSID (mod 4096).
  Other frames: missing. Rows follow S2b (AWID3) and S5a (AWID2 kept rows).
Part 2 (results/RV9_runs.csv, finished runs skipped): F-sem+ = F-sem fields + the four features.
  in-domain  S4 blocked protocol, RF and XGB, seed 0, AWID3 Rogue_AP and Evil_Twin: PR-AUC, ET-B and
             ET-D PR-AUC per block, clean-period rate at the tuned threshold, attribution per field;
  transfer   seed 0, RF and XGB, as S5 (AWID3 Evil_Twin <-> AWID2, all frames) and as RV8
             (AWID3 Rogue_AP <-> AWID2, announcements); F-sem fields kept in the source + the four features.

Usage (from the repository root):
    python scripts/23_rv9_fsem_plus.py
    python scripts/23_rv9_fsem_plus.py --summary-only
Output: results/RV9_runs.csv, results/RV9_fsem_plus.json
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.attribution import mean_abs_attribution  # noqa: E402
from src.frames import iter_parquet  # noqa: E402
from src.modeling import Capture, make_folds, fit, pr_auc, predict, tune  # noqa: E402
from src.utils import ROOT, load_paths, run_metadata, sha256_file, write_result  # noqa: E402


def _load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


s4 = _load("s4", "08_s4_reliance.py")              # SETS, eval_sample
s5p = _load("s5p", "12_s5_prepare.py")             # awid2_names, awid2_chunks, s2b
s5 = _load("s5", "13_s5_transfer.py")              # load, kept_fields, sets_for, awid2_fold
rv8 = _load("rv8", "22_rv8_announcement_transfer.py")
s2b = s5p.s2b
RUNS = ROOT / "results" / "RV9_runs.csv"
DERIVED = ["d.mfpc", "d.profile_change_ssid", "d.tsf_regress", "d.seq_gap"]
SRC_COLS = ["wlan.fc.type", "wlan.fc.subtype", "wlan.ssid", "wlan.bssid", "wlan.rsn.capabilities.mfpc",
            "wlan.fixed.timestamp", "wlan.seq"]
MODELS = ("RF", "XGB")
KEY = ["part", "setting", "kind", "model", "fold"]
COLUMNS = KEY + ["params", "fields", "threshold", "pr_auc", "prevalence", "pr_auc_ET-B", "prevalence_ET-B", "attack_ET-B",
                 "pr_auc_ET-D", "attack_ET-D", "clean_fpr", "distinct_scores", "attribution", "seconds"]


# ---------------------------------------------------------------- part 1
class State:
    def __init__(self):
        self.first_profile, self.last_tsf, self.last_seq = {}, {}, {}


def derive(df: pd.DataFrame, st: State) -> np.ndarray:
    """Columns: announcement flag, then DERIVED. Frame order within df is capture order."""
    t, s = s2b.parse_numeric(df["wlan.fc.type"]).to_numpy(), s2b.parse_numeric(df["wlan.fc.subtype"]).to_numpy()
    ann = (t == 0) & np.isin(s, [5, 8])
    out = np.full((len(df), 1 + len(DERIVED)), np.nan, dtype=np.float32)
    out[:, 0] = ann
    idx = np.flatnonzero(ann)
    mfpc = s2b.parse_numeric(df["wlan.rsn.capabilities.mfpc"]).to_numpy()[idx]
    tsf = s2b.parse_numeric(df["wlan.fixed.timestamp"]).to_numpy()[idx]
    seq = s2b.parse_numeric(df["wlan.seq"]).to_numpy()[idx]
    ssid = df["wlan.ssid"].fillna("").astype(str).to_numpy()[idx]
    bssid = df["wlan.bssid"].fillna("").astype(str).str.lower().to_numpy()[idx]
    change, regress, gap = (np.full(len(idx), np.nan) for _ in range(3))
    for i in range(len(idx)):
        prof = "none" if np.isnan(mfpc[i]) else str(int(mfpc[i]))
        change[i] = float(prof != st.first_profile.setdefault(ssid[i], prof))
        b = bssid[i]
        if not np.isnan(tsf[i]):
            if b in st.last_tsf:
                regress[i] = float(tsf[i] < st.last_tsf[b])
            st.last_tsf[b] = tsf[i]
        if not np.isnan(seq[i]):
            if b in st.last_seq:
                gap[i] = (seq[i] - st.last_seq[b]) % 4096
            st.last_seq[b] = seq[i]
    out[idx, 1], out[idx, 2], out[idx, 3], out[idx, 4] = mfpc, change, regress, gap
    return out


def derive_awid3(paths: dict, name: str) -> np.ndarray:
    path = paths["interim_dir"] / f"rv9_awid3_{name}_derived.npy"
    if path.exists():
        return np.load(path)
    st, parts, fns = State(), [], []
    for df in iter_parquet(paths["interim_dir"] / f"awid3_{name}.parquet", ["frame.number", "Label"] + SRC_COLS, 200_000):
        df = df.loc[s2b.valid_rows(df)]
        parts.append(derive(df, st))
        fns.append(s2b.parse_numeric(df["frame.number"]).to_numpy("int64"))
    d, fn = np.concatenate(parts), np.concatenate(fns)
    if not np.array_equal(fn, np.load(paths["interim_dir"] / f"awid3_{name}_fn.npy")):
        raise RuntimeError(f"{name}: rows differ from S2b")
    np.save(path, d)
    return d


def derive_awid2(paths: dict) -> np.ndarray:
    path = paths["interim_dir"] / "rv9_awid2_derived.npy"
    if path.exists():
        return np.load(path)
    st, parts, ys = State(), [], []
    for _, df in s5p.awid2_chunks(paths["awid2_dir"], s5p.awid2_names()):
        df = df.loc[df["class"].isin(["normal", "evil_twin"])]
        parts.append(derive(df, st))
        ys.append((df["class"] == "evil_twin").to_numpy(np.int8))
    d = np.concatenate(parts)
    if not np.array_equal(np.concatenate(ys), np.load(paths["interim_dir"] / "s5_awid2_y.npy")):
        raise RuntimeError("AWID2: rows differ from S5a")
    np.save(path, d)
    return d


def with_derived(cap: Capture, cols: np.ndarray, d: np.ndarray, extra: list[str], name: str) -> Capture:
    """A capture holding the chosen columns of cap plus the chosen derived features (family S)."""
    j = [DERIVED.index(f) + 1 for f in extra]
    X = np.hstack([cap.rows(np.arange(len(cap.y)), cols), d[:, j]]).astype(np.float32)
    names = [cap.columns[c] for c in cols] + extra
    fams = {**{cap.columns[c]: cap.families.get(cap.columns[c], "U") for c in cols}, **{f: "S" for f in extra}}
    return Capture(name, X, cap.y, cap.fn, names, fams)


def kept_derived(d: np.ndarray) -> list[str]:
    """Derived features not more than 99% missing and not constant in this domain."""
    out = []
    for j, f in enumerate(DERIVED, start=1):
        v = d[:, j]
        ok = v[~np.isnan(v)]
        if len(ok) >= 0.01 * len(v) and len(ok) and ok.min() < ok.max():
            out.append(f)
    return out


def done_keys() -> set:
    if not RUNS.exists():
        return set()
    return set(map(tuple, pd.read_csv(RUNS)[KEY].astype(str).to_numpy()))


def save(r: dict) -> None:
    pd.DataFrame([r]).reindex(columns=COLUMNS).to_csv(RUNS, mode="a", header=not RUNS.exists(), index=False)


# ---------------------------------------------------------------- part 2, in-domain
def in_domain(paths: dict, name: str, d: np.ndarray) -> None:
    interim = paths["interim_dir"]
    cap = Capture.load(interim, name)
    meta = json.loads((interim / f"awid3_{name}_features.json").read_text(encoding="utf-8"))["columns"]
    fams = np.array([cap.families.get(c, "U") for c in cap.columns])
    c2 = with_derived(cap, np.flatnonzero(np.isin(fams, s4.SETS["F-sem"])), d, DERIVED, name)
    cols = np.arange(len(c2.columns))
    folds, clean, _ = make_folds(c2)
    off = {c["name"]: c["offset"] for c in meta}
    tt = cap.rows(np.arange(len(cap.y)), cap.col_index(["wlan.fc.type"]))[:, 0] + off["wlan.fc.type"]
    finished = done_keys()
    for model in MODELS:
        for fold in folds:
            if ("in-domain", name, "blocked", model, str(fold.k)) in finished:
                continue
            t0 = time.time()
            params, thr = tune(c2, model, fold, cols)
            m, _, _ = fit(c2, model, params, 0, fold.train, cols, sample_seed=fold.k)
            s, y = predict(m, c2, fold.test, cols), c2.y[fold.test]
            ann, data = d[fold.test, 0] == 1, tt[fold.test] == 2
            cl = predict(m, c2, clean, cols)
            E = s4.eval_sample(c2, fold.test, seed=fold.k)
            imp = mean_abs_attribution(m, model, c2.rows(E, cols))
            r = {"part": "in-domain", "setting": name, "kind": "blocked", "model": model, "fold": fold.k,
                 "params": json.dumps(params), "fields": "|".join(c2.columns), "threshold": thr,
                 "pr_auc": pr_auc(y, s), "pr_auc_ET-B": pr_auc(y[ann], s[ann]), "attack_ET-B": int(y[ann].sum()),
                 "pr_auc_ET-D": pr_auc(y[data], s[data]), "attack_ET-D": int(y[data].sum()),
                 "clean_fpr": float((cl >= thr).mean()),
                 "attribution": json.dumps({f: round(float(v), 6) for f, v in zip(c2.columns, imp / imp.sum())})
                 if imp is not None and imp.sum() > 0 else "", "seconds": round(time.time() - t0, 1)}
            save(r)
            print(f"[RV9] in-domain {name} {model} fold {fold.k}  PR-AUC {r['pr_auc']:.4f}  ET-B {r['pr_auc_ET-B']:.4f}"
                  f"  ET-D {r['pr_auc_ET-D']:.4f}  ({r['seconds']:.0f} s)", flush=True)


# ---------------------------------------------------------------- part 2, transfer
def transfer(paths: dict, setting: str, caps: dict, derived: dict, meta_cols: list[dict], folds: dict) -> None:
    finished = done_keys()
    for direction, (src, tgt) in rv8.DIRECTIONS.items():
        S0, T0 = caps[src], caps[tgt]
        fields = s5.kept_fields(S0, meta_cols, src)
        sem = s5.sets_for(S0, fields)["F-sem"]
        extra = kept_derived(derived[src])
        S = with_derived(S0, sem, derived[src], extra, S0.name)
        T = with_derived(T0, sem, derived[tgt], extra, T0.name)
        cols = np.arange(len(S.columns))
        for model in MODELS:
            jobs = [("s2t", folds[src][0], -1)] + [("t2t", f, f.k) for f in folds[tgt]]
            for kind, fold, k in jobs:
                if ("transfer", f"{setting} {direction}", kind, model, str(k)) in finished:
                    continue
                t0 = time.time()
                cap = S if kind == "s2t" else T
                params, _ = tune(cap, model, fold, cols)
                rows = np.arange(len(S.y)) if kind == "s2t" else fold.train
                m, _, _ = fit(cap, model, params, 0, rows, cols, sample_seed=max(k, 0))
                test = np.arange(len(T.y)) if kind == "s2t" else fold.test
                s, y = predict(m, T, test, cols), T.y[test]
                ann = derived[tgt][test, 0] == 1
                r = {"part": "transfer", "setting": f"{setting} {direction}", "kind": kind, "model": model, "fold": k,
                     "params": json.dumps(params), "fields": "|".join(S.columns),
                     "pr_auc": pr_auc(y, s), "prevalence": float(y.mean()),
                     "pr_auc_ET-B": pr_auc(y[ann], s[ann]), "prevalence_ET-B": float(y[ann].mean()) if ann.any() else np.nan,
                     "distinct_scores": int(len(np.unique(s))), "seconds": round(time.time() - t0, 1)}
                save(r)
                print(f"[RV9] transfer {setting} {direction} {kind} {model} fold {k:>2}  PR-AUC {r['pr_auc']:.4f}"
                      f"  ET-B {r['pr_auc_ET-B']:.4f}  ({r['seconds']:.0f} s)", flush=True)


def run(paths: dict) -> None:
    interim = paths["interim_dir"]
    d3 = {n: derive_awid3(paths, n) for n in ("rogue_ap", "evil_twin")}
    d2 = derive_awid2(paths)
    print("[RV9] derived features ready", flush=True)
    for n in ("rogue_ap", "evil_twin"):
        in_domain(paths, n, d3[n])
    # as S5: AWID3 Evil_Twin <-> AWID2, all frames
    caps, meta = s5.load(interim)
    folds = {"awid3": make_folds(caps["awid3"])[0], "awid2": [s5.awid2_fold(caps["awid2"])]}
    transfer(paths, "S5", caps, {"awid3": d3["evil_twin"], "awid2": d2}, meta, folds)
    # as RV8: AWID3 Rogue_AP <-> AWID2, announcements
    m8 = json.loads((interim / "rv8_features.json").read_text(encoding="utf-8"))
    caps8 = rv8.load(interim, m8)
    sub = {"awid3": d3["rogue_ap"][d3["rogue_ap"][:, 0] == 1], "awid2": d2[d2[:, 0] == 1]}
    for tag in sub:
        if len(sub[tag]) != len(caps8[tag].y):
            raise RuntimeError(f"RV8 {tag}: {len(caps8[tag].y)} announcements, {len(sub[tag])} derived")
    folds8 = {"awid3": make_folds(caps8["awid3"])[0], "awid2": [rv8.awid2_fold(caps8["awid2"], interim)]}
    transfer(paths, "RV8", caps8, sub, m8["columns"], folds8)


# ---------------------------------------------------------------- summary
def kappa(ap, p):
    return (ap - p) / (1 - p)


def summarise(df: pd.DataFrame) -> dict:
    out = {"in_domain": {}, "transfer": {}, "readings": {}}
    s4r = pd.read_csv(ROOT / "results" / "S4_runs.csv")
    ind = df[df["part"] == "in-domain"]
    for (name, model), g in ind.groupby(["setting", "model"]):
        ref = s4r[(s4r.capture == name) & (s4r.protocol == "blocked") & (s4r.feature_set == "F-sem")
                  & (s4r.model == model) & (s4r.seed == 0)].sort_values("fold")
        att = [json.loads(a) for a in g["attribution"] if isinstance(a, str) and a]
        out["in_domain"][f"{name} {model}"] = {
            "folds": int(len(g)), "pr_auc": [round(v, 4) for v in g.sort_values("fold")["pr_auc"]],
            "pr_auc_f_sem_s4": [round(v, 4) for v in ref["pr_auc"]],
            "pr_auc_ET-B": [None if pd.isna(v) else round(v, 4) for v in g.sort_values("fold")["pr_auc_ET-B"]],
            "pr_auc_ET-D": [None if pd.isna(v) else round(v, 4) for v in g.sort_values("fold")["pr_auc_ET-D"]],
            "clean_fpr": [round(v, 6) for v in g.sort_values("fold")["clean_fpr"]],
            "clean_fpr_f_sem_s4": [round(v, 6) for v in ref["clean_fpr"]],
            "mean_attribution_derived": {f: round(float(np.mean([a.get(f, 0.0) for a in att])), 4) for f in DERIVED} if att else {}}
    for name in ind["setting"].unique():
        etb = {m: float(np.nanmean(ind[(ind.setting == name) & (ind.model == m)]["pr_auc_ET-B"])) for m in MODELS}
        n_folds = int((ind.setting == name).sum())
        out["readings"][f"in-domain {name}"] = {
            "mean_ET-B": {m: round(v, 4) for m, v in etb.items()},
            "reading": ("not read" if n_folds < 10 else "detects" if all(v >= 0.9 for v in etb.values())
                        else "does not" if all(v < 0.6 for v in etb.values()) else "partly")}
    tr = df[df["part"] == "transfer"]
    counts = {}
    for (setting, model), g in tr.groupby(["setting", "model"]):
        s, t = g[g.kind == "s2t"], g[g.kind == "t2t"]
        if s.empty or t.empty:
            continue
        s = s.iloc[0]
        rec = {"pr_auc_s2t": round(float(s["pr_auc"]), 4), "pr_auc_t2t": round(float(t["pr_auc"].mean()), 4),
               "pr_auc_ET-B_s2t": None if pd.isna(s["pr_auc_ET-B"]) else round(float(s["pr_auc_ET-B"]), 4),
               "pr_auc_ET-B_t2t": None if t["pr_auc_ET-B"].isna().all() else round(float(t["pr_auc_ET-B"].mean()), 4),
               "distinct_target_scores": int(s["distinct_scores"]), "fields": s["fields"]}
        # transfer on announcements: ET-B PR-AUC >= 0.5 and Gc <= 0.5 (kappa with the ET-B prevalence)
        ok = False
        if rec["pr_auc_ET-B_s2t"] is not None and rec["pr_auc_ET-B_t2t"] is not None and rec["pr_auc_ET-B_t2t"] >= 0.5:
            k_in = float(np.mean([kappa(a, p) for a, p in zip(t["pr_auc_ET-B"], t["prevalence_ET-B"])]))
            gc = 1 - kappa(s["pr_auc_ET-B"], s["prevalence_ET-B"]) / k_in if k_in > 0 else np.nan
            rec["Gc_ET-B"] = None if not np.isfinite(gc) else round(float(gc), 4)
            ok = bool(s["pr_auc_ET-B"] >= 0.5 and np.isfinite(gc) and gc <= 0.5)
        rec["transfers"] = ok
        out["transfer"][f"{setting} {model}"] = rec
        pairing = setting.split()[0]
        counts.setdefault(pairing, []).append(ok)
    for pairing, v in counts.items():
        n = sum(v)
        out["readings"][f"transfer {pairing}"] = {"configurations": len(v), "transfer": n,
                                                  "reading": "not read" if len(v) < 4 else
                                                  "yes" if n >= 3 else "no" if n == 0 else "partly"}
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--summary-only", action="store_true")
    args = parser.parse_args()
    paths = load_paths()
    if not args.summary_only:
        run(paths)
    interim = paths["interim_dir"]
    inputs = {p.name: sha256_file(p) for p in sorted(interim.glob("rv9_*_derived.npy"))}
    out = write_result("RV9_fsem_plus", {"derived_features": DERIVED, "results": summarise(pd.read_csv(RUNS))},
                       run_metadata("scripts/23_rv9_fsem_plus.py", inputs_sha256=inputs))
    print(f"[RV9] done -> {out}", flush=True)
    for k, v in json.loads(out.read_text(encoding="utf-8"))["results"]["readings"].items():
        print(f"  {k}: {v}", flush=True)


if __name__ == "__main__":
    main()
