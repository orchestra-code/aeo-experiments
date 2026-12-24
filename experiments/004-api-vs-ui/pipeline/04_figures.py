"""Stage 04: watermarked figures -> figures/*.{svg,png}.

They go to the experiment's ``figures/`` (next to the article's OG card, ``hero.webp``),
which is what ``scripts/sync_site_assets.py`` copies to ``site/public/figures/004-api-vs-ui/``.

F1 brand-gap  LEAD (spec §9). Gap to the app for the three API arms (H1 brand-set Jaccard
   gap), each whisker the interval its verdict used (ChatGPT: Holm, 95% for the
   first-ranked test and 90% for the second; Gemini: 90%), with the +/-0.10 equivalence
   band. Below them, low-emphasis and for reading alongside only (spec §4, no pooled
   estimate): the published Claude gaps of 009 and 011, read from those studies'
   stored results.
F2 overlap-levels  The same-prompt brand overlaps the gaps are built from, per platform:
   the app against itself across days, each API arm against the app on the same day, and
   each API arm against itself across days.
F3 robustness  The H1 gap of each API arm under R1 to R10 (spec §7), next to the main
   result. R rows use unadjusted 90% intervals, as 03_model reports them.
F4 search-behavior  Descriptive behavior per answer (no test): search queries, cited
   links and answer length, per arm.
F5 sources  Descriptive domain gaps (no verdict) next to the brand gap, per API arm. The
   instruments expose different fields, so part of a domain gap is the measure.

Every number comes from ``results/model_results.json`` (03_model) or the stored
``model_results.json`` of 009 and 011. Nothing is recomputed. No figure shows a brand,
domain, prompt, answer or query text.

Usage (repo root):
  uv run python experiments/004-api-vs-ui/pipeline/04_figures.py
"""

from __future__ import annotations

import json

import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator
import numpy as np
from common import EXP, RESULTS, SESOI

from aeo_research.plotting import (
    CATEGORICAL,
    INK,
    INK_MUTED,
    PLATFORM_COLORS,
    save_figure,
    theme,
)

FIGURES = EXP / "figures"
EXPERIMENTS = EXP.parent
RESULTS_009 = EXPERIMENTS / "009-claude-model-fidelity" / "results" / "model_results.json"
RESULTS_011 = EXPERIMENTS / "011-claude-code-fidelity" / "results" / "model_results.json"

#: Plain labels. ``cg_api_low`` is reasoning_effort "none" (reasoning off) and
#: ``cg_api_plain`` is OpenAI's default, "medium"; 01_frame records both per answer.
ARM_LABEL = {
    "cg_ui": "ChatGPT app (logged out)",
    "cg_api_low": "OpenAI API with reasoning off",
    "cg_api_plain": "OpenAI API at default reasoning",
    "gm_ui": "Gemini app (free)",
    "gm_api_plain": "Gemini API with Google Search",
}
ARM_SHORT = {
    "cg_api_low": "API with reasoning off",
    "cg_api_plain": "API at default reasoning",
    "gm_api_plain": "API with Google Search",
}
#: Color follows the platform; the apps (the references) are ink.
ARM_COLOR = {
    "cg_ui": INK,
    "cg_api_low": PLATFORM_COLORS["openai"],
    "cg_api_plain": PLATFORM_COLORS["openai"],
    "gm_ui": INK,
    "gm_api_plain": PLATFORM_COLORS["gemini"],
}
ARM_MARKER = {"cg_api_low": "o", "cg_api_plain": "s", "gm_api_plain": "D", "cg_ui": "o",
              "gm_ui": "o"}
API_ARMS = ("cg_api_low", "cg_api_plain", "gm_api_plain")
ALL_ARMS = ("cg_ui", "cg_api_low", "cg_api_plain", "gm_ui", "gm_api_plain")
PLATFORM_REF = {"chatgpt": "cg_ui", "gemini": "gm_ui"}
PLATFORM_ARMS = {"chatgpt": ("cg_api_low", "cg_api_plain"), "gemini": ("gm_api_plain",)}
PLATFORM_NAME = {"chatgpt": "ChatGPT", "gemini": "Gemini"}
VERDICT_LABEL = {
    "REAL": "real gap",
    "NEGLIGIBLE": "small and inside the band",
    "NULL": "equivalent",
    "INCONCLUSIVE": "inconclusive",
}
CLAUDE_COLOR = PLATFORM_COLORS["claude"]
GAP_XLABEL = "Gap to the app (0 = as close as the app is to itself across days)"


# ----------------------------------------------------------------- helpers


