"""Stage 23: robustness checks (spec §7) -> results/<mode>/robustness.md + .json.

Refuses to run when H_pos failed (model.json): the study has stopped. Part C
items are skipped when H_pos_C stopped Part C. Every row uses the primary
test's decision rule on an unadjusted 90% interval.

 1. Positive controls first: H_pos and H_pos_C restated from model.json.
 2. Placebo: H_pla restated (must not be real).
 3. Size-matched shortlist on every H1 comparison: each answer's R thinned at
    random to its retrieved third-party count, 20 seeded repeats (point and
    draws averaged over repeats).
 4. Chance-corrected retention: (within - between) / (1 - between), between =
    different prompts, same category, arm and run; H1 on corrected values.
 5. Vendor labels: H1 and H_pos third-party sets from the automatic labels
    instead of the signed map.
 6. All named brands (R_all) instead of lexicon brands: H1, H3, H3b, H5.
 7. Only pairs where both answers cite something: H1 (both with a retrieved
    third-party site), H7 (both with a cited third-party site).
 8. Per-intent refits of H1, H3, H5 with intervals; per-category H1 point
    estimates (two prompts per category: watch power, no verdicts).
 9. Per-model refits for every arm Audit F found with more than one model.
10. Mention set M instead of R: H1, H3, H5.
Also (spec §6): H6 without prompts whose redacted documents a person flagged
(Audit G read), H6 on lesser-known and well-known targets separately, and
H_pos_C on cited URLs instead of domains.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import defaultdict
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
M = C.stage("22_model")
Est, Panel = C.Est, C.Panel
N_THIN = 20


def thin(rows: list[dict], rep: int) -> list[dict]:
    """§7.3: R thinned at random to the answer's retrieved third-party count."""
    out = []
    for r in rows:
        rng = random.Random(C.rank_key(f"thin:{rep}:{r['task_id']}"))
        k = min(len(r["R"]), len(r["ret3"]))
        out.append(r | {"R_sm": set(rng.sample(sorted(r["R"]), k))})
    return out


def avg(ests: list[Est]) -> Est:
    return Est(float(np.mean([e.point for e in ests])), np.mean([e.raw for e in ests], axis=0))


def chance_corrected_h1(rows: list[dict], n_boot: int) -> dict:
    items = M.items_of(rows)
    p = Panel([items], n_boot=n_boot)
    w, b = C.within_pairs(rows), C.between_pairs(rows)
    for key in ("R", "ret3"):
        p.add_pairs(f"w{key}", w, C.set_value(key))
        p.add_pairs(f"b{key}", b, C.set_value(key))

    def cc(key):
        we, be = p.est(f"w{key}"), p.est(f"b{key}")
        with np.errstate(invalid="ignore", divide="ignore"):
            return Est((we.point - be.point) / (1 - be.point), (we.raw - be.raw) / (1 - be.raw))

    return {"cc_R": cc("R"), "cc_ret3": cc("ret3"), "diff": cc("R") - cc("ret3"),
            "between_pairs": len(b), "between_R": p.est("bR").point,
            "between_ret3": p.est("bret3").point}


