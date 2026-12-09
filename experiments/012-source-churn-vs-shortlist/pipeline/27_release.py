"""Stage 27: gate-checked public datasets -> data/public/ (spec §8 step 7).

Follows experiment 010's 25_release.py. Two files, written through
``aeo_research.release_dataset``:

- ``ai-shortlist-sources-answers.csv``: one row per answer evaluated in this study
  (every arm and panel of the confirmatory frame), derived counts and flags only.
- ``ai-shortlist-sources-mentions.csv``: one row per (answer, vendor on the frozen
  vendor list named in it): a pseudonymous vendor code and the classifier's status.
  Joins the answers file on ``run_id``. With it, every shortlist repeat rate in the
  article can be recomputed without naming a vendor.

What ships and what does not:

- SHIPS: panel, part, arm, platform, search mode, supplied pages, model, run, run
  date, category, intent, usable flags, counts of vendors, shortlisted vendors,
  searches, cited and retrieved URLs and sites (vendor and third-party sites under
  the three labelings), supplied pages, and for Part C the target class and whether
  the target or the neutral label was shortlisted.
- CODED: question ids ship as per-release codes (``q_NN`` for B2B, ``h_NN`` for
  headphones) in a seeded order; vendors ship as ``vNNN`` (B2B) and ``hNN``
  (headphones) codes, assigned in a seeded order over the whole frozen vendor
  lists, not in order of appearance. No mapping is published.
- NEVER SHIPS: question text, answer text, the supplied pages, URLs, domains,
  vendor names, search queries, the target's identity, anything from data/raw.

Checks: the frame is the confirmatory frame (``results/model.json`` mode), its row
count and arm counts match the article, every public string value and both
datasheets pass an alias scan (every canonical name and alias of at least 4
characters on both frozen vendor lists, whole word, case-insensitive), a domain
pattern scan, and a copy-rule scan (no em dash, no "honestly" or "genuinely").
After writing, the written files are scanned again; a hit deletes them.

Usage (from the repo root):
  EXP012_PHASE=study uv run python experiments/012-source-churn-vs-shortlist/pipeline/27_release.py
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C

from aeo_research import ColumnSpec, Datasheet, release_dataset

STUDY = "012-source-churn-vs-shortlist"
PUBLIC = C.EXP / "data" / "public"
ANSWERS_SLUG = "ai-shortlist-sources-answers"
MENTIONS_SLUG = "ai-shortlist-sources-mentions"
SPEC_COMMIT = "cae0557"
N_ANSWERS = 3299
#: The question whose page sets failed the coverage check: its no-pages answers are
#: kept but are outside the Part C analysis (results/audits.md, H).
PART_C_DROPPED = {"b2bn_28"}

PLATFORM = {"dfs_chatgpt": "chatgpt", "dfs_gemini": "gemini", "opus55_plain": "claude_api",
            "opus55_nosearch": "claude_api", "openai_search": "openai_api",
            "openai_nosearch": "openai_api"}
SEARCH = {"dfs_chatgpt": "on", "dfs_gemini": "on", "opus55_plain": "on",
          "openai_search": "on", "opus55_nosearch": "off", "openai_nosearch": "off",
          "c_none": "off"}
PAGES = {"c_none": "none", "c_set_a": "set_a", "c_set_b": "set_b",
         "c_set_a_redacted": "set_a_vendor_removed", "c_set_a_nameonly": "set_a_name_only"}
ARM_ORDER = ("dfs_chatgpt", "dfs_gemini", "opus55_plain", "opus55_nosearch", "openai_search",
             "openai_nosearch", "c_none", "c_set_a", "c_set_b", "c_set_a_redacted",
             "c_set_a_nameonly")
PANEL = {"b2b_new": "b2b", "consumer": "headphones"}

#: Words the alias scan may match: (reason). Each is an ordinary word or a platform
#: studied, never a vendor named in a public value.
SCAN_ALLOW = {
    "wave": "ordinary word, the run column; an alias in the B2B lexicon",
    "ones": "ordinary word ('the ones labeled'); an alias in the B2B lexicon",
    "nothing": "ordinary word in the gate's datasheet boilerplate; a headphone brand's "
               "canonical key",
}
DOMAIN_RX = re.compile(r"\.(com|io|ai|net|org)\b", re.IGNORECASE)
COPY_RX = re.compile(r"—|\bhonestly\b|\bgenuinely\b", re.IGNORECASE)

# ------------------------------------------------------------------ columns

ANSWER_COLUMNS = [
    ColumnSpec("run_id", "Id of one answer evaluated in this study; joins the mentions file"),
    ColumnSpec("panel", "b2b (40 B2B software buying questions, the main panel) or headphones "
                        "(40 consumer headphone questions, a check that the source result "
                        "generalizes)"),
    ColumnSpec("part", "A: platforms as served, search on. B: search on and off through the "
                       "APIs. C: the Claude API with search off, given pages we supplied "
                       "(or none)"),
    ColumnSpec("arm", "Configuration, as named in the analysis code: dfs_chatgpt, dfs_gemini, "
                      "opus55_plain (Claude API, search on), opus55_nosearch (Claude API, "
                      "search off), openai_search, openai_nosearch, and the Part C inputs "
                      "c_none, c_set_a, c_set_b, c_set_a_redacted (vendor removed) and "
                      "c_set_a_nameonly (name only)"),
    ColumnSpec("platform", "chatgpt, gemini, claude_api or openai_api"),
    ColumnSpec("search", "on (web search available), off (no search, no pages) or "
                         "supplied_pages (no search; the model read the pages we gave it)"),
    ColumnSpec("pages", "Part C only: none, set_a, set_b, set_a_vendor_removed or "
                        "set_a_name_only (see the notes); blank for Parts A and B"),
    ColumnSpec("model", "Model string the platform reported"),
    ColumnSpec("item_id", "Question id, a per-release code (q_01 to q_40 for B2B, h_01 to h_40 "
                          "for headphones) in a seeded order. Question text is not published"),
    ColumnSpec("category", "B2B software category (20 categories, 2 questions each), or "
                           "headphones"),
    ColumnSpec("intent", "B2B only: shortlist (asks for options) or evaluate (asks for help "
                         "evaluating options)"),
    ColumnSpec("wave", "Run number for the question within its arm: 1 to 6 for Parts A and "
                       "B, 1 to 8 for Part C"),
    ColumnSpec("run_date", "Date the answer was collected (see the notes)"),
    ColumnSpec("usable", "1 if the answer is usable: not empty, not a refusal, and classified"),
    ColumnSpec("empty", "1 if the answer was empty"),
    ColumnSpec("refusal", "1 if the answer was a refusal"),
    ColumnSpec("judge_ok", "1 if the classifier returned a valid classification"),
    ColumnSpec("part_c_analyzed", "Part C only: 1 if the question is one of the 29 with "
                                  "supplied pages; 0 for the one question whose pages were "
                                  "dropped (its no-pages answers are kept here). Blank for "
                                  "Parts A and B"),
    ColumnSpec("n_searches", "Web searches the platform reported for the answer (0 when "
                             "search was off or not reported)"),
    ColumnSpec("retrieved_list_present", "1 if the platform returned a list of pages it "
                                         "read or retrieved, beyond the ones it cited"),
    ColumnSpec("n_vendors", "Distinct vendors on the frozen vendor list that the answer named"),
    ColumnSpec("n_shortlisted", "Of those, the vendors labeled top choice or one of many "
                                "(the shortlist)"),
    ColumnSpec("n_top_choice", "Vendors on the list labeled top choice"),
    ColumnSpec("n_cautioned", "Vendors on the list labeled cautioned against"),
    ColumnSpec("n_names_all", "Every brand or product the classifier listed, on the vendor "
                              "list or not (names off the list are not released)"),
    ColumnSpec("n_shortlisted_all", "Of those, the ones labeled top choice or one of many"),
    ColumnSpec("n_cited_urls", "Cited URLs, before grouping by site"),
    ColumnSpec("n_retrieved_urls", "Retrieved URLs (pages read but not necessarily cited), "
                                   "before grouping by site"),
    ColumnSpec("n_cited_sites", "Distinct cited sites (registered domains), one per site per "
                                "answer"),
    ColumnSpec("n_cited_vendor_sites", "Cited sites labeled vendor (main labeling)"),
    ColumnSpec("n_cited_third_party_sites", "Cited sites labeled third party (main labeling)"),
    ColumnSpec("n_cited_third_party_broad", "Cited third-party sites when tools for a "
                                            "neighboring job also count as vendors"),
    ColumnSpec("n_cited_third_party_named", "Cited third-party sites when a site counts as a "
                                            "vendor only if the answers name that company"),
    ColumnSpec("n_retrieved_sites", "Distinct retrieved sites"),
    ColumnSpec("n_retrieved_vendor_sites", "Retrieved sites labeled vendor (main labeling)"),
    ColumnSpec("n_retrieved_third_party_sites", "Retrieved sites labeled third party (main "
                                                "labeling)"),
    ColumnSpec("n_retrieved_third_party_broad", "Retrieved third-party sites, neighboring-job "
                                                "labeling"),
    ColumnSpec("n_retrieved_third_party_named", "Retrieved third-party sites, named-in-answers "
                                                "labeling"),
    ColumnSpec("n_pages_supplied", "Part C: pages we supplied with the question (0 to 10)"),
    ColumnSpec("n_page_citations", "Part C: citations the answer made to the supplied pages"),
    ColumnSpec("n_outside_links", "Part C: links in the answer to pages we did not supply"),
    ColumnSpec("target_class", "Part C: well_known or lesser_known (see the notes); blank "
                               "where the question has no target"),
    ColumnSpec("target_shortlisted", "Part C: 1 if the target vendor, under its real name, "
                                     "was shortlisted"),
    ColumnSpec("label_shortlisted", "Part C: 1 if the neutral label that replaced the target's "
                                    "name was shortlisted"),
]

MENTION_COLUMNS = [
    ColumnSpec("run_id", "Answer id; joins the answers file"),
    ColumnSpec("vendor_code", "Pseudonymous vendor code: v001 onward for the B2B vendor list, "
                              "h01 onward for the headphone list. One code is one vendor "
                              "everywhere in this file. No mapping to names is published"),
    ColumnSpec("status", "The classifier's label for the vendor in this answer: top_choice, "
                         "one_of_many, generic_mention, cautioned_against, or unclassified "
                         "(named but not labeled). The shortlist is top_choice plus "
                         "one_of_many"),
]

# ------------------------------------------------------------------ helpers


def check_phase() -> None:
    if os.environ.get("EXP012_PHASE") != "study":
        raise SystemExit("export EXP012_PHASE=study before running this script")


def seeded(keys, salt: str) -> list[str]:
    return sorted(keys, key=lambda k: hashlib.sha256(f"{C.SEED}:{salt}:{k}".encode()).hexdigest())


def lexicons() -> tuple[dict[tuple[str, str], set[str]], dict[str, list[str]]]:
    """(B2B lexicon v3 aliases by (category, canonical), headphone lexicon)."""
    sys.path.insert(0, str(C.HARNESS))
    import common12

    _p, aliases, _cs, _sha = common12.lexicon_v3()
    return aliases, common12.brands005().HEADPHONE_LEXICON


def lexicon_sha() -> str:
    sys.path.insert(0, str(C.HARNESS))
    import common12

    return common12.lexicon_v3()[3]


def all_names() -> set[str]:
    b2b, hp = lexicons()
    names = set()
    for (_cat, canon), al in b2b.items():
        names |= {canon, *al}
    for canon, al in hp.items():
        names |= {canon, *al}
    return {n.strip().lower() for n in names if n and len(n.strip()) >= 4}


def alias_regex(names: set[str]) -> re.Pattern:
    alts = sorted((re.escape(n) for n in names), key=len, reverse=True)
    return re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(alts) + r")(?![A-Za-z0-9])",
                      re.IGNORECASE)


def scan_text(rx: re.Pattern, text: str, where: str, hits: list, allowed: Counter) -> None:
    for m in rx.finditer(text.replace("_", " ")):
        t = m.group(0).lower()
        if t in SCAN_ALLOW:
            allowed[t] += 1
        else:
            hits.append((where, m.group(0)))
    for m in DOMAIN_RX.finditer(text):
        hits.append((where, f"domain pattern {m.group(0)!r}"))
    for m in COPY_RX.finditer(text):
        hits.append((where, f"copy rule {m.group(0)!r}"))


def value_scan(frames: dict[str, pd.DataFrame], texts: dict[str, str]) -> dict:
    rx = alias_regex(all_names())
    hits: list = []
    allowed: Counter = Counter()
    for name, df in frames.items():
        for col in df.columns:
            vals = {str(v) for v in df[col].dropna().unique()}
            for v in vals:
                scan_text(rx, v, f"{name}.{col}={v!r}", hits, allowed)
        scan_text(rx, " ".join(df.columns), f"{name} header", hits, allowed)
    for name, text in texts.items():
        scan_text(rx, text, name, hits, allowed)
    return {"hits": hits, "allowed": dict(allowed)}


def file_scan(paths: list[Path]) -> dict:
    return value_scan({}, {p.name: p.read_text() for p in paths})


# ------------------------------------------------------------------ frames


def load_rows() -> list[dict]:
    res = json.loads((C.RESULTS / "model.json").read_text())
    if res.get("mode") != "confirmatory":
        raise SystemExit("results/model.json is not the confirmatory run")
    rows = C.read_jsonl(C.INTERIM / "main" / "answers.jsonl")
    if len(rows) != N_ANSWERS:
        raise SystemExit(f"frame has {len(rows)} answers; the article reports {N_ANSWERS}")
    if sum(len(set(r["dom"])) for r in rows) != 14508:
        raise SystemExit("cited-site count does not match the article's 14,508")
    return rows


def item_codes(rows: list[dict]) -> dict[str, str]:
    out = {}
    for panel, prefix in (("b2b_new", "q"), ("consumer", "h")):
        items = {r["item_id"] for r in rows if r["panel"] == panel}
        out.update({i: f"{prefix}_{k:02d}" for k, i in enumerate(seeded(items, "item"), 1)})
    return out


def vendor_codes() -> dict[tuple[str, str], str]:
    b2b, hp = lexicons()
    canon_b2b = {c.lower() for (_cat, c) in b2b}
    canon_hp = {c.lower() for c in hp}
    codes = {("b2b_new", k): f"v{n:03d}" for n, k in enumerate(seeded(canon_b2b, "vendor"), 1)}
    codes.update({("consumer", k): f"h{n:02d}"
                  for n, k in enumerate(seeded(canon_hp, "headphone"), 1)})
    return codes


def flag(x) -> int | None:
    return None if x is None else int(bool(x))


def build_frames(rows: list[dict]) -> tuple[pd.DataFrame, pd.DataFrame]:
    items, vcodes = item_codes(rows), vendor_codes()
    rows = sorted(rows, key=lambda r: (r["panel"] != "b2b_new", ARM_ORDER.index(r["arm"]),
                                       items[r["item_id"]], r["wave"]))
    ans, men = [], []
    for k, r in enumerate(rows, 1):
        rid = f"r{k:05d}"
        arm = r["arm"]
        part_c = arm in C.PART_C_ARMS
        analyzed = part_c and r["item_id"] not in PART_C_DROPPED
        has_target = analyzed and bool(r.get("target_class"))
        cats = r["cats"]
        ans.append({
            "run_id": rid, "panel": PANEL[r["panel"]], "part": r["part"], "arm": arm,
            "platform": PLATFORM.get(arm, "claude_api"),
            "search": SEARCH.get(arm, "supplied_pages"), "pages": PAGES.get(arm),
            "model": r["model"], "item_id": items[r["item_id"]], "category": r["category"],
            "intent": r["intent"] if r["panel"] == "b2b_new" else None,
            "wave": r["wave"], "run_date": r["run_date"],
            "usable": flag(r["usable"]), "empty": flag(r["empty"]),
            "refusal": flag(r["refusal"]), "judge_ok": flag(r["judge_ok"]),
            "part_c_analyzed": flag(analyzed) if part_c else None,
            "n_searches": r["n_searches"],
            "retrieved_list_present": flag(r["retrieved_present"]),
            "n_vendors": len(r["M"]), "n_shortlisted": len(r["R"]),
            "n_top_choice": sum(v == "top_choice" for v in cats.values()),
            "n_cautioned": sum(v == "cautioned_against" for v in cats.values()),
            "n_names_all": len(r["M_all"]), "n_shortlisted_all": len(r["R_all"]),
            "n_cited_urls": r["n_cited_urls"], "n_retrieved_urls": r["n_retrieved_urls"],
            "n_cited_sites": len(r["dom"]), "n_cited_vendor_sites": len(r["vendor"]),
            "n_cited_third_party_sites": len(r["third"]),
            "n_cited_third_party_broad": len(r["third_broad"]),
            "n_cited_third_party_named": len(r["third_named"]),
            "n_retrieved_sites": len(r["ret"]), "n_retrieved_vendor_sites": len(r["retv"]),
            "n_retrieved_third_party_sites": len(r["ret3"]),
            "n_retrieved_third_party_broad": len(r["ret3_broad"]),
            "n_retrieved_third_party_named": len(r["ret3_named"]),
            "n_pages_supplied": r["n_docs"], "n_page_citations": r["n_doc_citations"],
            "n_outside_links": r["n_outside_links"],
            "target_class": r["target_class"] if has_target else None,
            "target_shortlisted": flag(r["target_in_R"]) if has_target else None,
            "label_shortlisted": flag(r["label_in_R"]) if has_target else None,
        })
        for key, status in sorted(cats.items(), key=lambda kv: vcodes[(r["panel"], kv[0])]):
            men.append({"run_id": rid, "vendor_code": vcodes[(r["panel"], key)],
                        "status": status})
    answers = pd.DataFrame(ans)
    for c in ("part_c_analyzed", "retrieved_list_present", "target_shortlisted",
              "label_shortlisted"):
        answers[c] = answers[c].astype("Int64")
    return answers, pd.DataFrame(men)


def check_frames(answers: pd.DataFrame, mentions: pd.DataFrame) -> dict:
    """The article's numbers, recomputed from the public frames."""
    a = answers
    want = {("b2b", "dfs_chatgpt"): 240, ("b2b", "dfs_gemini"): 239,
            ("b2b", "opus55_plain"): 240, ("b2b", "opus55_nosearch"): 240,
            ("b2b", "openai_search"): 240, ("b2b", "openai_nosearch"): 240,
            ("b2b", "c_none"): 240, ("b2b", "c_set_a"): 232, ("b2b", "c_set_b"): 232,
            ("b2b", "c_set_a_redacted"): 224, ("b2b", "c_set_a_nameonly"): 224,
            ("headphones", "dfs_chatgpt"): 234, ("headphones", "dfs_gemini"): 234,
            ("headphones", "opus55_plain"): 240}
    got = a.groupby(["panel", "arm"]).size().to_dict()
    if got != want:
        raise SystemExit(f"arm counts differ from the article: {got}")
    t = a[a["target_class"].notna()]
    table = {}
    for cls in ("well_known", "lesser_known"):
        s = t[t["target_class"] == cls]
        table[cls] = [round(float(s[s["arm"] == arm][col].mean()), 2) for arm, col in (
            ("c_none", "target_shortlisted"), ("c_set_a", "target_shortlisted"),
            ("c_set_a_redacted", "target_shortlisted"),
            ("c_set_a_nameonly", "target_shortlisted"),
            ("c_set_a_nameonly", "label_shortlisted"))]
    if table != {"well_known": [0.96, 0.54, 0.04, 0.0, 0.38],
                 "lesser_known": [0.03, 0.07, 0.0, 0.0, 0.0]}:
        raise SystemExit(f"Part C target table differs from the article: {table}")
    sl = mentions[mentions["status"].isin(C.REC)].groupby("run_id").size()
    if not (a.set_index("run_id")["n_shortlisted"].reindex(sl.index) == sl).all():
        raise SystemExit("mentions shortlist does not match n_shortlisted")
    if len(mentions) != int(a["n_vendors"].sum()):
        raise SystemExit("mention rows do not match n_vendors")
    return table