def find(rows: list[dict], test: str, metric: str = "brand_j") -> dict:
    r = next((r for r in rows if r.get("test") == test and r.get("metric") == metric), None)
    if r is None:
        raise SystemExit(f"model_results.json has no row {test!r} / {metric!r}")
    return r


def pct(x: float) -> str:
    return f"{round(100 * x)}%"


def note_grid(width_ratios=(1,), sharey: bool = False, figsize=(12, 6.6), note_h: float = 0.9):
    """One row of panels plus a thin text row for the note (kept clear of the footer)."""
    fig = plt.figure(figsize=figsize)
    grid = fig.add_gridspec(2, len(width_ratios), height_ratios=[12, note_h],
                            width_ratios=list(width_ratios))
    axes = [fig.add_subplot(grid[0, 0])]
    for k in range(1, len(width_ratios)):
        axes.append(fig.add_subplot(grid[0, k], sharey=axes[0] if sharey else None))
        if sharey:
            axes[-1].tick_params(labelleft=False)
    note_ax = fig.add_subplot(grid[1, :])
    note_ax.axis("off")
    return fig, axes, note_ax


def write_note(note_ax, text: str) -> None:
    note_ax.text(0, 0.5, text, fontsize=9, color=INK_MUTED, ha="left", va="center",
                 transform=note_ax.transAxes)


def whisker(ax, r: dict, y: float, color: str, marker: str, hollow: bool = False,
            ms: float = 8, alpha: float = 1.0) -> None:
    ax.errorbar(r["estimate"], y, xerr=[[r["estimate"] - r["lo"]], [r["hi"] - r["estimate"]]],
                fmt=marker, color=color, mfc="white" if hollow else color, mec=color, ms=ms,
                capsize=3, lw=1.3, alpha=alpha)


def band(ax) -> None:
    ax.axvspan(-SESOI, SESOI, color=INK_MUTED, alpha=0.12, lw=0)
    ax.axvline(0, color=INK_MUTED, lw=1)


def x_grid(ax) -> None:
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", visible=True)


def sample_line(results: dict) -> str:
    meta = results["meta"]
    n_prompts = next(r["n_clusters"] for r in results["rows"] if r.get("section") == "H_pos")
    return (f"{meta['answers']} answers evaluated in this study: {n_prompts} prompts on "
            f"{len(meta['r4_coverage'])} days.")


# ----------------------------------------------------------------- figures


