"""Experiment 012 pilot report: aggregates only -> results/pilot_report.md.

Reads the pilot ledgers, response files, the judged answers and the Part C
document summary, all under the gitignored ``data/raw/pilot/``. Writes brand
codes and aggregates only: no prompt text, answer text, brand names or URLs.
Dice retentions on 5 prompts are mechanics checks, not findings.

Usage: uv run python experiments/012-source-churn-vs-shortlist/harness/pilot_report.py
"""

from __future__ import annotations

import itertools
import json
import statistics as st
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import answers12 as A  # noqa: E402
import common12 as c  # noqa: E402
import spend  # noqa: E402

OUT = c.RESULTS / "pilot_report.md"

#: Hand-written reading of the pilot (2026-12-01). The numbers quoted here are
#: the ones in the generated tables above it, plus a few one-off checks named
#: where they appear.
NARRATIVE = """## 7. Problems, deviations and surprises

1. **Gemini (DataForSEO) now serves two models.** 12 of 15 answers report `4 Hydrogen` and 3
   report `3.5 Flash-Lite`, interleaved within the same minute, so this is per-request routing,
   not a dated switch. Experiment 010's Gemini responses reported `3.5 Flash-Lite` on 439 of 440
   tasks (only the `model` field of 010's raw files was read for this check). Audit F's rule
   ("a mid-study change means analyzing each model separately") does not cover a standing mix.
   Gemini also returned no `sources[]` on 6 of 15 answers (4 of 12 on 4 Hydrogen, 2 of 3 on
   Flash-Lite), against 25 of 280 in exploration. Gemini returned no `google.com/search`
   shopping-card links in this pilot; the exclusion stays in the code.
2. **The OpenAI API route cites almost only vendor sites.** `openai_search` cites 5.5 domains per
   answer, 0.1 of them third party by the automatic map; its retrieved list is long in URLs (54 per
   answer) but short in third-party domains (1.3). H3b uses the shortlist only, so it is
   unaffected, but no source-side metric is usable on this route.
3. **Claude searches little at effort medium.** `opus55_plain` ran 1.5 searches per answer and
   retrieved 13.8 URLs (minimum 9), enough for Part C's 10 target pages per set, with about 8 cited.
4. **ChatGPT retrieved lists came back on every task** (`search_results` and `fan_out_queries` on
   15/15, model `gpt-6` throughout).
5. **Part C pages are long.** Median 11,900 tokens, 90th percentile 24,100. The pilot's 6,000-token
   cap truncated 87% of pages and kept 42% of page tokens. A cap cuts from the end, so on list
   articles it favors vendors listed early. This is the main input to the cap decision below.
6. **Fetching was easy.** 79 of 86 pages (92%) came over plain HTTP; 7 needed the fallback (four
   403s, two short or script-rendered pages, one connection error) and Firecrawl fetched all 7 for
   7 credits. No PDFs were among the targets. Audit H passed on 5 of 5 prompts with 9 or 10
   documents per set.
7. **Claude uses the documents heavily and never reaches outside them.** Every document-arm answer
   (80 of 80) carried document citations (about 28 spans per `set_a` answer, 72% of supplied
   documents cited); no answer wrote a URL from memory, claimed a search, refused or came back
   empty. Shortlists were shorter with documents (5.6 to 7.3 brands) than without (8.7 in `none`),
   and no `set_a` shortlist vendor was missing from the supplied documents (H9 mechanics 0.00).
8. **H_pos_C's overlap half misses as specified.** `set_a` x `set_b` cited-domain overlap is 0.34
   against the spec's "below 0.30" (cited URLs 0.22). The cause is the sets themselves: the two
   Claude runs with the lowest third-party overlap still share pages, so the supplied set A and
   set B share 26% of URLs and 36% of domains (one-off check over the five document sets). See the
   open decision on disjoint sets.
9. **Redaction bites.** The target's shortlist rate (mechanics only, 5 targets x 4 runs) was 45%
   in `set_a`, 5% in `set_a_redacted` and 0% in `set_a_nameonly`, against 60% with no documents.
   Name-only replacement removed the target as completely as sentence removal on these 5 prompts.
   Audit G's rule check passed on all 5 (zero names, aliases or domains left); one prompt's set A
   held a page on the target's own domain, which the redaction keeps (labeled, names removed).
   The human read of the redacted documents is in `data/raw/pilot/audit_g_review.md`, not done yet.
10. **Search-off answers make no false search claims.** The Audit A regex found none, and a looser
    scan found only product-feature uses of the word "search". A few search-off answers disclaim
    live access (2 of 15 on Claude, 3 of 15 on OpenAI) or advise checking current pricing.
11. **`c_none` and `opus55_nosearch` are the same request** (Claude, search off, no documents). The
    sanity contrast between them gives 0.84 within vs 0.86 across, as it should.
12. **Prompt caching works in batches when staged.** Run 1 of each document set wrote about 47,500
    tokens to the 1-hour cache ($0.22 per call); runs 2 to 4, submitted after run 1 was collected,
    read it ($0.033 per call). Submitting all four runs in one batch risks four cold writes, which
    cost more than no caching at all.
13. **Harness deviations, all in 012 code (no 008/009/010 file changed; no shared module changed).**
    The DataForSEO and OpenAI pilot runs were submitted back to back, not on the spec's 09:00 /
    21:00 schedule. The guard's prior for Part C document arms was lowered from $0.60 to the
    measured $0.50 realtime ($0.25 batch) after run 1, so runs 2 to 4 could pass the pilot guard;
    the $25 pilot cap itself was not changed. One judge call failed to parse (Gemini answer) and
    succeeded on retry. trafilatura 2.0.0 and pypdf 5.4.0 run in an ephemeral `uv run --with`
    environment and are not project dependencies yet.
14. **Panels.** `b2b_new`: 40 prompts, one (an evaluate-intent item) regenerated twice to clear a
    near-duplicate of a 009 prompt; the final maximum token Jaccard against 009's 40 is 0.56
    (rule: 0.60), within the new 40 0.47. Generator cost $0.06. `consumer`: 40 of 140
    non-duplicate headphone prompts, but **29 of the 40 were in the exploration's 95-prompt
    headphone panel** (10 in 010's exploration split).
15. **Tests.** `uv run pytest`: the new 012 tests pass; one pre-existing failure,
    `test_exp009_arms.py::test_extracted_prod_prompt_matches_spyglasses_source_byte_for_byte`,
    compares against the spyglasses main checkout, which is on a feature branch. Not caused by 012.

## 8. Open decisions for Jim at go/no-go

1. **Judge.** Settled: the production judge is `gpt-6-luna`, effort `none` (Vercel production
   value, Jim 2026-12-01), at spyglasses `bb89c11a9`; `harness/judge_pin.json` records the commit,
   file hashes and SDK versions. The judge code differs from 010's pin, so the seeded 10% 010
   bridge (Decision 4) is still owed before freeze. Judge cost is about $0.0007 per answer.
2. **Per-document cap.** 6,000 tokens truncates 87% of pages. Recommendation: **12,000** (half of
   pages whole, 73% of page tokens kept; Part C document arms about $64 instead of $43 on the
   section 6 model, total still well under $175). 8,000 is the middle option.
3. **Firecrawl.** Works as the fallback: 8% of pages, one credit each, no PDFs seen. At that rate
   600 pages need about 50 credits against the 10,000 cap. Keep it.
4. **H1 on ChatGPT (retrieved lists).** Viable today (15/15). Coverage has been intermittent in
   the past, so the spec needs a rule before freeze, for example: a ChatGPT answer without
   `search_results` drops out of H1's retrieved contrast, and if fewer than 4 of 6 runs per prompt
   have one, ChatGPT's H1 is reported as not tested.
5. **Gemini's model mix.** Decide whether Gemini stays in Part A as a mixed route (record the
   model per answer and add a per-model robustness check) or is analyzed only on the majority
   model. Its no-source rate (6/15) also thins its cited sets.
6. **H_pos_C, disjoint sets.** Either exclude pages common to both runs from set B (and backfill
   from set B's run), so the swap is a real swap, or redefine the check on cited URLs. As built, the
   supplied sets share 26% of URLs and the domain-overlap check fails at 0.34.
7. **Manipulation check definition.** With no search tool, 100% of API citations point to
   supplied documents by construction. Proposed definition: document citations over all pointed-to
   sources (document citations plus URLs written from memory), as computed here (1.00).
8. **`set_a_nameonly`.** Keep it as the robustness form (+120 calls, about $10)? It matched sentence
   removal on these 5 prompts.
9. **`none` arm vs Part B search-off.** Same request. Keep both (cleanest: `none` runs in Part C's
   batches on Part C's prompts) or reuse Part B's search-off answers for the 30 Part C prompts.
10. **Lesser-known targets.** As specified (named in set A, in the `none` shortlist at most 1 of 4),
    every prompt had candidates (5 to 13), but such a vendor may never be shortlisted even with
    documents, which floors H6 at zero for it. Consider adding "in the `set_a` shortlist at least
    once" as an eligibility rule; that needs set A run before targets are fixed, which changes the
    spec's order.
11. **Target's own pages in set A.** Keep them redacted (as now) or drop them from
    `set_a_redacted`? A vendor's own page can identify it without its name; Audit G's human read
    should look at that page first.
12. **Consumer panel overlap.** 29 of the 40 sampled headphone prompts were used in exploration.
    Resample from the 45 non-duplicate headphone prompts exploration did not use (40 of 45), or
    accept the overlap because the consumer panel is generalization only.
13. **Part C framing.** Documents first, then the unchanged prompt; no system prompt and no
    instruction to rely on the documents. Confirm this is the intended "natural behavior" framing.
14. **Schedule and batching.** Part A and B arms in the same batch and day (spec), and Part C's
    staged batches (run 1, then runs 2 to 4 within the hour) for the cache. Confirm.
15. **Dependencies.** Add trafilatura and pypdf to a dependency group in `pyproject.toml` at freeze
    (they currently run through `uv run --with`, pinned in the harness README).
"""
SUMMARY = c.PILOT / "docsets" / "summary.json"
PART_ORDER = ["dfs_chatgpt", "dfs_gemini", "opus55_plain", "opus55_nosearch", "openai_search",
              "openai_nosearch", "c_none", "c_set_a", "c_set_b", "c_set_a_redacted",
              "c_set_a_nameonly"]
