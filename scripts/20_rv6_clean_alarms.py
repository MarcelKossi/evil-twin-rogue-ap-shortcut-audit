"""Exploratory (journal 2026-12-02) - clean-period alarms against the rogue profile.

Reads the clean-period frames of AWID3 Rogue_AP and Evil_Twin from the Parquet tables and joins them
with the clean-period alarms of the 130 blocked fold models saved by scripts/19_rv5_prediction_dump.py.
Nothing is read unless each saved file matches its SHA-256 in results/RV5_predictions.json, the frame
numbers match the saved index and every clean-period frame is labelled Normal.
Rogue profile (fixed from S1c and RV2 before the run):
  Evil_Twin  BSSID or source address 0c:9d:92:54:fe:35
  Rogue_AP   beacon or probe response of 263 bytes with MFPC 0 (the rogue AP clones the BSSID)
Per fold model: alarms, alarms on rogue-profile frames (all, beacons), and the clean-period rate with
the rogue-profile frames left out, next to the stored rate (sensitivity; stored rates unchanged).

Usage (from the repository root):
    python scripts/20_rv6_clean_alarms.py
Output: results/RV6_clean_alarms.json
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.frames import has_value, iter_parquet  # noqa: E402
from src.utils import ROOT, load_paths, run_metadata, sha256_file, write_result  # noqa: E402


def _load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


s2b = _load("s2b", "06_build_features.py")      # parse_numeric, valid_rows
rv5 = _load("rv5", "19_rv5_prediction_dump.py")  # BLOCKED, dump_path
RV5_JSON = ROOT / "results" / "RV5_predictions.json"
COLS = ["frame.number", "frame.len", "wlan.fc.type", "wlan.fc.subtype", "wlan.bssid", "wlan.sa",
        "wlan.rsn.capabilities.mfpc", "Label"]
ROGUE_BSSID = "0c:9d:92:54:fe:35"
BEACON = 8


def clean_frames(path: Path, clean_rows: np.ndarray) -> pd.DataFrame:
    """Clean-period rows of the Parquet table; row numbers follow the valid rows, as in S2b."""
    parts, i = [], 0
    for df in iter_parquet(path, COLS, 200_000):
        df = df.loc[s2b.valid_rows(df)].reset_index(drop=True)
        df.index += i
        i += len(df)
        parts.append(df[np.isin(df.index.to_numpy(), clean_rows)])
    out = pd.concat(parts)
    if not np.array_equal(out.index.to_numpy(), clean_rows):
        raise RuntimeError(f"{path.name}: clean rows not found as saved ({len(out)} of {len(clean_rows)})")
    return out


def rogue_profile(cap: str, f: pd.DataFrame) -> np.ndarray:
    if cap == "evil_twin":
        return has_value(f, ["wlan.bssid", "wlan.sa"], ROGUE_BSSID).to_numpy()
    t, st = s2b.parse_numeric(f["wlan.fc.type"]), s2b.parse_numeric(f["wlan.fc.subtype"])
    return ((t == 0) & st.isin([5, 8]) & (s2b.parse_numeric(f["frame.len"]) == 263)
            & (s2b.parse_numeric(f["wlan.rsn.capabilities.mfpc"]) == 0)).to_numpy()


def summarise(cap: str, dump: Path, manifest: dict, paths: dict) -> dict:
    ix = np.load(dump / "index.npz")
    clean, cfn = ix["clean_rows"], ix["clean_fn"]
    code = (16 * ix["clean_type"] + ix["clean_subtype"]).astype(int)
    f = clean_frames(paths["interim_dir"] / f"awid3_{cap}.parquet", clean)
    if not np.array_equal(s2b.parse_numeric(f["frame.number"]).to_numpy(), cfn.astype("float64")):
        raise RuntimeError(f"{cap}: frame numbers differ from the saved index")
    if not (f["Label"].str.strip() == "Normal").all():
        raise RuntimeError(f"{cap}: a clean-period frame is not labelled Normal")
    rogue = rogue_profile(cap, f)
    flen = s2b.parse_numeric(f["frame.len"]).to_numpy()
    groups = pd.DataFrame({"type_subtype": code[rogue], "frame_len": flen[rogue]}).value_counts()
    profile = {"frames": int(rogue.sum()),
               "by_type_subtype_and_length": {f"{int(a)} / {int(b)}": int(n) for (a, b), n in groups.items()},
               "first_frame": int(cfn[rogue].min()) if rogue.any() else None,
               "last_frame": int(cfn[rogue].max()) if rogue.any() else None}
    beacon = code == BEACON
    models, exact65 = {}, []
    for fs, model in rv5.BLOCKED:
        cfg = f"{fs} {model}"
        per = []
        for k in range(5):
            p = rv5.dump_path(dump, "blocked", fs, model, k)
            if sha256_file(p) != manifest[f"{cap}/{p.name}"]:
                raise RuntimeError(f"{p.name}: SHA-256 differs from RV5_predictions.json")
            z = np.load(p)
            alarm = z["clean_scores"] >= float(z["threshold"])
            other = ~rogue
            rec = {"alarms": int(alarm.sum()), "on_rogue": int((alarm & rogue).sum()),
                   "beacon_alarms": int((alarm & beacon).sum()), "beacon_alarms_on_rogue": int((alarm & beacon & rogue).sum()),
                   "rate_stored": round(float(alarm.mean()), 6),
                   "rate_without_rogue": round(float(alarm[other].mean()), 6),
                   "rogue_frames_alarmed_share": round(float(alarm[rogue].mean()), 6) if rogue.any() else None}
            per.append(rec)
            if rec["beacon_alarms"] == 65:
                exact65.append({"config": cfg, "fold": k, "on_rogue": rec["beacon_alarms_on_rogue"]})
        models[cfg] = per
    reading = None
    if cap == "evil_twin":
        hits = [e["on_rogue"] for e in exact65]
        if not hits:
            reading = "not read: no fold model with exactly 65 beacon alarms"
        elif all(h == 65 for h in hits):
            reading = "yes"
        elif all(h < 32.5 for h in hits):
            reading = "no"
        else:
            reading = "partly"
    return {"clean_frames": int(len(clean)), "rogue_profile": profile,
            "fold_models_with_65_beacon_alarms": exact65, "reading": reading, "per_fold_model": models}


def main() -> None:
    paths = load_paths()
    manifest = json.loads(RV5_JSON.read_text(encoding="utf-8"))["dump_sha256"]
    res, inputs = {}, {RV5_JSON.name: sha256_file(RV5_JSON)}
    for cap in ("rogue_ap", "evil_twin"):
        dump = paths["interim_dir"] / "rv5" / cap
        res[cap] = summarise(cap, dump, manifest, paths)
        for p in (dump / "index.npz", paths["interim_dir"] / f"awid3_{cap}.parquet"):
            inputs[f"{cap}/{p.name}"] = sha256_file(p)
        r = res[cap]
        print(f"[RV6] {cap}: {r['rogue_profile']['frames']} rogue-profile frames in the clean period; "
              f"{len(r['fold_models_with_65_beacon_alarms'])} fold models with 65 beacon alarms; reading {r['reading']}",
              flush=True)
    out = write_result("RV6_clean_alarms", {"results": res},
                       run_metadata("scripts/20_rv6_clean_alarms.py", inputs_sha256=inputs))
    print(f"[RV6] done -> {out}", flush=True)


if __name__ == "__main__":
    main()
