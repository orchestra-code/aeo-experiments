"""Stage 22: pre-registered tests (spec §4, §5) -> results/<mode>/model.md + model.json.

Sequence (spec §7: controls first). Unless noted, ``b2b_new`` only, within =
same prompt and arm, different runs; pooled Dice; prompt-cluster bootstrap
(2,000 draws, seed 20261103, 90% percentile intervals), contrasts draw by draw.

Controls
  H_pos    per Part A platform (ChatGPT, Gemini, Claude API): within-prompt R
           retention minus cross-category R retention (same arm, same run),
           at least 0.10 with the 90% interval above 0; the same for cited
           third-party domains. Any failure: report and exit 1 (study stops).
  H_pos_C  Part C (prompts passing Audit H): document citations over all
           pointed-to sources (document citations plus URLs written from
           memory) in ``set_a`` at least 0.80, and ``set_a`` x ``set_b``
           cited-domain overlap (pooled Dice) below 0.30, both on the point
           estimate (intervals reported). Failure: Part C stops (H5, H6 and
           every Part C secondary not tested), exit 4 after the report.
  H_pla    per H1 platform: the H1 gap on one seeded random half of the prompts
           (drawn within intent) minus the other half, +/-0.10 band; must be
           null or negligible (warning otherwise, as 010).

Primary family (Holm, family alpha 0.05 one-sided; rank k reads its verdict
from the two-sided interval at level 1 - 2 x 0.05 / (m - k + 1))
  H1 x 2   ChatGPT and the Claude API: R retention minus retrieved third-party
           retention > 0.10 (margin test; p = share of draws <= 0.10). An answer
           without a retrieved list leaves the contrast; a prompt with fewer
           than 4 such runs drops; fewer than 20 prompts left = "not tested"
           (Jim, 2026-12-01; applied to both platforms).
  H3       Claude API: R retention within search-on minus R retention across
           search-on x search-off (same prompt, all run pairs); +/-0.10 band,
           four-way decision table (p = TOST p).
  H5       Part C: R retention within ``set_a`` minus across ``set_a`` x
           ``set_b``; +/-0.10 band (p = TOST p).
  H6       Part C: the target's real-name shortlist rate in ``set_a`` minus
           ``set_a_redacted``, one-sided > 0 (p = share of draws <= 0), with the
           four-way table at SESOI 0.10. Bootstrap over targets clustered by
           prompt, stratified by target class. Prompts failing Audit G's rule
           check are left out.

Secondary (unadjusted 90% intervals)
  H2       per Part A platform: shortlist Jaccard in within-prompt pairs sharing
           no cited third-party domain minus pairs sharing one (both answers
           with a third-party site and a shortlist; prompts with both kinds;
           mean of prompt differences), +/-0.10.
  H3b      H3 on the OpenAI API arms, +/-0.10.
  H6 described  the target counted when its real name or the neutral label is
           shortlisted, in ``set_a_redacted`` and ``set_a_nameonly``; set A
           (real name) minus each, alongside the primary outcome. Name-only on
           the primary outcome too (robustness arm).
  H6b      H6 for lesser-known minus well-known targets, > 0 (four-way table at
           0.10 reported); about N/2 prompts per class.
  H7       per Part A platform: cited third-party retention, same-day pairs
           minus next-day pairs (run dates 0 vs 1 day apart), +/-0.05.
  H8       share of ``set_a`` shortlist appearances also in the same prompt's
           ``none`` shortlist (union over its runs), with interval.
  H9       share of ``set_a`` shortlist appearances naming a vendor no supplied
           document names (lexicon v3), with interval.

Generalization: H1 and retention levels on the ``consumer`` panel (no
cross-category control: one category).

Label-set bracket (spec deviation 5): H_pos (cited third party), H_pla, H1 (primary,
Holm rerun per set), H2, H7 and consumer H1 recomputed with the broad and named
vendor labels; ``holds_under_all_three`` per result. Descriptives: R retention by arm and
the lead-figure contrasts (search on, search off, swapped, redacted, none, and
``set_a`` against the matching search-on answers, spec §6).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import date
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
Est, Panel = C.Est, C.Panel


# ------------------------------------------------------------ estimators


def items_of(*groups: list[dict]) -> list[str]:
    return sorted({r["item_id"] for g in groups for r in g})


def retention_contrast(rows_a: list[dict], rows_b: list[dict] | None, key: str = "R",
                       n_boot: int = C.N_BOOT) -> dict:
    """Within ``rows_a`` minus across ``rows_a`` x ``rows_b`` (same prompt), draw by draw.

    Only prompts present in both arms enter (a contrast needs both sides).
    """
    items = sorted(set(items_of(rows_a)) & set(items_of(rows_b))) if rows_b else items_of(rows_a)
    keep = set(items)
    a = [r for r in rows_a if r["item_id"] in keep]
    p = Panel([items], n_boot=n_boot)
    p.add_pairs("within", C.within_pairs(a), C.set_value(key))
    out = {"items": len(items), "within": p.est("within"), "n_within": p.n_pairs["within"]}
    if rows_b is not None:
        b = [r for r in rows_b if r["item_id"] in keep]
        p.add_pairs("across", C.cross_arm_pairs(a, b), C.set_value(key))
        out.update({"across": p.est("across"), "n_across": p.n_pairs["across"],
                    "diff": p.est("within") - p.est("across")})
    return out


def h_pos_est(rows: list[dict], key: str, n_boot: int) -> dict:
    items = items_of(rows)
    p = Panel([items], n_boot=n_boot)
    p.add_pairs("within", C.within_pairs(rows), C.set_value(key))
    p.add_pairs("cross", C.cross_category_pairs(rows), C.set_value(key))
    w, x = p.est("within"), p.est("cross")
    return {"within": w, "cross": x, "diff": w - x, "n_cross": p.n_pairs["cross"],
            "items": len(items)}


def h1_eligible(rows: list[dict], min_runs: int, min_prompts: int) -> dict:
    """The retrieved-list rule (Jim, 2026-12-01)."""
    with_list = [r for r in rows if r["retrieved_present"]]
    runs = defaultdict(set)
    for r in with_list:
        runs[r["item_id"]].add(r["wave"])
    ok_items = {i for i, w in runs.items() if len(w) >= min_runs}
    kept = [r for r in with_list if r["item_id"] in ok_items]
    all_items = {r["item_id"] for r in rows}
    return {"rows": kept, "answers": len(rows), "answers_with_list": len(with_list),
            "prompts": len(all_items), "prompts_kept": len(ok_items),
            "tested": len(ok_items) >= min_prompts}


def h1_est(rows: list[dict], n_boot: int, key_r: str = "R", key_s: str = "ret3",
           pair_filter=None) -> dict:
    items = items_of(rows)
    p = Panel([items], n_boot=n_boot)
    pairs = C.within_pairs(rows)
    if pair_filter:
        pairs = [(x, y) for x, y in pairs if pair_filter(x, y)]
    p.add_pairs("r", pairs, C.set_value(key_r))
    p.add_pairs("s", pairs, C.set_value(key_s))
    r, s = p.est("r"), p.est("s")
    return {"r": r, "s": s, "diff": r - s, "items": len(items), "pairs": len(pairs)}


def h_pla_est(rows: list[dict], n_boot: int, key_s: str = "ret3") -> dict:
    items = items_of(rows)
    half = C.placebo_halves(rows)
    p = Panel([items], n_boot=n_boot)
    pairs = C.within_pairs(rows)
    for h in ("A", "B"):
        ph = [(x, y) for x, y in pairs if half[x["item_id"]] == h]
        p.add_pairs(f"r{h}", ph, C.set_value("R"))
        p.add_pairs(f"s{h}", ph, C.set_value(key_s))
    ga = p.est("rA") - p.est("sA")
    gb = p.est("rB") - p.est("sB")
    return {"gap_a": ga, "gap_b": gb, "diff": ga - gb}


def rate_counts(rows: list[dict], outcome: str) -> tuple[dict, dict]:
    num, den = defaultdict(float), defaultdict(float)
    for r in rows:
        v = r.get(outcome)
        if v is None:
            continue
        num[r["item_id"]] += float(bool(v))
        den[r["item_id"]] += 1.0
    return num, den


def target_panel(rows: list[dict], n_boot: int) -> tuple[Panel, dict[str, str]]:
    """Targets clustered by prompt, strata = target class (one target per prompt)."""
    cls = {}
    for r in rows:
        if r.get("target"):
            cls[r["item_id"]] = r["target_class"] or "unknown"
    strata = [sorted(i for i, c in cls.items() if c == k) for k in sorted(set(cls.values()))]
    return Panel(strata, n_boot=n_boot), cls


def h6_est(rows: list[dict], n_boot: int, arm_b: str = "c_set_a_redacted",
           outcome_b: str = "target_in_R", classes: tuple[str, ...] | None = None) -> dict:
    """Set A real-name rate minus ``arm_b`` rate on ``outcome_b``, over targets."""
    p, cls = target_panel(rows, n_boot)
    out = {}
    for c in (None, "well_known", "lesser_known") if classes is None else classes:
        sel = [r for r in rows if c is None or cls.get(r["item_id"]) == c]
        na, da = rate_counts([r for r in sel if r["arm"] == "c_set_a"], "target_in_R")
        nb, db = rate_counts([r for r in sel if r["arm"] == arm_b], outcome_b)
        tag = c or "all"
        p.add_rate(f"a_{tag}", na, da)
        p.add_rate(f"b_{tag}", nb, db)
        a, b = p.est(f"a_{tag}"), p.est(f"b_{tag}")
        out[tag] = {"a": a, "b": b, "diff": a - b,
                    "targets": len({i for i in da} & {i for i in db})}
    if "well_known" in out and "lesser_known" in out:
        out["h6b"] = out["lesser_known"]["diff"] - out["well_known"]["diff"]
    return out


def h2_est(rows: list[dict], n_boot: int, key: str = "third") -> dict:
    """No-shared minus shared third-party shortlist Jaccard, mean of prompt differences."""
    items = items_of(rows)
    by_item = defaultdict(lambda: ([], []))
    for x, y in C.within_pairs(rows):
        if not (x[key] and y[key] and x["R"] and y["R"]):
            continue
        j = C.jaccard(x["R"], y["R"])
        by_item[x["item_id"]][0 if not (x[key] & y[key]) else 1].append(j)
    vals = {i: float(np.mean(ns)) - float(np.mean(sh)) for i, (ns, sh) in by_item.items()
            if ns and sh}
    p = Panel([items], n_boot=n_boot)
    p.add_mean("d", vals)
    return {"diff": p.est("d"), "prompts": len(vals),
            "no_shared_pairs": sum(len(v[0]) for v in by_item.values())}


def _days(x: dict, y: dict) -> int | None:
    try:
        return abs((date.fromisoformat(str(x["run_date"])[:10])
                    - date.fromisoformat(str(y["run_date"])[:10])).days)
    except ValueError:
        return None


def h7_est(rows: list[dict], n_boot: int, key: str = "third") -> dict:
    items = items_of(rows)
    pairs = C.within_pairs(rows)
    same = [(x, y) for x, y in pairs if _days(x, y) == 0]
    nxt = [(x, y) for x, y in pairs if _days(x, y) == 1]
    p = Panel([items], n_boot=n_boot)
    p.add_pairs("same", same, C.set_value(key))
    p.add_pairs("next", nxt, C.set_value(key))
    return {"same": p.est("same"), "next": p.est("next"),
            "diff": p.est("same") - p.est("next"), "n_same": len(same), "n_next": len(nxt)}


def h8_h9_est(rows_a: list[dict], rows_none: list[dict], n_boot: int) -> dict:
    items = items_of(rows_a)
    union = defaultdict(set)
    for r in rows_none:
        union[r["item_id"]] |= r["R"]
    n8, n9, den = defaultdict(float), defaultdict(float), defaultdict(float)
    for r in rows_a:
        i = r["item_id"]
        den[i] += len(r["R"])
        n8[i] += len(r["R"] & union.get(i, set()))
        n9[i] += len(r["R"] - r["docs_named"])
    p = Panel([items], n_boot=n_boot)
    p.add_rate("h8", n8, den)
    p.add_rate("h9", n9, den)
    return {"h8": p.est("h8"), "h9": p.est("h9"), "appearances": int(sum(den.values())),
            "prompts_with_none": len(union)}


def h_pos_c_est(rows_a: list[dict], rows_b: list[dict], n_boot: int) -> dict:
    items = items_of(rows_a)
    num = defaultdict(float)
    den = defaultdict(float)
    for r in rows_a:
        num[r["item_id"]] += r["n_doc_citations"]
        den[r["item_id"]] += r["n_doc_citations"] + r["n_outside_links"]
    p = Panel([items], n_boot=n_boot)
    p.add_rate("share", num, den)
    p.add_pairs("overlap", C.cross_arm_pairs(rows_a, rows_b), C.set_value("dom"))
    p.add_pairs("overlap_url", C.cross_arm_pairs(rows_a, rows_b), C.set_value("url"))
    share, ov = p.est("share"), p.est("overlap")
    return {"share": share, "overlap": ov, "overlap_url": p.est("overlap_url"),
            "citations": int(sum(num.values())),
            "outside": int(sum(den.values()) - sum(num.values())),
            "passed_share": bool(np.isfinite(share.point) and share.point >= C.H_POS_C_DOC_SHARE),
            "passed_overlap": bool(np.isfinite(ov.point) and ov.point < C.H_POS_C_OVERLAP)}


# ------------------------------------------------------------ data slices


def slices(rows: list[dict], audits: dict) -> dict:
    keep_c = set(audits.get("partc_keep") or [])
    keep_h6 = set(audits.get("h6_keep") or [])
    out = {arm: C.by_arm(rows, arm) for arm in C.PART if C.PART[arm] in "AB"}
    for arm in C.PART_C_ARMS:
        out[arm] = C.by_arm(rows, arm, items=keep_c)
    out["h6_rows"] = [r for arm in ("c_set_a", "c_set_a_redacted", "c_set_a_nameonly")
                      for r in C.by_arm(rows, arm, items=keep_h6)]
    out["consumer"] = {arm: C.by_arm(rows, arm, panel=C.GENERAL_PANEL) for arm in C.PART_A_ARMS}
    return out


def row_of(name: str, kind: str, e: Est, **extra) -> dict:
    lo, hi = e.ci()
    if kind == "margin":
        v = C.margin_verdict(lo, hi, C.MARGIN)
        p = C.p_margin(e)
    elif kind == "positive":
        v = C.pos_verdict(lo, hi)
        p = C.p_positive(e)
    else:
        band = extra.pop("band", C.EQ_BAND)
        v = C.eq_verdict(lo, hi, band)
        p = C.p_tost(e, band)
        extra["band"] = band
    return {"test": name, "kind": kind, "estimate": e.point, "lo": lo, "hi": hi, "p": p,
            "verdict": v, **extra}


# ------------------------------------------------------------ the run


class Report:
    def __init__(self, mode):
        self.mode = mode
        self.lines: list[str] = [f"# Experiment 012 model{mode.tag}", ""]
        if mode.kind != "confirmatory":
            self.lines += ["**NON-CONFIRMATORY.** " + (
                "Synthetic data with planted structure." if mode.kind == "synthetic" else
                "Pilot smoke test of the code on 5 prompts (3 Part A runs, 4 Part C runs); the "
                "H1 run rule is scaled to 2 runs and 1 prompt so the path runs. Not a finding."),
                ""]
        self.data: dict = {"mode": mode.kind, "world": mode.world}

    def say(self, s: str = "") -> None:
        self.lines.append(s)


def fmt_row(r: dict) -> str:
    return C.fmt_ci(r["estimate"], r["lo"], r["hi"])


def run(mode, rows: list[dict], audits: dict, n_boot: int,
        smoke_part_c: bool = False) -> tuple[Report, int]:
    rep = Report(mode)
    s = slices(rows, audits)
    d = rep.data

    # ---------------------------------------------------------------- H_pos
    rep.say("## H_pos (positive control; the study stops if it fails)")
    rep.say("")
    rep.say(f"Within-prompt retention minus cross-category retention (same arm, same run); "
            f"needs at least {C.H_POS_MIN:.2f} with the 90% interval above 0.")
    rep.say("")
    rep.say("| Platform | Set | Within | Cross | Difference [90% CI] | Cross pairs | Result |")
    rep.say("|---|---|---|---|---|---|---|")
    d["h_pos"] = []
    ok_all = True
    for arm in C.PART_A_ARMS:
        for key in ("R", "third"):
            hp = h_pos_est(s[arm], key, n_boot)
            lo, hi = hp["diff"].ci()
            ok = bool(np.isfinite(hp["diff"].point) and hp["diff"].point >= C.H_POS_MIN
                      and lo > 0)
            ok_all &= ok
            d["h_pos"].append({"arm": arm, "key": key, "within": hp["within"].point,
                               "cross": hp["cross"].point, "estimate": hp["diff"].point,
                               "lo": lo, "hi": hi, "passed": ok})
            rep.say(f"| {C.LABEL[arm]} | {'shortlist R' if key == 'R' else 'cited third party'} "
                    f"| {C.fmt(hp['within'].point)} | {C.fmt(hp['cross'].point)} | "
                    f"{C.fmt_ci(hp['diff'].point, lo, hi)} | {hp['n_cross']} | "
                    f"{'PASS' if ok else '**FAIL: STOP**'} |")
    rep.say("")
    d["h_pos_passed"] = ok_all
    if not ok_all:
        rep.say("**H_pos failed: the study stops (spec §4 controls). Nothing below is computed.**")
        return rep, 1

    # ---------------------------------------------------------------- H_pos_C
    rep.say("## H_pos_C (manipulation check; Part C stops if it fails)")
    rep.say("")
    hc = h_pos_c_est(s["c_set_a"], s["c_set_b"], n_boot)
    part_c_ok = hc["passed_share"] and hc["passed_overlap"]
    lo_s, hi_s = hc["share"].ci()
    lo_o, hi_o = hc["overlap"].ci()
    d["h_pos_c"] = {"share": hc["share"].point, "share_lo": lo_s, "share_hi": hi_s,
                    "overlap": hc["overlap"].point, "overlap_lo": lo_o, "overlap_hi": hi_o,
                    "overlap_url": hc["overlap_url"].point, "citations": hc["citations"],
                    "outside": hc["outside"], "passed": part_c_ok,
                    "prompts": len(items_of(s["c_set_a"]))}
    rep.say(f"- Document citations over all pointed-to sources in `set_a`: "
            f"{C.fmt_ci(hc['share'].point, lo_s, hi_s)} ({hc['citations']} document citations, "
            f"{hc['outside']} URLs written from memory); need at least "
            f"{C.H_POS_C_DOC_SHARE:.2f}: {'PASS' if hc['passed_share'] else 'FAIL'}.")
    rep.say(f"- Cited-domain overlap `set_a` x `set_b` (pooled Dice): "
            f"{C.fmt_ci(hc['overlap'].point, lo_o, hi_o)}; cited-URL overlap "
            f"{C.fmt(hc['overlap_url'].point)}; need below {C.H_POS_C_OVERLAP:.2f}: "
            f"{'PASS' if hc['passed_overlap'] else 'FAIL'}.")
    rep.say(f"- Part C prompts (Audit H pass): {d['h_pos_c']['prompts']}.")
    if not part_c_ok:
        rep.say("")
        rep.say("**H_pos_C failed: Part C stops. H5, H6 and the Part C secondaries are not "
                "tested.**")
        if smoke_part_c:
            rep.say("")
            rep.say("(Pilot smoke test only: `--smoke-part-c` runs the Part C code anyway, to "
                    "exercise it on real-shaped data. Never a result.)")
    rep.say("")
    part_c_stopped = not part_c_ok
    part_c_ok = part_c_ok or smoke_part_c

    # ---------------------------------------------------------------- H1 eligibility
    elig = {arm: h1_eligible(s[arm], mode.h1_min_runs, mode.h1_min_prompts) for arm in C.H1_ARMS}
    d["h1_eligibility"] = {a: {k: v for k, v in e.items() if k != "rows"}
                           for a, e in elig.items()}

    # ---------------------------------------------------------------- H_pla
    rep.say("## H_pla (placebo)")
    rep.say("")
    rep.say("The H1 gap on one seeded random half of the prompts (drawn within intent) minus the "
            f"other half, +/-{C.EQ_BAND:.2f}; must not be real (null or negligible expected; "
            "inconclusive is reported, not a failure).")
    rep.say("")
    d["h_pla"] = []
    for arm in C.H1_ARMS:
        if not elig[arm]["tested"]:
            rep.say(f"- {C.LABEL[arm]}: H1 not tested, so no placebo.")
            continue
        pl = h_pla_est(elig[arm]["rows"], n_boot)
        r = row_of(f"H_pla {arm}", "eq", pl["diff"])
        r["null"] = r["verdict"] in ("NULL", "NEGLIGIBLE")
        r["passed"] = r["verdict"] != "REAL"
        d["h_pla"].append(r | {"arm": arm})
        note = ("" if r["null"] else
                "  **WARNING: placebo shows a real difference**" if not r["passed"] else
                "  (note: inconclusive at this size, not a failure; half-width "
                f"{C.fmt((r['hi'] - r['lo']) / 2)})")
        rep.say(f"- {C.LABEL[arm]}: {fmt_row(r)} -> {C.label_of(r['verdict'], 'eq')} (gap "
                f"{C.fmt(pl['gap_a'].point)} and {C.fmt(pl['gap_b'].point)}){note}")
    rep.say("")

    # ---------------------------------------------------------------- primary family
    fam = []
    for arm in C.H1_ARMS:
        e = elig[arm]
        if e["tested"]:
            h1 = h1_est(e["rows"], n_boot)
            fam.append({"test": f"H1 {C.LABEL[arm]}", "id": f"H1_{arm}", "kind": "margin",
                        "est": h1["diff"], "p": C.p_margin(h1["diff"]), "r": h1["r"].point,
                        "s": h1["s"].point, "prompts": h1["items"], "pairs": h1["pairs"]})
        else:
            fam.append({"test": f"H1 {C.LABEL[arm]}", "id": f"H1_{arm}", "kind": "margin",
                        "est": Est.nan(n_boot), "p": float("nan"),
                        "note": f"not tested: {e['prompts_kept']} of {e['prompts']} prompts have "
                                f"a retrieved list on at least {mode.h1_min_runs} runs (need "
                                f"{mode.h1_min_prompts})"})
    h3 = retention_contrast(s["opus55_plain"], s["opus55_nosearch"], n_boot=n_boot)
    fam.append({"test": "H3 Claude API search on vs off", "id": "H3", "kind": "eq",
                "est": h3["diff"], "p": C.p_tost(h3["diff"]), "r": h3["within"].point,
                "s": h3["across"].point, "prompts": h3["items"]})
    if part_c_ok:
        h5 = retention_contrast(s["c_set_a"], s["c_set_b"], n_boot=n_boot)
        fam.append({"test": "H5 swapped sources (set A vs set B)", "id": "H5", "kind": "eq",
                    "est": h5["diff"], "p": C.p_tost(h5["diff"]), "r": h5["within"].point,
                    "s": h5["across"].point, "prompts": h5["items"]})
        h6 = h6_est(s["h6_rows"], n_boot)
        fam.append({"test": "H6 being named (set A vs redacted, real name)", "id": "H6",
                    "kind": "positive", "est": h6["all"]["diff"],
                    "p": C.p_positive(h6["all"]["diff"]), "r": h6["all"]["a"].point,
                    "s": h6["all"]["b"].point, "prompts": h6["all"]["targets"]})
    else:
        for tid, name, kind in (("H5", "H5 swapped sources (set A vs set B)", "eq"),
                                ("H6", "H6 being named (set A vs redacted, real name)",
                                 "positive")):
            fam.append({"test": name, "id": tid, "kind": kind, "est": Est.nan(n_boot),
                        "p": float("nan"), "note": "not tested: Part C stopped (H_pos_C)"})
    C.holm(fam)
    rep.say("## Primary family (Holm)")
    rep.say("")
    rep.say(f"Family alpha {C.FAMILY_ALPHA} (one-sided); tests ranked by p; rank k uses the "
            f"two-sided interval at level 1 - 2 x {C.FAMILY_ALPHA} / (m - k + 1). H1 p = share "
            "of draws at or below 0.10; H3 and H5 p = TOST p at +/-0.10; H6 p = share of draws "
            "at or below 0.")
    rep.say("")
    rep.say("| Test | Within or set A | Across or redacted | Estimate [90% CI] | Holm rank | "
            "CI level | Holm CI | p | Holm p | Verdict |")
    rep.say("|---|---|---|---|---|---|---|---|---|---|")
    d["primary"] = []
    for t in fam:
        lo, hi = t["est"].ci()
        row = {k: v for k, v in t.items() if k != "est"} | {
            "estimate": t["est"].point, "lo": lo, "hi": hi}
        d["primary"].append(row)
        verdict = C.label_of(t["verdict"], t["kind"])
        if t["kind"] == "positive" and "supported" in t:
            verdict += f" (one-sided > 0: {'supported' if t['supported'] else 'not supported'})"
        if t.get("note"):
            verdict = f"Not tested ({t['note']})"
        rep.say(f"| {t['test']} | {C.fmt(t.get('r'))} | {C.fmt(t.get('s'))} | "
                f"{C.fmt_ci(t['est'].point, lo, hi)} | {t.get('holm_rank', '-')} | "
                f"{C.fmt(t.get('ci_level'), 3)} | [{C.fmt(t.get('lo_holm'))}, "
                f"{C.fmt(t.get('hi_holm'))}] | {C.fmt(t['p'], 4)} | {C.fmt(t.get('p_holm'), 4)} "
                f"| {verdict} |")
    rep.say("")
    rep.say(C.DECISION_TABLE)
    rep.say("")
    for arm in C.H1_ARMS:
        e = d["h1_eligibility"][arm]
        rep.say(f"- H1 {C.LABEL[arm]} retrieved-list rule: {e['answers_with_list']} of "
                f"{e['answers']} answers have a list; {e['prompts_kept']} of {e['prompts']} "
                f"prompts kept (need {mode.h1_min_runs} runs each and {mode.h1_min_prompts} "
                "prompts).")
    rep.say("")

    # ---------------------------------------------------------------- secondary
    rep.say("## Secondary (unadjusted 90% intervals)")
    rep.say("")
    rep.say("| Test | Estimate [90% CI] | Detail | Verdict |")
    rep.say("|---|---|---|---|")
    sec = []
    for arm in C.SOURCE_ARMS:
        h2 = h2_est(s[arm], n_boot)
        sec.append(row_of(f"H2 {C.LABEL[arm]}", "eq", h2["diff"], arm=arm, id=f"H2_{arm}",
                          detail=f"{h2['prompts']} prompts, {h2['no_shared_pairs']} no-shared "
                                 "pairs"))
    h3b = retention_contrast(s["openai_search"], s["openai_nosearch"], n_boot=n_boot)
    sec.append(row_of("H3b OpenAI API search on vs off", "eq", h3b["diff"], id="H3b",
                      detail=f"within {C.fmt(h3b['within'].point)}, across "
                             f"{C.fmt(h3b['across'].point)}, {h3b['items']} prompts"))
    for arm in C.SOURCE_ARMS:
        h7 = h7_est(s[arm], n_boot)
        sec.append(row_of(f"H7 {C.LABEL[arm]}", "eq", h7["diff"], band=C.H7_BAND, arm=arm,
                          id=f"H7_{arm}",
                          detail=f"same-day {C.fmt(h7['same'].point)} ({h7['n_same']} pairs), "
                                 f"next-day {C.fmt(h7['next'].point)} ({h7['n_next']} pairs)"))
    if part_c_ok:
        h6 = h6_est(s["h6_rows"], n_boot)
        sec.append(row_of("H6b lesser-known minus well-known", "positive", h6["h6b"], id="H6b",
                          detail=f"lesser-known {C.fmt(h6['lesser_known']['diff'].point)} "
                                 f"({h6['lesser_known']['targets']} targets), well-known "
                                 f"{C.fmt(h6['well_known']['diff'].point)} "
                                 f"({h6['well_known']['targets']} targets)"))
        for arm_b, outcome, label in (
                ("c_set_a_redacted", "described", "H6 described: set A minus redacted "
                                                  "(name or label)"),
                ("c_set_a_nameonly", "target_in_R", "H6 name-only arm: set A minus name-only "
                                                    "(real name)"),
                ("c_set_a_nameonly", "described", "H6 described: set A minus name-only "
                                                  "(name or label)")):
            e6 = h6_est(s["h6_rows"], n_boot, arm_b=arm_b, outcome_b=outcome, classes=(None,))
            sec.append(row_of(label, "positive", e6["all"]["diff"], id=f"H6_{arm_b}_{outcome}",
                              detail=f"set A {C.fmt(e6['all']['a'].point)}, other arm "
                                     f"{C.fmt(e6['all']['b'].point)}"))
        hh = h8_h9_est(s["c_set_a"], s["c_none"], n_boot)
        for tid, label in (("h8", "H8 prior share (set A shortlist also in none)"),
                           ("h9", "H9 outside the documents (set A shortlist named in no "
                                  "document)")):
            e = hh[tid]
            lo, hi = e.ci()
            sec.append({"test": label, "id": tid.upper(), "kind": "descriptive",
                        "estimate": e.point, "lo": lo, "hi": hi, "p": float("nan"),
                        "verdict": "DESCRIPTIVE", "detail": f"{hh['appearances']} appearances"})
    for r in sec:
        v = r["verdict"] if r["kind"] == "descriptive" else C.label_of(r["verdict"], r["kind"])
        if r["kind"] == "eq" and r.get("band") != C.EQ_BAND:
            v += f" (band +/-{r['band']:.2f})"
        rep.say(f"| {r['test']} | {fmt_row(r)} | {r.get('detail', '')} | {v} |")
    rep.say("")
    d["secondary"] = sec

    # ---------------------------------------------------------------- generalization
    rep.say("## Generalization: consumer panel (H1, unadjusted; no cross-category control)")
    rep.say("")
    gen = []
    for arm in C.H1_ARMS:
        cr = s["consumer"][arm]
        if not cr:
            continue
        e = h1_eligible(cr, mode.h1_min_runs, mode.h1_min_prompts)
        if not e["tested"]:
            rep.say(f"- {C.LABEL[arm]}: not tested ({e['prompts_kept']} prompts kept).")
            continue
        h1 = h1_est(e["rows"], n_boot)
        r = row_of(f"H1 consumer {C.LABEL[arm]}", "margin", h1["diff"], arm=arm)
        gen.append(r)
        rep.say(f"- {C.LABEL[arm]}: R {C.fmt(h1['r'].point)}, retrieved third party "
                f"{C.fmt(h1['s'].point)}, gap {fmt_row(r)} -> {C.label_of(r['verdict'], 'margin')}")
    if not gen:
        rep.say("- no consumer answers in this mode.")
    rep.say("")
    d["generalization"] = gen

    # ---------------------------------------------------------------- descriptives
    rep.say("## Descriptives: shortlist retention by arm and the lead-figure contrasts")
    rep.say("")
    rep.say("| Arm or contrast | Prompts | R retention [90% CI] | Mean R size | Mean cited third "
            "party | Mean retrieved third party |")
    rep.say("|---|---|---|---|---|---|")
    desc = {}
    for arm in C.PART:
        rs = s[arm]
        if not rs:
            continue
        rc = retention_contrast(rs, None, n_boot=n_boot)
        lo, hi = rc["within"].ci()
        desc[arm] = {"within": rc["within"].point, "lo": lo, "hi": hi, "prompts": rc["items"],
                     "size_R": float(np.mean([len(r["R"]) for r in rs])),
                     "size_third": float(np.mean([len(r["third"]) for r in rs])),
                     "size_ret3": float(np.mean([len(r["ret3"]) for r in rs]))}
        x = desc[arm]
        rep.say(f"| `{arm}` within | {x['prompts']} | {C.fmt_ci(x['within'], lo, hi)} | "
                f"{C.fmt(x['size_R'], 1)} | {C.fmt(x['size_third'], 1)} | "
                f"{C.fmt(x['size_ret3'], 1)} |")
    for a, b in (("opus55_plain", "opus55_nosearch"), ("c_set_a", "c_set_b"),
                 ("c_set_a", "c_set_a_redacted"), ("c_set_a", "c_set_a_nameonly"),
                 ("c_set_a", "c_none"), ("c_set_a", "opus55_plain")):
        if not s[a] or not s[b]:
            continue
        rc = retention_contrast(s[a], s[b], n_boot=n_boot)
        lo, hi = rc["across"].ci()
        desc[f"{a}x{b}"] = {"across": rc["across"].point, "lo": lo, "hi": hi,
                            "prompts": rc["items"]}
        rep.say(f"| `{a}` x `{b}` | {rc['items']} | {C.fmt_ci(rc['across'].point, lo, hi)} | | | |")
    rep.say("")
    d["descriptives"] = desc
    d["part_c_stopped"] = part_c_stopped

    # ---------------------------------------------------------------- label-set bracket
    d["label_bracket"] = label_bracket(rep, mode, s, elig, fam, audits, n_boot)
    return rep, (4 if part_c_stopped else 0)


# ------------------------------------------------------------ label-set bracket

VARIANTS = ("broad", "named")


def _cell(r: dict, **extra) -> dict:
    return {"estimate": r["estimate"], "lo": r["lo"], "hi": r["hi"], "verdict": r["verdict"],
            **extra}


def _h_pos_cell(hp: dict) -> dict:
    lo, hi = hp["diff"].ci()
    ok = bool(np.isfinite(hp["diff"].point) and hp["diff"].point >= C.H_POS_MIN and lo > 0)
    return {"estimate": hp["diff"].point, "lo": lo, "hi": hi, "verdict": "PASS" if ok else "FAIL"}


def label_bracket(rep: Report, mode, s: dict, elig: dict, fam: list[dict], audits: dict,
                  n_boot: int) -> list[dict]:
    """Spec deviation 5: every confirmatory result that uses vendor or third-party sets,
    recomputed under the broad and named label sets with the same estimator, draws, bands
    and decision rule. The main-label numbers are copied from the rows above (never
    recomputed), so the main results are unchanged.

    H1 (primary) gets its Holm verdict from the primary family rerun with that label set's
    H1 estimates; H3, H5 and H6 do not use labels, but their Holm ranks depend on H1's p,
    so their adjusted verdicts are bracketed too (``label_free_estimate``).
    ``holds_under_all_three``: the broad and named decisions equal the main decision.
    """
    d = rep.data
    out: list[dict] = []

    def add(id_: str, test: str, kind: str, keyname: str | None, main: dict,
            variants: dict[str, dict], **extra) -> None:
        sets = {"main": main} | variants
        out.append({"id": id_, "test": test, "kind": kind,
                    "keys": ({v: C.LABEL_SETS[v][keyname] for v in C.LABEL_SETS}
                             if keyname else None),
                    **sets, **extra,
                    "holds_under_all_three": all(x["verdict"] == main["verdict"]
                                                 for x in sets.values())})

    # controls: H_pos on cited third party, H_pla on the H1 gap
    for h in d["h_pos"]:
        if h["key"] != "third":
            continue
        arm = h["arm"]
        add(f"H_pos_{arm}_third", f"H_pos {C.LABEL[arm]}, cited third party", "control",
            "third", _cell({**h, "verdict": "PASS" if h["passed"] else "FAIL"}),
            {v: _h_pos_cell(h_pos_est(s[arm], C.LABEL_SETS[v]["third"], n_boot))
             for v in VARIANTS})
    for h in d["h_pla"]:
        arm = h["arm"]
        add(f"H_pla_{arm}", f"H_pla {C.LABEL[arm]}", "eq", "ret3", _cell(h),
            {v: _cell(row_of(f"H_pla {arm}", "eq",
                             h_pla_est(elig[arm]["rows"], n_boot,
                                       key_s=C.LABEL_SETS[v]["ret3"])["diff"]))
             for v in VARIANTS})

    # primary: H1 with its retrieved third-party sets; Holm rerun per label set
    main_rows = {r["id"]: r for r in d["primary"]}
    fam_v: dict[str, list[dict]] = {}
    for v in VARIANTS:
        fv = []
        for t in fam:
            u = {k: t[k] for k in ("test", "id", "kind", "est", "p")}
            arm = t["id"].removeprefix("H1_")
            if t["id"].startswith("H1_") and elig[arm]["tested"]:
                h1 = h1_est(elig[arm]["rows"], n_boot, key_s=C.LABEL_SETS[v]["ret3"])
                u.update({"est": h1["diff"], "p": C.p_margin(h1["diff"]), "r": h1["r"].point,
                          "s": h1["s"].point})
            fv.append(u)
        fam_v[v] = C.holm(fv)

    def holm_cell(t: dict) -> dict:
        lo, hi = t["est"].ci()
        return {"estimate": t["est"].point, "lo": lo, "hi": hi, "verdict": t["verdict"],
                "p": t["p"], "holm_rank": t.get("holm_rank"), "lo_holm": t.get("lo_holm"),
                "hi_holm": t.get("hi_holm"), "p_holm": t.get("p_holm")}

    for k, t in enumerate(fam):
        m = main_rows[t["id"]]
        is_h1 = t["id"].startswith("H1_")
        main = _cell(m, p=m["p"], holm_rank=m.get("holm_rank"), lo_holm=m.get("lo_holm"),
                     hi_holm=m.get("hi_holm"), p_holm=m.get("p_holm"))
        add(t["id"], t["test"] + " (Holm)", t["kind"], "ret3" if is_h1 else None, main,
            {v: holm_cell(fam_v[v][k]) for v in VARIANTS}, primary=True,
            label_free_estimate=not is_h1, **({"note": m["note"]} if m.get("note") else {}))

    # secondary: H2 and H7 on cited third-party sets
    sec = {r["id"]: r for r in d["secondary"]}
    for arm in C.SOURCE_ARMS:
        add(f"H2_{arm}", f"H2 {C.LABEL[arm]}", "eq", "third", _cell(sec[f"H2_{arm}"]),
            {v: _cell(row_of("", "eq", h2_est(s[arm], n_boot, key=C.LABEL_SETS[v]["third"])
                             ["diff"])) for v in VARIANTS})
    for arm in C.SOURCE_ARMS:
        add(f"H7_{arm}", f"H7 {C.LABEL[arm]}", "eq", "third", _cell(sec[f"H7_{arm}"]),
            {v: _cell(row_of("", "eq", h7_est(s[arm], n_boot, key=C.LABEL_SETS[v]["third"])
                             ["diff"], band=C.H7_BAND)) for v in VARIANTS}, band=C.H7_BAND)

    # generalization: H1 on the consumer panel
    for g in d["generalization"]:
        arm = g["arm"]
        e = h1_eligible(s["consumer"][arm], mode.h1_min_runs, mode.h1_min_prompts)
        add(f"H1_consumer_{arm}", g["test"], "margin", "ret3", _cell(g),
            {v: _cell(row_of("", "margin", h1_est(e["rows"], n_boot,
                                                  key_s=C.LABEL_SETS[v]["ret3"])["diff"]))
             for v in VARIANTS})

    # report
    rep.say("## Label-set bracket (spec deviation 5)")
    rep.say("")
    if (audits.get("D") or {}).get("passed") == "bracketed":
        rep.say("Audit D did not reach 0.90 precision and recall. Under spec deviation 5, "
                "conclusions that use vendor or third-party sets are bracketed across three "
                "label sets.")
        rep.say("")
    rep.say("Every result above that uses vendor or third-party sets, recomputed under the "
            "three label sets in `domain_map_signed.csv`: `vendor` (main, the numbers above), "
            "`vendor_broad` (adjacent-job tools also vendors) and `vendor_named` (the original "
            "\"named in answers\" rule). Same estimator, draws, bands and decision rules; "
            "primary rows carry the Holm verdict from the family rerun under that label set "
            "(H3, H5 and H6 use no labels; their Holm rank can move with H1's p). A conclusion "
            "holds only if it holds under all three; otherwise the disagreement is reported.")
    rep.say("")
    rep.say("| Test | Main [90% CI] | Broad [90% CI] | Named [90% CI] | Holds under all three |")
    rep.say("|---|---|---|---|---|")

    def show(x: dict, kind: str) -> str:
        v = x["verdict"] if kind == "control" else C.label_of(x["verdict"], kind)
        return f"{C.fmt_ci(x['estimate'], x['lo'], x['hi'])}: {v}"

    for b in out:
        holds = "yes" if b["holds_under_all_three"] else "**NO: label sets disagree**"
        rep.say(f"| {b['test']} | {show(b['main'], b['kind'])} | {show(b['broad'], b['kind'])} "
                f"| {show(b['named'], b['kind'])} | {holds} |")
    rep.say("")
    return out


# ------------------------------------------------------------ dry-run expectations

EXPECT = {
    # world: [(test id, allowed verdicts, strict)]
    "zero": [("H1_dfs_chatgpt", {"NOT_SHOWN", "SMALLER"}, True),
             ("H1_opus55_plain", {"NOT_SHOWN", "SMALLER"}, True),
             ("H3", {"NULL", "NEGLIGIBLE", "INCONCLUSIVE"}, True),
             ("H5", {"NULL", "NEGLIGIBLE", "INCONCLUSIVE"}, True),
             ("H6", {"NULL", "NEGLIGIBLE", "INCONCLUSIVE", "OPPOSITE"}, True),
             ("H3b", {"NULL", "NEGLIGIBLE", "INCONCLUSIVE"}, False),
             ("H6b", {"NULL", "NEGLIGIBLE", "INCONCLUSIVE", "OPPOSITE"}, False),
             ("H2_dfs_chatgpt", {"NULL", "NEGLIGIBLE", "INCONCLUSIVE"}, False),
             ("H2_opus55_plain", {"NULL", "NEGLIGIBLE", "INCONCLUSIVE"}, False),
             ("H7_dfs_chatgpt", {"NULL", "NEGLIGIBLE", "INCONCLUSIVE"}, False),
             ("H7_opus55_plain", {"NULL", "NEGLIGIBLE", "INCONCLUSIVE"}, False)],
    "above_sesoi": [("H1_dfs_chatgpt", {"SUPPORTED"}, True),
                    ("H1_opus55_plain", {"SUPPORTED"}, True),
                    ("H3", {"REAL"}, True), ("H5", {"REAL"}, True), ("H6", {"REAL"}, True),
                    ("H3b", {"REAL"}, True),
                    ("H7_dfs_chatgpt", {"REAL"}, True), ("H7_opus55_plain", {"REAL"}, True),
                    ("H2_dfs_chatgpt", {"REAL"}, False), ("H2_opus55_plain", {"REAL"}, False),
                    ("H6b", {"REAL"}, False)],
    "realistic": [("H1_dfs_chatgpt", {"SUPPORTED"}, True),
                  ("H1_opus55_plain", {"SUPPORTED"}, True), ("H6", {"REAL"}, True)],
    "partc_fail": [("H5", {"NOT_TESTED"}, True), ("H6", {"NOT_TESTED"}, True)],
}


def expect_checks(rep: Report, world: str) -> bool:
    rows = {r.get("id"): r for r in rep.data.get("primary", []) + rep.data.get("secondary", [])}
    checks = []
    if "label_bracket" in rep.data:
        # the synthetic maps copy the main label into vendor_broad / vendor_named
        checks.append(("label-set bracket holds under all three (copied labels)",
                       all(b["holds_under_all_three"] for b in rep.data["label_bracket"]),
                       True))
    if world != "broken_join":
        checks.append(("H_pos passes", rep.data.get("h_pos_passed") is True, True))
        want_c = world != "partc_fail"
        checks.append((f"H_pos_C {'passes' if want_c else 'fails'}",
                       rep.data.get("h_pos_c", {}).get("passed") is want_c, True))
        checks.append(("H_pla not REAL on every tested H1 platform",
                       all(r["passed"] for r in rep.data.get("h_pla", [])), True))
    for tid, allowed, strict in EXPECT.get(world, []):
        v = (rows.get(tid) or {}).get("verdict")
        checks.append((f"{tid} in {sorted(allowed)} (got {v})", v in allowed, strict))
    rep.say(f"## Synthetic dry-run check: world `{world}`")
    rep.say("")
    ok = True
    for name, passed, strict in checks:
        mark = "PASS" if passed else ("FAIL" if strict else "soft miss (secondary, reported)")
        rep.say(f"- {mark}: {name}")
        ok &= passed or not strict
    rep.say("")
    rep.data["expect"] = [{"check": n, "passed": p, "strict": s} for n, p, s in checks]
    return ok


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    C.add_mode_args(ap)
    ap.add_argument("--n-boot", type=int, default=C.N_BOOT)
    ap.add_argument("--smoke-part-c", action="store_true",
                    help="pilot only: run the Part C code even when H_pos_C fails (smoke test)")
    ap.add_argument("--expect", action="store_true",
                    help="synthetic only: check the planted verdicts (exit 2 on a miss)")
    a = ap.parse_args()
    mode = C.mode_from_args(a)
    if a.smoke_part_c and mode.kind != "pilot":
        raise SystemExit("--smoke-part-c is for the pilot smoke test only")
    if a.expect and mode.kind != "synthetic":
        raise SystemExit("--expect is for synthetic worlds only")
    probs = C.instrument_problems(mode)
    audits_path = mode.results / "audits.json"
    if not audits_path.exists():
        probs.append(f"no {audits_path.relative_to(C.REPO)}; run 21_audits.py first")
        C.refuse(probs, "22_model.py")
    audits = json.loads(audits_path.read_text())
    if mode.confirmatory:
        if not audits.get("gate_audit_d"):
            probs.append("Audit D has not passed (spec §2: no metric before it does; spec "
                         "deviation 5: a bracketed sign-off is accepted)")
        if a.n_boot != C.N_BOOT:
            probs.append(f"the confirmatory run uses the full {C.N_BOOT} draws")
    if probs:
        C.refuse(probs, "22_model.py")
    rows = C.load_frame(mode)
    rep, code = run(mode, rows, audits, a.n_boot, a.smoke_part_c)
    if a.expect and not expect_checks(rep, mode.world):
        code = 2
    out = mode.results
    out.mkdir(parents=True, exist_ok=True)
    (out / "model.md").write_text("\n".join(rep.lines) + "\n")
    C.write_json(out / "model.json", rep.data)
    print("\n".join(rep.lines))
    sys.exit(code)


if __name__ == "__main__":
    main()