def f1_brand_gap(results: dict, r009: dict, r011: dict) -> dict:
    rows = results["rows"]
    h1 = {a: find(rows, f"H1 {a}") for a in API_ARMS}
    alongside = [
        ("Claude Code local run (011, Nov)", find(r011["rows"], "H1 cc_stock_full")),
        ("Claude Code scheduled task (011, Nov)", find(r011["rows"], "H1 sched_kit")),
        ("Claude API (011, Nov)", find(r011["rows"], "H1 opus55_plain")),
        ("Claude API (009, Sept)", find(r009["rows"], "H1b opus55_plain")),
    ]
    # Bottom to top: Claude (reading alongside), a gap row, Gemini, a gap row, ChatGPT.
    plotted: list[tuple[str, dict, str, str, bool, float]] = []
    y = 0.0
    for label, r in alongside:
        plotted.append((label, r, CLAUDE_COLOR, "^", True, y))
        y += 1
    claude_top = y - 1
    y += 0.9
    plotted.append((ARM_LABEL["gm_api_plain"], h1["gm_api_plain"], ARM_COLOR["gm_api_plain"],
                    ARM_MARKER["gm_api_plain"], False, y))
    gemini_y = y
    y += 1.9
    for a in ("cg_api_plain", "cg_api_low"):
        plotted.append((ARM_LABEL[a], h1[a], ARM_COLOR[a], ARM_MARKER[a], False, y))
        y += 1
    chatgpt_top = y - 1

    fig, (ax,), note_ax = note_grid(figsize=(12, 7.2), note_h=1.7)
    band(ax)
    for label, r, color, marker, hollow, yy in plotted:
        whisker(ax, r, yy, color, marker, hollow, alpha=0.75 if hollow else 1.0)
        verdict = VERDICT_LABEL.get(r.get("verdict") or "", "")
        ax.annotate(f"{r['estimate']:+.3f}, {verdict}", (r["hi"], yy), xytext=(6, 0),
                    textcoords="offset points", va="center", fontsize=9,
                    color=INK_MUTED if hollow else INK)
    ax.set_yticks([p[5] for p in plotted], [p[0] for p in plotted])
    for tick, p in zip(ax.get_yticklabels(), plotted):
        tick.set_color(INK_MUTED if p[4] else INK)
    heads = ((chatgpt_top + 0.6, "ChatGPT: each API setup against the ChatGPT app", INK),
             (gemini_y + 0.6, "Gemini: the API against the Gemini app", INK),
             (claude_top + 0.6, "Earlier Claude studies against claude.ai, for reading "
                                "alongside (no pooled test)", INK_MUTED))
    for yy, text, color in heads:
        ax.text(0.0, yy, "  " + text, transform=ax.get_yaxis_transform(), fontsize=10,
                fontweight="medium", color=color, va="center", ha="left")
    ax.set_ylim(-0.6, chatgpt_top + 1.0)
    ax.xaxis.set_major_locator(MultipleLocator(0.05))
    hi = max(p[1]["hi"] for p in plotted)
    ax.set_xlim(-0.12, max(0.25, hi + 0.13))
    ax.set_xlabel(GAP_XLABEL)
    x_grid(ax)
    cg_real = all(h1[a]["verdict"] == "REAL" for a in PLATFORM_ARMS["chatgpt"])
    gm_pass = h1["gm_api_plain"]["verdict"] in ("NULL", "NEGLIGIBLE")
    title = ("The OpenAI API was not shown to match the ChatGPT app's brands. "
             "The Gemini API stayed inside our band." if cg_real and gm_pass
             else "Gap to the app on the brands named, by API setup")
    fig.suptitle(title, x=0.01, ha="left", fontsize=13.5)
    levels = {p: find(rows, f"level within:{PLATFORM_REF[p]}")["estimate"] for p in PLATFORM_REF}
    write_note(note_ax,
               f"Shaded: the +/-{SESOI:.2f} equivalence band. Whiskers: the interval each "
               f"verdict used.\nChatGPT: Holm-adjusted, {pct(h1['cg_api_plain']['ci_level'])} "
               f"for default reasoning and {pct(h1['cg_api_low']['ci_level'])} for reasoning "
               f"off. Gemini: {pct(h1['gm_api_plain']['ci_level'])}. "
               + sample_line(results)
               + f"\nEach app against itself across days: ChatGPT {levels['chatgpt']:.3f}, "
               f"Gemini {levels['gemini']:.3f} (share of brands in common, 0 to 1)."
               + "\nClaude rows are each study's published result against claude.ai as it "
               "was then. Different instruments, references and dates.")
    save_figure(fig, FIGURES, "brand-gap")
    return {label: {k: r[k] for k in ("estimate", "lo", "hi", "ci_level", "verdict")}
            for label, r in alongside}


def f2_overlap_levels(results: dict) -> None:
    rows = results["rows"]
    fig, axes, note_ax = note_grid((1, 1), sharey=False, figsize=(12, 6.4), note_h=0.9)
    for ax, platform in zip(axes, ("chatgpt", "gemini")):
        ref = PLATFORM_REF[platform]
        arms = PLATFORM_ARMS[platform]
        app = PLATFORM_NAME[platform]
        levels = [(f"{app} app vs itself\nacross days", find(rows, f"level within:{ref}"),
                   INK, "o")]
        for a in arms:
            levels.append((f"{ARM_SHORT[a]} vs the app\nsame day",
                           find(rows, f"level cross:{a}|{ref}"), ARM_COLOR[a], ARM_MARKER[a]))
        for a in arms:
            levels.append((f"{ARM_SHORT[a]} vs itself\nacross days",
                           find(rows, f"level within:{a}"), INK_MUTED, ARM_MARKER[a]))
        levels = levels[::-1]  # top to bottom reading order
        for y, (_, r, color, marker) in enumerate(levels):
            whisker(ax, r, y, color, marker)
            ax.annotate(f"{r['estimate']:.3f}", (r["hi"], y), xytext=(6, 0),
                        textcoords="offset points", va="center", fontsize=9, color=INK_MUTED)
        ax.set_yticks(range(len(levels)), [label for label, *_ in levels])
        ax.set_ylim(-0.6, len(levels) - 0.4)
        ax.set_xlim(0.35, 0.85)
        ax.xaxis.set_major_locator(MultipleLocator(0.1))
        ax.set_title(app)
        ax.set_xlabel("Share of brands in common on the same prompt (0 to 1)")
        x_grid(ax)
    fig.suptitle("Gemini's app agrees with itself less than ChatGPT's does",
                 x=0.01, ha="left", fontsize=14)
    write_note(note_ax, "Mean brand-set Jaccard overlap: brands two answers share, divided by "
               "brands either one names. Whiskers: 90% intervals.\nThe gap in the lead figure "
               "is the app's own overlap minus the API's overlap with the app. "
               + sample_line(results))
    save_figure(fig, FIGURES, "overlap-levels")


