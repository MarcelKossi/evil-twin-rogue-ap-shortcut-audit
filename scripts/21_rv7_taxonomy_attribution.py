"""Exploratory (plan item 5 of 2026-11-22; journal 2026-12-02) - taxonomy robustness and Saabas vs TreeSHAP.

(a) From the per-field attributions saved by item 4 (results/RV5_field_attribution.csv; seed 0, blocked,
    F-all and F-chatz, LR/DT/RF/XGB), family shares and ARS under:
      T0 the registered taxonomy (checked against the S4 seed-0 shares),
      T1 every non-unanimous field moved to its minority vote (results/S2_taxonomy_agreement.json),
      T2 the two signal-strength fields as their own family R,
      T3 the airtime field wlan_radio.duration moved from A to C.
(b) Refit of DT, RF and XGB (seed 0, stored S4 hyperparameters, 5 folds, F-all and F-chatz). The Saabas
    values of the refit on the S4 evaluation sample must equal the saved ones (relative difference <= 1e-6).
    Then, on 2,000 rows of that sample (seed = fold number), Saabas and TreeSHAP of the same model.
    One small file per fold model in data/interim/rv7/; a finished fold model is skipped on a re-run.

Usage (from the repository root):
    python scripts/21_rv7_taxonomy_attribution.py
Output: results/RV7_taxonomy_attribution.json
"""

from __future__ import annotations

import importlib.util
import json
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.attribution import _tree_contributions, mean_abs_attribution  # noqa: E402
from src.modeling import Capture, fit, make_folds  # noqa: E402
from src.utils import ROOT, load_paths, run_metadata, sha256_file, write_result  # noqa: E402


def _load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


s4 = _load("s4", "08_s4_reliance.py")            # eval_sample
rv5 = _load("rv5", "19_rv5_prediction_dump.py")  # set_columns
FIELDS_CSV = ROOT / "results" / "RV5_field_attribution.csv"
S4_RUNS = ROOT / "results" / "S4_runs.csv"
AGREEMENT = ROOT / "results" / "S2_taxonomy_agreement.json"
FAMS = ("S", "A", "C", "U")
RSSI = ("radiotap.dbm_antsignal", "wlan_radio.signal_dbm")
AIRTIME = "wlan_radio.duration"
SETS, TREES, SUB = ("F-all", "F-chatz"), ("DT", "RF", "XGB"), 2_000
TOL, AGREE, ARS_CUT, ARS_MOVE = 1e-6, 0.05, 0.25, 0.10


def r6(v):
    return None if v is None or not np.isfinite(v) else round(float(v), 6)


def shares(values: np.ndarray, families: list[str], names=FAMS + ("R",)) -> dict:
    tot = float(values.sum())
    return {f: (float(values[np.array(families) == f].sum()) / tot if tot > 0 else np.nan) for f in names}


def minority_votes() -> dict:
    out = {}
    for field, text in json.loads(AGREEMENT.read_text(encoding="utf-8"))["fields_not_unanimous"].items():
        votes = [v.split(":")[1] for v in text.replace("votes ", "").split()]
        major = Counter(votes).most_common(1)[0][0]
        out[field] = next(v for v in votes if v != major)
    return out