LEDGER_OF = {"dfs_chatgpt": "ledger_chatgpt", "dfs_gemini": "ledger_gemini"}


def f2(x, nd=2):
    return "n/a" if x is None else f"{x:.{nd}f}"


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def pct(n, d):
    return f"{n}/{d}" + (f" ({100 * n / d:.0f}%)" if d else "")


def ledger_rows() -> dict[str, list[dict]]:
    """arm -> latest ledger records (every route)."""
    out = defaultdict(list)
    for plat in ("chatgpt", "gemini"):
        for r in c.latest_records(c.PILOT / f"ledger_{plat}.jsonl").values():
            out[f"dfs_{plat}"].append(r)
    for r in c.latest_records(c.PILOT / "ledger_openai.jsonl").values():
        out[r["arm"]].append(r)
    for f in sorted(c.PILOT.glob("ledger_claude_*.jsonl")):
        for r in c.latest_records(f).values():
            out[r["arm"]].append(r)
    return out


def within(rows, key, arm, items=None):
    g = defaultdict(list)
    for r in rows:
        if r["arm"] == arm and (items is None or r["item_id"] in items):
            g[r["item_id"]].append(r)
    pairs = [(x["S"][key], y["S"][key]) for grp in g.values()
             for x, y in itertools.combinations(grp, 2)]
    return c.pooled_dice(pairs), len(pairs)


