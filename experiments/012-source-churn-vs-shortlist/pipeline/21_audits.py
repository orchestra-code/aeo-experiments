"""Stage 21: data-quality audits A to H (spec §2) -> results/<mode>/audits.md + audits.json.

Runs before the model; 22_model.py reads audits.json (the Part C keep list,
the Audit D gate, the arms that need per-model refits).

A  Refusals and empty results (010's rules): empty, refusal, judge failure and
   max_tokens stops by arm; per arm and run the non-empty share (flag below
   0.95, 010's 38 of 40); search-on answers with no search and no cited source;
   search-off and document answers written as if they had searched (the
   harness regex), and search-off answers that contain links.
B  Citation fields: the route table quoted from ``harness/answers12.py``;
   agreement of in-text link domains with the cited domains (mean Jaccard over
   answers with both); google.com links removed.
C  Independence: third-party domains that recur across prompts (counts only).
D  Domain map: the person's sign-off (precision and recall on 100 held-back,
   appearance-weighted domains, both at least 0.90, and the sha256 of the map
   they signed). Fails loudly when absent in the confirmatory run. Spec
   deviation 5: a sign-off whose ``gate`` reads "not passed ... bracket" is
   accepted as ``passed = "bracketed"`` (the run proceeds; every vendor or
   third-party conclusion is bracketed across three label sets in 22_model);
   any other failing sign-off stops the run. Also the share of appearances the
   map does not cover, reviewed-vs-automatic label disagreements, and the
   vendor share of appearances under each label set.
E  Judge repeatability: the seeded 10% re-judge sample against the first pass,
   category agreement over lexicon brands (010's audit_e), at least 0.90.
F  Models: reported model per arm; the Gemini Hydrogen rule's drop rate; arms
   with more than one model among usable answers (per-model refits, §7.9).
G  Redaction: the rule check per prompt (zero names, aliases or domains left in
   either redaction form) and the human read of 30 redacted documents (signed
   file; fails loudly when absent in the confirmatory run). A rule failure
   removes the prompt from H6; documents with a leftover clue are reported and
   dropped in a robustness refit.
H  Fetch coverage: at least 70% of target pages fetched in each set and the
   sets within 2 documents; failing prompts leave Part C. Pages shared by the
   two sets are counted (set B excludes set A's pages, Jim 2026-12-01).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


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


def pct(n: int, d: int) -> str:
    return f"{n}/{d}" + (f" ({100 * n / d:.0f}%)" if d else "")


def route_table() -> list[str]:
    """Audit B: the route table in harness/answers12.py's docstring, quoted."""
    path = C.HARNESS / "answers12.py"
    if not path.exists():
        return ["(harness/answers12.py not found)"]
    lines = [ln for ln in path.read_text().splitlines() if ln.startswith("|")]
    return lines or ["(no route table in harness/answers12.py)"]


def audit_a(rows: list[dict]) -> dict:
    out = {}
    for arm in C.PART:
        rs = [r for r in rows if r["arm"] == arm]
        if not rs:
            continue
        waves = defaultdict(list)
        for r in rs:
            waves[r["wave"]].append(r)
        low = {w: sum(not x["empty"] for x in g) / len(g) for w, g in waves.items()
               if sum(not x["empty"] for x in g) / len(g) < C.AUDIT_A_MIN_SHARE}
        out[arm] = {
            "answers": len(rs), "empty": sum(r["empty"] for r in rs),
            "refusal": sum(r["refusal"] for r in rs),
            "judge_failed": sum(not r["judge_ok"] for r in rs),
            "max_tokens": sum(r.get("stop_reason") == "max_tokens" for r in rs),
            "search_on_no_search": sum(r["search_on_no_search"] for r in rs)
            if arm in C.SEARCH_ON else None,
            "search_off_claim": sum(r["search_off_claim"] for r in rs)
            if arm in C.SEARCH_OFF or arm in C.DOC_ARMS else None,
            "search_off_links": sum(r["search_off_links"] for r in rs)
            if arm in C.SEARCH_OFF else None,
            "usable": sum(r["usable"] for r in rs), "runs_below_min": low,
        }
    return out


