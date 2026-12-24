"""Stage 26: watermarked article figures -> results/figures/*.{svg,png}.

Follows experiment 010's 24_figures.py: the figure helper (``save_figure``) bakes
in the watermark and caption, and color follows the platform
(``aeo_research.plotting.PLATFORM_COLORS``, the validated palette).

F1 shortlist_by_input  LEAD (the article's heroFigure). Shortlist repeat rate
   (pooled Dice retention) with its 90% interval for the five Claude API
   comparisons the article tells as a story: two search-on answers, search on
   vs search off, two set A answers, set A vs set B, set A vs no pages. Read
   from ``results/model.json`` (``descriptives``); nothing is recomputed.
F2 target_by_input  The target vendor's shortlist rate by input (no pages,
   set A, set A vendor removed, name only with the real name, name only with
   the neutral label), well-known vs lesser-known targets. Computed from the
   Part C rows of ``data/interim/main/answers.jsonl`` (``target_class``,
   ``target_in_R``, ``label_in_R``) over the 28 targets that have edited page
   sets, and checked against the article's table before anything is drawn.

The existing ``source_vs_shortlist`` figure (exploration/figure.py) is left alone.

Usage (from the repo root):
  EXP012_PHASE=study uv run python experiments/012-source-churn-vs-shortlist/pipeline/26_figures.py
"""

from __future__ import annotations

import json
import os
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C

from aeo_research.plotting import (
    CATEGORICAL,
    GRID,
    INK,
    INK_MUTED,
    PLATFORM_COLORS,
    save_figure,
    theme,
)

FIGURES = C.RESULTS / "figures"

#: F1 rows, top to bottom: (descriptives key, field, label, group).
F1_ROWS = (
    ("opus55_plain", "within", "Two answers, both with search on", "search"),
    ("opus55_plainxopus55_nosearch", "across", "One with search on, one with search off", "search"),
    ("c_set_a", "within", "Two answers, both given set A", "pages"),
    ("c_set_axc_set_b", "across", "One given set A, one given set B", "pages"),
    ("c_set_axc_none", "across", "One given set A, one given no pages", "pages"),
)
#: The article's numbers (rounded to 2 places); the figure refuses to draw if they differ.
F1_ARTICLE = (0.82, 0.71, 0.87, 0.67, 0.63)
F1_GROUPS = {
    "search": "Live web search (40 questions)",
    "pages": "Pages we supplied, search off (29 questions)",
}

#: F2 bars: (arm, flag, x label).
F2_INPUTS = (
    ("c_none", "target_in_R", "No pages"),
    ("c_set_a", "target_in_R", "Set A,\nas found"),
    ("c_set_a_redacted", "target_in_R", "Set A,\nvendor removed"),
    ("c_set_a_nameonly", "target_in_R", "Set A, name only:\nreal name"),
    ("c_set_a_nameonly", "label_in_R", "Set A, name only:\nneutral label"),
)
F2_CLASSES = (("well_known", "Well-known targets"), ("lesser_known", "Lesser-known targets"))
F2_ARTICLE = {
    "well_known": (0.96, 0.54, 0.04, 0.00, 0.38),
    "lesser_known": (0.03, 0.07, 0.00, 0.00, 0.00),
}


def check_phase() -> None:
    if os.environ.get("EXP012_PHASE") != "study":
        raise SystemExit("export EXP012_PHASE=study before running this script")


def f1_values(desc: dict) -> list[tuple[str, str, float, float, float]]:
    out = []
    for (key, field, label, group), want in zip(F1_ROWS, F1_ARTICLE):
        d = desc[key]
        est, lo, hi = d[field], d["lo"], d["hi"]
        if round(est, 2) != want:
            raise SystemExit(f"F1 {key}: model.json gives {est:.3f}, the article says {want}")
        out.append((label, group, est, lo, hi))
    return out


def f1_shortlist_by_input(desc: dict) -> list[tuple]:
    rows = f1_values(desc)
    color = PLATFORM_COLORS["claude"]
    # y positions, top to bottom, with a gap between the two groups
    ys = np.array([6.0, 5.0, 2.8, 1.8, 0.8])
    fig, ax = plt.subplots(figsize=(12, 6.4))
    for (label, _g, est, lo, hi), y in zip(rows, ys):
        ax.plot([lo, hi], [y, y], color=color, lw=2.5, solid_capstyle="round", zorder=2)
        ax.plot([est], [y], marker="o", ms=11, color=color, mec="white", mew=1.5, ls="none",
                zorder=3)
        ax.annotate(f"{est:.2f}", (hi, y), xytext=(9, 0), textcoords="offset points",
                    va="center", fontsize=12, color=INK, fontweight="bold")
    for group, y in (("search", 6.75), ("pages", 3.55)):
        ax.text(0.0, y, F1_GROUPS[group], transform=ax.get_yaxis_transform(), ha="left",
                va="center", fontsize=11, color=INK_MUTED, fontweight="bold")
    ax.set_yticks(ys, [r[0] for r in rows], fontsize=11.5, color=INK)
    ax.set_ylim(0.2, 7.15)
    ax.set_xlim(0.5, 1)
    ax.set_xticks([0.5, 0.6, 0.7, 0.8, 0.9, 1], ["0.50", "0.60", "0.70", "0.80", "0.90", "1.00"],
                  color=INK_MUTED)
    ax.set_xlabel("Shortlist repeat rate: share of shortlist places held by vendors "
                  "on both shortlists", color=INK_MUTED)
    ax.grid(axis="x", color=GRID, lw=0.8)
    ax.grid(axis="y", visible=False)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.tick_params(length=0)
    fig.suptitle("How much two Claude API answers to the same question share on their "
                 "shortlists\nDot: repeat rate. Line: 90% interval.", x=0.02, ha="left",
                 fontsize=13, color=INK, linespacing=1.6)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    save_figure(fig, FIGURES, "shortlist_by_input")
    return rows