def run(mode, rows: list[dict], audits: dict, model: dict, n_boot: int) -> tuple[list, list]:
    s = M.slices(rows, audits)
    out: list[dict] = []
    md: list[str] = []

    def add(item: str, label: str, kind: str, e: Est, band: float = C.EQ_BAND, **extra):
        r = M.row_of(label, kind, e, band=band, **extra) if kind == "eq" else \
            M.row_of(label, kind, e, **extra)
        r["item"] = item
        out.append(r)

    elig = {arm: M.h1_eligible(s[arm], mode.h1_min_runs, mode.h1_min_prompts)
            for arm in C.H1_ARMS}
    h1_rows = {arm: e["rows"] for arm, e in elig.items() if e["tested"]}
    part_c = not model.get("part_c_stopped")

    # 3 size-matched
    for arm, rs in h1_rows.items():
        draws = []
        for k in range(N_THIN):
            draws.append(M.h1_est(thin(rs, k), n_boot, key_r="R_sm")["diff"])
        add("3", f"H1 {C.LABEL[arm]}, size-matched shortlist (20 repeats)", "margin", avg(draws))
    # 4 chance-corrected
    for arm, rs in h1_rows.items():
        cc = chance_corrected_h1(rs, n_boot)
        add("4", f"H1 {C.LABEL[arm]}, chance-corrected", "margin", cc["diff"],
            detail=f"between R {C.fmt(cc['between_R'])}, between retrieved third party "
                   f"{C.fmt(cc['between_ret3'])} ({cc['between_pairs']} pairs)")
    # 5 automatic vendor labels
    for arm, rs in h1_rows.items():
        add("5", f"H1 {C.LABEL[arm]}, automatic vendor labels", "margin",
            M.h1_est(rs, n_boot, key_s="ret3_auto")["diff"])
    for arm in C.PART_A_ARMS:
        hp = M.h_pos_est(s[arm], "third_auto", n_boot)
        lo, hi = hp["diff"].ci()
        ok = bool(np.isfinite(hp["diff"].point) and hp["diff"].point >= C.H_POS_MIN and lo > 0)
        out.append({"item": "5", "test": f"H_pos {C.LABEL[arm]}, third party, automatic labels",
                    "kind": "control", "estimate": hp["diff"].point, "lo": lo, "hi": hi,
                    "p": float("nan"), "verdict": "PASS" if ok else "FAIL"})
    # 6 all named brands, 10 mention set
    for item, key, name in (("6", "R_all", "all named brands"), ("10", "M", "mention set M")):
        for arm, rs in h1_rows.items():
            add(item, f"H1 {C.LABEL[arm]}, {name}", "margin",
                M.h1_est(rs, n_boot, key_r=key)["diff"])
        for test, a, b in (("H3", "opus55_plain", "opus55_nosearch"),
                           ("H3b", "openai_search", "openai_nosearch"),
                           ("H5", "c_set_a", "c_set_b")):
            if test == "H5" and not part_c:
                continue
            add(item, f"{test}, {name}", "eq",
                M.retention_contrast(s[a], s[b], key=key, n_boot=n_boot)["diff"])
    # 7 only pairs where both cite something
    for arm, rs in h1_rows.items():
        add("7", f"H1 {C.LABEL[arm]}, pairs where both have a retrieved third-party site",
            "margin", M.h1_est(rs, n_boot, pair_filter=lambda x, y: bool(x["ret3"] and y["ret3"])
                               )["diff"])
    for arm in C.SOURCE_ARMS:
        rs = [r for r in s[arm] if r["third"]]
        add("7", f"H7 {C.LABEL[arm]}, answers citing a third-party site", "eq",
            M.h7_est(rs, n_boot)["diff"], band=C.H7_BAND)
    # 8 per intent, per category
    intents = sorted({r["intent"] for r in rows if r["panel"] == C.PRIMARY_PANEL and r["intent"]})
    for it in intents:
        for arm, rs in h1_rows.items():
            sub = [r for r in rs if r["intent"] == it]
            if sub:
                add("8", f"H1 {C.LABEL[arm]}, intent {it}", "margin", M.h1_est(sub, n_boot)["diff"])
        for test, a, b in (("H3", "opus55_plain", "opus55_nosearch"),
                           ("H5", "c_set_a", "c_set_b")):
            if test == "H5" and not part_c:
                continue
            sa = [r for r in s[a] if r["intent"] == it]
            sb = [r for r in s[b] if r["intent"] == it]
            if sa and sb:
                add("8", f"{test}, intent {it}", "eq",
                    M.retention_contrast(sa, sb, n_boot=n_boot)["diff"])
    cat_rows = []
    for arm, rs in h1_rows.items():
        by = defaultdict(list)
        for r in rs:
            by[r["category"]].append(r)
        for cat, sub in sorted(by.items()):
            e = M.h1_est(sub, 200)
            cat_rows.append({"arm": arm, "category": cat, "prompts": e["items"],
                             "estimate": e["diff"].point})
    # 9 per model
    for arm in audits.get("per_model_arms") or []:
        models = sorted({str(r["model"]) for r in rows if r["arm"] == arm})
        for mdl in models:
            sub = [r for r in rows if r["arm"] == arm and str(r["model"]) == mdl
                   and r["panel"] == C.PRIMARY_PANEL]
            if arm in C.H1_ARMS:
                e = M.h1_eligible(sub, mode.h1_min_runs, 1)
                if e["rows"]:
                    add("9", f"H1 {C.LABEL[arm]}, model {mdl}", "margin",
                        M.h1_est(e["rows"], n_boot)["diff"])
            rc = M.retention_contrast(sub, None, n_boot=n_boot)
            lo, hi = rc["within"].ci()
            out.append({"item": "9", "test": f"R retention {C.LABEL[arm]}, model {mdl}",
                        "kind": "descriptive", "estimate": rc["within"].point, "lo": lo,
                        "hi": hi, "p": float("nan"), "verdict": "DESCRIPTIVE"})
    # spec §6 extras on Part C
    if part_c:
        clue = set(audits.get("h6_clue_prompts") or [])
        h6r = [r for r in s["h6_rows"] if r["item_id"] not in clue]
        add("G", f"H6 without prompts flagged in the Audit G read ({len(clue)} dropped)",
            "positive", M.h6_est(h6r, n_boot, classes=(None,))["all"]["diff"])
        h6 = M.h6_est(s["h6_rows"], n_boot)
        for cls in ("well_known", "lesser_known"):
            add("6b", f"H6 on {cls.replace('_', '-')} targets only", "positive",
                h6[cls]["diff"], detail=f"{h6[cls]['targets']} targets")
        hc = M.h_pos_c_est(s["c_set_a"], s["c_set_b"], n_boot)
        lo, hi = hc["overlap_url"].ci()
        out.append({"item": "C", "test": "H_pos_C overlap on cited URLs (below 0.30)",
                    "kind": "control", "estimate": hc["overlap_url"].point, "lo": lo, "hi": hi,
                    "p": float("nan"),
                    "verdict": "PASS" if hc["overlap_url"].point < C.H_POS_C_OVERLAP else "FAIL"})

    md += [f"# Experiment 012 robustness{mode.tag}", ""]
    if mode.kind != "confirmatory":
        md += ["**NON-CONFIRMATORY.**", ""]
    md += ["## 1-2. Controls (from model.json)", ""]
    for h in model.get("h_pos", []):
        md.append(f"- H_pos {C.LABEL[h['arm']]} {h['key']}: {C.fmt_ci(h['estimate'], h['lo'], h['hi'])} "
                  f"{'PASS' if h['passed'] else 'FAIL'}")
    hpc = model.get("h_pos_c") or {}
    md.append(f"- H_pos_C: document share {C.fmt(hpc.get('share'))}, overlap "
              f"{C.fmt(hpc.get('overlap'))}: {'PASS' if hpc.get('passed') else 'FAIL (Part C stopped)'}")
    for h in model.get("h_pla", []):
        md.append(f"- H_pla {C.LABEL[h['arm']]}: {C.fmt_ci(h['estimate'], h['lo'], h['hi'])} "
                  f"{C.label_of(h['verdict'], 'eq')}")
    md += ["", "## 3-10 and spec §6 checks", "", "| Item | Check | Estimate [90% CI] | Verdict |",
           "|---|---|---|---|"]
    for r in out:
        v = r["verdict"] if r["kind"] in ("control", "descriptive") else C.label_of(r["verdict"],
                                                                                  r["kind"])
        md.append(f"| {r['item']} | {r['test']} | {C.fmt_ci(r['estimate'], r['lo'], r['hi'])} | {v} |")
    md += ["", "## 8. Per-category H1 point estimates (two prompts per category; no verdicts)",
           "", "| Platform | Category | Prompts | H1 gap |", "|---|---|---|---|"]
    for r in cat_rows:
        md.append(f"| {C.LABEL[r['arm']]} | {r['category']} | {r['prompts']} | "
                  f"{C.fmt(r['estimate'])} |")
    return out + [{"item": "8cat", **r} for r in cat_rows], md


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    C.add_mode_args(ap)
    ap.add_argument("--n-boot", type=int, default=C.N_BOOT)
    a = ap.parse_args()
    mode = C.mode_from_args(a)
    probs = C.instrument_problems(mode)
    mpath = mode.results / "model.json"
    if not mpath.exists():
        probs.append("no model.json; run 22_model.py first")
    if probs:
        C.refuse(probs, "23_robustness.py")
    model = json.loads(mpath.read_text())
    if not model.get("h_pos_passed"):
        C.refuse(["H_pos failed in 22_model: the study has stopped (spec §4)"],
                 "23_robustness.py", code=1)
    if mode.confirmatory and a.n_boot != C.N_BOOT:
        C.refuse([f"the confirmatory run uses the full {C.N_BOOT} draws"], "23_robustness.py")
    audits = json.loads((mode.results / "audits.json").read_text())
    rows = C.load_frame(mode)
    out, md = run(mode, rows, audits, model, a.n_boot)
    (mode.results / "robustness.md").write_text("\n".join(md) + "\n")
    C.write_json(mode.results / "robustness.json", out)
    print(f"23_robustness{mode.tag}: {len(out)} rows -> "
          f"{(mode.results / 'robustness.md').relative_to(C.REPO)}")


if __name__ == "__main__":
    main()