def cross(rows, key, arm_a, arm_b):
    g = defaultdict(lambda: defaultdict(list))
    for r in rows:
        g[r["item_id"]][r["arm"]].append(r)
    pairs = [(x["S"][key], y["S"][key]) for d in g.values() for x in d[arm_a] for y in d[arm_b]]
    return c.pooled_dice(pairs), len(pairs)


def between(rows, key, arm):
    rs = [r for r in rows if r["arm"] == arm]
    pairs = [(x["S"][key], y["S"][key]) for x, y in itertools.combinations(rs, 2)
             if x["item_id"] != y["item_id"]]
    return c.pooled_dice(pairs), len(pairs)


def main() -> None:
    led = ledger_rows()
    rows = A.frame(require_judged=False)
    judged_ok = [r for r in rows if r["judge_ok"]]
    usable = [r for r in judged_ok if not r["empty"] and not r["refusal"]]
    by_arm = defaultdict(list)
    for r in usable:
        by_arm[r["arm"]].append(r)
    routes = spend.by_route()
    summary = json.loads(SUMMARY.read_text()) if SUMMARY.exists() else None
    md: list[str] = []
    add = md.append

    add("# Experiment 012 pilot report")
    add("")
    add("Pilot of spec §8 step 2: 5 prompts on every route and arm, run 2026-12-01. "
        "Generated by `harness/pilot_report.py` from the pilot ledgers (gitignored "
        "`data/raw/pilot/`). Aggregates and brand codes only. **Every retention below is a "
        "mechanics check on 5 prompts, not a finding.** Nothing here is confirmatory, and the "
        "spec is not frozen.")
    add("")
    add("Pilot prompts: 5 of experiment 009's 40 exploration-era prompts (seed 20261201, five "
        "categories, 3 evaluate and 2 shortlist), already excluded from the confirmatory test. "
        "Item ids are in `data/raw/pilot/pilot_items.json`.")
    add("")

    # ---------------------------------------------------------------- 1 calls and cost
    add("## 1. Calls, success, cost, tokens, models")
    add("")
    add("| Arm | Part | Route | Calls | Collected | Failed | Cost, total | Cost per call | "
        "Input tokens (mean) | Output tokens (mean) | Searches per call | Models reported |")
    add("|---|---|---|---|---|---|---|---|---|---|---|---|")
    route_of = {"dfs_chatgpt": "DataForSEO task API", "dfs_gemini": "DataForSEO task API",
                "openai_search": "OpenAI Responses API", "openai_nosearch": "OpenAI Responses API"}
    per_call = {}
    for arm in PART_ORDER:
        recs = led.get(arm, [])
        if not recs:
            continue
        col = [r for r in recs if r.get("status") == "collected"]
        fail = [r for r in recs if r.get("status") == "failed"]
        if arm.startswith("dfs_"):
            cost = sum(float(r.get("cost") or 0) for r in recs)
            ins = outs = srch = None
            srch = mean([len(json.loads(Path(r["result_path"]).read_text()).get("fan_out_queries")
                             or []) for r in col])
        else:
            cost = sum(float(r.get("cost_usd") or 0) for r in col)
            u = [r.get("usage") or {} for r in col]
            if arm.startswith("openai"):
                ins = mean([x.get("input_tokens") for x in u])
                outs = mean([x.get("output_tokens") for x in u])
                srch = mean([r.get("n_search_calls") for r in col])
            else:
                ins = mean([(x.get("input_tokens") or 0) + (x.get("cache_read_input_tokens") or 0)
                            + (x.get("cache_creation_input_tokens") or 0) for x in u])
                outs = mean([x.get("output_tokens") for x in u])
                srch = mean([r.get("n_searches") for r in col])
        models = Counter(r.get("model") for r in col)
        pc = cost / len(col) if col else None
        per_call[arm] = pc
        add(f"| `{arm}` | {A.PART[arm]} | {route_of.get(arm, 'Anthropic Batches API')} | "
            f"{len(recs)} | {len(col)} | {len(fail)} | ${cost:.3f} | "
            f"{'$' + f2(pc, 4) if pc is not None else 'n/a'} | "
            f"{f2(ins, 0) if ins is not None else 'n/a'} | {f2(outs, 0) if outs is not None else 'n/a'} | "
            f"{f2(srch, 1) if srch is not None else 'n/a'} | "
            f"{', '.join(f'{m} ({n})' for m, n in models.most_common())} |")
    add("")
    add("DataForSEO searches per call = fan-out queries returned (ChatGPT) or 0 (Gemini returns "
        "none). Claude token means include cache reads and writes. Claude costs are batch prices "
        "(50% off tokens; $0.01 per search undiscounted); OpenAI costs are standard-tier "
        "`gpt-5.6-terra` prices ($2.00 input, $0.20 cached input, $12.00 output per 1M; $10 per "
        "1,000 `web_search_call` items, every item counted, so search cost is an upper bound).")
    add("")

    # spend table
    add("### Spend by route (reconciles with the ledgers)")
    add("")
    add("| Route | Calls | USD |")
    add("|---|---|---|")
    groups = defaultdict(lambda: [0, 0.0])
    for k, v in routes.items():
        g = k.split(":")[0]
        if k == "anthropic:b2b_new_generator":
            g = "anthropic (b2b_new generator, Haiku)"
        groups[g][0] += v["calls"]
        groups[g][1] += v["usd"]
    for g, (n, usd) in sorted(groups.items()):
        add(f"| {g} | {n} | ${usd:.2f} |")
    tot = sum(v["usd"] for v in routes.values())
    pend = sum(v["pending"] for v in routes.values())
    add(f"| **Total** | {sum(v['calls'] for v in routes.values())} | **${tot:.2f}** |")
    add("")
    add(f"Pilot cap $25.00; spent ${tot:.2f}" + (f" (plus ${pend:.2f} prior on pending calls)"
                                                if pend else "") +
        f". Firecrawl: {spend.firecrawl_credits()} credits of the 500-credit pilot cap.")
    add("")

    # ---------------------------------------------------------------- 2 coverage
    add("## 2. Coverage of the citation and retrieval fields")
    add("")
    add("| Arm | Answers | With a cited source | Cited URLs (mean) | Retrieved list present | "
        "Retrieved URLs (mean, min) | Other |")
    add("|---|---|---|---|---|---|---|")
    for arm in ("dfs_chatgpt", "dfs_gemini", "opus55_plain", "openai_search"):
        ans = [r["src"] for r in rows if r["arm"] == arm]
        if not ans:
            continue
        n = len(ans)
        cited = [len(a["cited_urls"]) for a in ans]
        ret = [len(a["retrieved_urls"]) for a in ans]
        other = ""
        if arm == "dfs_chatgpt":
            fo = sum(a["has_fan_out"] for a in ans)
            other = f"fan_out_queries present {pct(fo, n)}"
        if arm == "dfs_gemini":
            g_links = sum(1 for a in ans for u in a["all_links"]
                          if c.registered_domain(u) in c.EXCLUDE_DOMAINS)
            g_src = sum(1 for a in ans for u in a["cited_urls"]
                        if c.registered_domain(u) in c.EXCLUDE_DOMAINS)
            n_with = sum(any(c.registered_domain(u) in c.EXCLUDE_DOMAINS
                             for u in a["all_links"] + a["cited_urls"]) for a in ans)
            other = (f"google.com links (non-source, removed): {g_links} in answer text, "
                     f"{g_src} in sources[], {n_with} answers")
        if arm == "opus55_plain":
            other = f"searches per answer {f2(mean([a['n_searches'] for a in ans]), 1)}"
        add(f"| `{arm}` | {n} | {pct(sum(x > 0 for x in cited), n)} | {f2(mean(cited), 1)} | "
            f"{pct(sum(x > 0 for x in ret), n)} | {f2(mean(ret), 1)}, {min(ret) if ret else 'n/a'} | "
            f"{other} |")
    add("")
    cg = [r["src"] for r in rows if r["arm"] == "dfs_chatgpt"]
    n_sr = sum(a["has_search_results"] for a in cg)
    add(f"**H1's ChatGPT test (retrieved lists).** `search_results` came back on {pct(n_sr, len(cg))} "
        "ChatGPT answers in this pilot (one afternoon). The skill notes coverage is intermittent "
        "(empty on every task on 2026-09-01, full on 2026-11-23). "
        + ("It is viable today, but a run of empty days during Part A would remove ChatGPT from H1; "
           "the spec needs a rule for that (see open decisions)." if cg and n_sr == len(cg) else
           "Coverage was partial, so H1's ChatGPT arm is at risk; see open decisions."))
    add("")

    # ---------------------------------------------------------------- 3 audits A, F
    add("## 3. Audit A (refusals, empty, search flags) and Audit F (models)")
    add("")
    add("| Arm | Answers | Empty | Refusal | Judge failed | Stopped at max_tokens | "
        "Search-on, no search | Search-off, claims a search | Search-off, contains links |")
    add("|---|---|---|---|---|---|---|---|---|")
    for arm in PART_ORDER:
        rs = [r for r in rows if r["arm"] == arm]
        if not rs:
            continue
        n = len(rs)
        empty = sum(r["empty"] for r in rs)
        refusal = sum(r["refusal"] for r in rs)
        jfail = sum(not r["judge_ok"] for r in rs)
        maxtok = sum(r["src"].get("stop_reason") == "max_tokens" for r in rs)
        on_ns = (sum((r["src"].get("n_searches") or 0) == 0 and not r["src"]["cited_urls"]
                     for r in rs) if arm in A.SEARCH_ON else None)
        off_claim = (sum(bool(A.SEARCH_CLAIM.search(r["src"]["answer"])) for r in rs)
                     if arm in A.SEARCH_OFF or arm.startswith("c_set") else None)
        off_links = (sum(bool(r["src"]["all_links"]) for r in rs)
                     if arm in A.SEARCH_OFF or arm.startswith("c_set") else None)
        add(f"| `{arm}` | {n} | {empty} | {refusal} | {jfail} | {maxtok} | "
            f"{'n/a' if on_ns is None else on_ns} | {'n/a' if off_claim is None else off_claim} | "
            f"{'n/a' if off_links is None else off_links} |")
    add("")
    add("Search-on, no search: no search call and no cited source (DataForSEO: no fan-out query "
        "and no source). Search-off claim: a regex for first-person search or browsing language "
        "(`answers12.SEARCH_CLAIM`); every hit is listed for reading in "
        "`data/raw/pilot/audit_a_flags.jsonl`. Document arms are scanned too, since a claim to "
        "have searched is wrong there as well.")
    add("")
    flags = []
    for r in rows:
        a = r["src"]
        if (r["arm"] in A.SEARCH_OFF or r["arm"].startswith("c_set")):
            for m in A.SEARCH_CLAIM.finditer(a["answer"]):
                s = max(0, m.start() - 120)
                flags.append({"task_id": r["task_id"], "kind": "search_claim",
                              "context": a["answer"][s:m.end() + 120]})
        if r["arm"] in A.SEARCH_ON and (a.get("n_searches") or 0) == 0 and not a["cited_urls"]:
            flags.append({"task_id": r["task_id"], "kind": "search_on_no_search"})
    with (c.PILOT / "audit_a_flags.jsonl").open("w") as f:
        for x in flags:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")

    # ---------------------------------------------------------------- 4 mechanics
    add("## 4. Mechanics checks (5 prompts; noise, not findings)")
    add("")
    add("Pooled Dice within prompt, 010's definitions: `R` = lexicon v3 brands the judge marks "
        "top choice or one of many; third party = cited registered domains not labeled vendor "
        "by the automatic pilot map (no human sign-off). Between = different prompts, same arm.")
    add("")
    add("| Arm | Answers | R, within (pairs) | R, between | Cited all domains | Cited third party | "
        "Retrieved third party | Mean size: R / cited / third party / retrieved third party |")
    add("|---|---|---|---|---|---|---|---|")
    for arm in PART_ORDER:
        rs = by_arm.get(arm, [])
        if not rs:
            continue
        w, npairs = within(usable, "R", arm)
        b, _ = between(usable, "R", arm)
        add(f"| `{arm}` | {len(rs)} | {f2(w)} ({npairs}) | {f2(b)} | {f2(within(usable, 'dom', arm)[0])} | "
            f"{f2(within(usable, 'third', arm)[0])} | {f2(within(usable, 'ret3', arm)[0])} | "
            f"{f2(mean([len(r['S']['R']) for r in rs]), 1)} / {f2(mean([len(r['S']['dom']) for r in rs]), 1)} / "
            f"{f2(mean([len(r['S']['third']) for r in rs]), 1)} / {f2(mean([len(r['S']['ret3']) for r in rs]), 1)} |")
    add("")
    add("| Contrast (Part) | Within A | Across A x B | Gap (pipeline check for H3 / H3b / H5) |")
    add("|---|---|---|---|")
    for a_arm, b_arm, lab in (("opus55_plain", "opus55_nosearch", "Claude search on vs off (B, H3)"),
                              ("openai_search", "openai_nosearch", "OpenAI search on vs off (B, H3b)"),
                              ("c_set_a", "c_set_b", "set A vs set B (C, H5)"),
                              ("c_set_a", "c_none", "set A vs none (C, H8 context)"),
                              ("opus55_nosearch", "c_none", "two identical search-off requests (sanity)")):
        w, _ = within(usable, "R", a_arm)
        x, n = cross(usable, "R", a_arm, b_arm)
        if w is None or x is None:
            continue
        add(f"| {lab} | {f2(w)} | {f2(x)} ({n} pairs) | {f2(w - x)} |")
    add("")

    # ---------------------------------------------------------------- 5 Part C
    add("## 5. Part C: documents, targets, redaction, manipulation check")
    add("")
    if summary:
        items = summary["items"]
        fetch = Counter()
        reasons = Counter()
        pdf = Counter()
        pages = {}
        for f in (c.PILOT / "pages").glob("*.json"):
            p = json.loads(f.read_text())
            pages[p["url"]] = p
        for p in pages.values():
            fetch[p["outcome"]] += 1
            if p.get("fallback_reason"):
                reasons[p["fallback_reason"]] += 1
            if p.get("is_pdf"):
                pdf[p["outcome"]] += 1
        n_pages = len(pages)
        add(f"**Fetch** ({n_pages} distinct target pages across both sets of 5 prompts):")
        add("")
        add("| Outcome | Pages |")
        add("|---|---|")
        add(f"| Plain HTTP OK (status 200, >= 500 characters of text) | {pct(fetch['http_ok'], n_pages)} |")
        nf = n_pages - fetch["http_ok"]
        add(f"| Needed the fallback | {pct(nf, n_pages)}: "
            + ", ".join(f"{k} {v}" for k, v in reasons.most_common()) + " |")
        add(f"| Firecrawl OK | {fetch['firecrawl_ok']} |")
        add(f"| Failed after both | {fetch['failed']} |")
        add(f"| Needs fallback, not tried | {fetch['needs_fallback']} |")
        add(f"| PDFs among targets | {sum(pdf.values())} ("
            + ", ".join(f"{k} {v}" for k, v in pdf.items()) + ") |")
        add("")
        fc = c.read_jsonl(spend.FIRECRAWL_LEDGER)
        if fc:
            add(f"Firecrawl: {len(fc)} calls, {spend.firecrawl_credits()} credits "
                f"({sum(1 for x in fc if x.get('credits_reported'))} calls reported credits; "
                "the rest are counted at 1 per page). Credits per page fetched: "
                f"{f2(spend.firecrawl_credits() / max(1, fetch['firecrawl_ok']), 2)}.")
            add("")
        sizes = summary["page_tokens"]
        if sizes:
            q = st.quantiles(sizes, n=10) if len(sizes) >= 10 else sizes
            add(f"**Token sizes** of fetched pages (Anthropic `count_tokens`, document block with "
                f"title and source line): median {st.median(sizes):.0f}, 90th percentile "
                f"{q[-1]:.0f}, max {max(sizes)}, {len(sizes)} pages.")
            add("")
            add("| Per-document cap (tokens) | Pages truncated | Tokens kept, all pages | Share of tokens kept |")
            add("|---|---|---|---|")
            for cap, e in summary["cap_effect"].items():
                add(f"| {cap} | {pct(e['truncated'], len(sizes))} | {e['tokens_kept']:,} | "
                    f"{e['tokens_kept'] / e['tokens_full']:.2f} |")
            add("")
        add(f"Pilot cap used: **{summary['cap']} tokens per document**.")
        add("")
        add("| Prompt | Set A docs / targets | Set B docs / targets | Audit H | Tokens set A (capped) | "
            "Eligible targets, well-known / lesser-known | Target class | Audit G rule | Sentences removed | "
            "Docs on the target's own domain |")
        add("|---|---|---|---|---|---|---|---|---|---|")
        for k, (item, s) in enumerate(sorted(items.items())):
            sa, sb, g = s["stats"]["set_a"], s["stats"]["set_b"], s["audit_g"]
            add(f"| P{k + 1} | {sa['n_docs']}/{sa['targets']} | {sb['n_docs']}/{sb['targets']} | "
                f"{'pass' if s['audit_h_pass'] else 'FAIL'} | {sa.get('tokens_capped', 0):,} | "
                f"{s['eligible']['well_known']} / {s['eligible']['lesser_known']} | "
                f"{(s['target_class'] or 'none') + (' (swapped)' if s['class_swapped'] else '')} | "
                f"{('PASS' if g.get('rule_pass') else 'FAIL') if g else 'n/a'} | "
                f"{g.get('removed_sentences', 'n/a')} | {g.get('docs_on_target_domain', 'n/a')} |")
        add("")
        n_items = len(items)
        add(f"Audit H (coverage >= 70% in both sets, sets within 2 documents): "
            f"{pct(sum(s['audit_h_pass'] for s in items.values()), n_items)} prompts pass. "
            f"Target feasibility: {pct(sum(s['eligible']['well_known'] > 0 for s in items.values()), n_items)} "
            f"prompts have an eligible well-known target, "
            f"{pct(sum(s['eligible']['lesser_known'] > 0 for s in items.values()), n_items)} an eligible "
            "lesser-known one.")
        add("")

    # manipulation check
    sa = [r for r in rows if r["arm"] == "c_set_a"]
    if sa:
        n = len(sa)
        with_cit = sum(bool(r["src"]["doc_citations"]) for r in sa)
        ncit = sum(len(r["src"]["doc_citations"]) for r in sa)
        nlinks = sum(len(r["src"]["outside_links"]) for r in sa)
        docs_cited = mean([len(r["src"]["cited_urls"]) / r["src"]["n_docs"]
                           for r in sa if r["src"]["n_docs"]])
        add("**Manipulation check (H_pos_C).** With no search tool, every API citation points to a "
            "supplied document by construction, so the share is computed over all sources the "
            "answer points to: document citations plus any URL written into the text from memory.")
        add("")
        add(f"- `c_set_a` answers with at least one document citation: {pct(with_cit, n)}; "
            f"{f2(ncit / n, 1)} citation spans per answer; share of supplied documents cited per "
            f"answer {f2(docs_cited)}.")
        add(f"- Share of pointed-to sources that are supplied documents: "
            f"{f2(ncit / (ncit + nlinks) if ncit + nlinks else None)} ({ncit} citations, {nlinks} "
            "URLs written from memory). Spec threshold 0.80.")
        sb = [r for r in rows if r["arm"] == "c_set_b"]
        if sb:
            dom_x, npairs = cross(usable, "dom", "c_set_a", "c_set_b")
            url_x, _ = cross(usable, "url", "c_set_a", "c_set_b")
            dom_w, _ = within(usable, "dom", "c_set_a")
            add(f"- Cited-domain overlap, `set_a` x `set_b` (pooled Dice, {npairs} pairs): "
                f"{f2(dom_x)}; cited-URL overlap {f2(url_x)}; within `set_a` {f2(dom_w)}. Spec "
                "threshold: below 0.30.")
        # H9 and target rates
        support = []
        for r in by_arm.get("c_set_a", []):
            ds = A.docset(r["item_id"])
            if not ds:
                continue
            named = {b for d in ds["sets"]["set_a"]
                     for b in c.extract_brands(d["title"] + "\n" + d["text"], r["category"])}
            support += [b not in named for b in r["S"]["R"]]
        if support:
            add(f"- H9 mechanics: share of `set_a` shortlist appearances naming a vendor that no "
                f"supplied document names: {f2(sum(support) / len(support))} "
                f"({len(support)} appearances).")
        tr = {}
        for arm in ("c_none", "c_set_a", "c_set_a_redacted", "c_set_a_nameonly", "c_set_b"):
            hit = tot_ = 0
            for r in by_arm.get(arm, []):
                ds = A.docset(r["item_id"])
                if ds and ds.get("target"):
                    tot_ += 1
                    hit += ds["target"] in r["S"]["R"]
            tr[arm] = (hit, tot_)
        if any(v[1] for v in tr.values()):
            add("- H6 mechanics, target vendor's shortlist rate by arm: "
                + "; ".join(f"`{k}` {pct(h, t)}" for k, (h, t) in tr.items() if t) + ".")
        add("")
        refusals = sum(r["refusal"] or r["empty"] for r in rows if r["arm"].startswith("c_set"))
        nocite = sum(not r["src"]["doc_citations"] for r in rows if r["arm"].startswith("c_set"))
        ndoc = sum(1 for r in rows if r["arm"].startswith("c_set"))
        add(f"Document arms overall: {ndoc} answers, {refusals} empty or refused, {nocite} with no "
            "document citation.")
        add("")
        # cache economics
        cache = defaultdict(lambda: Counter())
        for r in led.get("c_set_a", []) + led.get("c_set_b", []) + led.get("c_set_a_redacted", []) \
                + led.get("c_set_a_nameonly", []):
            if r.get("status") != "collected":
                continue
            u = r.get("usage") or {}
            k = "run 1" if int(r["wave"]) == 1 else "runs 2-4"
            cache[k]["n"] += 1
            cache[k]["read"] += u.get("cache_read_input_tokens") or 0
            cache[k]["write"] += u.get("cache_creation_input_tokens") or 0
            cache[k]["input"] += u.get("input_tokens") or 0
            cache[k]["usd"] += float(r.get("cost_usd") or 0)
        if cache:
            add("| Document-arm calls | Calls | Cache write tokens (mean) | Cache read tokens (mean) | "
                "Uncached input (mean) | Cost per call |")
            add("|---|---|---|---|---|---|")
            for k in ("run 1", "runs 2-4"):
                v = cache.get(k)
                if v:
                    add(f"| {k} | {v['n']} | {v['write'] / v['n']:,.0f} | {v['read'] / v['n']:,.0f} | "
                        f"{v['input'] / v['n']:,.0f} | ${v['usd'] / v['n']:.4f} |")
            add("")

    # ---------------------------------------------------------------- 6 budget
    add("## 6. Budget for the full study, from measured per-call costs")
    add("")
    pc = per_call
    doc_pc = mean([pc.get(a) for a in ("c_set_a", "c_set_b", "c_set_a_redacted", "c_set_a_nameonly")])
    judge_n = sum(1 for r in c.read_jsonl(spend.JUDGED) if r.get("ok") and r.get("usage"))
    judge_pc = (routes.get("judge", {}).get("usd", 0) / judge_n) if judge_n else None
    fc_pages = (summary and sum(1 for f in (c.PILOT / "pages").glob("*.json"))) or 0
    fc_credits = spend.firecrawl_credits()
    fc_rate = fc_credits / fc_pages if fc_pages else None
    dfs_pc = mean([pc.get("dfs_chatgpt"), pc.get("dfs_gemini")])
    lines = [
        ("Part A, DataForSEO", 960, dfs_pc, "$2.30"),
        ("Part A, Claude (opus55_plain)", 480, pc.get("opus55_plain"), "$35"),
        ("Part B, Claude search off", 240, pc.get("opus55_nosearch"), "$12"),
        ("Part B, OpenAI search on", 240, pc.get("openai_search"), "measure in pilot"),
        ("Part B, OpenAI search off", 240, pc.get("openai_nosearch"), "measure in pilot"),
        ("Part C, Claude `none`", 120, pc.get("c_none"), "(in $50)"),
        ("Part C, Claude document arms (set_a, set_b, set_a_redacted)", 360, doc_pc, "(in $50)"),
        ("Part C, Claude `set_a_nameonly` (robustness form, if kept)", 120, doc_pc, "not budgeted"),
        ("Judge, including the 010 bridge", 3000, judge_pc, "$3"),
    ]
    add("| Item | Calls | Measured per call | Projected | Spec estimate |")
    add("|---|---|---|---|---|")
    total = 0.0
    for lab, n, p_, est in lines:
        proj = n * p_ if p_ is not None else None
        total += proj or 0
        add(f"| {lab} | {n} | {'$' + f2(p_, 4) if p_ is not None else 'n/a'} | "
            f"{'$' + f2(proj) if proj is not None else 'n/a'} | {est} |")
    add(f"| Part C, Firecrawl fallback | up to 600 pages | "
        f"{f2(fc_rate) + ' credits per target page' if fc_rate is not None else 'n/a'} | "
        f"{(f'{600 * fc_rate:.0f} credits' if fc_rate is not None else 'n/a')} | cap 10,000 credits |")
    add(f"| **Total (USD)** | | | **${total:.2f}** | cap $175 |")
    add("")
    add("Assumptions: the spec's call counts (Part A: 80 prompts x 6 runs on Claude, 160 x 6 on "
        "DataForSEO; Part B: 40 x 6 per arm; Part C: 30 prompts x 4 runs per arm). Part C document "
        "arms are priced at the pilot's mean per call, which mixes run 1 (cache write) and runs "
        "2 to 4 (cache read) in the full study's proportion. The pilot ran 10 or fewer documents "
        "per set at the pilot cap.")
    add("")
    base = total - (120 * doc_pc if doc_pc else 0)
    add(f"Without the `set_a_nameonly` arm: ${base:.2f}. "
        + (f"The proposed $175 cap holds with room ({total / 175:.0%} of it)." if total < 175 else
           "The proposed $175 cap does NOT hold."))
    add("")
    if summary and summary.get("cap_effect"):
        doc_rows = [r for a in ("c_set_a", "c_set_b", "c_set_a_redacted", "c_set_a_nameonly")
                    for r in led.get(a, []) if r.get("status") == "collected"]
        out_usd = mean([(r.get("usage") or {}).get("output_tokens", 0) * 10 / 1e6 for r in doc_rows])
        n_pg = len(summary["page_tokens"])
        if out_usd is not None and n_pg:
            add("**Part C cost by per-document cap** (model: 10 documents per set; batch prices; run 1 "
                "writes the 1-hour cache at $4 per 1M, runs 2 to 4 read it at $0.10 per 1M; output at "
                "the pilot's mean; 30 prompts x 4 document arms x 4 runs):")
            add("")
            add("| Cap (tokens) | Tokens per set (mean) | Per set, 4 runs | 30 prompts x 4 document arms |")
            add("|---|---|---|---|")
            for cap, e in summary["cap_effect"].items():
                t = 10 * e["tokens_kept"] / n_pg
                per = t * 4e-6 + 3 * t * 0.1e-6 + 4 * out_usd
                add(f"| {cap} | {t:,.0f} | ${per:.2f} | ${per * 120:.2f} |")
            add("")
    add(NARRATIVE)
    md_path = OUT
    md_path.write_text("\n".join(md) + "\n")
    print(f"wrote {md_path.relative_to(c.REPO)} ({len(md)} lines); spend ${tot:.4f}")


if __name__ == "__main__":
    main()