ROBUSTNESS = (
    ("Main result", "H1 {a}", "brand_j"),
    ("R1 top 10 brands only", "R1 {a}", "top10_j"),
    ("R2 brand order (RBO)", "R2 {a}", "brand_rbo"),
    ("R3 without day 1", "R3 -w1 {a}", "brand_j"),
    ("R3 without day 2", "R3 -w2 {a}", "brand_j"),
    ("R3 without day 3", "R3 -w3 {a}", "brand_j"),
    ("R4 unplaced names added", "R4 {a}", "brand_j"),
    ("R5 categories resampled", "R5 {a}", "brand_j"),
    ("R6 app interface kept", "R6 {a}", "brand_j"),
    ("R7 answers with search only", "R7 {a}", "brand_j"),
    ("R8 expected app model only", "R8 {a}", "brand_j"),
    ("R9 pilot prompts dropped", "R9 {a}", "brand_j"),
    ("R10 resubmitted answers dropped", "R10 {a}", "brand_j"),
)


def f3_robustness(results: dict) -> dict:
    rows = results["rows"]
    fig, axes, note_ax = note_grid((1, 1, 1), sharey=True, figsize=(13, 7.2), note_h=0.9)
    out = {}
    labels = [label for label, *_ in ROBUSTNESS][::-1]
    for ax, a in zip(axes, API_ARMS):
        checks = [(label, find(rows, test.format(a=a), metric))
                  for label, test, metric in ROBUSTNESS][::-1]
        band(ax)
        for y, (label, r) in enumerate(checks):
            main = label == "Main result"
            whisker(ax, r, y, ARM_COLOR[a], ARM_MARKER[a], hollow=not main, ms=7)
            ax.annotate("real" if r["verdict"] == "REAL" else "pass", (r["hi"], y),
                        xytext=(5, 0), textcoords="offset points", va="center", fontsize=8.5,
                        color=INK_MUTED)
        out[a] = {label: {k: r[k] for k in ("estimate", "lo", "hi", "verdict")}
                  for label, r in checks}
        ax.set_yticks(range(len(labels)), labels)
        ax.set_ylim(-0.6, len(labels) - 0.4)
        ax.set_xlim(-0.12, 0.25)
        ax.xaxis.set_major_locator(MultipleLocator(0.1))
        ax.set_title(ARM_LABEL[a], fontsize=12)
        ax.set_xlabel("Gap to the app")
        x_grid(ax)
    fig.suptitle("The ChatGPT gaps hold under every check. Gemini's pass is close to the line.",
                 x=0.01, ha="left", fontsize=14)
    write_note(note_ax, f"Shaded: the +/-{SESOI:.2f} equivalence band. Filled: the main "
               "result, at the interval its verdict used. Hollow: robustness checks, "
               "unadjusted 90% intervals.\n\"real\" means the interval excludes 0 and reaches "
               "past the band; \"pass\" means it stays inside. R2 measures brand order, not "
               "which brands.")
    save_figure(fig, FIGURES, "robustness")
    return out


def f4_search_behavior(results: dict) -> dict:
    by_arm = {d["arm"]: d for d in results["descriptives"]["by_arm"]}
    arms = list(ALL_ARMS)
    panels = (
        ("queries", "Search queries per answer", "Mean per answer", lambda v: f"{v:.1f}"),
        ("cited_urls", "Cited links per answer", "Mean per answer", lambda v: f"{v:.1f}"),
        ("chars", "Answer length", "Mean characters per answer", lambda v: f"{v:,.0f}"),
    )
    fig, axes, note_ax = note_grid((1, 1, 1), sharey=True, figsize=(13, 6.2), note_h=1.0)
    ys = np.arange(len(arms))
    for ax, (key, title, xlabel, fmt) in zip(axes, panels):
        vals = [by_arm[a][key] for a in arms]
        known = [v for v in vals if v is not None]
        for y, a, v in zip(ys, arms, vals):
            if v is None:
                ax.annotate("not reported", (0, y), xytext=(4, 0), textcoords="offset points",
                            va="center", fontsize=9.5, color=INK_MUTED, style="italic")
                continue
            ax.barh(y, v, color=ARM_COLOR[a], height=0.6, alpha=0.9)
            ax.annotate(fmt(v), (v, y), xytext=(4, 0), textcoords="offset points",
                        va="center", fontsize=10)
        ax.set_yticks(list(ys), [ARM_LABEL[a] for a in arms])
        ax.set_xlim(0, max(known) * 1.35)
        ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:,.0f}"))
        ax.set_title(title, fontsize=12)
        ax.set_xlabel(xlabel)
        ax.grid(axis="y", visible=False)
        ax.grid(axis="x", visible=True)
    axes[0].invert_yaxis()
    fig.suptitle("The ChatGPT app writes longer answers with more links than the OpenAI API",
                 x=0.01, ha="left", fontsize=14)
    write_note(note_ax, "Descriptive only. Each instrument reports searches its own way: "
               "DataForSEO's search queries for the ChatGPT app, the API's own search queries "
               "for OpenAI and Gemini.\nThe Gemini app reports no queries. Cited links: the "
               "app's sources, OpenAI's citations, and the Gemini API's grounding sources. "
               + sample_line(results))
    save_figure(fig, FIGURES, "search-behavior")
    return {a: {k: by_arm[a][k] for k in ("queries", "search_calls", "cited_urls", "chars",
                                          "brands")} for a in arms}