# ---------------------------------------------------------------- (a)
def part_a(runs: pd.DataFrame) -> dict:
    att = pd.read_csv(FIELDS_CSV)
    minority = minority_votes()
    maps = {"T0": lambda f, fam: fam,
            "T1": lambda f, fam: minority.get(f, fam),
            "T2": lambda f, fam: "R" if f in RSSI else fam,
            "T3": lambda f, fam: "C" if f == AIRTIME else fam}
    rows, check, moved = [], 0.0, {}
    for (cap, fs, model, k), g in att.groupby(["capture", "feature_set", "model", "fold"]):
        v = g["mean_abs_attribution"].to_numpy()
        for t, m in maps.items():
            fam = [m(f, fa) for f, fa in zip(g["field"], g["family"])]
            sh = shares(v, fam)
            rows.append({"capture": cap, "feature_set": fs, "model": model, "fold": k, "taxonomy": t, **sh})
            if t == "T0":
                ref = runs[(runs.capture == cap) & (runs.protocol == "blocked") & (runs.feature_set == fs)
                           & (runs.model == model) & (runs.fold == k) & (runs.seed == 0)].iloc[0]
                for f4 in FAMS:
                    if np.isfinite(sh[f4]) and np.isfinite(ref[f"share_{f4}"]):
                        check = max(check, abs(sh[f4] - ref[f"share_{f4}"]))
            if t == "T1":
                moved[(cap, fs)] = sorted(f for f in g["field"] if f in minority)
    d = pd.DataFrame(rows)
    med = d.groupby(["capture", "feature_set", "model", "taxonomy"])[list(FAMS) + ["R"]].median()
    table, changes = {}, []
    for (cap, fs, model), g in med.groupby(level=[0, 1, 2]):
        g = g.droplevel([0, 1, 2])
        table[f"{cap} {fs} {model}"] = {t: {f: r6(g.loc[t, f]) for f in list(FAMS) + ["R"]} for t in g.index}
        if fs != "F-all":
            continue
        a0 = g.loc["T0", "A"]
        for t in ("T1", "T3"):
            a = g.loc[t, "A"]
            if (a >= ARS_CUT) != (a0 >= ARS_CUT) or abs(a - a0) > ARS_MOVE:
                changes.append({"config": f"{cap} {model}", "taxonomy": t, "ars_T0": r6(a0), "ars": r6(a)})
    return {"s4_share_check_max_abs_diff": r6(check), "s4_reproduced": bool(check <= TOL),
            "fields_moved_by_T1": {f"{c} {s}": {f: minority[f] for f in v} for (c, s), v in moved.items()},
            "median_shares": table, "f_all_ars_changes": changes, "reading": "robust" if not changes else "changes listed"}


# ---------------------------------------------------------------- (b)
def contributions(model, family: str, Z: np.ndarray, method: str) -> np.ndarray:
    est = model[-1]
    if family == "XGB":
        import xgboost
        return est.get_booster().predict(xgboost.DMatrix(Z), pred_contribs=True,
                                          approx_contribs=(method == "saabas"))[:, :-1]
    if method == "saabas":
        if family == "DT":
            return _tree_contributions(est, Z)
        return sum(_tree_contributions(t, Z) for t in est.estimators_) / len(est.estimators_)
    import shap
    sv = shap.TreeExplainer(est).shap_values(Z, check_additivity=False)
    sv = sv[1] if isinstance(sv, list) else sv
    return sv[:, :, 1] if np.ndim(sv) == 3 else sv


def fold_model(cap: Capture, fs: str, model: str, fold, runs: pd.DataFrame, saved: pd.DataFrame) -> dict:
    cols = rv5.set_columns(cap, fs)
    names = [cap.columns[c] for c in cols]
    fam = [cap.families.get(n, "U") for n in names]
    ref = runs[(runs.capture == cap.name) & (runs.protocol == "blocked") & (runs.feature_set == fs)
               & (runs.model == model) & (runs.fold == fold.k) & (runs.seed == 0)].iloc[0]
    m, _, _ = fit(cap, model, json.loads(ref["params"]), 0, fold.train, cols, sample_seed=fold.k)
    E = s4.eval_sample(cap, fold.test, seed=fold.k)
    XE = cap.rows(E, cols)
    full = mean_abs_attribution(m, model, XE)
    want = saved.set_index("field").loc[names, "mean_abs_attribution"].to_numpy()
    rel = float(np.max(np.abs(full - want)) / max(np.max(np.abs(want)), 1e-12))
    idx = np.random.default_rng(fold.k).choice(len(E), size=min(SUB, len(E)), replace=False)
    Z = m[:-1].transform(XE[idx])
    if Z.shape[1] != len(cols):
        raise RuntimeError(f"{cap.name} {fs} {model}: {Z.shape[1]} transformed columns for {len(cols)} fields")
    out = {"refit_rel_diff": rel}
    for method in ("saabas", "treeshap"):
        v = np.abs(contributions(m, model, Z, method)).mean(axis=0)
        out[method] = {"shares": shares(v, fam, FAMS),
                       "frame_len_share": float(v[names.index("frame.len")] / v.sum()) if "frame.len" in names and v.sum() > 0 else None,
                       "top_fields": [names[i] for i in np.argsort(-v)[:5]]}
    a, b = out["saabas"]["shares"], out["treeshap"]["shares"]
    finite = all(np.isfinite(a[f]) and np.isfinite(b[f]) for f in FAMS)
    diff = max(abs(a[f] - b[f]) for f in FAMS) if finite else np.nan
    top_a = max(FAMS, key=lambda f: a[f] if np.isfinite(a[f]) else -1)
    top_b = max(FAMS, key=lambda f: b[f] if np.isfinite(b[f]) else -1)
    out.update({"max_share_diff": diff, "top_family": [top_a, top_b],
                "agrees": bool(np.isfinite(diff) and diff <= AGREE and top_a == top_b)})
    return out