# --------------------------------------------------------------- datasheets


def common_notes(answers: pd.DataFrame) -> list[str]:
    pin = json.loads(C.JUDGE_PIN.read_text())
    b2b = answers[answers["panel"] == "b2b"]
    dates = sorted(answers.loc[answers["part"] != "C", "run_date"].unique())
    c_dates = sorted(answers.loc[answers["part"] == "C", "run_date"].unique())
    return [
        (f"Pre-registered: spec frozen at commit {SPEC_COMMIT} (2026-12-01; "
        f"experiments/{STUDY}/spec.md). Changes made after the freeze are listed in the "
        "spec's section 'Deviations from the frozen spec'."),
        ("Questions. 40 B2B software buying questions, two for each of 20 software "
        "categories; in each pair one asks for a shortlist and one asks for help evaluating "
        "options. No question names a vendor. 40 consumer headphone questions were asked on "
        "ChatGPT, Gemini and the Claude API as a check that the source result holds outside "
        "B2B software. Question text is not published."),
        ("Parts A and B. ChatGPT and Gemini were asked through DataForSEO's LLM scraper from a "
        "US location; only Gemini answers from its Gemini 4 model count (model value "
        "'4 Hydrogen'), and one B2B question run never got one, so Gemini has 239 B2B "
        "answers. The Claude API (Opus 5.5) was asked with its web search tool on "
        "(opus55_plain) and off (opus55_nosearch); the OpenAI API (gpt-5.6-terra) with "
        "search on and off. Each question ran six times on each arm, from "
        f"{dates[0]} to {dates[-1]}. One headphone question is longer than DataForSEO "
        "accepts, so ChatGPT and Gemini have 39 headphone questions (234 answers each)."),
        ("Run dates. A DataForSEO run date is the scraper's timestamp in UTC, so evening runs "
        "in the US can carry the next day's date; a Claude API or OpenAI API run date is "
        "the date our collector recorded."),
        ("Part C (Claude API, search off, run on "
        f"{', '.join(c_dates)}). For 29 B2B questions we built two sets of web pages from "
        "two of Claude's own earlier answers to that question: up to 10 pages each, the "
        "pages it had cited or read. The two sets share no pages. Each question was asked "
        "eight times with each input: no pages (c_none), set A (c_set_a), set B (c_set_b), "
        "set A with one vendor's name and domain replaced by a neutral label and every "
        "sentence about it removed (c_set_a_redacted, pages = set_a_vendor_removed), and "
        "set A with only that vendor's name and domain replaced by the neutral label "
        "(c_set_a_nameonly, pages = set_a_name_only). The removed vendor, the target, was "
        "picked at random for each question before the other inputs ran. A person read 30 "
        "of the edited documents and found no clue left that would identify the target. "
        "Thirty questions were asked with no pages; one of them is not among the 29 because "
        "its page sets covered too little of Claude's earlier answers, so its 8 no-pages "
        "answers have part_c_analyzed = 0."),
        ("Targets. Well-known: shortlisted with no pages in at least 6 of 8 answers. "
        "Lesser-known: named in set A, but shortlisted with no pages in at most 2 of 8. One "
        "of the 29 questions had no eligible target, which leaves 28 targets (14 of each "
        "class); that question's rows have a blank target_class. The target's identity is "
        "not released."),
        ("Shortlist. The vendors counted are those on the frozen B2B vendor list used by "
        f"experiment 010 (lexicon v3, sha256 {lexicon_sha()}) and, for headphones, "
        "experiment 005's frozen headphone list. The Spyglasses production classifier, "
        f"pinned (harness/judge_pin.json: sha256 {pin['sha256']}, Spyglasses commit "
        f"{pin['commit'][:7]}, model {pin['model']}, reasoning effort "
        f"{pin['reasoningEffort']}), labeled each vendor named in an answer as a top choice, "
        "one of many, a generic mention, or cautioned against. A vendor is shortlisted when "
        "it is a top choice or one of many. A second pass on 10% of answers agreed with the "
        "first 95% of the time."),
        ("Vendor or third party. Each cited or retrieved site counts as a vendor when the "
        "company's own site markets a product for that category's job; everything else "
        "(publishers, review and comparison sites, retailers, government bodies and so on) "
        "is third party. Because some calls are hard, the counts are also given under two "
        "other labelings: one that counts tools for a neighboring job as vendors (_broad) "
        "and one that counts a site as a vendor only when the answers name that company "
        "(_named). The study reports a conclusion only if it holds under all three."),
        ("Why three labelings. The plan required a person to check the vendor labels on a "
        "held-back sample of 100 domains, with precision and recall of 0.90. That check could "
        "not work as designed: a person labeling blind cannot apply a rule that depends on the "
        "answers. Four samples were drawn while the definition was fixed; under the final "
        "definition the check reached precision 0.94 and recall 0.86. The plan's gate was "
        "replaced by the three-labeling rule above. The spec's deviations 3 to 5 have the "
        "full record."),
        (f"Usable answers: {int(answers['usable'].sum()):,} of {len(answers):,}; none was "
        f"empty or a refusal. B2B answers: {len(b2b):,}."),
        ("Not released: question text, answer text, the supplied pages, URLs, domains, vendor "
        "names, search queries and the target's identity. Site counts are released, but not "
        "which sites, so source repeat rates cannot be recomputed from these files; shortlist "
        "repeat rates can, from the mentions file."),
    ]