def audit_b(rows: list[dict]) -> dict:
    out = {}
    for arm in C.SEARCH_ON:
        rs = [r for r in rows if r["arm"] == arm and r["usable"]]
        js = [C.jaccard(r["link_domains"] - C.EXCLUDE_DOMAINS, r["dom"]) for r in rs
              if r["dom"] and (r["link_domains"] - C.EXCLUDE_DOMAINS)]
        out[arm] = {"answers": len(rs), "with_links_and_cited": len(js),
                    "link_vs_cited_jaccard": sum(js) / len(js) if js else None,
                    "google_links_removed": sum(r["google_links"] for r in rs)}
    return out


def audit_c(rows: list[dict]) -> dict:
    out = {}
    for arm in C.SOURCE_ARMS + ("openai_search",):
        rs = [r for r in rows if r["arm"] == arm and r["usable"]]
        prompts_of = defaultdict(set)
        appear = Counter()
        for r in rs:
            for d in r["third"] | r["ret3"]:
                prompts_of[d].add(r["item_id"])
                appear[d] += 1
        n = sum(appear.values())
        rec = sum(c for d, c in appear.items() if len(prompts_of[d]) >= 2)
        out[arm] = {"domains": len(appear), "appearances": n,
                    "share_appearances_recurring": rec / n if n else None,
                    "domains_in_5plus_prompts": sum(len(v) >= 5 for v in prompts_of.values()),
                    "max_prompts_per_domain": max((len(v) for v in prompts_of.values()),
                                                  default=0)}
    return out


def audit_d(mode, meta: dict, rows: list[dict]) -> dict:
    dmap = mode.raw / "domain_map_signed.csv"
    out = {"unmapped_appearances": meta.get("unmapped_domain_appearances", {})}
    total = sum(len(r["dom"]) + len(r["ret"]) for r in rows)
    out["unmapped_share"] = (sum(out["unmapped_appearances"].values()) / total) if total else None
    dis = sum(len(r["third"] ^ r["third_auto"]) + len(r["ret3"] ^ r["ret3_auto"]) for r in rows)
    out["auto_vs_reviewed_disagreements"] = dis
    # spec deviation 5: vendor share of cited and retrieved appearances per label set
    out["label_sets"] = {
        name: {"vendor_share": (1 - sum(len(r[k["third"]]) + len(r[k["ret3"]]) for r in rows)
                                / total) if total else None}
        for name, k in C.LABEL_SETS.items()}
    if mode.kind == "pilot":
        out.update({"signed": False, "passed": None,
                    "note": "pilot: automatic map, no human sign-off (Audit D is not run on the "
                            "pilot)"})
        return out
    s = C.audit_d_signoff(mode.raw, dmap)  # SystemExit when absent or invalid
    out.update({"signed": True, "signed_by": s["signed_by"], "date": s["date"],
                "n_domains": s["n_domains"], "precision": s["precision"],
                "recall": s["recall"], "passed": s["passed"], "gate_note": s.get("gate")})
    return out


def audit_e(mode, rows: list[dict]) -> dict:
    path = mode.interim / "rejudge.jsonl"
    if not path.exists():
        if mode.confirmatory:
            raise SystemExit("Audit E: the 10% re-judge sample is missing "
                             f"({mode.raw / 'judged_rejudge_study.jsonl'}); run the judge on it")
        return {"present": False, "note": "no re-judge sample in this mode"}
    second = C.read_jsonl(path)
    first = {r["task_id"]: r for r in rows}
    conf = Counter()
    n_ans = 0
    for s in second:
        f = first.get(s["task_id"])
        if f is None:
            continue
        n_ans += 1
        for b, cat in f["cats"].items():
            conf[(cat, s["cats"].get(b, "unclassified"))] += 1
    n = sum(conf.values())
    agree = sum(c for (u, v), c in conf.items() if u == v)
    po = agree / n if n else None
    return {"present": True, "answers": n_ans, "share_of_usable": n_ans / len(rows) if rows else None,
            "mentions": n, "agreement": po,
            "passed": po is not None and po >= C.AUDIT_E_MIN}


