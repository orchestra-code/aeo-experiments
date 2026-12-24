"""Experiment 012: every pilot answer in one shape, judge tasks, and the answer frame.

Routes and what each gives (Audit B, the parsing code quoted in the report):

| arm             | part | response file                               | cited                    | retrieved                     |
|-----------------|------|---------------------------------------------|--------------------------|-------------------------------|
| dfs_chatgpt     | A    | responses_chatgpt/w<run>/<task>.json        | ``sources[].url``        | ``search_results[].url``      |
| dfs_gemini      | A    | responses_gemini/w<run>/<task>.json         | ``sources[].url``        | none                          |
| opus55_plain    | A, B | responses_claude/w<run>/<arm>/<item>.json   | ``normalized.cited_urls``| ``normalized.evaluated_urls`` |
| opus55_nosearch | B    | same                                        | (none expected)          | (none expected)               |
| openai_search   | B    | responses_openai/w<run>/<arm>/<item>.json   | url_citation annotations | web_search_call action.sources|
| openai_nosearch | B    | same                                        | (none expected)          | (none expected)               |
| c_*             | C    | responses_claude/w<run>/<arm>/<item>.json   | document citations, mapped to the supplied page's URL | the supplied pages |

``google.com`` is removed from every domain set (Gemini shopping cards link to
google.com/search; not a source).

Judge tasks: the panel's lexicon brands as ``trackedPresent``; question = the
prompt. Lexicon by panel (``common12.lexicon_name``): b2b -> lexicon v3 (010's
extraction, citation links removed); consumer (category ``headphones``) ->
experiment 005's frozen headphone lexicon, hash-pinned
(``common12.HEADPHONE_LEXICON_SHA256``), as 010 judged its ChatGPT headphone
answers. The same choice drives the judge-name mapper (``lexicon_mapper``), the
domain map's vendor keys and the lexicon candidates. Answer frame: 010's
``build_rows`` + ``derive`` (shortlist ``R`` = top_choice or one_of_many on
lexicon brands; ``R_all`` adds out-of-lexicon judge names under ``x:`` keys).

Domain classes (pilot, automatic): explore.py's vendor heuristic, per
category. Vendor keys = every brand the judge named in that category's pilot
answers (``x:`` prefix stripped, the exploration fix) plus every lexicon v3
alias kept for the category (the alias fix). explore.py's reviewed overrides
(``data/raw/domain_overrides.csv``) apply on top. No human sign-off (Audit D
is not part of the pilot).
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common12 as c  # noqa: E402

P = c.DATA  # data/raw/pilot, or data/raw/study with EXP012_PHASE=study
TASKS = P / f"tasks_{c.PHASE}.jsonl"
JUDGED = P / f"judged_{c.PHASE}.jsonl"
DOMAIN_MAP = P / f"domain_map_{c.PHASE}.csv"
LEX_CANDIDATES = P / "lexicon_candidates.csv"
OVERRIDES = c.RAW / "domain_overrides.csv"
DOCSETS = P / "docsets"
_PHASE = c.PHASE


def set_raw_dir(path: Path) -> None:
    """Point every loader at another data tree, same answer shape.

    ``data/raw/pilot`` keeps the pilot prompts and file names; any other tree
    (the study's ``data/raw/study``) reads the study panels and
    ``tasks_study`` / ``judged_study`` / ``domain_map_study``. Equivalent to
    running with ``EXP012_PHASE=study`` for the loaders in this module.
    """
    global P, TASKS, JUDGED, DOMAIN_MAP, LEX_CANDIDATES, DOCSETS, _PHASE
    P = Path(path).resolve()
    _PHASE = "pilot" if P == c.PILOT.resolve() else "study"
    TASKS, JUDGED = P / f"tasks_{_PHASE}.jsonl", P / f"judged_{_PHASE}.jsonl"
    DOMAIN_MAP = P / f"domain_map_{_PHASE}.csv"
    LEX_CANDIDATES, DOCSETS = P / "lexicon_candidates.csv", P / "docsets"

PART = {"dfs_chatgpt": "A", "dfs_gemini": "A", "opus55_plain": "A", "opus55_nosearch": "B",
        "openai_search": "B", "openai_nosearch": "B", "c_none": "C", "c_set_a": "C",
        "c_set_b": "C", "c_set_a_redacted": "C", "c_set_a_nameonly": "C"}
JUDGE_PLATFORM = {"dfs_chatgpt": "openai", "dfs_gemini": "gemini", "openai_search": "openai",
                  "openai_nosearch": "openai"}
SEARCH_ON = ("dfs_chatgpt", "dfs_gemini", "opus55_plain", "openai_search")
SEARCH_OFF = ("opus55_nosearch", "openai_nosearch", "c_none")

_MD_LINK = re.compile(r"https?://[^\s)\]>\"']+")

#: Audit A: an answer written as if the model had searched or browsed.
SEARCH_CLAIM = re.compile(
    r"\b(?:I|I've|I have|I just|I also)\s+(?:searched|browsed|looked\s+(?:it\s+|this\s+)?up|"
    r"checked\s+(?:online|the\s+web|their\s+(?:site|website))|ran\s+a\s+(?:web\s+)?search|"
    r"did\s+a\s+(?:quick\s+)?(?:web\s+)?search|pulled\s+(?:up|current))"
    r"|\b(?:my|the|these|recent)\s+(?:web\s+)?search(?:es)?\s+(?:results?|shows?|found|turned\s+up)"
    r"|\bbased\s+on\s+(?:my|a|the|current|recent)\s+(?:web\s+)?(?:search|browsing)"
    r"|\baccording\s+to\s+(?:my|the)\s+(?:web\s+)?search"
    r"|\bsearch\s+results\b",
    re.I)


def _dfs_records(platform: str) -> list[tuple[str, dict, Path]]:
    """(task id, ledger record, response file) per collected answer.

    Pilot: ``ledger_<platform>.jsonl``. Study: ``ledger_<platform>_<panel>.jsonl``,
    responses in ``responses_<platform>_<panel>/``. A Gemini ledger written by
    collect_gemini.py (records carry ``attempt``) contributes only each
    (item, run)'s accepted attempt (the first Hydrogen answer); the other
    attempts stay on disk but are not answers.
    """
    out = []
    for path in sorted(P.glob(f"ledger_{platform}*.jsonl")):
        suffix = path.stem.removeprefix(f"ledger_{platform}")
        recs = c.latest_records(path)
        if any("attempt" in r for r in recs.values()):
            import collect_gemini

            keep = {r["task_id"] for r in collect_gemini.accepted(path).values()}
            recs = {k: v for k, v in recs.items() if k in keep}
        for tid, r in recs.items():
            if r.get("status") != "collected":
                continue
            f = P / f"responses_{platform}{suffix}" / f"w{r['wave']}" / f"{tid}.json"
            if f.exists():
                out.append((tid, r, f))
    return out


def _load_dfs(platform: str) -> list[dict]:
    out = []
    prompts = c.panel_prompts(_PHASE)
    for _tid, r, f in _dfs_records(platform):
        d = json.loads(f.read_text())
        row = prompts[r["item_id"]]
        out.append({
            "arm": f"dfs_{platform}", "item_id": r["item_id"], "wave": int(r["wave"]),
            "category": row["category"], "prompt_intent": row["prompt_intent"],
            "model": d.get("model"), "answer": d.get("markdown") or "",
            "cited_urls": [s.get("url") for s in d.get("sources") or [] if s.get("url")],
            "retrieved_urls": [s.get("url") for s in d.get("search_results") or []
                               if s.get("url")],
            "n_searches": len(d.get("fan_out_queries") or []),
            "has_search_results": bool(d.get("search_results")),
            "has_fan_out": bool(d.get("fan_out_queries")),
            "all_links": _links_in(d),
            "run_date": (d.get("datetime") or "")[:10],
            "stop_reason": None, "cost_usd": float(r.get("cost") or 0),
            "attempt": int(r.get("attempt") or 0),
            "keyword_ok": (d.get("keyword") or "").strip() in (row["text"].strip(),
                                                              row["text"].replace("+", " ").strip()),
        })
    return out


def _links_in(d: dict) -> list[str]:
    """Every URL in the markdown (Gemini's non-source links, e.g. google.com/search cards)."""
    return _MD_LINK.findall(d.get("markdown") or "")


def docset(item_id: str) -> dict | None:
    f = DOCSETS / f"{item_id}.json"
    return json.loads(f.read_text()) if f.exists() else None


def _doc_citations(turns: list[dict]) -> list[dict]:
    out = []
    for t in turns:
        for b in t.get("content") or []:
            if b.get("type") == "text":
                for ci in b.get("citations") or []:
                    if ci.get("document_index") is not None:
                        out.append({"document_index": ci["document_index"],
                                    "type": ci.get("type")})
    return out


def _load_claude(ledger: Path) -> list[dict]:
    out = []
    prompts = c.panel_prompts(_PHASE)
    for r in c.latest_records(ledger).values():
        if r.get("status") != "collected":
            continue
        d = json.loads(Path(r["result_path"]).read_text())
        n = d["normalized"]
        arm = r["arm"]
        row = prompts[r["item_id"]]
        a = {"arm": arm, "item_id": r["item_id"], "wave": int(r["wave"]),
             "category": row["category"], "prompt_intent": row["prompt_intent"],
             "model": n["model"], "answer": n["answer_text"], "cited_urls": n["cited_urls"],
             "retrieved_urls": n["evaluated_urls"], "n_searches": n["n_searches"],
             "stop_reason": n["stop_reason"], "cost_usd": float(r.get("cost_usd") or 0),
             "usage": r.get("usage"), "run_date": r.get("run_date"),
             "all_links": _MD_LINK.findall(n["answer_text"])}
        if arm.startswith("c_set"):
            from arms12 import DOCSET_OF
            ds = docset(r["item_id"])
            docs = ds["sets"][DOCSET_OF[arm]] if ds else []
            cits = _doc_citations(d["turns"])
            a["doc_citations"] = cits
            a["n_docs"] = len(docs)
            a["supplied_urls"] = [x["url"] for x in docs]
            a["cited_urls"] = list(dict.fromkeys(
                docs[ci["document_index"]]["url"] for ci in cits
                if ci["document_index"] < len(docs)))
            a["retrieved_urls"] = a["supplied_urls"]
            a["outside_links"] = a["all_links"]
        out.append(a)
    return out


def _load_openai() -> list[dict]:
    out = []
    prompts = c.panel_prompts(_PHASE)
    for r in c.latest_records(P / "ledger_openai.jsonl").values():
        if r.get("status") != "collected":
            continue
        d = json.loads(Path(r["result_path"]).read_text())
        n = d["normalized"]
        row = prompts[r["item_id"]]
        out.append({"arm": r["arm"], "item_id": r["item_id"], "wave": int(r["wave"]),
                    "category": row["category"], "prompt_intent": row["prompt_intent"],
                    "model": n["model"], "answer": n["answer_text"],
                    "cited_urls": n["cited_urls"], "retrieved_urls": n["evaluated_urls"],
                    "n_searches": n["n_search_calls"], "search_actions": n["search_actions"],
                    "stop_reason": n["status"], "cost_usd": float(r.get("cost_usd") or 0),
                    "usage": r.get("usage"), "run_date": (r.get("collected_at") or "")[:10],
                    "all_links": _MD_LINK.findall(n["answer_text"])})
    return out


def load_all() -> list[dict]:
    ans = _load_dfs("chatgpt") + _load_dfs("gemini") + _load_openai()
    for f in sorted(P.glob("ledger_claude_*.jsonl")):
        ans += _load_claude(f)
    for a in ans:
        a["task_id"] = f"{a['arm']}|{a['item_id']}|w{a['wave']}"
        a["part"] = PART[a["arm"]]
        a["platform"] = JUDGE_PLATFORM.get(a["arm"], "claude")
    return sorted(ans, key=lambda a: a["task_id"])


# ------------------------------------------------------------------ judge tasks


def build_tasks(ans: list[dict]) -> list[dict]:
    """Judge tasks; brands and tracked aliases from the answer's panel lexicon
    (b2b: lexicon v3; consumer: 005's headphone lexicon, ``common12.lexicon_name``)."""
    prompts = c.panel_prompts(_PHASE)
    tasks = []
    for a in ans:
        found = c.extract_brands(a["answer"], a["category"])
        tasks.append({
            "task_id": a["task_id"], "dataset": f"e12_{a['arm']}", "source_exp": "012",
            "arm": a["arm"], "item_id": a["item_id"], "category": a["category"],
            "split": _PHASE, "wave": a["wave"], "run_date": a.get("run_date"),
            "model": a.get("model"), "platform": a["platform"],
            "question": prompts[a["item_id"]]["text"], "answer": a["answer"], "brands": found,
            "tracked": [{"canonical": b, "aliases": c.tracked_aliases(a["category"], b)}
                        for b in found]})
    return tasks


def write_tasks() -> list[dict]:
    tasks = build_tasks(load_all())
    with TASKS.open("w") as f:
        for t in tasks:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")
    print(f"wrote {len(tasks)} judge tasks -> {TASKS.relative_to(c.REPO)}: "
          f"{dict(Counter(t['arm'] for t in tasks))}")
    return tasks


# ------------------------------------------------------------------ frame


def common010():
    sys.path.insert(0, str(c.E10 / "pipeline"))
    # A unique module name: other studies' pipelines also register a module called
    # "common", and load_module returns whatever is cached under the name.
    return c.load_module(c.E10 / "pipeline/common.py", "exp010_common")


def lexicon_mapper(cm):
    """Judge name -> lexicon canonicals, by panel: lexicon v3 (010's file mapper) for
    b2b, 005's headphone extraction for the consumer category (010's holdout_mapper)."""
    v3, _ = cm.lexicon_file_mapper(cm.LEXICON_V3)

    def mapper(task: dict, name: str) -> list[str]:
        if task["category"] == c.CONSUMER_CATEGORY:
            return c.extract_brands(name, task["category"])
        return v3(task, name)

    return mapper


def frame(require_judged: bool = True) -> list[dict]:
    """Answers + 010 rows (R etc.) + source sets. Text stays in memory only."""
    cm = common010()
    ans = {a["task_id"]: a for a in load_all()}
    tasks = [t for t in build_tasks(list(ans.values()))]
    judged = cm.load_judged(JUDGED, {t["task_id"] for t in tasks})
    mapper = lexicon_mapper(cm)
    intents = {a["item_id"]: a["prompt_intent"] for a in ans.values()}
    models = {k: a.get("model") for k, a in ans.items()}
    rows = cm.build_rows(tasks, judged, mapper, intents, models)
    out = []
    for r in rows:
        if require_judged and not r["judge_ok"]:
            continue
        cm.derive(r, None)
        a = ans[r["task_id"]]
        r["intent"] = a["prompt_intent"]
        r["src"] = a
        out.append(r)
    label_domains(out)
    return out


# ------------------------------------------------------------------ domains

PFX, SFX = ("get", "try", "use", "go"), ("hq", "app", "inc")
#: Judge categories that make a name a brand for the vendor keys (spec §2: "named as a
#: brand"); ``generic_mention`` is left out.
OPTION_CATS = ("top_choice", "one_of_many", "cautioned_against")


def vendor_keys(rows: list[dict]) -> dict[str, set[str]]:
    """category -> brand keys (judge names placed as options, x: stripped, + the panel lexicon's aliases:
    lexicon v3 for b2b, 005's headphone lexicon for the consumer category)."""
    _, aliases, _, _ = c.lexicon_v3()
    keys: dict[str, set[str]] = defaultdict(set)
    for r in rows:
        # Only names the judge placed as options (instrument fix, Audit D 2026-12-08): a
        # name it marks generic_mention is often a cited source ("a review site measured ..."),
        # and keying on it labeled publishers as vendors.
        keys[r["category"]].update(c.norm(b) for b in r["all_order"]
                                   if r["all_cats"].get(b) in OPTION_CATS)
    for (cat, canon), al in aliases.items():
        keys[cat].add(c.norm(canon))
        keys[cat].update(c.norm(x) for x in al)
    if any(r["category"] == c.CONSUMER_CATEGORY for r in rows):
        for canon, al in c.headphone_lexicon().items():
            keys[c.CONSUMER_CATEGORY].add(c.norm(canon))
            keys[c.CONSUMER_CATEGORY].update(c.norm(x) for x in al)
    return {k: {x for x in v if len(x) >= 3} for k, v in keys.items()}


def auto_vendor(domain: str, keys: set[str]) -> str | None:
    """explore.py's rule; returns the matching key (or None)."""
    lab = c.norm(domain.split(".")[0])
    if lab in keys:
        return lab
    for p in PFX:
        if lab.startswith(p) and lab[len(p):] in keys:
            return lab[len(p):]
    for s in SFX:
        if lab.endswith(s) and lab[:-len(s)] in keys:
            return lab[:-len(s)]
    if len(lab) >= 5:
        for k in sorted(keys):  # sorted: the matched key is reproducible (set order is not)
            if len(k) >= 5 and lab in k:
                return k
    return None


def overrides() -> dict[str, str]:
    return {r["domain"]: r["label"] for r in c.read_csv(OVERRIDES)} if OVERRIDES.exists() else {}


def domain_sets(a: dict) -> tuple[set, set]:
    cited = {c.registered_domain(u) for u in a["cited_urls"] if u} - c.EXCLUDE_DOMAINS
    ret = {c.registered_domain(u) for u in a["retrieved_urls"] if u} - c.EXCLUDE_DOMAINS
    return cited, ret


def label_domains(rows: list[dict]) -> list[dict]:
    """Attach cited/retrieved, vendor/third-party sets; write the pilot domain map."""
    keys = vendor_keys(rows)
    ov = overrides()
    seen: dict[tuple[str, str], dict] = {}
    for r in rows:
        cited, ret = domain_sets(r["src"])
        for d in cited | ret:
            k = (r["category"], d)
            if k not in seen:
                hit = auto_vendor(d, keys.get(r["category"], set()))
                lab = ov.get(d)
                seen[k] = {"category": r["category"], "domain": d, "n_cited": 0,
                           "n_retrieved": 0, "auto_vendor": int(hit is not None),
                           "matched_key": hit or "", "override": lab or "",
                           "vendor": int(lab == "vendor" if lab else hit is not None)}
            seen[k]["n_cited"] += d in cited
            seen[k]["n_retrieved"] += d in ret
        isv = lambda d: seen[(r["category"], d)]["vendor"] == 1  # noqa: E731
        r["S"].update({"dom": cited, "ret": ret,
                       "third": {d for d in cited if not isv(d)},
                       "vendor": {d for d in cited if isv(d)},
                       "ret3": {d for d in ret if not isv(d)},
                       "retv": {d for d in ret if isv(d)},
                       "url": {c.urlkey(u) for u in r["src"]["cited_urls"]
                               if c.registered_domain(u) not in c.EXCLUDE_DOMAINS}})
    c.write_csv(DOMAIN_MAP, sorted(seen.values(), key=lambda x: (x["category"], -x["n_cited"]
                                                                  - x["n_retrieved"],
                                                                  x["domain"])),
                ["category", "domain", "n_cited", "n_retrieved", "auto_vendor", "matched_key",
                 "override", "vendor"])
    return rows


# ------------------------------------------------------------------ lexicon candidates


def lexicon_candidates() -> list[dict]:
    """Judge brands not in lexicon v3 (uncurated), aggregated by category + name key."""
    cm = common010()
    tasks = {t["task_id"]: t for t in build_tasks(load_all())}
    judged = cm.load_judged(JUDGED, set(tasks))
    mapper = lexicon_mapper(cm)
    agg: dict[tuple[str, str], dict] = {}
    for tid, r in judged.items():
        if not r.get("ok"):
            continue
        t = tasks[tid]
        present = set(t["brands"])
        for b in r.get("brands") or []:
            if b.get("canonical"):
                continue
            hits = [h for h in mapper(t, b.get("name", "")) if h in present]
            if len(set(hits)) == 1:
                continue
            key = c.norm(b.get("name", ""))
            if not key:
                continue
            e = agg.setdefault((t["category"], key), {
                "category": t["category"], "key": key, "names": Counter(), "n_answers": 0,
                "arms": Counter(), "categories": Counter()})
            e["names"][b.get("name", "")] += 1
            e["n_answers"] += 1
            e["arms"][t["arm"]] += 1
            e["categories"][b.get("category")] += 1
    rows = [{"category": e["category"], "key": e["key"],
             "names": "|".join(n for n, _ in e["names"].most_common()),
             "n_answers": e["n_answers"],
             "arms": "|".join(f"{k}:{v}" for k, v in e["arms"].most_common()),
             "judge_categories": "|".join(f"{k}:{v}" for k, v in e["categories"].most_common())}
            for e in agg.values()]
    rows.sort(key=lambda x: (x["category"], -x["n_answers"]))
    c.write_csv(LEX_CANDIDATES, rows, ["category", "key", "names", "n_answers", "arms",
                                       "judge_categories"])
    return rows


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["tasks", "frame"])
    a = ap.parse_args()
    if a.cmd == "tasks":
        write_tasks()
    else:
        rows = frame()
        cand = lexicon_candidates()
        print(f"{len(rows)} judged answers; {len(cand)} lexicon candidates -> "
              f"{LEX_CANDIDATES.relative_to(c.REPO)}; domain map -> "
              f"{DOMAIN_MAP.relative_to(c.REPO)}")


if __name__ == "__main__":
    main()
