"""Publication versions of the S1d label-structure figures (Rogue_AP and Evil_Twin captures).

Reads the same Parquet tables as scripts/04_figures_labels.py, through its collect() function, and
draws them in the style of scripts/25_figures.py (IJIS artwork rules: Arial or Helvetica, text of at
least 8 pt, information readable in greyscale): no title inside the figure, panel letters, PDF and PNG. The S1d outputs (figures/*.png and
results/S1d_figure_data.json) are not touched. Two checks: the Parquet SHA-256 equal the ones S1d
recorded, and every count S1d stored is recomputed and equal. Beacons whose length falls outside the
plotted range are counted and named in the figure, not dropped silently.

Outputs:
  manuscript/figures/fig_labels_rogue_ap.pdf|png    (not tracked)
  manuscript/figures/fig_labels_evil_twin.pdf|png   (not tracked)
  results/FIG_labels.json                            (inputs SHA-256, checks, counts outside the range)

Usage (from the repository root):
    python scripts/26_label_figures.py
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.utils import ROOT, load_paths, run_metadata, sha256_file, write_result  # noqa: E402


def load_script(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


S1D = load_script("s1d", "04_figures_labels.py")   # collect(), filter bounds, rogue MAC
FIGS = load_script("figs", "25_figures.py")        # style, widths, panel letters, inks
plt.rcdefaults()                                   # drop the screen style that script 04 sets on import

FIG_DIR = ROOT / "manuscript" / "figures"
C_NORMAL, C_ATTACK, C_MISSED, C_DATA = "#0072B2", "#D55E00", "#000000", "#56B4E9"  # missed: black, greyscale-safe
ROGUE_YLIM, ET_YLIM = (200, 400), (120, 450)


def filter_lines(ax, window) -> None:
    for x in window:
        ax.axvline(x / 1e6, color=FIGS.INK_2, lw=0.7, ls=(0, (3, 2)), zorder=0)


def outside(b, ylim) -> dict:
    out = b.loc[(b["flen"] < ylim[0]) | (b["flen"] > ylim[1])]
    return {"beacons": int(len(out)), "lengths": sorted(out["flen"].astype(int).unique().tolist())}


def outside_note(ax, info: dict) -> None:
    if info["beacons"]:
        lengths = ", ".join(f"{v:,}" for v in info["lengths"])
        ax.text(0.01, 0.97, f"{info['beacons']:,} beacons of {lengths} bytes lie outside the range shown",
                transform=ax.transAxes, ha="left", va="top", fontsize=8, color=FIGS.INK_2)


def rogue_stats(data: dict) -> dict:
    """Same expressions as fig_rogue() of script 04."""
    b, d = data["beacons"], data["deauth"]
    norm, att = b.loc[~b["attack"]], b.loc[b["attack"]]
    inw = d["fn"].between(*S1D.ROGUE_WINDOW)
    return {"beacons_normal": len(norm), "beacons_attack": len(att),
            "beacon_lengths_attack": sorted(att["flen"].astype(int).unique().tolist()),
            "beacon_lengths_normal": sorted(norm["flen"].astype(int).unique().tolist()),
            "unprotected_deauth_total": len(d), "unprotected_deauth_in_window": int(inw.sum()),
            "unprotected_deauth_labelled_attack": int(d["attack"].sum())}


def et_stats(data: dict) -> dict:
    """Same expressions as fig_evil_twin() of script 04."""
    a, b = data["attack"], data["beacons"]
    is_data = a["st"] == 40
    legit = b.loc[~b["rogue_mac"]]
    rogue_att = b.loc[b["rogue_mac"] & b["attack"]]
    rogue_norm = b.loc[b["rogue_mac"] & ~b["attack"]]
    before = rogue_norm["fn"] < S1D.ET_WINDOW[0]
    return {"attack_frames": len(a), "attack_qos_data": int(is_data.sum()),
            "legit_beacons": len(legit), "rogue_beacons_labelled_attack": len(rogue_att),
            "rogue_beacons_labelled_normal": len(rogue_norm),
            "rogue_beacons_labelled_normal_before_window": int(before.sum()),
            "first_rogue_beacon_frame_number": int(b.loc[b["rogue_mac"], "fn"].min()),
            "rogue_beacon_lengths": sorted(b.loc[b["rogue_mac"], "flen"].astype(int).unique().tolist()),
            "legit_beacon_lengths": sorted(legit["flen"].astype(int).unique().tolist())}


def fig_rogue(data: dict):
    b, d = data["beacons"], data["deauth"]
    norm, att = b.loc[~b["attack"]], b.loc[b["attack"]]
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(FIGS.DOUBLE, 3.6), sharex=True,
                                   gridspec_kw={"height_ratios": [3, 2], "hspace": 0.22})
    ax1.scatter(norm["fn"] / 1e6, norm["flen"], s=4, color=C_NORMAL, marker="o", linewidths=0, rasterized=True)
    ax1.scatter(att["fn"] / 1e6, att["flen"], s=6, color=C_ATTACK, marker="^", linewidths=0, rasterized=True)
    filter_lines(ax1, S1D.ROGUE_WINDOW)
    ax1.set_ylim(*ROGUE_YLIM)
    ax1.set_ylabel("beacon length (bytes)")
    info = outside(b, ROGUE_YLIM)
    outside_note(ax1, info)
    FIGS.letter(ax1, "a", dx=-0.115)

    bins = np.arange(0, b["fn"].max() + 20_000, 20_000)
    counts, edges = np.histogram(d["fn"], bins=bins)
    ax2.bar(edges[:-1] / 1e6, counts, width=0.018, align="edge", color=C_NORMAL, linewidth=0)
    filter_lines(ax2, S1D.ROGUE_WINDOW)
    ax2.set_ylabel("deauth. frames\nper 20,000")
    ax2.set_xlabel("frame number (millions)")
    FIGS.letter(ax2, "b", dx=-0.115)
    fig.align_ylabels([ax1, ax2])
    handles = [Line2D([], [], marker="o", ls="none", color=C_NORMAL, ms=3.5,
                      label=f"beacons labelled Normal (n = {len(norm):,})"),
               Line2D([], [], marker="^", ls="none", color=C_ATTACK, ms=4,
                      label=f"beacons labelled RogueAP (n = {len(att):,})"),
               Patch(facecolor=C_NORMAL, label=f"unprotected deauthentications, all labelled Normal (n = {len(d):,})"),
               Line2D([], [], color=FIGS.INK_2, lw=0.7, ls=(0, (3, 2)), label="bounds of the published Rogue_AP filter")]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 0.0), ncol=2, handletextpad=0.4,
               columnspacing=1.2)
    return fig, info


def fig_evil_twin(data: dict):
    a, b = data["attack"], data["beacons"]
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(FIGS.DOUBLE, 4.0), sharex=True,
                                   gridspec_kw={"height_ratios": [2, 3], "hspace": 0.22})
    bins = np.arange(0, b["fn"].max() + 50_000, 50_000)
    is_data = a["st"] == 40
    c_data, edges = np.histogram(a.loc[is_data, "fn"], bins=bins)
    c_other, _ = np.histogram(a.loc[~is_data, "fn"], bins=bins)
    ax1.bar(edges[:-1] / 1e6, c_data, width=0.046, align="edge", color=C_DATA, linewidth=0)
    ax1.bar(edges[:-1] / 1e6, c_other, width=0.046, align="edge", bottom=c_data, color=C_ATTACK, linewidth=0)
    filter_lines(ax1, S1D.ET_WINDOW)
    ax1.set_ylabel("Evil_Twin frames\nper 50,000")
    FIGS.letter(ax1, "a", dx=-0.115)

    legit = b.loc[~b["rogue_mac"]]
    rogue_att = b.loc[b["rogue_mac"] & b["attack"]]
    rogue_norm = b.loc[b["rogue_mac"] & ~b["attack"]]
    ax2.scatter(legit["fn"] / 1e6, legit["flen"], s=4, color=C_NORMAL, marker="o", linewidths=0, rasterized=True)
    ax2.scatter(rogue_att["fn"] / 1e6, rogue_att["flen"], s=6, color=C_ATTACK, marker="^", linewidths=0,
                rasterized=True)
    ax2.scatter(rogue_norm["fn"] / 1e6, rogue_norm["flen"], s=12, color=C_MISSED, marker="x", linewidths=0.8,
                rasterized=True, zorder=3)
    filter_lines(ax2, S1D.ET_WINDOW)
    ax2.set_ylim(*ET_YLIM)
    ax2.set_ylabel("beacon length (bytes)")
    ax2.set_xlabel("frame number (millions)")
    info = outside(b, ET_YLIM)
    outside_note(ax2, info)
    FIGS.letter(ax2, "b", dx=-0.115)
    fig.align_ylabels([ax1, ax2])
    # legend filled column by column: panel a and the filter bounds, then panel b
    handles = [Patch(facecolor=C_DATA, label=f"QoS data frames labelled Evil_Twin (n = {int(is_data.sum()):,})"),
               Patch(facecolor=C_ATTACK, label=f"other frames labelled Evil_Twin (n = {int((~is_data).sum()):,})"),
               Line2D([], [], color=FIGS.INK_2, lw=0.7, ls=(0, (3, 2)), label="bounds of the published Evil_Twin filter"),
               Line2D([], [], marker="o", ls="none", color=C_NORMAL, ms=3.5,
                      label=f"legitimate AP beacons (n = {len(legit):,})"),
               Line2D([], [], marker="^", ls="none", color=C_ATTACK, ms=4,
                      label=f"rogue AP beacons labelled Evil_Twin (n = {len(rogue_att):,})"),
               Line2D([], [], marker="x", ls="none", color=C_MISSED, ms=4, mew=0.9,
                      label=f"rogue AP beacons labelled Normal (n = {len(rogue_norm):,})")]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 0.0), ncol=2, handletextpad=0.4,
               columnspacing=1.2)
    return fig, info


def main() -> None:
    FIGS.style()
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    paths = load_paths()
    stored = json.loads((ROOT / "results" / "S1d_figure_data.json").read_text(encoding="utf-8"))
    parquet = {"Rogue_AP": paths["interim_dir"] / "awid3_rogue_ap.parquet",
               "Evil_Twin": paths["interim_dir"] / "awid3_evil_twin.parquet"}
    sha = {p.name: sha256_file(p) for p in parquet.values()}
    checks = {"parquet_sha256_match_s1d": sha == stored["meta"]["inputs_sha256"]}
    outputs, ranges = [], {}
    for cap, stats, draw, name in (("Rogue_AP", rogue_stats, fig_rogue, "fig_labels_rogue_ap"),
                                   ("Evil_Twin", et_stats, fig_evil_twin, "fig_labels_evil_twin")):
        print(f"[labels] {cap}: collecting", flush=True)
        data = S1D.collect(parquet[cap], cap)
        values = stats(data)
        diff = {k: {"stored": stored[cap].get(k), "now": v} for k, v in values.items() if stored[cap].get(k) != v}
        checks[f"{cap}_s1d_values_reproduced"] = not diff
        if diff:
            checks[f"{cap}_differences"] = diff
        fig, ranges[cap] = draw(data)
        checks[f"{name}_artwork"] = FIGS.artwork(fig)
        for ext in ("pdf", "png"):
            path = FIG_DIR / f"{name}.{ext}"
            fig.savefig(path, dpi=300 if ext == "png" else None)
            outputs.append(str(path.relative_to(ROOT)).replace("\\", "/"))
        plt.close(fig)
        print(f"  {cap}: reproduced {not diff}; outside the plotted range {ranges[cap]}", flush=True)
    meta = run_metadata("scripts/26_label_figures.py", matplotlib=matplotlib.__version__,
                        inputs_sha256={**sha, "S1d_figure_data.json": sha256_file(ROOT / "results" / "S1d_figure_data.json")})
    write_result("FIG_labels", {"outputs": outputs, "checks": checks, "outside_plotted_range": ranges}, meta)
    ok = checks["parquet_sha256_match_s1d"] and checks["Rogue_AP_s1d_values_reproduced"] and \
        checks["Evil_Twin_s1d_values_reproduced"] and \
        all(v["min_font_pt"] >= 8 for k, v in checks.items() if k.endswith("_artwork"))
    print("checks passed" if ok else "CHECK FAILED: see results/FIG_labels.json", flush=True)


if __name__ == "__main__":
    main()