def audit_f(rows_all: list[dict], meta: dict) -> dict:
    out = {"gemini": meta.get("gemini", {}), "arms": {}, "per_model_arms": []}
    for arm in C.PART:
        rs = [r for r in rows_all if r["arm"] == arm and r["usable"]]
        if not rs:
            continue
        models = Counter(str(r["model"]) for r in rs)
        by_wave = defaultdict(Counter)
        for r in rs:
            by_wave[r["wave"]][str(r["model"])] += 1
        out["arms"][arm] = {"models": dict(models),
                            "by_wave": {str(w): dict(c) for w, c in sorted(by_wave.items())}}
        if len(models) > 1:
            out["per_model_arms"].append(arm)
    return out


def audit_g(mode, meta: dict) -> dict:
    partc = meta.get("partc") or {}
    items = {i: (p.get("audit_g") or {}) for i, p in partc.items() if p.get("target")}
    rule_fail = sorted(i for i, g in items.items() if g.get("rule_pass") is False)
    out = {"prompts_with_target": len(items), "rule_pass": len(items) - len(rule_fail),
           "rule_fail": rule_fail,
           "docs_on_target_domain": sum(int(g.get("docs_on_target_domain") or 0)
                                        for g in items.values())}
    if mode.kind == "pilot":
        out.update({"human_read": None,
                    "note": "pilot: the human read file (audit_g_review.md) is not signed"})
        return out
    if not items:
        out["human_read"] = None
        return out
    s = C.audit_g_signoff(mode.raw)  # SystemExit when absent or invalid
    docs = s["documents"]
    clue = sorted({d["item_id"] for d in docs if d.get("leftover_clue")})
    out.update({"human_read": len(docs), "signed_by": s["signed_by"], "date": s["date"],
                "documents_with_clue": sum(bool(d.get("leftover_clue")) for d in docs),
                "prompts_with_clue": clue})
    return out


def audit_h(meta: dict) -> dict:
    partc = meta.get("partc") or {}
    out = {"prompts": {}, "keep": [], "drop": []}
    for item, p in sorted(partc.items()):
        st = p.get("stats") or {}
        a, b = st.get("set_a") or {}, st.get("set_b") or {}
        ok = (a.get("coverage", 0) >= C.AUDIT_H_MIN_COVERAGE
              and b.get("coverage", 0) >= C.AUDIT_H_MIN_COVERAGE
              and abs(a.get("n_docs", 0) - b.get("n_docs", 0)) <= C.AUDIT_H_MAX_DOC_GAP)
        da = set((p.get("supplied_domains") or {}).get("set_a", []))
        db = set((p.get("supplied_domains") or {}).get("set_b", []))
        out["prompts"][item] = {"coverage_a": a.get("coverage"), "coverage_b": b.get("coverage"),
                                "docs_a": a.get("n_docs"), "docs_b": b.get("n_docs"),
                                "shared_pages": p.get("shared_pages"),
                                "supplied_domain_dice": (2 * len(da & db) / (len(da) + len(db))
                                                         if da or db else None),
                                "pass": ok}
        (out["keep"] if ok else out["drop"]).append(item)
    return out