def f5_sources(results: dict) -> dict:
    rows = results["rows"]
    metrics = (
        ("brand_j", "Brands named (the tested measure)", "H1 {a}", INK, "o"),
        ("cited_j", "Domains cited", "gap {a}", CATEGORICAL[3], "s"),
        ("eval_j", "Domains in search results", "gap {a}", CATEGORICAL[4], "D"),
    )
    fig, (ax,), note_ax = note_grid(figsize=(12, 6.4), note_h=1.3)
    band(ax)
    out = {}
    offsets = (0.22, 0.0, -0.22)
    arms = API_ARMS[::-1]
    for y, a in enumerate(arms):
        out[a] = {}
        for (metric, _label, test, color, marker), dy in zip(metrics, offsets):
            r = find(rows, test.format(a=a), metric)
            whisker(ax, r, y + dy, color, marker, ms=7)
            out[a][metric] = {k: r[k] for k in ("estimate", "lo", "hi", "ci_level")}
    for (_metric, label, _test, color, marker) in metrics:
        ax.plot([], [], marker, color=color, ms=7, label=label)
    ax.legend(loc="lower right", fontsize=9.5)
    ax.set_yticks(range(len(arms)), [ARM_LABEL[a] for a in arms])
    ax.set_ylim(-0.6, len(arms) - 0.4)
    ax.set_xlim(-0.12, 0.3)
    ax.xaxis.set_major_locator(MultipleLocator(0.05))
    ax.set_xlabel(GAP_XLABEL)
    x_grid(ax)
    fig.suptitle("For ChatGPT the sources differ more than the brands do", x=0.01, ha="left",
                 fontsize=14)
    write_note(note_ax, "Domain gaps are descriptive and get no verdict: the app and the APIs "
               "expose different fields, so part of each domain gap is the measure.\nThe "
               "Gemini API reports one list of grounding sources, so its two domain gaps are "
               "the same.\nThe shaded band is the brand test's. Brand whiskers: the interval "
               "each verdict used; domain whiskers: 90%.")
    save_figure(fig, FIGURES, "sources")
    return out


def main() -> None:
    path = RESULTS / "model_results.json"
    if not path.exists():
        raise SystemExit(f"no {path}; run 03_model.py first (it gates the real data)")
    results = json.loads(path.read_text())
    meta = results["meta"]
    if meta.get("synthetic") or meta.get("mode") != "study":
        raise SystemExit("model_results.json is not the study's; refusing")
    if not meta.get("h_pos_passed"):
        raise SystemExit("H_pos failed in model_results.json; the study stopped, no figures")
    r009 = json.loads(RESULTS_009.read_text())
    r011 = json.loads(RESULTS_011.read_text())
    theme()
    alongside = f1_brand_gap(results, r009, r011)
    f2_overlap_levels(results)
    robustness = f3_robustness(results)
    behavior = f4_search_behavior(results)
    sources = f5_sources(results)
    for name in ("brand-gap", "overlap-levels", "robustness", "search-behavior", "sources"):
        print(f"wrote {FIGURES / name}.svg and .png")
    print("read alongside:", json.dumps(alongside, indent=1))
    print("robustness:", json.dumps(robustness, indent=1))
    print("search-behavior:", json.dumps(behavior, indent=1))
    print("sources:", json.dumps(sources, indent=1))


if __name__ == "__main__":
    main()