def part_b(paths: dict, runs: pd.DataFrame) -> dict:
    att = pd.read_csv(FIELDS_CSV)
    cache = paths["interim_dir"] / "rv7"
    cache.mkdir(parents=True, exist_ok=True)
    res = {}
    for name in ("rogue_ap", "evil_twin"):
        cap = Capture.load(paths["interim_dir"], name)
        folds, _, _ = make_folds(cap)
        for fs in SETS:
            for model in TREES:
                for fold in folds:
                    f = cache / f"{name}__{fs}__{model}__{fold.k}.json"
                    if not f.exists():
                        t0 = time.time()
                        saved = att[(att.capture == name) & (att.feature_set == fs) & (att.model == model)
                                    & (att.fold == fold.k)]
                        r = fold_model(cap, fs, model, fold, runs, saved)
                        tmp = f.with_suffix(".tmp")
                        tmp.write_text(json.dumps(r, default=float), encoding="utf-8")
                        tmp.replace(f)
                        print(f"[RV7] {name} {fs:<8} {model:<3} fold {fold.k}  refit diff {r['refit_rel_diff']:.1e}  "
                              f"max share diff {r['max_share_diff']:.3f}  ({time.time() - t0:.0f} s)", flush=True)
                    res[f"{name} {fs} {model} {fold.k}"] = json.loads(f.read_text(encoding="utf-8"))
    n = len(res)
    n_agree = sum(r["agrees"] for r in res.values())
    refit_ok = all(r["refit_rel_diff"] <= TOL for r in res.values())
    share = n_agree / n if n else np.nan
    reading = ("not read: a refit differs from the saved model" if not refit_ok else
               "agree" if share >= 0.9 else "disagree" if share < 0.5 else "partly")
    for r in res.values():
        r["max_share_diff"] = r6(r["max_share_diff"])
        r["refit_rel_diff"] = float(f"{r['refit_rel_diff']:.3g}")
        for method in ("saabas", "treeshap"):
            r[method]["shares"] = {f: r6(v) for f, v in r[method]["shares"].items()}
            r[method]["frame_len_share"] = r6(r[method]["frame_len_share"]) if r[method]["frame_len_share"] is not None else None
    return {"fold_models": n, "refits_reproduced": refit_ok, "agreeing": n_agree, "reading": reading,
            "disagreeing": [k for k, r in res.items() if not r["agrees"]], "per_fold_model": res}


def main() -> None:
    paths = load_paths()
    runs = pd.read_csv(S4_RUNS)
    res = {"a_taxonomy": part_a(runs)}
    print(f"[RV7] (a) S4 shares reproduced: {res['a_taxonomy']['s4_reproduced']}; reading: {res['a_taxonomy']['reading']}",
          flush=True)
    res["b_saabas_vs_treeshap"] = part_b(paths, runs)
    b = res["b_saabas_vs_treeshap"]
    print(f"[RV7] (b) {b['agreeing']} of {b['fold_models']} fold models agree; refits reproduced: "
          f"{b['refits_reproduced']}; reading: {b['reading']}", flush=True)
    inputs = {p.name: sha256_file(p) for p in (FIELDS_CSV, S4_RUNS, AGREEMENT)}
    out = write_result("RV7_taxonomy_attribution", {"results": res},
                       run_metadata("scripts/21_rv7_taxonomy_attribution.py", inputs_sha256=inputs))
    print(f"[RV7] done -> {out}", flush=True)


if __name__ == "__main__":
    main()
