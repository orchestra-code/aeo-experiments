"""Stage 20: the per-answer frame (spec §3) -> data/interim/<mode>/answers.jsonl + meta.json.

One row per answer: prompt code, panel, category, intent, part, arm, wave, run
date, reported model, Audit A flags, the shortlist ``R`` (010's
``build_rows`` + ``derive``: lexicon brands the judge marks top choice or one
of many), ``R_all`` (all judge names, out-of-lexicon names under ``x:``),
the mention set ``M``, cited and retrieved registered domains split by the
signed domain map into vendor and third party (and by the automatic labels,
for §7.5, and by the broad and named label sets, for the spec deviation 5
bracket), cited URL keys, and for Part C the target, its class, whether its
real name is shortlisted, whether the neutral label is shortlisted
("described", Jim 2026-12-01), the document-citation counts and the lexicon
brands named in the supplied documents (H9). No prompt, answer or page text
is written; the interim directory is gitignored either way.

Rules applied here:

- Gemini (Jim, 2026-12-01): only answers whose reported model matches
  ``common.GEMINI_MODEL`` ("Hydrogen") are kept, the first per prompt and run
  (resends are later attempts); a slot never answered by Hydrogen is dropped.
  Counts go to meta.json for Audit F.
- ``google.com`` is removed from every domain set (Audit B).
- A domain missing from the signed map counts as third party and is counted
  (Audit D reports the unmapped share).

Inputs by mode:

- ``--synthetic <world>``: ``synthetic12.write_world`` writes the world under
  ``data/interim/synthetic/<world>/raw/`` first.
- ``--pilot``: the harness (``answers12.load_all``, its judge file, 010's
  ``build_rows``), the pilot's automatic domain map and the Part C document
  sets, all read-only.
- confirmatory: the same harness path on the study collection
  (``data/raw/study``, ``answers12.set_raw_dir``), with the signed domain map
  ``domain_map_signed.csv`` and the Audit E second pass
  ``judged_rejudge_study.jsonl`` there.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit



def _common():
    """Load common.py as ``e12_common`` (never as ``common``: the harness imports 010's)."""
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


# ------------------------------------------------------------- helpers


def registered_domain(url: str) -> str:
    """002's heuristic (as the harness uses), loaded once."""
    mod = C.load_module(C.EXPERIMENTS / "002-prompt-consistency/pipeline/common.py", "c002")
    return mod.registered_domain(url)


def urlkey(u: str) -> str:
    p = urlsplit(u)
    return p.netloc.lower().removeprefix("www.") + p.path.rstrip("/")


def read_csv(path: Path) -> list[dict]:
    csv.field_size_limit(sys.maxsize)
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


#: Label positions in a domain-map value (spec deviation 5 adds broad and named).
MAIN, AUTO, BROAD, NAMED = range(4)


def read_domain_map(path: Path) -> dict[tuple[str, str], tuple[int, int, int, int]]:
    """(category, domain) -> (vendor, auto_vendor, vendor_broad, vendor_named).

    The reviewed (main), automatic, broad and named labels. A map without the
    ``vendor_broad`` / ``vendor_named`` columns (synthetic worlds before them, the
    pilot's automatic map), or a blank cell, falls back to the main label.
    """
    out = {}
    for r in read_csv(path):
        v = int(r["vendor"])

        def col(name: str, v: int = v, r: dict = r) -> int:
            x = (r.get(name) or "").strip()
            return int(x) if x else v

        out[(r["category"], r["domain"])] = (v, int(r.get("auto_vendor") or v),
                                             col("vendor_broad"), col("vendor_named"))
    return out


# ------------------------------------------------------------- inputs


def synthetic_inputs(mode) -> dict:
    S12.write_world(mode.world, mode.raw)
    raw = mode.raw
    return {
        "prompts": {r["item_id"]: r for r in read_csv(raw / "prompts.csv")},
        "records": C.read_jsonl(raw / "answers.jsonl"),
        "domain_map": read_domain_map(raw / "domain_map_signed.csv"),
        "domain_map_path": raw / "domain_map_signed.csv",
        "partc": json.loads((raw / "partc.json").read_text()),
        "rejudge": C.read_jsonl(raw / "judged_rejudge.jsonl"),
        "source": f"synthetic world {mode.world}",
    }


def harness_inputs(mode) -> dict:
    """Pilot or study collection through the harness loaders, read-only."""
    phase = "pilot" if mode.kind == "pilot" else "study"
    os.environ["EXP012_PHASE"] = phase  # read by common12 at import
    sys.path.insert(0, str(C.HARNESS))
    import answers12 as A  # noqa: PLC0415
    import common12 as hc  # noqa: PLC0415

    if not hasattr(A, "set_raw_dir"):
        C.refuse(["harness/answers12.py has no set_raw_dir(); it cannot read "
                  f"{mode.raw}"], "20_answers.py")
    A.set_raw_dir(mode.raw)
    if mode.confirmatory:
        prompts_rows = list(hc.panel_prompts("study").values())
        dmap_path = mode.raw / "domain_map_signed.csv"
    else:
        prompts_rows = [dict(r, panel=C.PRIMARY_PANEL) for r in hc.pilot_prompts().values()]
        dmap_path = A.DOMAIN_MAP
    prompts = {r["item_id"]: {"item_id": r["item_id"], "panel": r.get("panel", C.PRIMARY_PANEL),
                              "category": r["category"],
                              "intent": r.get("prompt_intent") or r.get("intent")}
               for r in prompts_rows}

    ans = {a["task_id"]: a for a in A.load_all()}
    tasks = A.build_tasks(list(ans.values()))
    c10 = A.common010()
    judged = c10.load_judged(A.JUDGED, {t["task_id"] for t in tasks})
    mapper, _ = c10.lexicon_file_mapper(c10.LEXICON_V3)
    intents = {a["item_id"]: a.get("prompt_intent") for a in ans.values()}
    rows = c10.build_rows(tasks, judged, mapper, intents, {k: a.get("model")
                                                           for k, a in ans.items()})
    records = []
    for r in rows:
        a = ans[r["task_id"]]
        retrieved_present = (bool(a.get("has_search_results")) if a["arm"] == "dfs_chatgpt"
                             else bool(a.get("retrieved_urls")))
        records.append({
            "task_id": r["task_id"], "arm": a["arm"], "item_id": a["item_id"],
            "wave": int(a["wave"]), "run_date": a.get("run_date"), "model": a.get("model"),
            "attempt": int(a.get("attempt") or 0),
            "empty": r["empty"], "refusal": r["refusal"], "judge_ok": r["judge_ok"],
            "order": r["order"], "cats": r["cats"], "all_order": r["all_order"],
            "all_cats": r["all_cats"],
            "cited_urls": a.get("cited_urls") or [], "retrieved_urls": a.get("retrieved_urls") or [],
            "retrieved_present": retrieved_present, "n_searches": int(a.get("n_searches") or 0),
            "search_claim": bool(A.SEARCH_CLAIM.search(a.get("answer") or "")),
            "link_urls": a.get("all_links") or [], "stop_reason": a.get("stop_reason"),
            "n_doc_citations": len(a.get("doc_citations") or []),
            "n_outside_links": len(a.get("outside_links") or []),
            "n_docs": int(a.get("n_docs") or 0),
        })
    # Part C document sets: targets, Audit G/H statistics, brands named per set
    partc = {}
    summary_path = A.DOCSETS / "summary.json"
    summary = json.loads(summary_path.read_text()) if summary_path.exists() else {"items": {}}
    for item in sorted({rec["item_id"] for rec in records if rec["arm"].startswith("c_")}):
        ds = A.docset(item)
        if not ds:
            continue
        cat = ds["category"]
        sm = summary["items"].get(item, {})
        sets = ds["sets"]
        urls_a = {d["url"] for d in sets.get("set_a", [])}
        partc[item] = {
            "target": ds.get("target"), "target_class": ds.get("target_class"),
            "class_swapped": ds.get("class_swapped", False),
            "stats": sm.get("stats") or {
                s: {"targets": len(ds["plan"][s]["targets"]), "n_docs": len(sets[s]),
                    "coverage": len(sets[s]) / max(1, len(ds["plan"][s]["targets"]))}
                for s in ("set_a", "set_b")},
            "audit_g": sm.get("audit_g") or {},
            "named": {s: sorted({b for d in docs
                                 for b in hc.extract_brands(d["title"] + "\n" + d["text"], cat)})
                      for s, docs in sets.items()},
            "supplied_domains": {s: [d["domain"] for d in docs] for s, docs in sets.items()},
            "shared_pages": sum(d["url"] in urls_a for d in sets.get("set_b", [])),
        }
    # Audit E: the seeded 10% re-judge, built with the same 010 code
    rejudge = None
    rj_path = mode.raw / REJUDGE_FILE.format(phase=phase)
    if rj_path.exists():
        judged2 = c10.load_judged(rj_path, {t["task_id"] for t in tasks})
        rows2 = c10.build_rows([t for t in tasks if t["task_id"] in judged2], judged2, mapper,
                               intents, {k: a.get("model") for k, a in ans.items()},
                               pass_name="second")
        rejudge = [{"task_id": r["task_id"], "cats": r["cats"]} for r in rows2 if r["judge_ok"]]
    return {
        "prompts": prompts, "records": records, "domain_map": read_domain_map(dmap_path),
        "domain_map_path": dmap_path, "partc": partc, "rejudge": rejudge,
        "gemini_ledger": gemini_ledger_audit(A, hc),
        "source": "pilot (harness, read-only)" if mode.kind == "pilot" else "study collection",
    }


#: Audit E's second judge pass over the seeded 10% sample (judge output format).
REJUDGE_FILE = "judged_rejudge_{phase}.jsonl"


def gemini_ledger_audit(A, hc) -> dict | None:
    """Audit F from the Gemini ledgers: every attempt's reported model, every slot.

    The harness passes on only each slot's accepted (first Hydrogen) attempt
    when its ledger records attempts, so the drop rate is read here.
    """
    slots, kept, models = set(), set(), Counter()
    for path in sorted(A.P.glob("ledger_gemini*.jsonl")):
        suffix = path.stem.removeprefix("ledger_gemini")
        for tid, r in hc.latest_records(path).items():
            slot = (path.name, r.get("item_id"), r.get("wave"))
            slots.add(slot)
            if r.get("status") != "collected":
                continue
            f = A.P / f"responses_gemini{suffix}" / f"w{r['wave']}" / f"{tid}.json"
            if not f.exists():
                continue
            model = str(json.loads(f.read_text()).get("model"))
            models[model] += 1
            if C.GEMINI_MODEL.search(model):
                kept.add(slot)
    if not slots:
        return None
    return {"slots": len(slots), "slots_kept": len(kept), "slots_dropped": len(slots - kept),
            "answers_received": sum(models.values()),
            "answers_other_model": sum(n for m, n in models.items()
                                       if not C.GEMINI_MODEL.search(m)),
            "models": dict(models), "drop_rate": len(slots - kept) / len(slots),
            "source": "ledgers"}


# ------------------------------------------------------------- the frame


def gemini_filter(records: list[dict]) -> tuple[list[dict], dict]:
    """Keep the first Hydrogen answer per Gemini (prompt, run); drop the rest (Audit F)."""
    slots: dict[tuple, list[dict]] = defaultdict(list)
    out = []
    for r in records:
        if r["arm"] == "dfs_gemini":
            slots[(r["item_id"], r["wave"])].append(r)
        else:
            out.append(r)
    models = Counter()
    kept = dropped = other = 0
    for grp in slots.values():
        grp.sort(key=lambda r: (int(r.get("attempt") or 0), r["task_id"]))
        models.update(str(r.get("model")) for r in grp)
        other += sum(not C.GEMINI_MODEL.search(str(r.get("model") or "")) for r in grp)
        hyd = [r for r in grp if C.GEMINI_MODEL.search(str(r.get("model") or ""))]
        if hyd:
            out.append(hyd[0])
            kept += 1
        else:
            dropped += 1
    return out, {"slots": len(slots), "slots_kept": kept, "slots_dropped": dropped,
                 "answers_received": sum(models.values()), "answers_other_model": other,
                 "models": dict(models),
                 "drop_rate": dropped / len(slots) if slots else None}


def frame_row(rec: dict, prompt: dict, dmap: dict, partc: dict, unmapped: Counter) -> dict:
    cat = prompt["category"]
    cited = {registered_domain(u) for u in rec["cited_urls"] if u} - C.EXCLUDE_DOMAINS
    ret = {registered_domain(u) for u in rec["retrieved_urls"] if u} - C.EXCLUDE_DOMAINS

    def lab(d: str, auto: bool = False) -> int:
        v = dmap.get((cat, d))
        if v is None:
            unmapped[rec["arm"]] += 1
            return 0
        return v[AUTO] if auto else v[MAIN]

    def lab_set(d: str, pos: int) -> int:
        """Broad or named label (spec deviation 5); main when the map lacks it.

        Not counted in ``unmapped`` (the main labels count each appearance already).
        """
        v = dmap.get((cat, d))
        if v is None:
            return 0
        return v[pos] if len(v) > pos else v[MAIN]

    order, cats = rec["order"], rec["cats"]
    all_cats = rec["all_cats"]
    R = {b for b in order if cats.get(b) in C.REC}
    R_all = {b for b in rec["all_order"] if all_cats.get(b) in C.REC}
    arm = rec["arm"]
    usable = bool(rec["judge_ok"] and not rec["empty"] and not rec["refusal"])
    row = {
        "task_id": rec["task_id"], "panel": prompt["panel"], "part": C.PART[arm], "arm": arm,
        "platform": C.LABEL[arm], "item_id": rec["item_id"], "category": cat,
        "intent": prompt.get("intent"), "wave": int(rec["wave"]), "run_date": rec.get("run_date"),
        "model": rec.get("model"), "usable": usable, "empty": bool(rec["empty"]),
        "refusal": bool(rec["refusal"]), "judge_ok": bool(rec["judge_ok"]),
        "stop_reason": rec.get("stop_reason"), "n_searches": int(rec.get("n_searches") or 0),
        "retrieved_present": bool(rec.get("retrieved_present", bool(ret))),
        "search_on_no_search": arm in C.SEARCH_ON and not rec.get("n_searches") and not cited,
        "search_off_claim": (arm in C.SEARCH_OFF or arm in C.DOC_ARMS)
        and bool(rec.get("search_claim")),
        "search_off_links": arm in C.SEARCH_OFF and bool(rec.get("link_urls")),
        "n_cited_urls": len(rec["cited_urls"]), "n_retrieved_urls": len(rec["retrieved_urls"]),
        "google_links": sum(registered_domain(u) in C.EXCLUDE_DOMAINS
                            for u in rec["cited_urls"] + rec.get("link_urls", [])),
        "cats": cats,
        "R": R, "R_all": R_all, "M": set(order), "M_all": set(rec["all_order"]),
        "dom": cited, "ret": ret,
        "third": {d for d in cited if not lab(d)}, "vendor": {d for d in cited if lab(d)},
        "ret3": {d for d in ret if not lab(d)}, "retv": {d for d in ret if lab(d)},
        "third_auto": {d for d in cited if not lab(d, True)},
        "ret3_auto": {d for d in ret if not lab(d, True)},
        "third_broad": {d for d in cited if not lab_set(d, BROAD)},
        "ret3_broad": {d for d in ret if not lab_set(d, BROAD)},
        "third_named": {d for d in cited if not lab_set(d, NAMED)},
        "ret3_named": {d for d in ret if not lab_set(d, NAMED)},
        "url": {urlkey(u) for u in rec["cited_urls"]
                if registered_domain(u) not in C.EXCLUDE_DOMAINS},
        "link_domains": {registered_domain(u) for u in rec.get("link_urls", [])},
        "n_doc_citations": int(rec.get("n_doc_citations") or 0),
        "n_outside_links": int(rec.get("n_outside_links") or 0),
        "n_docs": int(rec.get("n_docs") or 0),
        "target": None, "target_class": None, "target_in_R": None, "label_in_R": None,
        "described": None, "docs_named": set(),
    }
    pc = partc.get(rec["item_id"]) if arm in C.PART_C_ARMS else None
    if pc and pc.get("target"):
        t = pc["target"]
        row.update({"target": t, "target_class": pc.get("target_class"),
                    "target_in_R": t in R, "label_in_R": C.LABEL_KEY in R_all,
                    "described": t in R or C.LABEL_KEY in R_all})
    if pc and arm in C.DOC_ARMS:
        row["docs_named"] = set(pc["named"].get(arm.removeprefix("c_"), []))
    return row


def build_frame(inp: dict) -> tuple[list[dict], dict]:
    records, gem = gemini_filter(inp["records"])
    if inp.get("gemini_ledger"):
        gem = inp["gemini_ledger"] | {"after_filter": gem}
    unmapped: Counter = Counter()
    rows = []
    missing_prompt = 0
    for rec in records:
        p = inp["prompts"].get(rec["item_id"])
        if p is None:
            missing_prompt += 1
            continue
        rows.append(frame_row(rec, p, inp["domain_map"], inp["partc"], unmapped))
    rows.sort(key=lambda r: r["task_id"])
    meta = {"source": inp["source"], "records": len(inp["records"]), "rows": len(rows),
            "usable": sum(r["usable"] for r in rows), "missing_prompt": missing_prompt,
            "gemini": gem, "unmapped_domain_appearances": dict(unmapped),
            "domain_map_sha256": (C.sha256_file(inp["domain_map_path"])
                                  if inp.get("domain_map_path") else None),
            "domain_map_rows": len(inp["domain_map"]), "partc": inp["partc"],
            "doc_cap_tokens": C.DOC_CAP_TOKENS,
            "set_b_excludes_set_a_pages": C.SET_B_EXCLUDES_SET_A_PAGES,
            "rejudge_present": inp["rejudge"] is not None,
            "by_arm": dict(Counter(r["arm"] for r in rows))}
    return rows, meta


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    C.add_mode_args(ap)
    mode = C.mode_from_args(ap.parse_args())
    if mode.kind == "synthetic" and mode.world not in S12.WORLDS:
        raise SystemExit(f"unknown world {mode.world!r}; choose from {', '.join(S12.WORLDS)}")
    probs = C.instrument_problems(mode)
    if probs:
        C.refuse(probs, "20_answers.py")
    inp = synthetic_inputs(mode) if mode.kind == "synthetic" else harness_inputs(mode)
    rows, meta = build_frame(inp)
    C.write_jsonl(mode.frame_path, rows)
    if inp["rejudge"] is not None:
        C.write_jsonl(mode.interim / "rejudge.jsonl", inp["rejudge"])
    elif (mode.interim / "rejudge.jsonl").exists():
        (mode.interim / "rejudge.jsonl").unlink()
    C.write_json(mode.meta_path, meta)
    g = meta["gemini"]
    print(f"20_answers{mode.tag}: {meta['rows']} answers ({meta['usable']} usable) -> "
          f"{mode.frame_path.relative_to(C.REPO)}; Gemini slots {g['slots_kept']}/{g['slots']} "
          f"kept (dropped {g['slots_dropped']}, other-model answers {g['answers_other_model']})")


if __name__ == "__main__":
    main()
