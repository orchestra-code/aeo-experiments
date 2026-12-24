"""Experiment 012: synthetic power simulation for the pre-registered tests -> results/power.md.

Spec §5 asks, before freeze, for a synthetic power simulation of Part C and of
H6 at target level, with the pipeline returning null on a zero effect and real
on an effect above the SESOI. This script draws whole synthetic studies with
``synthetic12.generate`` (the real design's structure, calibrated to the
exploration retention in spec §A and the pilot's aggregates), builds the frame
with ``20_answers.build_frame`` and runs the estimators and decision rules of
``22_model`` on them, unchanged.

Part C (H5, H6, H6b): N in {24, 30, 32} prompts x R in {4, 6, 8} runs per arm, in
worlds: zero (no effect), SESOI (H5 gap 0.10; H6 0.10 in each class),
realistic (pilot magnitudes), and for H6b planted differences of 0, +0.10 and
+0.20 between lesser-known and well-known targets (about N/2 targets each).
Parts A and B (H1 x 2, H3) at the planned 40 prompts x 6 runs.

Each verdict is read at three interval levels: 90% (Holm rank m, and every
unadjusted secondary), 95% and 98% (Holm rank 1 of 5). Decisive = any verdict
but INCONCLUSIVE. For H6 and H6b (one-sided) REAL counts only the hypothesized
direction.

Cost: Part C Claude calls priced from the pilot (batch, staged cache): a
document set's first run writes its documents to the 1-hour cache, later runs
read them. The pilot measured $0.2192 (47,547 tokens written) and $0.0332 (read)
per call at a 6,000-token cap; output plus the uncached tail is about $0.0287
per call either way. The 12,000-token cap's tokens per set scale by the
pilot's tokens kept at 12,000 vs 6,000 (837,137 / 484,567 over the 86 fetched
pages). ``none`` is $0.0242 per call; the judge about $0.0007 per answer.

Usage: uv run python experiments/012-source-churn-vs-shortlist/pipeline/12_power.py
       [--sims 300] [--n-boot 1000]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import replace
from pathlib import Path

import numpy as np


def _common():
    import importlib.util

    if "e12_common" not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            "e12_common", Path(__file__).resolve().parent / "common.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules["e12_common"] = mod
        spec.loader.exec_module(mod)
    return sys.modules["e12_common"]


C = _common()
S12 = C.load_module(C.PIPELINE / "synthetic12.py", "e12_synthetic")
A20 = C.stage("20_answers")
M = C.stage("22_model")

LEVELS = (0.90, 0.95, 0.98)
#: N: Part C prompts that pass Audit H. With set B excluding set A's pages, an offline check
#: on 010's Claude API runs found 25 to 32 of 40 b2b_new prompts can build two sets within 2
#: documents (harness, 2026-12-01), so 40 is out of reach: 24, 30 and the feasible maximum 32.
SIZES = [(24, 4), (24, 6), (24, 8), (30, 4), (30, 6), (30, 8), (32, 4), (32, 6), (32, 8)]

# ------------------------------------------------------------------ cost model

COST_RUN1_6K = 0.2192
COST_LATER_6K = 0.0332
WRITE_TOKENS_6K = 47_547
WRITE_PER_TOKEN = 4.0e-6          # batch, 1-hour cache write
READ_PER_TOKEN = 0.10e-6          # batch, cache read
OUT_PER_CALL = COST_LATER_6K - WRITE_TOKENS_6K * READ_PER_TOKEN   # output + uncached tail
TOKENS_KEPT = {6000: 484_567, 12000: 837_137}
WRITE_TOKENS_12K = WRITE_TOKENS_6K * TOKENS_KEPT[12000] / TOKENS_KEPT[6000]
NONE_PER_CALL = 0.0242
JUDGE_PER_ANSWER = 0.0007
DOC_ARMS = 4                      # set_a, set_b, set_a_redacted, set_a_nameonly


def part_c_cost(n: int, r: int, write_tokens: float = WRITE_TOKENS_12K) -> float:
    run1 = write_tokens * WRITE_PER_TOKEN + OUT_PER_CALL
    later = write_tokens * READ_PER_TOKEN + OUT_PER_CALL
    claude = n * (DOC_ARMS * (run1 + (r - 1) * later) + r * NONE_PER_CALL)
    return claude + n * r * (DOC_ARMS + 1) * JUDGE_PER_ANSWER


# ------------------------------------------------------------------ worlds

BASE = S12.WORLDS["realistic"]


def part_c_world(name: str, n: int, r: int, seed: int) -> S12.World:
    h6 = {"zero": {"well_known": (0.75, 0.0), "lesser_known": (0.10, 0.0)},
          "sesoi": {"well_known": (0.75, 0.10), "lesser_known": (0.20, 0.10)},
          "realistic": {"well_known": (0.75, 0.67), "lesser_known": (0.10, 0.08)},
          "h6b_0": {"well_known": (0.75, 0.15), "lesser_known": (0.40, 0.15)},
          "h6b_10": {"well_known": (0.75, 0.10), "lesser_known": (0.40, 0.20)},
          "h6b_20": {"well_known": (0.75, 0.10), "lesser_known": (0.40, 0.30)}}[name]
    gap = H5_PLANTED.get(name, H5_PLANTED["realistic"])
    return replace(BASE, name=f"power_{name}", seed=seed, n_c=n, runs_c=r, gap_h5=gap, h6=h6,
                   n_consumer=0, n_b2b=max(40, n))


#: H5 target values as the pipeline measures them (zero, the SESOI, the pilot's 0.13).
H5_TARGET = {"zero": 0.0, "sesoi": 0.10, "realistic": 0.13}
#: Planted swap gaps; calibrate_h5() rescales them so the large-sample measured H5 hits the
#: target (the target vendor, unswapped, steadies both arms, so measured < planted).
H5_PLANTED = dict(H5_TARGET)


def calibrate_h5() -> None:
    for name, t in H5_TARGET.items():
        if t <= 0:
            continue
        for _ in range(3):
            m = population(name)["H5"]
            H5_PLANTED[name] *= t / m


def frame(w: S12.World, parts: tuple[str, ...]) -> list[dict]:
    data = S12.generate(w, parts)
    dmap = {(d["category"], d["domain"]): (d["vendor"], d["auto_vendor"])
            for d in data["domain_map"]}
    rows, _ = A20.build_frame({"prompts": {p["item_id"]: p for p in data["prompts"]},
                               "records": data["records"], "domain_map": dmap,
                               "domain_map_path": None, "partc": data["partc"],
                               "rejudge": None, "source": w.name})
    return [r for r in rows if r["usable"]]


def verdicts(e, kind: str) -> dict:
    out = {"est": e.point}
    for lv in LEVELS:
        lo, hi = e.ci(1 - lv)
        if lv == 0.90:
            out["hw"] = (hi - lo) / 2
        if kind == "eq":
            v = C.eq_verdict(lo, hi, C.EQ_BAND)
        elif kind == "positive":
            v = C.pos_verdict(lo, hi)
        else:
            v = C.margin_verdict(lo, hi, C.MARGIN)
        out[lv] = v
    return out


def sim_part_c(name: str, n: int, r: int, sims: int, n_boot: int) -> list[dict]:
    out = []
    for k in range(sims):
        rows = frame(part_c_world(name, n, r, 10_000 + k), ("C",))
        keep = sorted({x["item_id"] for x in rows if x["part"] == "C"})
        audits = {"partc_keep": keep, "h6_keep": keep}
        s = M.slices(rows, audits)
        h5 = M.retention_contrast(s["c_set_a"], s["c_set_b"], n_boot=n_boot)["diff"]
        h6 = M.h6_est(s["h6_rows"], n_boot)
        out.append({"H5": verdicts(h5, "eq"), "H6": verdicts(h6["all"]["diff"], "positive"),
                    "H6b": verdicts(h6["h6b"], "positive"),
                    "n_wk": h6["well_known"]["targets"], "n_lk": h6["lesser_known"]["targets"]})
    return out


def sim_part_ab(name: str, sims: int, n_boot: int) -> list[dict]:
    worlds = {
        "zero": replace(BASE, gap_h3=0.0, ret3_prof={"dfs_chatgpt": (0.81, 6.7),
                                                      "opus55_plain": (0.78, 5.5),
                                                      "openai_search": (0.30, 1.3)}),
        "sesoi": replace(BASE, gap_h3=0.10, ret3_prof={"dfs_chatgpt": (0.61, 6.7),
                                                        "opus55_plain": (0.58, 5.5),
                                                        "openai_search": (0.30, 1.3)}),
        "realistic": BASE,
    }
    out = []
    for k in range(sims):
        w = replace(worlds[name], name=f"power_ab_{name}", seed=20_000 + k, n_consumer=0)
        rows = frame(w, ("A", "B"))
        s = M.slices(rows, {})
        res = {}
        for arm in C.H1_ARMS:
            e = M.h1_eligible(s[arm], C.H1_MIN_RUNS, C.H1_MIN_PROMPTS)
            res[f"H1 {C.LABEL[arm]}"] = verdicts(M.h1_est(e["rows"], n_boot)["diff"], "margin")
        res["H3"] = verdicts(M.retention_contrast(s["opus55_plain"], s["opus55_nosearch"],
                                                  n_boot=n_boot)["diff"], "eq")
        out.append(res)
    return out


def population(name: str) -> dict:
    """Large-sample values of the planted contrasts (2,000 prompts x 6 runs, one draw)."""
    rows = frame(part_c_world(name, 2000, 6, 99), ("C",))
    keep = sorted({x["item_id"] for x in rows if x["part"] == "C"})
    s = M.slices(rows, {"partc_keep": keep, "h6_keep": keep})
    h5 = M.retention_contrast(s["c_set_a"], s["c_set_b"], n_boot=10)
    h6 = M.h6_est(s["h6_rows"], 10)
    return {"H5": h5["diff"].point, "H6": h6["all"]["diff"].point, "H6b": h6["h6b"].point,
            "set_a_within": h5["within"].point, "set_a_x_set_b": h5["across"].point,
            "rate_set_a": h6["all"]["a"].point, "rate_redacted": h6["all"]["b"].point}


def _sizes(raw: dict) -> list[tuple[int, int]]:
    return sorted({tuple(int(x) for x in k.split("|")[1:]) for k in raw["part_c"]})


def _keys_back(x):
    """JSON turned the level keys (0.9, 0.95, 0.98) into strings; turn them back."""
    if isinstance(x, dict):
        return {(float(k) if k in ("0.9", "0.95", "0.98") else k): _keys_back(v)
                for k, v in x.items()}
    if isinstance(x, list):
        return [_keys_back(v) for v in x]
    return x


def summarize(res: list[dict], test: str, lv: float) -> dict:
    v = [r[test][lv] for r in res]
    n = len(v)
    real = {"REAL", "SUPPORTED"}
    return {"real": sum(x in real for x in v) / n,
            "decisive": sum(x not in ("INCONCLUSIVE", "NA", "NOT_SHOWN", "SMALLER") for x in v) / n,
            "null": sum(x in ("NULL", "NEGLIGIBLE") for x in v) / n,
            "hw": float(np.nanmean([r[test]["hw"] for r in res])),
            "est": float(np.nanmean([r[test]["est"] for r in res]))}


#: The Holm level each Part C test is expected to read its verdict at, by world. With m = 5:
#: zero world -> H5's TOST p is near 0, so it ranks among the first (98%); H6's one-sided p is
#: near 0.5, so it ranks last (90%). SESOI world -> H1 x 2 and H3 rank first (p near 0), H6
#: (p of a few percent) fourth (95%), H5 (TOST p near 0.5) last (90%).
EXPECTED_LEVEL = {("zero", "H5"): 0.98, ("zero", "H6"): 0.90,
                  ("sesoi", "H5"): 0.90, ("sesoi", "H6"): 0.95}
CRITERIA = "zero-effect world not REAL >= 95% and SESOI world REAL >= 80%, for H5 and H6"


def meets(raw: dict, n: int, r: int, worst: bool = False) -> tuple[bool, dict]:
    vals = {}
    for test in ("H5", "H6"):
        lz = 0.98 if worst else EXPECTED_LEVEL[("zero", test)]
        ls = 0.98 if worst else EXPECTED_LEVEL[("sesoi", test)]
        vals[(test, "zero_not_real")] = 1 - summarize(raw["part_c"][f"zero|{n}|{r}"], test, lz)["real"]
        vals[(test, "sesoi_real")] = summarize(raw["part_c"][f"sesoi|{n}|{r}"], test, ls)["real"]
    ok = all(v >= (0.95 if k[1] == "zero_not_real" else 0.80) for k, v in vals.items())
    return ok, vals


def recommendation(raw: dict) -> list[str]:
    sizes = sorted({tuple(int(x) for x in k.split("|")[1:]) for k in raw["part_c"]},
                   key=lambda nr: part_c_cost(*nr))
    L = ["", "## Recommendation", "",
         f"Criteria: {CRITERIA}. REAL for H6 counts only the hypothesized direction. Each test is "
         "read at the Holm level it is expected to get in that world (zero: H5 98%, H6 90%; "
         "SESOI: H5 90%, H6 95%; see the note in `12_power.py`), and at the strictest level "
         "(98%) as a worst case. N is capped at about 32 by Audit H (set B excludes set A's "
         "pages).", "",
         "| N | R | Part C cost | Added over 30 x 4 | H5 zero not REAL | H5 SESOI REAL | "
         "H6 zero not REAL | H6 SESOI REAL | Meets (expected level) | Meets (98% worst case) |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    base = part_c_cost(30, 4)
    first = first_worst = None
    for n, r in sizes:
        ok, v = meets(raw, n, r)
        okw, _ = meets(raw, n, r, worst=True)
        if ok and first is None:
            first = (n, r)
        if okw and first_worst is None:
            first_worst = (n, r)
        L.append(f"| {n} | {r} | ${part_c_cost(n, r):.0f} | ${part_c_cost(n, r) - base:+.0f} | "
                 f"{pc(v[('H5', 'zero_not_real')])} | {pc(v[('H5', 'sesoi_real')])} | "
                 f"{pc(v[('H6', 'zero_not_real')])} | {pc(v[('H6', 'sesoi_real')])} | "
                 f"{'yes' if ok else 'no'} | {'yes' if okw else 'no'} |")
    L.append("")
    if first:
        n, r = first
        L.append(f"**Smallest (N, R) meeting the criteria at the expected Holm levels: {n} prompts "
                 f"x {r} runs**, Part C about ${part_c_cost(n, r):.0f} "
                 f"(${part_c_cost(n, r) - base:+.0f} over the spec's 30 x 4 at the 12,000-token "
                 "cap).")
    else:
        L.append("**No (N, R) in the sweep meets the criteria at the expected Holm levels.**")
    if first_worst:
        n, r = first_worst
        L.append(f"At the 98% worst case the smallest is {n} x {r} "
                 f"(${part_c_cost(n, r):.0f}).")
    else:
        L.append("No (N, R) in the sweep meets them at the 98% worst case.")
    L += ["", "### Reading", "",
          "- H6 is the binding test. Its interval is driven by between-target spread (per-target "
          "shortlist rates sit near 0 or 1) and by the runs per arm; prompts beyond about 32 are "
          "not available (Audit H), so runs are the lever.",
          "- H5 is comfortable at every size: a 0.10 gap is REAL in over 90% of studies, and the "
          "zero world never returns REAL (its interval is narrow, so excluding 0 lands it inside "
          "the band, NEGLIGIBLE, not REAL).",
          "- H6b (secondary) is underpowered at every option: with about 15 targets per class it "
          "detects a +0.10 difference in under half of studies and +0.20 in about two thirds to "
          "three quarters. Report it as an estimate with its interval. The pilot points the "
          "other way (lesser-known targets were never shortlisted, even with documents), so a "
          "floor effect is the likelier outcome; the realistic world returns \"opposite\" every "
          "time.",
          "- Parts A and B are adequately sized at 40 x 6: H1 half-widths about 0.04 (both "
          "platforms supported in every simulated study at a 0.20 gap and at exploration "
          "magnitudes; never at zero), H3 half-width 0.01 to 0.03 (decisive in every study).",
          "- The Parts A/B zero world lands H1 near +0.03, not 0: retrieved lists are longer than "
          "shortlists and drift by day in the generator. It stays far from the 0.10 margin.",
          "- Costs use the 12,000-token cap (about 82,100 cached tokens per set, scaled from the "
          "pilot's 47,547 at 6,000) and four document arms (set A, set B, redacted, name-only) "
          "plus `none`; the first run of each set writes the cache, later runs read it. Each "
          "extra run per arm adds about 30 x (4 x $0.037 + $0.024) = $5."]
    return L


def pc(x: float) -> str:
    return f"{100 * x:.0f}%"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sims", type=int, default=300)
    ap.add_argument("--sims-ab", type=int, default=200)
    ap.add_argument("--n-boot", type=int, default=1000)
    ap.add_argument("--sizes", default=None,
                    help="Part C cells as NxR,NxR (default: the full sweep)")
    ap.add_argument("--merge", action="store_true",
                    help="add the --sizes cells to the saved simulations instead of starting over")
    ap.add_argument("--report-only", action="store_true",
                    help="rewrite results/power.md from results/synthetic/power_sims.json")
    a = ap.parse_args()
    out_json = C.RESULTS / "synthetic" / "power_sims.json"
    if a.report_only:
        raw = _keys_back(json.loads(out_json.read_text()))
        a.sims = len(next(iter(raw["part_c"].values())))
        a.sims_ab = len(next(iter(raw["part_ab"].values())))
        a.n_boot = raw.get("n_boot", a.n_boot)
        write_report(raw, a)
        print("12_power: report rewritten -> results/power.md")
        return
    t0 = time.time()
    calibrate_h5()
    sizes = ([tuple(int(x) for x in c.split("x")) for c in a.sizes.split(",")] if a.sizes
             else SIZES)
    if a.merge:
        raw = _keys_back(json.loads(out_json.read_text()))
    else:
        raw = {"part_c": {}, "part_ab": {}, "population": {}}
    raw["h5_planted"] = dict(H5_PLANTED)
    for name in ("zero", "sesoi", "realistic", "h6b_0", "h6b_10", "h6b_20"):
        if name not in raw["population"]:
            raw["population"][name] = population(name)
        for n, r in sizes:
            raw["part_c"][f"{name}|{n}|{r}"] = sim_part_c(name, n, r, a.sims, a.n_boot)
        print(f"  part C {name} done ({time.time() - t0:.0f}s)", flush=True)
    for name in ("zero", "sesoi", "realistic"):
        if name not in raw["part_ab"]:
            raw["part_ab"][name] = sim_part_ab(name, a.sims_ab, a.n_boot)
            print(f"  parts A/B {name} done ({time.time() - t0:.0f}s)", flush=True)
    raw["n_boot"] = a.n_boot
    C.write_json(out_json, raw)
    write_report(raw, a)
    print(f"12_power: {time.time() - t0:.0f}s -> results/power.md; raw -> "
          f"{out_json.relative_to(C.REPO)}")


def write_report(raw: dict, a) -> None:
    base = part_c_cost(30, 4)
    L = ["# Experiment 012: synthetic power simulation (pre-freeze)", "",
         "Generated by `pipeline/12_power.py`. Synthetic studies drawn with "
         "`pipeline/synthetic12.py`, built with `20_answers.build_frame` and tested with "
         f"`22_model`'s estimators and decision rules unchanged; {a.sims} simulated studies per "
         f"Part C cell, {a.sims_ab} per Parts A/B world, {a.n_boot} bootstrap draws each "
         "(the confirmatory run uses 2,000). Prompt-cluster bootstrap, seed per simulated study.",
         "",
         "## Calibration inputs (aggregates only)", "",
         "- Shortlist and source retention (pooled Dice, within prompt): spec §A exploration "
         "(ChatGPT R 0.81, retrieved third party 0.36; Claude API 0.78 and 0.53; Gemini R 0.64, "
         "cited third party 0.24) and the pilot's set sizes.",
         "- Part C: pilot `set_a` within 0.86, `set_a` x `set_b` 0.74, `set_a` x `none` 0.73 "
         "(5 prompts x 4 runs); per-prompt within retention spread about 0.07 to 0.10.",
         "- H6 target rates (pilot, 5 targets x 4 runs): well-known `set_a` 0.75 and redacted "
         "0.08; lesser-known 0 and 0. Per-target rates sit near 0 or 1, so targets are drawn "
         "from a Beta with concentration 1 (U-shaped), the conservative choice for the "
         "between-target variance that drives H6's interval.",
         "- Between-prompt variability: each prompt's candidate probabilities are drawn "
         "afresh, plus a prompt-level shift (SD 0.05) in retention.", ""]
    L += ["## Large-sample values of each Part C world", "",
          "One draw of 2,000 prompts x 6 runs: what each world plants, as the pipeline measures it.",
          "", "| World | H5 gap | H6 (set A minus redacted) | H6b (lesser minus well-known) | "
          "set A rate | redacted rate |", "|---|---|---|---|---|---|"]
    for name, p in raw["population"].items():
        L.append(f"| {name} | {p['H5']:+.3f} | {p['H6']:+.3f} | {p['H6b']:+.3f} | "
                 f"{p['rate_set_a']:.2f} | {p['rate_redacted']:.2f} |")
    L += ["", "## Part C: H5 and H6 by prompts (N) and runs per arm (R)", "",
          "Half-width = mean 90% half-width. REAL = interval excludes 0 and extends beyond the "
          "band (H6: in the hypothesized direction). Decisive = not inconclusive. Each at the 90% "
          "level and, in brackets, at 98% (Holm rank 1 of 5; the strictest level a primary test "
          "can get). Cost = Part C Claude plus judge at the 12,000-token cap; added = over the "
          f"spec's 30 x 4 (${base:.0f}).", ""]
    for test in ("H5", "H6"):
        L += [f"### {test}", "",
              "| N | R | Half-width (zero / SESOI / realistic) | Zero: not REAL | SESOI: REAL | "
              "SESOI: decisive | Realistic: REAL | Part C cost | Added |",
              "|---|---|---|---|---|---|---|---|---|"]
        for n, r in _sizes(raw):
            z = {lv: summarize(raw["part_c"][f"zero|{n}|{r}"], test, lv) for lv in LEVELS}
            s = {lv: summarize(raw["part_c"][f"sesoi|{n}|{r}"], test, lv) for lv in LEVELS}
            re_ = {lv: summarize(raw["part_c"][f"realistic|{n}|{r}"], test, lv) for lv in LEVELS}
            cost = part_c_cost(n, r)
            L.append(f"| {n} | {r} | {z[0.90]['hw']:.3f} / {s[0.90]['hw']:.3f} / "
                     f"{re_[0.90]['hw']:.3f} | {pc(1 - z[0.90]['real'])} ({pc(1 - z[0.98]['real'])}) | "
                     f"{pc(s[0.90]['real'])} ({pc(s[0.98]['real'])}) | "
                     f"{pc(s[0.90]['decisive'])} ({pc(s[0.98]['decisive'])}) | "
                     f"{pc(re_[0.90]['real'])} ({pc(re_[0.98]['real'])}) | ${cost:.0f} | "
                     f"${cost - base:+.0f} |")
        L.append("")
    L += ["### H6b (secondary): lesser-known minus well-known, about N/2 targets per class", "",
          "| N | R | Targets per class | Half-width | Planted 0: not REAL | +0.10: REAL | "
          "+0.20: REAL | +0.20: decisive | Realistic (pilot direction, negative): opposite |",
          "|---|---|---|---|---|---|---|---|---|"]
    for n, r in _sizes(raw):
        z = summarize(raw["part_c"][f"h6b_0|{n}|{r}"], "H6b", 0.90)
        p10 = summarize(raw["part_c"][f"h6b_10|{n}|{r}"], "H6b", 0.90)
        p20 = summarize(raw["part_c"][f"h6b_20|{n}|{r}"], "H6b", 0.90)
        rr = raw["part_c"][f"realistic|{n}|{r}"]
        opp = sum(x["H6b"][0.90] == "OPPOSITE" for x in rr) / len(rr)
        k = raw["part_c"][f"h6b_0|{n}|{r}"][0]
        L.append(f"| {n} | {r} | {k['n_lk']} / {k['n_wk']} | {z['hw']:.3f} | {pc(1 - z['real'])} | "
                 f"{pc(p10['real'])} | {pc(p20['real'])} | {pc(p20['decisive'])} | {pc(opp)} |")
    L += ["", "## Parts A and B at the planned size (40 prompts x 6 runs)", "",
          "| Test | World | Mean estimate | Half-width | REAL or supported (90% / 98%) | "
          "Decisive (90% / 98%) |", "|---|---|---|---|---|---|"]
    for test in ("H1 ChatGPT", "H1 Claude API", "H3"):
        for name in ("zero", "sesoi", "realistic"):
            res = raw["part_ab"][name]
            s9, s8 = summarize(res, test, 0.90), summarize(res, test, 0.98)
            L.append(f"| {test} | {name} | {s9['est']:+.3f} | {s9['hw']:.3f} | "
                     f"{pc(s9['real'])} / {pc(s8['real'])} | {pc(s9['decisive'])} / "
                     f"{pc(s8['decisive'])} |")
    L += ["", "Parts A/B worlds: zero = H1 gap 0 (retrieved third-party retention equal to the "
          "shortlist's) and H3 gap 0; SESOI = H1 gap 0.20 (margin 0.10 plus 0.10) and H3 gap "
          "0.10; realistic = exploration retention and the pilot's H3 gap (0.02). H1 decisive "
          "means supported (lower bound above 0.10)."]
    L += recommendation(raw)
    (C.RESULTS / "power.md").write_text("\n".join(L) + "\n")
    (C.RESULTS / "synthetic").mkdir(parents=True, exist_ok=True)
    (C.RESULTS / "synthetic" / "power_summary.json").write_text(json.dumps({
        "cost": {f"{n}x{r}": part_c_cost(n, r) for n, r in _sizes(raw)},
        "write_tokens_12k": WRITE_TOKENS_12K, "out_per_call": OUT_PER_CALL}, indent=1))


if __name__ == "__main__":
    main()
