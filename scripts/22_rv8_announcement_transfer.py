"""Exploratory (plan item 7 of 2026-11-22; journal 2026-12-02) - announcement-level transfer
AWID3 Rogue_AP <-> AWID2 evil_twin.

Part 1 (cached in data/interim/rv8_*): announcements only (wlan.fc.type 0, subtype 8 or 5) of AWID3
Rogue_AP (valid rows, labels as in S2b) and of AWID2 Trn and Tst (normal and evil_twin rows).
Shared fields and encoding by the S5a rule (scripts/12_s5_prepare.py), on these two tables.
Part 2 (results/RV8_runs.csv, finished runs skipped): as S5, seed 0. For each direction, the fields
not more than 99% missing and not constant in the source; F-all, F-noA, F-sem, F-chatz; 5 families.
  s->t  tuned on the source, trained on all source rows, tested on all target rows; ARS on a source sample;
  t->t  AWID3 blocked protocol (5 folds), AWID2 official split.
Summary: PR-AUC, prevalence, G, Gc (kappa = (AP - p)/(1 - p), in-domain PR-AUC >= 0.5), distinct target
scores, top source fields. A configuration transfers if target PR-AUC >= 0.5 and Gc <= 0.5.

Usage (from the repository root):
    python scripts/22_rv8_announcement_transfer.py
    python scripts/22_rv8_announcement_transfer.py --summary-only
Output: results/RV8_runs.csv, results/RV8_announcement_transfer.json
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
from src.modeling import GRIDS, Capture, Fold, fit, make_folds, pr_auc, predict, tune  # noqa: E402
from src.utils import ROOT, load_paths, run_metadata, sha256_file, write_result  # noqa: E402


def _load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


s5p = _load("s5p", "12_s5_prepare.py")    # awid2_names, awid2_chunks, awid3_chunks, profile, encode, SKIP
s5 = _load("s5", "13_s5_transfer.py")     # kept_fields, sets_for
s4 = _load("s4", "08_s4_reliance.py")     # eval_sample
s2b = s5p.s2b
RUNS = ROOT / "results" / "RV8_runs.csv"
S5_JSON = ROOT / "results" / "S5_transfer.json"
DIRECTIONS = {"AWID3->AWID2": ("awid3", "awid2"), "AWID2->AWID3": ("awid2", "awid3")}
KEY = ["direction", "kind", "feature_set", "model", "fold"]
TRANSFER_AP, TRANSFER_GC = 0.5, 0.5


def parquet_columns(path: Path) -> list[str]:
    import pyarrow.parquet as pq
    return pq.ParquetFile(path).schema.names


def announcements(df: pd.DataFrame) -> pd.Series:
    t, s = s2b.parse_numeric(df["wlan.fc.type"]), s2b.parse_numeric(df["wlan.fc.subtype"])
    return (t == 0) & s.isin([5, 8])


# ---------------------------------------------------------------- part 1
def prepare(paths: dict) -> dict:
    interim, awid2_dir = paths["interim_dir"], paths["awid2_dir"]
    meta_path = interim / "rv8_features.json"
    if meta_path.exists():
        return json.loads(meta_path.read_text(encoding="utf-8"))
    pq_path = interim / "awid3_rogue_ap.parquet"
    a3_cols = [c for c in parquet_columns(pq_path) if c not in s5p.SKIP]
    names = s5p.awid2_names()
    shared = [c for c in a3_cols if c in names]
    fams = pd.read_csv(s5p.TAXONOMY).set_index("field")["family"].to_dict()
    parts2, n_kept2 = [], 0
    for split, df in s5p.awid2_chunks(awid2_dir, names):
        df = df.loc[df["class"].isin(["normal", "evil_twin"])]
        n_kept2 += len(df)
        df = df.loc[announcements(df), shared + ["class"]].assign(split=int(split == "Tst"))
        parts2.append(df)
    a2 = pd.concat(parts2, ignore_index=True)
    parts3, n_valid3 = [], 0
    for df in s5p.awid3_chunks(pq_path, shared):
        n_valid3 += len(df)
        parts3.append(df.loc[announcements(df)])
    a3 = pd.concat(parts3, ignore_index=True)
    everything = lambda df: df.index == df.index                                     # noqa: E731
    st2, n2 = s5p.profile([a2], shared, everything)
    st3, n3 = s5p.profile([a3], shared, everything)
    spec = {}
    for c in shared:
        numeric = all(s["nonnull"] == 0 or s["numeric"] / s["nonnull"] >= s5p.NUMERIC_SHARE for s in (st2[c], st3[c]))
        v = None if st2[c]["values"] is None or st3[c]["values"] is None else st2[c]["values"] | st3[c]["values"]
        spec[c] = {"kind": "numeric" if numeric else "text",
                   "offset": (lambda m: m if np.isfinite(m) else 0.0)(min(st2[c]["min"], st3[c]["min"])) if numeric else 0.0,
                   "mapping": None if numeric or v is None or len(v) > s5p.MAX_CATEGORIES
                   else {x: float(i) for i, x in enumerate(sorted(v))}}
    for tag, df, y in (("awid2", a2, (a2["class"] == "evil_twin").to_numpy()),
                       ("awid3", a3, (a3["Label"] != "Normal").to_numpy())):
        np.save(interim / f"rv8_{tag}_X.npy", s5p.encode(df, spec))
        np.save(interim / f"rv8_{tag}_y.npy", y.astype(np.int8))
        fn = (np.arange(1, len(df) + 1) if tag == "awid2"
              else s2b.parse_numeric(df["frame.number"]).to_numpy("int64"))
        np.save(interim / f"rv8_{tag}_fn.npy", fn)
    np.save(interim / "rv8_awid2_split.npy", a2["split"].to_numpy(np.int8))
    meta = {"columns": [{"name": c, "family": fams.get(c, "U"), "kind": spec[c]["kind"], "offset": spec[c]["offset"],
                         "missing_awid3": round(1 - st3[c]["nonnull"] / n3, 6),
                         "missing_awid2": round(1 - st2[c]["nonnull"] / n2, 6)} for c in shared],
            "rows": {"awid2": {"kept_rows": n_kept2, "announcements": n2, "attack": int((a2["class"] == "evil_twin").sum()),
                               "tst": int(a2["split"].sum())},
                     "awid3": {"valid_rows": n_valid3, "announcements": n3, "attack": int((a3["Label"] != "Normal").sum())}}}
    meta_path.write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return meta


def load(interim: Path, meta: dict) -> dict:
    cols = meta["columns"]
    names = [c["name"] for c in cols]
    fams = {c["name"]: c["family"] if c["family"] in ("S", "A", "C", "U") else "U" for c in cols}
    return {tag: Capture(cap_name, np.load(interim / f"rv8_{tag}_X.npy", mmap_mode="r"), np.load(interim / f"rv8_{tag}_y.npy"),
                         np.load(interim / f"rv8_{tag}_fn.npy"), names, fams)
            for tag, cap_name in (("awid3", "rogue_ap"), ("awid2", "awid2"))}


def awid2_fold(cap: Capture, interim: Path) -> Fold:
    """As in S5: train Trn, test Tst, validation = stratified 20% of Trn (seed 0)."""
    split = np.load(interim / "rv8_awid2_split.npy")
    trn, tst = np.flatnonzero(split == 0), np.flatnonzero(split == 1)
    rng = np.random.default_rng(0)
    val = np.sort(np.concatenate([rng.choice(r, len(r) // 5, replace=False)
                                  for r in (trn[cap.y[trn] == 1], trn[cap.y[trn] == 0])]))
    return Fold(0, tst, val, trn, np.setdiff1d(trn, val))


# ---------------------------------------------------------------- part 2
def run(caps: dict, meta: dict, interim: Path) -> None:
    done = pd.read_csv(RUNS) if RUNS.exists() else pd.DataFrame(columns=KEY)
    finished = set(map(tuple, done[KEY].astype(str).to_numpy()))
    folds = {"awid3": make_folds(caps["awid3"])[0], "awid2": [awid2_fold(caps["awid2"], interim)]}
    for direction, (src, tgt) in DIRECTIONS.items():
        S, T = caps[src], caps[tgt]
        fields = s5.kept_fields(S, meta["columns"], src)
        print(f"[RV8] {direction}: {len(fields)} fields kept in the source", flush=True)
        for fs, cols in s5.sets_for(S, fields).items():
            if not len(cols):
                continue
            for family in GRIDS:
                jobs = [("s2t", folds[src][0], -1)] + [("t2t", f, f.k) for f in folds[tgt]]
                for kind, fold, k in jobs:
                    if (direction, kind, fs, family, str(k)) in finished:
                        continue
                    t0 = time.time()
                    cap = S if kind == "s2t" else T
                    params, _ = tune(cap, family, fold, cols)
                    rows = np.arange(len(S.y)) if kind == "s2t" else fold.train
                    model, n_train, n_att = fit(cap, family, params, 0, rows, cols, sample_seed=max(k, 0))
                    test_rows = np.arange(len(T.y)) if kind == "s2t" else fold.test
                    s, y = predict(model, T, test_rows, cols), T.y[test_rows]
                    r = {"direction": direction, "kind": kind, "feature_set": fs, "model": family, "fold": k,
                         "params": json.dumps(params), "n_fields": len(cols), "fields": "|".join(S.columns[c] for c in cols),
                         "n_train": n_train, "attack_train": n_att, "pr_auc": pr_auc(y, s), "prevalence": float(y.mean()),
                         "n": int(len(y)), "attack": int(y.sum()), "distinct_scores": int(len(np.unique(s)))}
                    if kind == "s2t":
                        E = s4.eval_sample(S, np.arange(len(S.y)), 0)
                        imp = mean_abs_attribution(model, family, S.rows(E, cols))
                        fam = np.array([S.families[S.columns[c]] for c in cols])
                        ok = imp is not None and imp.sum() > 0
                        r["ars"] = float(imp[fam == "A"].sum() / imp.sum()) if ok else np.nan
                        r["top_fields"] = "|".join(S.columns[cols[i]] for i in np.argsort(-imp)[:3]) if ok else ""
                    r["seconds"] = round(time.time() - t0, 1)
                    pd.DataFrame([r]).to_csv(RUNS, mode="a", header=not RUNS.exists(), index=False)
                    print(f"[RV8] {direction} {kind} {fs:<7} {family:<3} fold {k:>2}  PR-AUC {r['pr_auc']:.4f}"
                          f"  (prevalence {r['prevalence']:.4f}, {r['distinct_scores']} scores)", flush=True)


def kappa(ap: float, p: float) -> float:
    return (ap - p) / (1 - p)


def summarise(df: pd.DataFrame) -> dict:
    res, per_direction = {}, {}
    for (d, fs, m), g in df.groupby(["direction", "feature_set", "model"]):
        s = g[g["kind"] == "s2t"]
        t = g[g["kind"] == "t2t"]
        if s.empty or t.empty:
            continue
        s = s.iloc[0]
        inside = float(t["pr_auc"].mean())
        k_in = float(np.mean([kappa(a, p) for a, p in zip(t["pr_auc"], t["prevalence"])]))
        gc = (1 - kappa(s["pr_auc"], s["prevalence"]) / k_in) if inside >= 0.5 and k_in > 0 else np.nan
        transfers = bool(s["pr_auc"] >= TRANSFER_AP and np.isfinite(gc) and gc <= TRANSFER_GC)
        res[f"{d} | {fs} | {m}"] = {
            "pr_auc_s2t": round(float(s["pr_auc"]), 4), "prevalence_target": round(float(s["prevalence"]), 4),
            "pr_auc_t2t": round(inside, 4), "G": round(1 - float(s["pr_auc"]) / inside, 4) if inside > 0 else None,
            "Gc": None if not np.isfinite(gc) else round(float(gc), 4), "distinct_target_scores": int(s["distinct_scores"]),
            "ars": None if pd.isna(s.get("ars")) else round(float(s["ars"]), 4),
            "top_source_fields": "" if pd.isna(s.get("top_fields")) else s.get("top_fields", ""), "transfers": transfers}
        per_direction.setdefault(d, []).append(transfers)
    reading = {}
    for d, v in per_direction.items():
        n = sum(v)
        reading[d] = {"configurations": len(v), "transfer": n,
                      "reading": ("yes" if n >= 10 else "no" if n <= 2 else "some") if len(v) == 20
                      else f"not read: {len(v)} of 20 configurations"}
    s5_et_b = {}
    if S5_JSON.exists():
        for k, v in json.loads(S5_JSON.read_text(encoding="utf-8"))["results"]["configurations"].items():
            s5_et_b[k] = {"pr_auc_ET-B": v.get("pr_auc_ET-B"), "pr_auc_ET-B_t2t": v.get("pr_auc_ET-B_t2t"), "G_ET-B": v.get("G_ET-B")}
    return {"configurations": res, "reading": reading, "s5_evil_twin_announcements_for_comparison": s5_et_b}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--summary-only", action="store_true")
    args = parser.parse_args()
    paths = load_paths()
    interim = paths["interim_dir"]
    meta = prepare(paths)
    print(f"[RV8] announcements: {meta['rows']}", flush=True)
    if not args.summary_only:
        run(load(interim, meta), meta, interim)
    inputs = {p.name: sha256_file(p) for p in [interim / "rv8_features.json"] +
              [interim / f"rv8_{t}_{a}.npy" for t in ("awid2", "awid3") for a in ("X", "y", "fn")]}
    out = write_result("RV8_announcement_transfer", {"rows": meta["rows"], "shared_fields": meta["columns"],
                                                     "results": summarise(pd.read_csv(RUNS))},
                       run_metadata("scripts/22_rv8_announcement_transfer.py", inputs_sha256=inputs))
    print(f"[RV8] done -> {out}", flush=True)
    for d, r in json.loads(out.read_text(encoding="utf-8"))["results"]["reading"].items():
        print(f"  {d}: {r['transfer']} of {r['configurations']} configurations transfer -> {r['reading']}", flush=True)


if __name__ == "__main__":
    main()