def f2_rates() -> dict[str, list[tuple[int, int]]]:
    rows = [r for r in C.read_jsonl(C.INTERIM / "main" / "answers.jsonl")
            if r["usable"] and r["part"] == "C" and r["panel"] == C.PRIMARY_PANEL]
    targeted = {r["item_id"] for r in rows if r["arm"] == "c_set_a_redacted"}
    counts: dict[tuple[str, str, str], list[int]] = defaultdict(lambda: [0, 0])
    targets: dict[str, set[str]] = defaultdict(set)
    for r in rows:
        if r["item_id"] not in targeted or not r.get("target_class"):
            continue
        targets[r["target_class"]].add(r["item_id"])
        for flag in ("target_in_R", "label_in_R"):
            c = counts[(r["target_class"], r["arm"], flag)]
            c[0] += bool(r[flag])
            c[1] += 1
    if {k: len(v) for k, v in targets.items()} != {"well_known": 14, "lesser_known": 14}:
        raise SystemExit(f"F2: expected 14 + 14 targets, found {dict(targets)}")
    out = {}
    for cls, _ in F2_CLASSES:
        vals = [tuple(counts[(cls, arm, flag)]) for arm, flag, _ in F2_INPUTS]
        got = [round(k / n, 2) for k, n in vals]
        if got != list(F2_ARTICLE[cls]):
            raise SystemExit(f"F2 {cls}: computed {got}, the article says {F2_ARTICLE[cls]}")
        out[cls] = vals
    return out


def f2_target_by_input() -> dict[str, list[tuple[int, int]]]:
    rates = f2_rates()
    colors = {"well_known": CATEGORICAL[0], "lesser_known": CATEGORICAL[1]}
    x = np.arange(len(F2_INPUTS))
    w = 0.36
    fig, ax = plt.subplots(figsize=(12, 6.4))
    for k, (cls, label) in enumerate(F2_CLASSES):
        vals = np.array([a / n for a, n in rates[cls]])
        xs = x + (k - 0.5) * (w + 0.02)
        ax.bar(xs, vals, width=w, color=colors[cls], label=label, zorder=2, linewidth=0)
        for xi, v in zip(xs, vals):
            ax.annotate(f"{v:.2f}", (xi, v), xytext=(0, 4), textcoords="offset points",
                        ha="center", va="bottom", fontsize=11, color=INK)
    n = rates["well_known"][0][1]
    ax.set_xticks(x, [lab for _, _, lab in F2_INPUTS], fontsize=11, color=INK)
    ax.set_ylim(0, 1.08)
    ax.set_yticks([0, 0.25, 0.5, 0.75, 1], ["0", "0.25", "0.50", "0.75", "1.00"],
                  color=INK_MUTED)
    ax.set_ylabel("Share of answers that shortlisted the target", color=INK_MUTED)
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.grid(axis="x", visible=False)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.tick_params(length=0)
    ax.legend(loc="upper right", frameon=False, fontsize=11)
    fig.suptitle("Take a vendor out of the pages, and Claude stops shortlisting it\n"
                 f"14 well-known and 14 lesser-known target vendors, {n} answers per bar. "
                 "Last bar: the neutral label was shortlisted.",
                 x=0.02, ha="left", fontsize=13, color=INK, linespacing=1.6)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    save_figure(fig, FIGURES, "target_by_input")
    return rates


def main() -> None:
    check_phase()
    res = json.loads((C.RESULTS / "model.json").read_text())
    if res.get("mode") != "confirmatory":
        raise SystemExit(f"model.json is not the confirmatory run ({res.get('mode')!r})")
    theme()
    f1 = f1_shortlist_by_input(res["descriptives"])
    print("F1 shortlist_by_input (repeat rate [90% interval]):")
    for label, _g, est, lo, hi in f1:
        print(f"  {label}: {est:.2f} [{lo:.2f}, {hi:.2f}]")
    f2 = f2_target_by_input()
    print("F2 target_by_input (shortlisted / answers):")
    for cls, _ in F2_CLASSES:
        cells = ", ".join(f"{lab.replace(chr(10), ' ')} {a}/{n} = {a / n:.2f}"
                          for (_, _, lab), (a, n) in zip(F2_INPUTS, f2[cls]))
        print(f"  {cls}: {cells}")
    print(f"wrote figures to {FIGURES}")


if __name__ == "__main__":
    main()