def report(mode, res: dict) -> list[str]:
    L = [f"# Experiment 012 audits{mode.tag}", ""]
    if mode.kind != "confirmatory":
        L += ["**NON-CONFIRMATORY.** "
              + ("Synthetic data with planted structure." if mode.kind == "synthetic"
                 else "Pilot smoke test of the code on 5 prompts; not a finding."), ""]
    L += ["## A. Refusals, empty results, search flags", "",
          "| Arm | Answers | Usable | Empty | Refusal | Judge failed | max_tokens | "
          "Search-on, no search | Search-off, claims search | Search-off, links | "
          "Runs below 0.95 non-empty |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for arm, a in res["A"].items():
        f = lambda x: "n/a" if x is None else str(x)  # noqa: E731
        L.append(f"| `{arm}` | {a['answers']} | {a['usable']} | {a['empty']} | {a['refusal']} | "
                 f"{a['judge_failed']} | {a['max_tokens']} | {f(a['search_on_no_search'])} | "
                 f"{f(a['search_off_claim'])} | {f(a['search_off_links'])} | "
                 f"{len(a['runs_below_min'])} |")
    L += ["", "## B. Citation fields", "", "Route table (quoted from `harness/answers12.py`):", ""]
    L += route_table()
    L += ["", "| Arm | Answers | With links and cited | In-text link vs cited domains (mean "
          "Jaccard) | google.com links removed |", "|---|---|---|---|---|"]
    for arm, b in res["B"].items():
        L.append(f"| `{arm}` | {b['answers']} | {b['with_links_and_cited']} | "
                 f"{C.fmt(b['link_vs_cited_jaccard'])} | {b['google_links_removed']} |")
    L += ["", "## C. Independence (third-party domains across prompts; counts only)", "",
          "| Arm | Domains | Appearances | Share of appearances on a domain in 2+ prompts | "
          "Domains in 5+ prompts | Max prompts per domain |", "|---|---|---|---|---|---|"]
    for arm, c in res["C"].items():
        L.append(f"| `{arm}` | {c['domains']} | {c['appearances']} | "
                 f"{C.fmt(c['share_appearances_recurring'])} | {c['domains_in_5plus_prompts']} | "
                 f"{c['max_prompts_per_domain']} |")
    d = res["D"]
    L += ["", "## D. Domain map", ""]
    if d.get("signed"):
        if d["passed"] == "bracketed":
            verdict = ("NOT PASSED: Audit D did not reach 0.90 precision and recall. Under spec "
                       "deviation 5 the run proceeds, and every conclusion that uses vendor or "
                       "third-party sets is bracketed across three label sets (`vendor` main, "
                       "`vendor_broad`, `vendor_named`); a conclusion holds only if it holds "
                       "under all three (model.md, label-set bracket)")
        else:
            verdict = "PASS" if d["passed"] else "FAIL"
        L.append(f"Signed by {d['signed_by']} on {d['date']}: precision {C.fmt(d['precision'])}, "
                 f"recall {C.fmt(d['recall'])} on {d['n_domains']} domains (need "
                 f"{C.AUDIT_D_MIN:.2f} each): **{verdict}**.")
    else:
        L.append(d.get("note", ""))
    L.append(f"Appearances not in the map (counted third party): {C.fmt(d['unmapped_share'], 3)}. "
             f"Reviewed vs automatic label disagreements over appearances: "
             f"{d['auto_vs_reviewed_disagreements']}.")
    if d.get("label_sets"):
        L.append("Vendor share of cited and retrieved appearances by label set (spec deviation "
                 "5): " + ", ".join(f"{k} {C.fmt(v['vendor_share'], 3)}"
                                    for k, v in d["label_sets"].items()) + ".")
    e = res["E"]
    L += ["", "## E. Judge repeatability", ""]
    if e.get("present"):
        L.append(f"{e['answers']} answers re-judged ({C.fmt(e['share_of_usable'])} of usable), "
                 f"{e['mentions']} brand mentions: category agreement {C.fmt(e['agreement'])} "
                 f"(need {C.AUDIT_E_MIN:.2f}): **{'PASS' if e['passed'] else 'FAIL'}**.")
    else:
        L.append(e["note"])
    f_ = res["F"]
    g = f_["gemini"]
    L += ["", "## F. Models", "",
          f"Gemini (Hydrogen only): {g.get('slots_kept')} of {g.get('slots')} prompt-runs kept, "
          f"{g.get('slots_dropped')} dropped (never Hydrogen; drop rate "
          f"{C.fmt(g.get('drop_rate'), 3)}); {g.get('answers_other_model')} of "
          f"{g.get('answers_received')} answers received reported another model.", "",
          "| Arm | Models among usable answers |", "|---|---|"]
    for arm, x in f_["arms"].items():
        L.append(f"| `{arm}` | " + ", ".join(f"{m} ({n})" for m, n in x["models"].items()) + " |")
    if f_["per_model_arms"]:
        L.append("")
        L.append("More than one model: " + ", ".join(f"`{a}`" for a in f_["per_model_arms"])
                 + " (per-model refits in 23_robustness, §7.9).")
    gg = res["G"]
    L += ["", "## G. Redaction", "",
          f"Rule check: {gg['rule_pass']} of {gg['prompts_with_target']} prompts pass; "
          f"failing prompts leave H6: {', '.join(gg['rule_fail']) or 'none'}. Documents on the "
          f"target's own domain (kept, redacted): {gg['docs_on_target_domain']}."]
    if gg.get("human_read"):
        L.append(f"Human read: {gg['human_read']} documents by {gg['signed_by']} ({gg['date']}); "
                 f"{gg['documents_with_clue']} with a leftover clue (prompts: "
                 f"{', '.join(gg['prompts_with_clue']) or 'none'}).")
    elif gg.get("note"):
        L.append(gg["note"])
    h = res["H"]
    L += ["", "## H. Fetch coverage", "",
          f"{len(h['keep'])} of {len(h['prompts'])} Part C prompts pass (coverage >= "
          f"{C.AUDIT_H_MIN_COVERAGE:.0%} in both sets, within {C.AUDIT_H_MAX_DOC_GAP} documents); "
          f"dropped: {', '.join(h['drop']) or 'none'}. Pages shared by set A and set B: "
          f"{sum(int(p['shared_pages'] or 0) for p in h['prompts'].values())}. Supplied-domain "
          "overlap (Dice, mean over prompts): "
          + C.fmt(_mean([p["supplied_domain_dice"] for p in h["prompts"].values()])) + "."]
    return L


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def run(mode) -> dict:
    rows_all = C.load_frame(mode, include_unusable=True)
    rows = [r for r in rows_all if r["usable"]]
    meta = json.loads(mode.meta_path.read_text())
    res = {"mode": mode.kind, "world": mode.world,
           "A": audit_a(rows_all), "B": audit_b(rows), "C": audit_c(rows),
           "D": audit_d(mode, meta, rows), "E": audit_e(mode, rows), "F": audit_f(rows_all, meta),
           "G": audit_g(mode, meta), "H": audit_h(meta)}
    g = res["G"]
    res["partc_keep"] = res["H"]["keep"]
    res["h6_keep"] = [i for i in res["H"]["keep"] if i not in set(g["rule_fail"])
                      and (meta["partc"].get(i) or {}).get("target")]
    res["h6_clue_prompts"] = g.get("prompts_with_clue") or []
    res["per_model_arms"] = res["F"]["per_model_arms"]
    res["gate_audit_d"] = res["D"].get("passed")
    return res


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    C.add_mode_args(ap)
    mode = C.mode_from_args(ap.parse_args())
    probs = C.instrument_problems(mode)
    if probs:
        C.refuse(probs, "21_audits.py")
    res = run(mode)
    out = mode.results
    C.write_json(out / "audits.json", res)
    lines = report(mode, res)
    (out / "audits.md").parent.mkdir(parents=True, exist_ok=True)
    (out / "audits.md").write_text("\n".join(lines) + "\n")
    print(f"21_audits{mode.tag}: -> {(out / 'audits.md').relative_to(C.REPO)}; Part C keep "
          f"{len(res['partc_keep'])}, H6 keep {len(res['h6_keep'])}, Audit D "
          f"{res['gate_audit_d']}, Audit E {res['E'].get('agreement')}")
    if mode.confirmatory and not res["gate_audit_d"]:
        print("Audit D failed: no metric may be computed (spec §2).", file=sys.stderr)
        raise SystemExit(2)
    if res["gate_audit_d"] == "bracketed":
        print("Audit D did not reach 0.90: conclusions are bracketed across three label sets "
              "(spec deviation 5).", file=sys.stderr)


if __name__ == "__main__":
    main()