def write_datasheets(answers: pd.DataFrame, mentions: pd.DataFrame) -> dict[str, dict]:
    notes = common_notes(answers)
    n_by = answers.groupby("panel").size().to_dict()
    paths = {}
    paths["answers"] = release_dataset(
        answers, ANSWER_COLUMNS, PUBLIC,
        Datasheet(
            title="When AI sources change: answers on ChatGPT, Gemini, the Claude API and "
                  "the OpenAI API",
            dataset_slug=ANSWERS_SLUG, study=STUDY, unit="answers",
            notes=[
                (f"One row per answer evaluated in this study ({len(answers):,}): "
                f"{n_by['b2b']:,} answers to the 40 B2B questions and {n_by['headphones']} "
                "answers to the 40 headphone questions. The per-vendor rows are in "
                f"{MENTIONS_SLUG}.csv (join on run_id)."),
                *notes,
            ],
        ),
    )
    paths["mentions"] = release_dataset(
        mentions, MENTION_COLUMNS, PUBLIC,
        Datasheet(
            title="When AI sources change: each listed vendor in each answer",
            dataset_slug=MENTIONS_SLUG, study=STUDY, unit="vendor mentions",
            notes=[
                (f"One row per vendor on the frozen vendor lists named in an answer evaluated "
                f"in this study ({len(mentions):,} rows from "
                f"{mentions['run_id'].nunique():,} answers; answers that name no listed "
                f"vendor have no rows). Join to {ANSWERS_SLUG}.csv on run_id."),
                ("Vendor codes. One code is one vendor everywhere in this file. Codes were "
                "assigned in a seeded order over the whole frozen vendor lists, not in order "
                "of appearance. They are not the codes of experiment 010's release. No "
                "mapping to names is published."),
                ("Shortlist repeat rate. For each pair of answers to the same question, the "
                "places held by vendors on both shortlists are 2 x (vendors shortlisted in "
                "both), out of (size of one shortlist + size of the other). The study adds up "
                "both numbers over all pairs, then divides. Which pairs each comparison uses "
                "is described in the spec."),
                *notes,
            ],
        ),
    )
    return paths


