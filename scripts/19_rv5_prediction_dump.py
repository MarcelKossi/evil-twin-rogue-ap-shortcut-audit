"""Exploratory (plan item 4 of 2026-11-22; journal 2026-11-27) - seed-0 prediction dump.

Refits, with seed 0 and the hyperparameters stored in results/S3_runs.csv and S4_runs.csv (no new
tuning), the seed-0 models that S8 needs, and saves their scores in data/interim/rv5/ (not
tracked), one file per fold model; a fold model already saved is skipped on a re-run.
  blocked  S3 F-all, F-noFV (5 families) and F-filter (DT3); S4 F-noA, F-sem, F-chatz (5 families).
           S4 F-all blocked is the same model as S3 F-all and is saved once. Per fold model: scores
           of the test block and of the clean period, and the threshold (stored by S3; rebuilt for
           the S4 sets as `tune` built it: seed-0 fit on the tuning rows, F1-best threshold on the
           validation block; also rebuilt for F-all, as a check against the S3 threshold).
  random   S4 F-all, F-noA, F-sem, F-chatz (5 families), hyperparameters stored by S4, threshold 0.5.
  For F-all and F-chatz with LR, DT, RF and XGB: mean |attribution| per field on the S4 evaluation
  sample of each blocked fold.

The summary then reads the saved scores:
  reproduction  PR-AUC within 1e-6 of the stored seed-0 value, clean-period false-positive rate equal
                to the stored one, F-all threshold equal to the S3 threshold, family shares rebuilt
                from the per-field vectors within 1e-6 of the S4 shares;
  a  random vs blocked per block, on the random-test frames of each block;
  b  sub-tasks per block (ET-B beacons and probe responses, ET-D data frames; ET-M counted only);
  c  clean-period alarms of the blocked models;
  and writes the per-field attributions to results/RV5_field_attribution.csv.
Block-bootstrap confidence intervals are computed by the S8 script from the saved scores.

Usage (from the repository root):
    python scripts/19_rv5_prediction_dump.py                       # dump, then the summary
    python scripts/19_rv5_prediction_dump.py --captures rogue_ap
    python scripts/19_rv5_prediction_dump.py --summary-only
Output: data/interim/rv5/<capture>/*.npz, results/RV5_predictions.json, results/RV5_field_attribution.csv
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.attribution import mean_abs_attribution  # noqa: E402
from src.modeling import (FILTER_VARIABLES, GRIDS, Capture, f1_threshold, fit, make_folds, pr_auc,  # noqa: E402
                          predict, random_window_fold)
from src.utils import ROOT, load_paths, run_metadata, sha256_file, write_result  # noqa: E402


def _load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


s4 = _load("s4", "08_s4_reliance.py")          # SETS, CHATZOGLOU_16, FAMILIES, ATTRIBUTED, eval_sample
S3_RUNS, S4_RUNS = ROOT / "results" / "S3_runs.csv", ROOT / "results" / "S4_runs.csv"
S3_SETS = ("F-all", "F-noFV", "F-filter")
BLOCKED = [("F-filter", "DT3")] + [(fs, m) for fs in ("F-all", "F-noFV", "F-noA", "F-sem", "F-chatz") for m in GRIDS]
RANDOM = [(fs, m) for fs in ("F-all", "F-noA", "F-sem", "F-chatz") for m in GRIDS]
ATTR_SETS = ("F-all", "F-chatz")
SUBTASKS = {"ET-B": lambda t, s: (t == 0) & np.isin(s, [5, 8]), "ET-D": lambda t, s: t == 2,
            "ET-M": lambda t, s: (t == 0) & np.isin(s, [10, 12])}
FRAME_CLASS = {0: "management", 1: "control", 2: "data"}
TOL, GAP, CHUNK, CLEAN_RATE = 1e-6, 0.02, 1_000, 1e-3


def r6(v):
    return None if v is None or not np.isfinite(v) else round(float(v), 6)


def set_columns(cap: Capture, fs: str) -> np.ndarray:
    fams = np.array([cap.families.get(c, "U") for c in cap.columns])
    fv = [c for c in FILTER_VARIABLES if c in cap.columns]
    if fs == "F-noFV":
        return cap.col_index([c for c in cap.columns if c not in fv])
    if fs == "F-filter":
        return cap.col_index(fv)
    keep = s4.SETS[fs]                          # same column order as S3 and S4
    return cap.col_index(s4.CHATZOGLOU_16) if keep is None else np.flatnonzero(np.isin(fams, keep))


def stored(runs: dict, cap: str, protocol: str, fold: int, fs: str, model: str, source: str) -> pd.Series:
    d = runs[source]
    sel = (d["capture"] == cap) & (d["fold"] == fold) & (d["feature_set"] == fs) & (d["model"] == model) & (d["seed"] == 0)
    if source == "S4":
        sel &= d["protocol"] == protocol
    rows = d[sel]
    if len(rows) != 1:
        raise RuntimeError(f"{source}: {len(rows)} seed-0 rows for {cap} {protocol} fold {fold} {fs} {model}")
    return rows.iloc[0]


def dump_path(dump: Path, protocol: str, fs: str, model: str, k: int) -> Path:
    return dump / f"{protocol}__{fs}__{model}__{k}.npz"


def save_npz(path: Path, **arrays) -> None:
    tmp = path.with_name(path.stem + ".tmp.npz")
    with open(tmp, "wb") as fh:
        np.savez_compressed(fh, **arrays)
    os.replace(tmp, path)                       # a cut run leaves no half-written dump


def frame_codes(cap: Capture, meta: list[dict], rows: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    off = {c["name"]: c["offset"] for c in meta}
    ts = cap.rows(rows, cap.col_index(["wlan.fc.type", "wlan.fc.subtype"]))
    return ts[:, 0] + off["wlan.fc.type"], ts[:, 1] + off["wlan.fc.subtype"]


# ---------------------------------------------------------------- dump
def dump_capture(cap: Capture, meta: list[dict], runs: dict, dump: Path) -> None:
    folds, clean, _ = make_folds(cap)
    rfold = random_window_fold(cap)
    index = dump / "index.npz"
    if not index.exists():
        window = np.concatenate([f.test for f in folds])
        t_w, s_w = frame_codes(cap, meta, window)
        t_c, s_c = frame_codes(cap, meta, clean)
        save_npz(index, window_rows=window, window_block=np.repeat(np.arange(len(folds)), [len(f.test) for f in folds]),
                 window_fn=cap.fn[window], window_type=t_w, window_subtype=s_w, clean_rows=clean,
                 clean_fn=cap.fn[clean], clean_type=t_c, clean_subtype=s_c, random_rows=rfold.test)
    fams = np.array([cap.families.get(c, "U") for c in cap.columns])
    plan = [("blocked", fs, m, f) for fs, m in BLOCKED for f in folds] + [("random", fs, m, rfold) for fs, m in RANDOM]
    for protocol, fs, model, fold in plan:
        path = dump_path(dump, protocol, fs, model, fold.k)
        if path.exists():
            continue
        t0 = time.time()
        cols = set_columns(cap, fs)
        source = "S3" if protocol == "blocked" and fs in S3_SETS else "S4"
        row = stored(runs, cap.name, protocol, fold.k, fs, model, source)
        params = json.loads(row["params"])
        thr_rebuilt = np.nan
        if protocol == "blocked" and (fs == "F-all" or source == "S4"):
            m0, _, _ = fit(cap, model, params, 0, fold.tune_train, cols, sample_seed=fold.k)
            thr_rebuilt = f1_threshold(cap.y[fold.val], predict(m0, cap, fold.val, cols))
        if protocol == "random":
            thr = 0.5
        else:
            thr = float(row["threshold"]) if source == "S3" else thr_rebuilt
        model_fit, _, _ = fit(cap, model, params, 0, fold.train, cols, sample_seed=max(fold.k, 0))
        test = predict(model_fit, cap, fold.test, cols)
        cl = predict(model_fit, cap, clean, cols) if protocol == "blocked" else np.empty(0, np.float32)
        attr = np.empty(0)
        if protocol == "blocked" and fs in ATTR_SETS and model in s4.ATTRIBUTED:
            E = s4.eval_sample(cap, fold.test, seed=fold.k)
            attr = mean_abs_attribution(model_fit, model, cap.rows(E, cols))
        save_npz(path, test_scores=test, clean_scores=cl, threshold=np.float64(thr),
                 threshold_rebuilt=np.float64(thr_rebuilt), attribution=attr,
                 columns=np.array([cap.columns[c] for c in cols]), families=fams[cols],
                 params=np.array(json.dumps(params)))
        print(f"[RV5] {cap.name} {protocol:<7} fold {fold.k:>2} {fs:<8} {model:<3}  "
              f"PR-AUC {pr_auc(cap.y[fold.test], test):.4f}  ({time.time() - t0:.0f} s)", flush=True)


# ---------------------------------------------------------------- summary
def gap_pattern(d: list) -> str:
    """Pattern of the per-block differences random - blocked (rule of the journal, 2026-11-27)."""
    if any(v is None for v in d):
        return "block without attack frame"
    if all(abs(v) < GAP for v in d):
        return "no gap"
    if all(abs(v) < GAP for v in d[:3]) and max(d[3], d[4]) >= GAP:
        return "concentrated in blocks 3-4"
    return "elsewhere or mixed"


def subtask_scores(y: np.ndarray, s: np.ndarray, t: np.ndarray, st: np.ndarray) -> dict:
    out = {"all": {"n": int(len(y)), "attack": int(y.sum()), "pr_auc": r6(pr_auc(y, s))}}
    for name, f in SUBTASKS.items():
        m = f(t, st)
        out[name] = {"n": int(m.sum()), "attack": int(y[m].sum())}
        if name != "ET-M":                      # deviation 1: counted only
            out[name]["pr_auc"] = r6(pr_auc(y[m], s[m]))
    return out


def summarise_capture(cap: Capture, runs: dict, dump: Path, manifest: dict, attr_rows: list) -> dict:
    ix = dict(np.load(dump / "index.npz"))
    window, block, clean = ix["window_rows"], ix["window_block"], ix["clean_rows"]
    folds, clean_now, _ = make_folds(cap)
    if not (np.array_equal(window, np.concatenate([f.test for f in folds])) and np.array_equal(clean, clean_now)
            and np.array_equal(ix["random_rows"], random_window_fold(cap).test)):
        raise RuntimeError(f"{cap.name}: saved index differs from the current folds")
    n_blocks = len(folds)
    yw = cap.y[window]
    pos = {k: np.flatnonzero(block == k) for k in range(n_blocks)}
    rnd = ix["random_rows"]
    rpos = np.searchsorted(window, rnd)          # random-test frames are window frames
    rblock = block[rpos]
    design = {"blocks": [subtask_scores(yw[p], np.zeros(len(p)), ix["window_type"][p], ix["window_subtype"][p])
                         for p in pos.values()],
              "clean_rows": int(len(clean)),
              "random_test": [{"rows": int((rblock == k).sum()), "attack": int(cap.y[rnd[rblock == k]].sum())}
                              for k in range(n_blocks)]}
    for b in design["blocks"]:
        for v in b.values():
            v.pop("pr_auc", None)
    checks, failures = {"fold_models": 0, "pr_auc": 0.0, "clean_fpr": 0.0, "threshold_f_all": 0.0, "shares": 0.0}, []
    blocked, random_res, flags, clean_high, scores_b = {}, {}, [], [], {}

    def fail(what, cfg, k, mine, theirs):
        failures.append({"check": what, "config": cfg, "fold": k, "dump": mine, "stored": theirs})

    for fs, model in BLOCKED:
        files = [dump_path(dump, "blocked", fs, model, k) for k in range(n_blocks)]
        if not all(f.exists() for f in files):
            continue
        cfg = f"{fs} {model}"
        source = "S3" if fs in S3_SETS else "S4"
        sc = np.empty(len(window), np.float32)
        res = {"per_block": [], "clean": []}
        for k, f in enumerate(files):
            z = np.load(f)
            manifest[f"{cap.name}/{f.name}"] = sha256_file(f)
            s, cl, thr = z["test_scores"], z["clean_scores"], float(z["threshold"])
            sc[pos[k]] = s
            checks["fold_models"] += 1
            refs = [stored(runs, cap.name, "blocked", k, fs, model, source)]
            if fs == "F-all":
                refs.append(stored(runs, cap.name, "blocked", k, fs, model, "S4"))
            ap, fpr = pr_auc(yw[pos[k]], s), float((cl >= thr).mean())
            for ref in refs:
                d_ap, d_fpr = abs(ap - ref["pr_auc"]), abs(fpr - ref["clean_fpr"])
                checks["pr_auc"], checks["clean_fpr"] = max(checks["pr_auc"], d_ap), max(checks["clean_fpr"], d_fpr)
                if not d_ap <= TOL:
                    fail("pr_auc", cfg, k, ap, float(ref["pr_auc"]))
                if not d_fpr <= 1e-12:
                    fail("clean_fpr", cfg, k, fpr, float(ref["clean_fpr"]))
            if source == "S3":                  # the saved threshold is the one in S3_runs.csv
                if not abs(thr - float(refs[0]["threshold"])) <= 1e-12:
                    fail("threshold_saved", cfg, k, thr, float(refs[0]["threshold"]))
            if fs == "F-all":                   # rebuilt as for the S4 sets, against the S3 threshold
                d_thr = abs(float(z["threshold_rebuilt"]) - float(refs[0]["threshold"]))
                checks["threshold_f_all"] = max(checks["threshold_f_all"], d_thr)
                if not d_thr <= 1e-9:
                    fail("threshold_rebuilt", cfg, k, float(z["threshold_rebuilt"]), float(refs[0]["threshold"]))
            if len(z["attribution"]):
                a, fam = z["attribution"], z["families"]
                ref = stored(runs, cap.name, "blocked", k, fs, model, "S4")
                for name, v, fa in zip(z["columns"], a, fam):
                    attr_rows.append({"capture": cap.name, "feature_set": fs, "model": model, "fold": k,
                                      "field": str(name), "family": str(fa), "mean_abs_attribution": float(v)})
                for f4 in s4.FAMILIES:
                    mine = float(a[fam == f4].sum() / a.sum()) if a.sum() > 0 else np.nan
                    theirs = float(ref[f"share_{f4}"])
                    same = (np.isnan(mine) and np.isnan(theirs)) or abs(mine - theirs) <= TOL
                    if np.isfinite(mine) and np.isfinite(theirs):
                        checks["shares"] = max(checks["shares"], abs(mine - theirs))
                    if not same:
                        fail(f"share_{f4}", cfg, k, mine, theirs)
            sub = subtask_scores(yw[pos[k]], s, ix["window_type"][pos[k]], ix["window_subtype"][pos[k]])
            res["per_block"].append(sub)
            for name in ("ET-B", "ET-D"):
                v, a = sub[name].get("pr_auc"), sub["all"]["pr_auc"]
                if v is not None and a is not None and v < 0.5 and a >= 0.9:
                    flags.append({"protocol": "blocked", "config": cfg, "block": k, "subtask": name,
                                  "pr_auc_subtask": v, "pr_auc_all": a, "attack_subtask": sub[name]["attack"]})
            alarm = cl >= thr
            ct = ix["clean_type"][alarm]
            code = (16 * ct + ix["clean_subtype"][alarm]).astype(int)
            codes, counts = np.unique(code, return_counts=True)
            res["clean"].append({"threshold": r6(thr), "alarms": int(alarm.sum()), "rate": r6(alarm.mean()),
                                 "by_class": {FRAME_CLASS.get(int(c), str(c)): int((ct == c).sum()) for c in np.unique(ct)},
                                 "by_type_subtype": {str(c): int(n) for c, n in zip(codes, counts)},
                                 "chunks_with_alarm": int(len(np.unique(np.flatnonzero(alarm) // CHUNK))),
                                 "chunks": int(-(-len(clean) // CHUNK))})
            if alarm.mean() > CLEAN_RATE:
                clean_high.append({"config": cfg, "block": k, "rate": r6(alarm.mean()), "alarms": int(alarm.sum())})
        if (fs, model) in RANDOM:              # kept for (a) only
            scores_b[(fs, model)] = sc
        blocked[cfg] = res

    vs = {}
    for fs, model in RANDOM:
        f = dump_path(dump, "random", fs, model, -1)
        if not f.exists():
            continue
        cfg = f"{fs} {model}"
        z = np.load(f)
        manifest[f"{cap.name}/{f.name}"] = sha256_file(f)
        s = z["test_scores"]
        yr = cap.y[rnd]
        ref = stored(runs, cap.name, "random", -1, fs, model, "S4")
        ap = pr_auc(yr, s)
        checks["fold_models"] += 1
        checks["pr_auc"] = max(checks["pr_auc"], abs(ap - ref["pr_auc"]))
        if not abs(ap - ref["pr_auc"]) <= TOL:
            fail("pr_auc", f"random {cfg}", -1, ap, float(ref["pr_auc"]))
        per = []
        for k in range(n_blocks):
            m = rblock == k
            sub = subtask_scores(yr[m], s[m], ix["window_type"][rpos[m]], ix["window_subtype"][rpos[m]])
            per.append(sub)
            for name in ("ET-B", "ET-D"):
                v, a = sub[name].get("pr_auc"), sub["all"]["pr_auc"]
                if v is not None and a is not None and v < 0.5 and a >= 0.9:
                    flags.append({"protocol": "random", "config": cfg, "block": k, "subtask": name,
                                  "pr_auc_subtask": v, "pr_auc_all": a, "attack_subtask": sub[name]["attack"]})
        random_res[cfg] = {"pr_auc": r6(ap), "per_block": per}
        if (fs, model) in scores_b:
            sb = scores_b[(fs, model)][rpos]
            rv = [per[k]["all"]["pr_auc"] for k in range(n_blocks)]
            bv = [r6(pr_auc(yr[rblock == k], sb[rblock == k])) for k in range(n_blocks)]
            d = [None if a is None or b is None else round(a - b, 6) for a, b in zip(rv, bv)]
            vs[cfg] = {"random": rv, "blocked": bv, "d": d, "pattern": gap_pattern(d)}
    pats = pd.Series({c: v["pattern"] for c, v in vs.items()}, dtype=object)
    counts = {"all": pats.value_counts().to_dict(),
              "F-sem": pats[[c for c in pats.index if c.startswith("F-sem ")]].value_counts().to_dict()}
    n_conc = int((pats == "concentrated in blocks 3-4").sum())
    n_conc_sem = int(counts["F-sem"].get("concentrated in blocks 3-4", 0))
    if cap.name != "evil_twin":
        reading = "no reading (rule set for Evil_Twin)"
    elif len(pats) == 20:
        reading = ("yes" if n_conc >= 15 and n_conc_sem >= 4 else "no" if n_conc <= 5 else "in between")
    else:
        reading = f"not read: {len(pats)} of 20 configurations"
    return {"design": design,
            "reproduction": {**{k: (r6(v) if isinstance(v, float) else v) for k, v in checks.items()},
                             "failures": failures, "all_reproduced": not failures},
            "random_vs_blocked": {"per_config": vs, "pattern_counts": counts,
                                  "concentrated_in_blocks_3_4": n_conc, "of_which_F_sem": n_conc_sem,
                                  "reading": reading},
            "blocked": blocked, "random": random_res,
            "subtask_flags": flags, "clean_rate_above_1e-3": clean_high}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--captures", nargs="+", default=["rogue_ap", "evil_twin"])
    parser.add_argument("--summary-only", action="store_true")
    args = parser.parse_args()
    interim = load_paths()["interim_dir"]
    runs = {"S3": pd.read_csv(S3_RUNS), "S4": pd.read_csv(S4_RUNS)}
    for name in args.captures:
        dump = interim / "rv5" / name
        dump.mkdir(parents=True, exist_ok=True)
        if not args.summary_only:
            meta = json.loads((interim / f"awid3_{name}_features.json").read_text(encoding="utf-8"))["columns"]
            dump_capture(Capture.load(interim, name), meta, runs, dump)
    res, manifest, attr_rows, inputs = {}, {}, [], {}
    for name in ["rogue_ap", "evil_twin"]:
        dump = interim / "rv5" / name
        if not (dump / "index.npz").exists():
            continue
        cap = Capture.load(interim, name)
        print(f"[RV5] summary {name}", flush=True)
        res[name] = summarise_capture(cap, runs, dump, manifest, attr_rows)
        for suffix in ("_features.json", "_X.npy", "_y.npy", "_fn.npy"):
            p = interim / f"awid3_{name}{suffix}"
            inputs[p.name] = sha256_file(p)
    for p in (S3_RUNS, S4_RUNS):
        inputs[p.name] = sha256_file(p)
    pd.DataFrame(attr_rows, columns=["capture", "feature_set", "model", "fold", "field", "family",
                                     "mean_abs_attribution"]).to_csv(ROOT / "results" / "RV5_field_attribution.csv",
                                                                     index=False)
    out = write_result("RV5_predictions", {"results": res, "dump_sha256": manifest},
                       run_metadata("scripts/19_rv5_prediction_dump.py", inputs_sha256=inputs))
    print(f"[RV5] done -> {out}", flush=True)
    for name, r in res.items():
        rep = r["reproduction"]
        print(f"  {name}: {rep['fold_models']} fold models, reproduced {rep['all_reproduced']} "
              f"({len(rep['failures'])} failures); random vs blocked: {r['random_vs_blocked']['pattern_counts']['all']} "
              f"-> {r['random_vs_blocked']['reading']}", flush=True)


if __name__ == "__main__":
    main()
