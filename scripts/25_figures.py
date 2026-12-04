"""Figures and the hypothesis table of the paper, drawn from the result files only.

No model is trained and no statistic is recomputed: every plotted value is read from
results/*.json|csv. Two values are recomputed only as checks (they must equal the stored ones):
the Spearman rho of H3a and the F-all blocked PR-AUC, which S3 and S4 both store. A third check
ties the two transfer figures: the configurations marked in fig_ars_vs_gap (in-domain PR-AUC
below 0.5 in S5) must be the ones RV4 leaves out of Gc.
Configuration values follow deviation 11: mean over the 5 blocks, then over seeds.

Figures (PDF for the manuscript, PNG for a quick look), in manuscript/figures/ (not tracked):
  fig_protocol             schematic of the blocked and random protocols
  fig_feature_sets         blocked PR-AUC of every feature set and model family (S3, S4)
  fig_ars                  attribution shares of the four families, F-all, blocked (S4)
  fig_attr_vs_ablation     H1c and H2a drops with their CIs, and ARS against the drop without A (S4, S8)
  fig_random_vs_blocked    random minus blocked PR-AUC on the same frames, per block (S8)
  fig_transfer             chance-corrected transfer gap Gc, all frames and announcements (RV4, RV8, RV9);
                           configurations with an in-domain PR-AUC below 0.5 have no Gc (S8 note, 22 Nov)
  fig_ars_vs_gap           source ARS against the transfer gap G, H3a (S5, S8); all 32 registered
                           configurations, those with an in-domain PR-AUC below 0.5 marked
  fig_fsem_plus            per-block PR-AUC of F-sem and F-sem+ (RV9)
  figA_clean_alarms        Evil_Twin clean-period alarm rate with and without the rogue frames (RV6)
  figA_saabas_treeshap     artefact share under Saabas and TreeSHAP, per fold model (RV7)
Table: manuscript/tables/hypotheses.tex (S8).
Manifest: results/FIG_figures.json (inputs SHA-256, outputs, checks).

Usage (from the repository root):
    python scripts/25_figures.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch, Rectangle  # noqa: E402
from scipy.stats import spearmanr  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.utils import ROOT, run_metadata, sha256_file, write_result  # noqa: E402

RES = ROOT / "results"
FIG_DIR = ROOT / "manuscript" / "figures"
TAB_DIR = ROOT / "manuscript" / "tables"
INPUTS = ["S3_runs.csv", "S4_runs.csv", "S5_transfer.json", "S8_statistics.json", "RV4_transfer.json",
          "RV6_clean_alarms.json", "RV7_taxonomy_attribution.json", "RV8_announcement_transfer.json",
          "RV9_fsem_plus.json"]

# Springer Nature widths: single column 84 mm, double column 174 mm.
SINGLE, DOUBLE = 84 / 25.4, 174 / 25.4
CAPTURES = {"rogue_ap": "Rogue_AP", "evil_twin": "Evil_Twin"}
MODELS = ["LR", "DT", "RF", "XGB", "MLP"]
ATTRIBUTED = ["LR", "DT", "RF", "XGB"]
# Okabe-Ito colours (colour-vision safe); one colour per model family in every figure.
MODEL_C = {"LR": "#0072B2", "DT": "#E69F00", "RF": "#009E73", "XGB": "#CC79A7", "MLP": "#56B4E9", "DT3": "#000000"}
FAMILY_C = {"A": "#D55E00", "S": "#0072B2", "C": "#8C8C8C", "U": "#D9D9D9"}
FAMILY_HATCH = {"A": "////", "S": None, "C": None, "U": None}
FAMILY_NAME = {"A": "artefact (A)", "S": "semantic (S)", "C": "context (C)", "U": "ambiguous (U)"}
FSET_C = {"F-all": "#000000", "F-noA": "#E69F00", "F-chatz": "#56B4E9", "F-sem": "#009E73", "F-sem+": "#D55E00"}
MODEL_MARKER = {"LR": "o", "DT": "s", "RF": "^", "XGB": "P", "MLP": "v", "DT3": "D"}
FSET_MARKER = {"F-all": "o", "F-noA": "s", "F-chatz": "^", "F-sem": "D", "F-sem+": "P"}
FILLED_CAP = "rogue_ap"            # filled marker = Rogue_AP, open marker = Evil_Twin
FILLED_DIR = "AWID3->AWID2"        # filled marker = AWID3 -> AWID2, open marker = AWID2 -> AWID3
DIR_MARKER = {"AWID3->AWID2": "o", "AWID2->AWID3": "^"}
DIR_NAME = {"AWID3->AWID2": "AWID3 → AWID2", "AWID2->AWID3": "AWID2 → AWID3"}
INK, INK_2, GRID = "#111111", "#555555", "#E6E6E6"


def style() -> None:
    """IJIS artwork rules: Arial or Helvetica, text 8-12 pt at final size (9 and 8 pt here), lines at
    least 0.3 pt, information readable in greyscale (marker shape and fill, not colour alone); open frame,
    outward ticks, embedded TrueType fonts. Liberation Sans has the metrics of Arial where Arial is absent."""
    plt.rcParams.update({
        "font.family": "sans-serif", "font.sans-serif": ["Arial", "Helvetica", "Liberation Sans", "DejaVu Sans"],
        "mathtext.fontset": "custom", "mathtext.rm": "sans", "mathtext.it": "sans:italic", "mathtext.bf": "sans:bold",
        "mathtext.cal": "sans:italic",
        "font.size": 9, "axes.titlesize": 9, "axes.labelsize": 9,
        "legend.fontsize": 8, "xtick.labelsize": 8, "ytick.labelsize": 8,
        "axes.titleweight": "normal", "axes.titlelocation": "left",
        "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": INK_2,
        "axes.labelcolor": INK, "xtick.color": INK_2, "ytick.color": INK_2, "xtick.direction": "out",
        "ytick.direction": "out", "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6,
        "lines.linewidth": 1.0, "legend.frameon": False, "axes.grid": False,
        "pdf.fonttype": 42, "ps.fonttype": 42, "savefig.dpi": 400, "savefig.bbox": "tight",
        "savefig.pad_inches": 0.02, "figure.dpi": 100,
    })


def mk(color: str, filled: bool) -> dict:
    """Marker colours: filled or open, same edge colour."""
    return {"color": color, "mfc": color if filled else "white", "mec": color}


def fill_handles(filled_label: str, open_label: str, size: float = 4.5) -> list:
    return [Line2D([], [], marker="o", ls="none", ms=size, label=filled_label, **mk(INK_2, True)),
            Line2D([], [], marker="o", ls="none", ms=size, label=open_label, mew=0.9, **mk(INK_2, False))]


def letter(ax, text: str, dx: float = -0.12, dy: float = 1.04) -> None:
    ax.text(dx, dy, text, transform=ax.transAxes, fontsize=10, fontweight="bold", va="bottom", ha="right")


def read_json(name: str) -> dict:
    return json.loads((RES / name).read_text(encoding="utf-8"))


def config_mean(df: pd.DataFrame, keys: list[str], col: str = "pr_auc") -> pd.Series:
    """Deviation 11: mean over blocks within a seed, then mean over seeds."""
    return df.groupby(keys + ["seed"])[col].mean().groupby(level=keys).mean()


# ---------------------------------------------------------------- figures
def fig_protocol():
    """Schematic, not to scale. Rows: blocked protocol (test block B2), random protocol."""
    fig, ax = plt.subplots(figsize=(DOUBLE, 2.5))
    fig.subplots_adjust(left=0.005, right=0.995, top=0.99, bottom=0.01)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    pre1, w0, w1 = 0.28, 0.28, 0.90
    clean0 = pre1 - 0.07
    blocks = np.linspace(w0, w1, 6)
    k, h = 2, 0.15
    train_c, test_c, val_c, clean_c, unused_c = "#BFD7EA", "#D55E00", "#E69F00", "#00533C", "#EDEDED"

    def box(x0, x1, y, color, label=None, text_color=INK):
        ax.add_patch(Rectangle((x0, y), x1 - x0, h, facecolor=color, edgecolor="white", linewidth=0.8))
        if label:
            ax.text((x0 + x1) / 2, y + h / 2, label, ha="center", va="center", fontsize=8, color=text_color)

    def purge(x, y):
        ax.add_patch(Rectangle((x - 0.006, y), 0.012, h, facecolor="white", edgecolor=INK_2, hatch="//////",
                               linewidth=0.3))

    # blocked protocol
    yb = 0.56
    ax.text(0, yb + h + 0.13, "Blocked protocol (test block $B_2$ shown; each of $B_0, \\dots, B_4$ is tested in turn)",
            fontsize=9, ha="left", va="bottom")
    box(0, clean0, yb, train_c, label="before the window")
    box(clean0, pre1, yb, clean_c, label="clean", text_color="white")
    for j in range(5):
        c, tc = (test_c, "white") if j == k else (val_c, INK) if j == k + 1 else (train_c, INK)
        box(blocks[j], blocks[j + 1], yb, c, label=f"$B_{j}$", text_color=tc)
    box(w1, 1.0, yb, unused_c, label="unused")
    for x in (blocks[k], blocks[k + 1], clean0, pre1):
        purge(x, yb)
    ax.plot([w0, w0, w1, w1], [yb + h + 0.02, yb + h + 0.05, yb + h + 0.05, yb + h + 0.02], color=INK_2, lw=0.6)
    ax.text((w0 + w1) / 2, yb + h + 0.055, "attack window $W$, cut into 5 consecutive blocks",
            ha="center", va="bottom", fontsize=8, color=INK_2)

    # random protocol
    yr = 0.10
    ax.text(0, yr + h + 0.05, "Random protocol (stratified 80/20 split of the window's frames, frame by frame)",
            fontsize=9, ha="left", va="bottom")
    box(0, clean0, yr, train_c, label="before the window")
    box(clean0, pre1, yr, clean_c, label="clean", text_color="white")
    for x in (clean0, pre1):
        purge(x, yr)
    rng = np.random.default_rng(3)
    edges = np.linspace(w0, w1, 61)
    test = rng.random(60) < 0.2
    for j in range(60):
        ax.add_patch(Rectangle((edges[j], yr), edges[j + 1] - edges[j], h,
                               facecolor=test_c if test[j] else train_c, edgecolor="none"))
    box(w1, 1.0, yr, unused_c, label="unused")
    handles = [Patch(facecolor=c, label=l) for c, l in
               [(train_c, "training"), (val_c, "validation (tuning), then training"), (test_c, "test"),
                (clean_c, "clean period"), (unused_c, "not used")]] + \
              [Patch(facecolor="white", edgecolor=INK_2, hatch="//////", linewidth=0.3, label="purge (10,000 frames)")]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 0.06), ncol=6, fontsize=8,
              handlelength=1.2, columnspacing=0.9)
    return fig, {}


def fig_feature_sets():
    s3, s4 = pd.read_csv(RES / "S3_runs.csv"), pd.read_csv(RES / "S4_runs.csv")
    s4 = s4[s4["protocol"] == "blocked"]
    a = config_mean(s3, ["capture", "feature_set", "model"])
    b = config_mean(s4, ["capture", "feature_set", "model"])
    check = float(np.nanmax(np.abs((a.xs("F-all", level=1) - b.xs("F-all", level=1)).to_numpy())))
    order = ["F-filter", "F-all", "F-noFV", "F-noA", "F-chatz", "F-sem"]
    names = order
    vals = pd.concat([a, b[b.index.get_level_values("feature_set") != "F-all"]])
    fig, axes = plt.subplots(1, 2, figsize=(DOUBLE, 2.6), sharey=True, gridspec_kw={"wspace": 0.06})
    offsets = dict(zip(MODELS, np.linspace(-0.24, 0.24, 5)))
    lo = 1.0
    for ax, (cap, cname), lt in zip(axes, CAPTURES.items(), "ab"):
        for i, fs in enumerate(order):
            for m in (["DT3"] if fs == "F-filter" else MODELS):
                v = vals.get((cap, fs, m), np.nan)
                if np.isfinite(v):
                    lo = min(lo, v)
                    ax.plot(i + (0 if m == "DT3" else offsets[m]), v, marker=MODEL_MARKER[m],
                            ms=4.5, color=MODEL_C[m], mec="white", mew=0.4, ls="none", zorder=3)
        ax.set_xticks(range(len(order)), names)
        ax.set_title(cname)
        ax.axvline(0.5, color=GRID, lw=0.8, zorder=0)
        letter(ax, lt)
    axes[0].set_ylabel("PR-AUC, blocked protocol")
    axes[0].set_ylim(max(0.0, lo - 0.05), 1.02)
    handles = [Line2D([], [], marker=MODEL_MARKER["DT3"], ls="none", color=MODEL_C["DT3"], ms=4.5,
                      label="depth-3 tree")] + \
              [Line2D([], [], marker=MODEL_MARKER[m], ls="none", color=MODEL_C[m], ms=4.5, label=m) for m in MODELS]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, -0.12), ncol=6, handletextpad=0.2)
    return fig, {"f_all_s3_vs_s4_max_abs_diff": round(check, 6)}


def fig_ars():
    s4 = pd.read_csv(RES / "S4_runs.csv")
    s4 = s4[(s4["protocol"] == "blocked") & (s4["feature_set"] == "F-all") & s4["model"].isin(ATTRIBUTED)]
    fams = ["A", "S", "C", "U"]
    sh = {f: config_mean(s4, ["capture", "model"], f"share_{f}") for f in fams}
    fig, axes = plt.subplots(1, 2, figsize=(DOUBLE, 1.75), sharey=True, gridspec_kw={"wspace": 0.08})
    out = {}
    for ax, (cap, cname), lt in zip(axes, CAPTURES.items(), "ab"):
        left = np.zeros(len(ATTRIBUTED))
        for f in fams:
            v = np.array([sh[f][(cap, m)] for m in ATTRIBUTED])
            ax.barh(range(len(ATTRIBUTED)), v, left=left, color=FAMILY_C[f], height=0.62, edgecolor="white", lw=0.4,
                    hatch=FAMILY_HATCH[f])
            if f == "A":
                for j, x in enumerate(v):
                    ax.text(0.015, j, f"{x:.3f}" if x > 0.99 else f"{x:.2f}", ha="left", va="center", fontsize=8,
                            color="white", bbox={"facecolor": FAMILY_C["A"], "edgecolor": "none", "pad": 0.6})
                out[cap] = {m: round(float(x), 4) for m, x in zip(ATTRIBUTED, v)}
            left += v
        ax.axvline(0.25, color=INK, lw=0.7, ls=(0, (3, 2)))
        ax.set_xlim(0, 1.01)
        ax.set_yticks(range(len(ATTRIBUTED)), ATTRIBUTED)
        ax.invert_yaxis()
        ax.set_title(cname)
        ax.set_xlabel("share of mean |attribution|")
        letter(ax, lt, dx=-0.08)
    handles = [Patch(facecolor=FAMILY_C[f], edgecolor="white", hatch=FAMILY_HATCH[f], label=FAMILY_NAME[f])
               for f in fams] + \
              [Line2D([], [], color=INK, lw=0.7, ls=(0, (3, 2)), label="ARS = 0.25 (H2a threshold)")]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, -0.30), ncol=5, handlelength=1.2)
    return fig, {"ars_per_model": out}


def fig_attr_vs_ablation():
    s8 = read_json("S8_statistics.json")["hypotheses"]
    s4 = pd.read_csv(RES / "S4_runs.csv")
    s4 = s4[(s4["protocol"] == "blocked") & (s4["feature_set"] == "F-all")]
    ars = config_mean(s4, ["capture", "model"], "share_A")
    fig, axes = plt.subplots(1, 2, figsize=(DOUBLE, 2.5), gridspec_kw={"wspace": 0.35})
    ax = axes[0]
    for c, (cap, cname) in enumerate(CAPTURES.items()):
        for j, m in enumerate(MODELS):
            d = s8["H1c"][cap]["families"][m]
            x = j + (-0.12 if c == 0 else 0.12)
            ax.errorbar(x, d["drop"], yerr=[[d["drop"] - d["ci95"][0]], [d["ci95"][1] - d["drop"]]],
                        fmt=MODEL_MARKER[m], ms=4.5, mew=0.9, elinewidth=0.8, capsize=0,
                        **mk(MODEL_C[m], cap == FILLED_CAP))
    ax.axhline(0.20, color=INK, lw=0.7, ls=(0, (3, 2)))
    ax.axhline(0, color=GRID, lw=0.8, zorder=0)
    ax.text(2.5, 0.235, "H1c threshold", ha="center", va="bottom", fontsize=8, color=INK_2)
    ax.set_xticks(range(5), MODELS)
    ax.set_ylabel("relative PR-AUC drop,\nfilter fields removed (F-noFV)")
    ax.set_title("H1c: removing the filter fields")
    letter(ax, "a", dx=-0.16)
    ax = axes[1]
    for c, (cap, cname) in enumerate(CAPTURES.items()):
        for m in ATTRIBUTED:
            d = s8["H2a"][cap]["families"][m]
            ax.errorbar(ars[(cap, m)], d["drop"], yerr=[[d["drop"] - d["ci95"][0]], [d["ci95"][1] - d["drop"]]],
                        fmt=MODEL_MARKER[m], ms=4.5, mew=0.9, elinewidth=0.8, capsize=0,
                        **mk(MODEL_C[m], cap == FILLED_CAP))
    ax.axhline(0.10, color=INK, lw=0.7, ls=(0, (3, 2)))
    ax.axvline(0.25, color=INK, lw=0.7, ls=(0, (1, 2)))
    ax.axhline(0, color=GRID, lw=0.8, zorder=0)
    ax.text(1.0, 0.135, "drop threshold", ha="right", va="bottom", fontsize=8, color=INK_2)
    ax.text(0.23, 0.30, "ARS\nthreshold", ha="right", va="top", fontsize=8, color=INK_2)
    ax.set_xlim(0, 1.02)
    ax.set_xlabel("artefact reliance score (ARS)")
    ax.set_ylabel("relative PR-AUC drop,\nfamily A removed (F-noA)")
    ax.set_title("H2a: attribution vs removing family A")
    letter(ax, "b", dx=-0.16)
    for a in axes:
        a.margins(y=0.08)
    handles = [Line2D([], [], marker=MODEL_MARKER[m], ls="none", color=MODEL_C[m], ms=4.5, label=m) for m in MODELS] + \
              fill_handles("Rogue_AP (filled)", "Evil_Twin (open)")
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, -0.13), ncol=7, handletextpad=0.2)
    return fig, {}


def fig_random_vs_blocked():
    per = read_json("S8_statistics.json")["random_vs_blocked_per_block"]
    fig, axes = plt.subplots(1, 2, figsize=(DOUBLE, 2.4), sharey=True, gridspec_kw={"wspace": 0.06})
    rng = np.random.default_rng(0)
    out = {}
    for ax, (cap, cname), lt in zip(axes, CAPTURES.items(), "ab"):
        big = 0
        for cfg, rows in per[cap].items():
            fs = cfg.split()[0]
            for k, r in enumerate(rows):
                x = k + rng.uniform(-0.22, 0.22)
                ax.plot([x, x], r["ci95"], color=FSET_C[fs], lw=0.6, alpha=0.7)
                ax.plot(x, r["d"], FSET_MARKER[fs], ms=3.4, color=FSET_C[fs], mec="white", mew=0.3)
                big += int(r["d"] >= 0.05)
        out[cap] = {"differences_at_least_0.05": big}
        ax.axhline(0, color=INK_2, lw=0.6)
        ax.set_xticks(range(5), [f"$B_{k}$" for k in range(5)])
        ax.set_xlabel("test block")
        ax.set_title(cname)
        letter(ax, lt, dx=-0.08)
    axes[0].set_ylabel("PR-AUC difference,\nrandom minus blocked")
    handles = [Line2D([], [], marker=FSET_MARKER[f], ls="none", color=FSET_C[f], ms=3.8, label=f)
               for f in ["F-all", "F-noA", "F-chatz", "F-sem"]]
    axes[0].legend(handles=handles, loc="upper left", ncol=2, handletextpad=0.2)
    return fig, out


def fig_transfer():
    rv4_all = read_json("RV4_transfer.json")["results"]["a_chance_corrected_gap"]["all"]
    rv4, left_out = rv4_all["configurations"], set(rv4_all["left_out_in_domain_below_0.5"])
    rv8 = read_json("RV8_announcement_transfer.json")["results"]["configurations"]
    rv9 = read_json("RV9_fsem_plus.json")["results"]["transfer"]
    orders = {"all frames": ["F-all", "F-noA", "F-chatz", "F-sem"],
              "announcements": ["F-all", "F-noA", "F-chatz", "F-sem", "F-sem+"]}
    fig, axes = plt.subplots(1, 2, figsize=(DOUBLE, 2.6), sharey=True,
                             gridspec_kw={"wspace": 0.06, "width_ratios": [4, 5]})
    offsets = dict(zip(MODELS, np.linspace(-0.24, 0.24, 5)))
    hi, lo, missing = 1.0, 0.0, {}

    def put(ax, panel, key, gc):
        nonlocal hi, lo
        direction, fs, m = key
        if gc is None or not np.isfinite(gc):
            missing[(panel, fs)] = missing.get((panel, fs), 0) + 1
            return
        hi, lo = max(hi, gc), min(lo, gc)
        x = orders[panel.split(",")[0]].index(fs) + offsets[m] + (-0.04 if direction == "AWID3->AWID2" else 0.04)
        ax.plot(x, gc, MODEL_MARKER[m], ms=4.2, mew=0.9, ls="none", **mk(MODEL_C[m], direction == FILLED_DIR))

    axes[0].set_title("All frames")
    axes[1].set_title("Announcements (beacons and probe responses)")
    for k, v in rv4.items():
        # RV4 stores a Gc for every configuration; the S8 note leaves out those with an in-domain PR-AUC below 0.5
        put(axes[0], "all frames", tuple(k.split(" | ")), None if k in left_out else v.get("Gc"))
    for k, v in rv8.items():
        put(axes[1], "announcements", tuple(k.split(" | ")), v.get("Gc"))
    for k, v in rv9.items():
        setting, direction, m = k.split()
        if setting == "RV8":
            put(axes[1], "announcements, F-sem+", (direction, "F-sem+", m), v.get("Gc_ET-B"))
    for ax, panel, lt in zip(axes, orders, "ab"):
        order = orders[panel]
        ax.axhline(0.5, color=INK, lw=0.7, ls=(0, (3, 2)))
        ax.axhline(1.0, color=INK_2, lw=0.6, ls=(0, (1, 2)))
        ax.set_xticks(range(len(order)), order)
        ax.set_xlim(-0.5, len(order) - 0.5)
        letter(ax, lt, dx=-0.08)
        for (pn, fs), n in missing.items():
            if pn.split(",")[0] == panel and n == len(MODELS) * len(DIR_MARKER):
                ax.text(order.index(fs), 0.75, "n.d.", ha="center", va="center", fontsize=8, color=INK_2)
    axes[1].text(3.0, 0.48, "transfer\ncriterion", ha="center", va="top", fontsize=8, color=INK_2)
    axes[1].text(3.0, 1.02, "chance", ha="center", va="bottom", fontsize=8, color=INK_2)
    axes[0].set_ylabel("chance-corrected transfer gap $G_c$")
    axes[0].set_ylim(lo - 0.06, hi + 0.08)
    handles = [Line2D([], [], marker=MODEL_MARKER[m], ls="none", color=MODEL_C[m], ms=4.2, label=m) for m in MODELS] + \
              fill_handles(DIR_NAME["AWID3->AWID2"] + " (filled)", DIR_NAME["AWID2->AWID3"] + " (open)", 4.2)
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, -0.14), ncol=7, handletextpad=0.2)
    return fig, {"configurations_without_Gc": {f"{k[0]} {k[1]}": v for k, v in missing.items()},
                 "rv4_left_out": len(left_out)}


def fig_ars_vs_gap():
    cfg = read_json("S5_transfer.json")["results"]["configurations"]
    h3a = read_json("S8_statistics.json")["hypotheses"]["H3a"]
    left_out = set(read_json("RV4_transfer.json")["results"]["a_chance_corrected_gap"]["all"]
                   ["left_out_in_domain_below_0.5"])
    rows = [(k, *k.split(" | "), v.get("ars"), v.get("G"), v.get("pr_auc_t2t")) for k, v in cfg.items()]
    df = pd.DataFrame(rows, columns=["key", "direction", "feature_set", "model", "ars", "G", "in_domain"])
    df = df.dropna(subset=["ars", "G"])
    rho = float(spearmanr(df["ars"], df["G"]).statistic)
    df["weak"] = df["in_domain"] < 0.5
    fig, ax = plt.subplots(figsize=(SINGLE, 3.3))
    for _, r in df.iterrows():
        c = FSET_C[r["feature_set"]]
        ax.plot(r["ars"], r["G"], FSET_MARKER[r["feature_set"]], ms=4.6, mew=0.9, ls="none",
                **mk(c, r["direction"] == FILLED_DIR))
        if r["weak"]:
            ax.plot(r["ars"], r["G"], "x", ms=3.2, mew=0.9, color="white", zorder=3)
    ax.set_xlabel("source ARS")
    ax.set_ylabel("transfer gap $G = 1 - T/I$")
    num = lambda v: f"{v:.2f}".replace("-", "\u2212")  # noqa: E731
    ax.text(0.55, 0.10, f"Spearman ρ = {num(h3a['rho'])}, all {len(df)} configurations\n"
            f"95% CI {num(h3a['ci95'][0])} to {num(h3a['ci95'][1])}",
            transform=ax.transAxes, ha="center", va="bottom", fontsize=8, color=INK_2)
    ax.margins(0.06)
    handles = [Line2D([], [], marker=FSET_MARKER[f], ls="none", color=FSET_C[f], ms=4.6, label=f)
               for f in ["F-all", "F-noA", "F-chatz", "F-sem"]] + \
              fill_handles(DIR_NAME["AWID3->AWID2"] + " (filled)", DIR_NAME["AWID2->AWID3"] + " (open)", 4.6) + \
              [(Line2D([], [], marker="o", ls="none", ms=4.6, **mk(INK_2, True)),
                Line2D([], [], marker="x", ls="none", ms=3.2, mew=0.9, color="white"))]
    labels = [h.get_label() for h in handles[:-1]] + ["in-domain PR-AUC < 0.5"]
    ax.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=2, handletextpad=0.3,
              columnspacing=0.8)
    weak = sorted(df.loc[df["weak"], "key"])
    return fig, {"configurations": int(len(df)), "rho_recomputed": round(rho, 6), "rho_s8": h3a["rho"],
                 "rho_matches": bool(abs(rho - h3a["rho"]) < 1e-5), "marked_in_domain_below_0.5": weak,
                 "marked_match_rv4_left_out": weak == sorted(k for k in left_out if k in set(df["key"]))}


def fig_fsem_plus():
    ind = read_json("RV9_fsem_plus.json")["results"]["in_domain"]
    fig, axes = plt.subplots(1, 2, figsize=(DOUBLE, 2.3), sharey=True, gridspec_kw={"wspace": 0.06})
    for ax, (cap, cname), lt in zip(axes, CAPTURES.items(), "ab"):
        for m, ls in (("RF", "-"), ("XGB", "--")):
            r = ind[f"{cap} {m}"]
            ax.plot(range(5), r["pr_auc_f_sem_s4"], ls, marker="o", ms=3.5, color=FSET_C["F-sem"], lw=0.9)
            ax.plot(range(5), r["pr_auc"], ls, marker="s", ms=3.5, color=FSET_C["F-sem+"], lw=0.9)
        ax.set_xticks(range(5), [f"$B_{k}$" for k in range(5)])
        ax.set_xlabel("test block")
        ax.set_title(cname)
        ax.set_ylim(0, 1.04)
        letter(ax, lt, dx=-0.08)
    axes[0].set_ylabel("PR-AUC, blocked protocol")
    handles = [Line2D([], [], color=FSET_C["F-sem"], marker="o", ms=3.5, label="F-sem"),
               Line2D([], [], color=FSET_C["F-sem+"], marker="s", ms=3.5, label="F-sem+ (consistency features)"),
               Line2D([], [], color=INK_2, ls="-", label="RF"), Line2D([], [], color=INK_2, ls="--", label="XGB")]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, -0.2), ncol=4)
    return fig, {}


def figA_clean_alarms():
    pf = read_json("RV6_clean_alarms.json")["results"]["evil_twin"]["per_fold_model"]
    keys = [k for k in pf if k.split()[0] in ("F-filter", "F-all", "F-noA")]
    stored = np.array([np.mean([r["rate_stored"] for r in pf[k]]) for k in keys]) * 1e4
    without = np.array([np.mean([r["rate_without_rogue"] for r in pf[k]]) for k in keys]) * 1e4
    fig, ax = plt.subplots(figsize=(SINGLE * 0.86, 2.9))
    y = np.arange(len(keys))
    ax.hlines(y, without, stored, color=GRID, lw=1.6, zorder=1)
    ax.plot(stored, y, "o", ms=4, color="#D55E00", label="all clean-period frames", zorder=2)
    ax.plot(without, y, "o", ms=4, color=INK, mfc="white", mew=0.9, label="rogue-AP frames left out", zorder=3)
    ax.set_yticks(y, [k.replace("F-filter DT3", "F-filter depth-3 tree") for k in keys])
    ax.invert_yaxis()
    ax.set_xlim(left=-0.25)
    ax.set_xlabel("false-alarm rate (per 10,000 frames)")
    ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.18), ncol=1)
    return fig, {}


def figA_saabas_treeshap():
    pf = read_json("RV7_taxonomy_attribution.json")["results"]["b_saabas_vs_treeshap"]["per_fold_model"]
    fig, ax = plt.subplots(figsize=(SINGLE, 2.9))
    for k, v in pf.items():
        cap, fs, m, _ = k.split()
        ax.plot(v["treeshap"]["shares"]["A"], v["saabas"]["shares"]["A"], MODEL_MARKER[m], ms=4, mew=0.9,
                alpha=0.9, ls="none", **mk(MODEL_C[m], cap == FILLED_CAP))
    ax.plot([0, 1], [0, 1], color=INK_2, lw=0.6, ls=(0, (3, 2)))
    ax.set_xlim(-0.03, 1.03)
    ax.set_ylim(-0.03, 1.03)
    ax.set_aspect("equal")
    ax.text(0.17, 0.02, "F-chatz", fontsize=8, color=INK_2, ha="left", va="bottom")
    ax.text(0.55, 0.97, "F-all", fontsize=8, color=INK_2, ha="right", va="center")
    ax.set_xlabel("artefact share, TreeSHAP")
    ax.set_ylabel("artefact share, Saabas")
    models = sorted({k.split()[2] for k in pf}, key=MODELS.index)
    handles = [Line2D([], [], marker=MODEL_MARKER[m], ls="none", color=MODEL_C[m], ms=4, label=m) for m in models] + \
              fill_handles("Rogue_AP (filled)", "Evil_Twin (open)", 4)
    ax.legend(handles=handles, loc="lower right", handletextpad=0.2)
    sets = sorted({k.split()[1] for k in pf})
    return fig, {"fold_models": len(pf), "per_feature_set": {f: sum(k.split()[1] == f for k in pf) for f in sets}}


def artwork(fig) -> dict:
    """Smallest text size in the figure (IJIS: at least 8 pt) and the font family resolved for it."""
    from matplotlib import font_manager
    from matplotlib.text import Text
    sizes = [t.get_fontsize() for t in fig.findobj(Text) if t.get_visible() and t.get_text().strip()]
    font = Path(font_manager.findfont(font_manager.FontProperties())).stem
    return {"min_font_pt": round(min(sizes), 2), "font": font}


# ---------------------------------------------------------------- table
def hypotheses_table() -> str:
    s8 = read_json("S8_statistics.json")
    h, holm = s8["hypotheses"], s8["holm"]
    def f(v: float) -> str:
        if v >= 0.001:
            return f"{v:.3g}"
        m, e = f"{v:.1e}".split("e")
        return f"${m}\\times10^{{{int(e)}}}$"

    def n(v: float, d: int) -> str:
        return f"${v:.{d}f}$"
    # H2b and H3b have no effect-size threshold in the protocol (S8 sets thresholds_hold to True for them)
    no_threshold = {"H2b", "H3b"}
    effect = {
        "H1c": f"qualifying families (drop $\\geq$ 0.20, CI above 0): {h['H1c']['rogue_ap']['qualifying']} (Rogue\\_AP), "
               f"{h['H1c']['evil_twin']['qualifying']} (Evil\\_Twin)",
        "H2a": f"median ARS {h['H2a']['rogue_ap']['median_ars']:.2f} / {h['H2a']['evil_twin']['median_ars']:.2f}; "
               f"qualifying families (drop $\\geq$ 0.10): {h['H2a']['rogue_ap']['qualifying']} / {h['H2a']['evil_twin']['qualifying']}",
        "H2b": f"Evil\\_Twin PR-AUC {h['H2b']['evil_twin']['pr_auc']['mean_random']:.3f} vs "
               f"{h['H2b']['evil_twin']['pr_auc']['mean_blocked']:.3f} (p {f(h['H2b']['evil_twin']['pr_auc']['p'])}); "
               f"Rogue\\_AP and ARS: no difference",
        "H3a": f"$\\rho$ = {n(h['H3a']['rho'], 2)} (95\\% CI {n(h['H3a']['ci95'][0], 2)} to {n(h['H3a']['ci95'][1], 2)})",
        "H3b": f"median $G$ {h['H3b']['f_sem_part']['median_G_f_sem']:.2f} (F-sem) vs "
               f"{h['H3b']['f_sem_part']['median_G_f_all']:.2f} (F-all)",
        "H4": f"mean $\\Delta G$ {n(h['H4']['ii']['mean_dG'], 3)} (95\\% CI {n(h['H4']['ii']['ci95'][0], 3)} to "
              f"{n(h['H4']['ii']['ci95'][1], 3)}); (i) p {f(h['H4']['i']['p'])}, (iii) p {f(h['H4']['iii']['p'])}",
    }
    lines = ["\\begin{tabular}{llllp{0.45\\linewidth}}", "\\toprule",
             "Hypothesis & $p$ & Holm $p$ & Threshold met & Main effect \\\\", "\\midrule"]
    for k in ["H1c", "H2a", "H2b", "H3a", "H3b", "H4"]:
        met = "none" if k in no_threshold else "yes" if holm[k]["thresholds_hold"] else "no"
        lines.append(f"{k} & {f(holm[k]['p'])} & {f(holm[k]['p_holm'])} & {met} & {effect[k]} \\\\")
    lines += ["\\botrule", "\\end{tabular}", ""]
    return "\n".join(lines)


BUILDERS = [fig_protocol, fig_feature_sets, fig_ars, fig_attr_vs_ablation, fig_random_vs_blocked, fig_transfer,
            fig_ars_vs_gap, fig_fsem_plus, figA_clean_alarms, figA_saabas_treeshap]


def main() -> None:
    style()
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    TAB_DIR.mkdir(parents=True, exist_ok=True)
    checks, outputs = {}, []
    for build in BUILDERS:
        fig, info = build()
        for ext in ("pdf", "png"):
            path = FIG_DIR / f"{build.__name__}.{ext}"
            fig.savefig(path, dpi=300 if ext == "png" else None)
            outputs.append(str(path.relative_to(ROOT)).replace("\\", "/"))
        plt.close(fig)
        info = dict(info or {}, **artwork(fig))
        checks[build.__name__] = info
        print(f"  {build.__name__}: {info}", flush=True)
    tab = TAB_DIR / "hypotheses.tex"
    tab.write_text(hypotheses_table(), encoding="utf-8")
    outputs.append(str(tab.relative_to(ROOT)).replace("\\", "/"))
    meta = run_metadata("scripts/25_figures.py", matplotlib=matplotlib.__version__,
                        inputs_sha256={n: sha256_file(RES / n) for n in INPUTS})
    write_result("FIG_figures", {"outputs": outputs, "checks": checks}, meta)
    small = {k: v["min_font_pt"] for k, v in checks.items() if v.get("min_font_pt", 99) < 8}
    if small:
        print(f"  text below 8 pt: {small}", flush=True)
    ok = not small and checks.get("fig_ars_vs_gap", {}).get("rho_matches") and \
        checks.get("fig_ars_vs_gap", {}).get("marked_match_rv4_left_out") and \
        checks.get("fig_feature_sets", {}).get("f_all_s3_vs_s4_max_abs_diff", 1) < 1e-6
    print("checks passed" if ok else "CHECK FAILED: see results/FIG_figures.json", flush=True)


if __name__ == "__main__":
    main()