def main() -> None:
    check_phase()
    rows = load_rows()
    answers, mentions = build_frames(rows)
    table = check_frames(answers, mentions)
    pre = value_scan({"answers": answers, "mentions": mentions},
                     {"answer columns": "\n".join(c.description for c in ANSWER_COLUMNS),
                      "mention columns": "\n".join(c.description for c in MENTION_COLUMNS),
                      "notes": "\n".join(common_notes(answers))})
    if pre["hits"]:
        raise SystemExit(f"release scan hits, nothing written: {pre['hits'][:20]}")
    paths = write_datasheets(answers, mentions)
    written = [p for d in paths.values() for p in d.values()]
    post = file_scan(written)
    if post["hits"]:
        for p in written:
            p.unlink()
        raise SystemExit(f"written files failed the scan and were deleted: {post['hits'][:20]}")
    print(f"answers: {len(answers):,} rows; mentions: {len(mentions):,} rows")
    print(f"Part C target table (well-known, lesser-known): {table}")
    print(f"alias scan before writing: 0 hits; allowed {pre['allowed']}")
    print(f"alias, domain and copy scan of written files: 0 hits; allowed {post['allowed']}")
    for p in written:
        print(f"wrote {p.relative_to(C.REPO)}")


if __name__ == "__main__":
    main()
