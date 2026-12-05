# Experiment 012 harness

Pilot and collection code for `spec.md`. Keys come only from this repo's `.env.local`
(`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `DATAFORSEO_API_KEY`, `FIRECRAWL_API_KEY`). Every output
with prompt text, answers, URLs or page text goes under the gitignored `data/raw/`; the pilot's
under `data/raw/pilot/`, the study's under `data/raw/study/`. Experiments 008, 009 and 010 are
imported, never edited.

**Phase.** Every script reads and writes the pilot tree by default. `EXP012_PHASE=study` switches
the whole harness to `data/raw/study/`, the study panels (`b2b_new` + `consumer`), the $175 study
cap and the 10,000-credit Firecrawl cap (`common12.PHASE`); `../run_wave.py` sets it for every
collector it calls.

| Script | What it does |
|---|---|
| `common12.py` | Paths, phase (`EXP012_PHASE`), seeds, caps (per-document token cap 12,000; Part C prompt count 30), key reading (refuses any other key file), lexicon v3 loading and extraction (010's), domain helpers (002's `registered_domain`, explore.py's `x:` fix), study panels and the Part C prompt draw. |
| `make_panels.py` | `pilot`: the 5 pilot prompts. `b2b-new`: 40 new prompts through 009's `make_prompts` logic plus a near-duplicate check. `consumer`: 40 headphone prompts from 002 that 012's exploration did not use (redrawn 2026-12-01; the first draw is `prompts_consumer_v0.csv`). |
| `arms12.py` | Claude arm registry: 009's `opus55_plain` request plus one documented edit per arm (search off; Part C documents and redaction forms). |
| `collect_claude.py` | Batches collector for every 012 Claude arm (wraps 009's `collect_anthropic.py`): idempotent ledger, response files, pilot-wide spend guard, Part C cache order. |
| `collect_openai.py` | Part B OpenAI Responses API, search on and off, 008's request on the production ChatGPT pin; `--check-pin` reads the pin from spyglasses `origin/main`. |
| `collect_gemini.py` | Part A Gemini (DataForSEO task API) with the Hydrogen rule: an answer whose reported model does not contain the word `hydrogen` is kept and resent, up to 3 resends per (item, run), then dropped; every attempt is a ledger row with its model; `status` gives the resend and drop rates. |
| `bridge010.py` | The 010 judge bridge (spec Decision 4): `tasks` (seeded 10% of 010 Stage 1, 010's own task records), `report` (`results/judge_bridge.md`). |
| `answers12.py` | Every pilot answer in one shape; judge tasks; the answer frame (010's `build_rows` / `derive`); the automatic pilot domain map; lexicon-extension candidates. |
| `judge_runner.mts` | The Spyglasses recommendation judge (adapted from 010's runner), pinned in `judge_pin.json`. |
| `docsets.py` | Part C: run pair choice, the set B rule (default: pages common to both runs excluded, backfilled from set B's run, other domains first), page fetching (HTTP, Firecrawl fallback with a credit ledger and cap), token sizes and the per-document cap (12,000), targets, redaction, Audit G review file, set A x set B overlap. |
| `spend.py` | Spend by route from every ledger of the phase, and the guard each collector calls ($25 pilot, $175 study). |
| `pilot_report.py` | Writes `results/pilot_report.md` (aggregates only). |

DataForSEO goes through the repo's `scripts/llm_scraper.py` unchanged.

## Commands used for the pilot (2026-12-01, repo root)

```bash
H=experiments/012-source-churn-vs-shortlist/harness
P=experiments/012-source-churn-vs-shortlist/data/raw/pilot
E=$PWD/.env.local

# panels
uv run python $H/make_panels.py pilot
uv run python $H/make_panels.py consumer
uv run python $H/make_panels.py b2b-new

# Part A and B, Claude (Batches) and Part C none
uv run python $H/collect_claude.py submit --ledger $P/ledger_claude_a.jsonl --arms opus55_plain --waves 1,2,3
uv run python $H/collect_claude.py submit --ledger $P/ledger_claude_b.jsonl --arms opus55_nosearch --waves 1,2,3
uv run python $H/collect_claude.py submit --ledger $P/ledger_claude_c.jsonl --arms c_none --waves 1,2,3,4
uv run python $H/collect_claude.py collect --ledger $P/ledger_claude_a.jsonl   # same for b and c

# Part A, ChatGPT and Gemini (DataForSEO task API; never tasks_ready)
for plat in chatgpt gemini; do for w in 1 2 3; do
  uv run python scripts/llm_scraper.py submit --prompts $P/prompts_pilot.csv --intent b2b --wave $w \
    --ledger $P/ledger_$plat.jsonl --platform $plat --tag-prefix aeo-exp012-pilot \
    --max-total-tasks 30 --env-file $E
done; done
uv run python scripts/llm_scraper.py collect --ledger $P/ledger_chatgpt.jsonl \
  --out-dir $P/responses_chatgpt --env-file $E --wait 60          # same for gemini

# Part B, OpenAI API
uv run python $H/collect_openai.py --check-pin --dry-run
uv run python $H/collect_openai.py --waves 1,2,3

# judge (from the pinned spyglasses worktree; node_modules symlinked from the main checkout)
uv run python $H/answers12.py tasks
cd /Users/jcw/projects/spyglasses/.claude/worktrees/judge-012-bb89c11/packages/core && \
  node_modules/.bin/tsx /Users/jcw/projects/aeo-experiments/$H/judge_runner.mts; cd -
uv run python $H/answers12.py frame        # domain map + lexicon candidates

# Part C documents (the pilot ran plan with the old set B rule and a 6,000-token cap)
uv run python $H/docsets.py plan --setb as_run
uv run python $H/docsets.py fetch
uv run python $H/docsets.py build --cap 6000

# Part C document arms: run 1 writes each set's 1-hour cache; runs 2-4 after it is collected
uv run python $H/collect_claude.py submit --ledger $P/ledger_claude_c.jsonl \
  --arms c_set_a,c_set_b,c_set_a_redacted,c_set_a_nameonly --waves 1
uv run python $H/collect_claude.py collect --ledger $P/ledger_claude_c.jsonl --wait 60
uv run python $H/collect_claude.py submit --ledger $P/ledger_claude_c.jsonl \
  --arms c_set_a,c_set_b,c_set_a_redacted,c_set_a_nameonly --waves 2,3,4
uv run python $H/collect_claude.py collect --ledger $P/ledger_claude_c.jsonl --wait 60
uv run python $H/answers12.py tasks   # then the judge again, then answers12.py frame

# spend and report
uv run python $H/spend.py
uv run python $H/pilot_report.py
```

## Decisions implemented after the pilot (Jim, 2026-12-01)

- **Per-document cap 12,000 tokens** (`common12.DOC_TOKEN_CAP`, `docsets.py build` default).
- **Set B excludes pages common to both runs** (normalized URL, `common12.urlkey`), then
  backfills from set B's own run, cited first then retrieved, pages on a domain not in set A
  first (`docsets.py plan --setb exclude_common`, the default). Run pair: `--pair-rule feasible`
  is the default (Jim, 2026-12-01): the lowest-overlap run pair whose planned set B stays within
  2 pages of set A (else the pair with the largest set B); `lowest_overlap` is the first pair only.
  Option, not default: `--setb exclude_common_domains` (also drop run B pages on set A domains).
- **Part C eligibility** (Jim, 2026-12-01): a b2b_new prompt is eligible when some pair of its
  Part A Claude runs plans set A and set B within 2 pages under the default rules
  (`docsets.py eligibility` -> `data/raw/study/docsets/eligibility.json`). It is judged on
  planned set sizes (URL availability), before any fetch; Audit H's 70% fetch-coverage rule is
  still applied at `build`, and a drawn prompt that fails it drops out without replacement. In
  the study `common12.part_c_items` draws only eligible prompts (seed order, intents
  alternating, the other intent filling when one runs out, all of them if fewer than 30) and
  refuses to run without the eligibility file.
- **Gemini: Hydrogen only** (`collect_gemini.py`; the rule is in its docstring).
- **Consumer panel redrawn** from the 002 headphone prompts 012's exploration did not use.
- **trafilatura 2.0.0 and pypdf 5.4.0 are project dependencies** (`uv add`); no `uv run --with`.

## Study, Parts A and B: `../run_wave.py`

Schedule-driven driver (6 runs over 3 days at about 09:00 and 21:00 New York time, start date
fixed at freeze in `../collection_schedule.json`). Not installed in launchd. Check it with:

```bash
uv run python experiments/012-source-churn-vs-shortlist/run_wave.py --dry-run --start 2026-12-14
uv run python experiments/012-source-churn-vs-shortlist/run_wave.py --dry-run --start 2026-12-14 \
  --now 2026-12-14T09:05:00-05:00      # shows the run 1 commands, each collector in --dry-run
```

Routes per run: Claude `opus55_plain` + `opus55_nosearch` on `b2b_new` (one batch: Part A and
Part B search off), Claude `opus55_plain` on `consumer`, ChatGPT and Gemini (DataForSEO) on both
panels, OpenAI `openai_search` + `openai_nosearch` on `b2b_new`. Ledgers per platform and panel
under `data/raw/study/` (`ledger_<route>_<panel>.jsonl`; OpenAI `ledger_openai.jsonl`).

## Study, Part C: staged commands (not scheduled by the driver)

Order: Part A complete (collected, judged, domain map signed under Audit D) -> eligibility ->
items -> none arm -> judge -> targets and document sets -> document arms. From the repo root:

```bash
export EXP012_PHASE=study
H=experiments/012-source-churn-vs-shortlist/harness
S=experiments/012-source-churn-vs-shortlist/data/raw/study
B=experiments/012-source-churn-vs-shortlist/data/raw/prompts_b2b_new.csv
J="cd /Users/jcw/projects/spyglasses/.claude/worktrees/judge-012-bb89c11/packages/core && \
   node_modules/.bin/tsx $PWD/$H/judge_runner.mts --tasks $PWD/$S/tasks_study.jsonl \
   --out $PWD/$S/judged_study.jsonl; cd -"

# 0. Part A judged (answers12.py tasks + the judge, as in step 2), then eligibility and items
uv run python $H/docsets.py eligibility        # -> $S/docsets/eligibility.json
ITEMS=$(uv run python $H/docsets.py items)     # 30 eligible b2b_new prompts by seed (PART_C_N)
# 1. none arm, 8 runs, one batch
uv run python $H/collect_claude.py submit --ledger $S/ledger_claude_c.jsonl --prompts $B \
  --out-dir $S/responses_claude_c --arms c_none --waves 1,2,3,4,5,6,7,8 --items $ITEMS --max-cost 250
uv run python $H/collect_claude.py collect --ledger $S/ledger_claude_c.jsonl --prompts $B \
  --out-dir $S/responses_claude_c --wait 60
# 2. judge (every answer so far; already-judged tasks are skipped)
uv run python $H/answers12.py tasks && eval "$J"
# 3. fix targets and build the document sets (set B exclude_common, pair rule feasible,
#    12,000-token cap)
uv run python $H/docsets.py plan
uv run python $H/docsets.py fetch
uv run python $H/docsets.py build
uv run python $H/docsets.py overlap
#    then the Audit G human read: $S/audit_g_review.md
# 4. document arms: run 1 in one batch (writes each set's 1-hour cache) ...
uv run python $H/collect_claude.py submit --ledger $S/ledger_claude_c.jsonl --prompts $B \
  --out-dir $S/responses_claude_c --arms c_set_a,c_set_b,c_set_a_redacted,c_set_a_nameonly \
  --waves 1 --items $ITEMS --max-cost 250
uv run python $H/collect_claude.py collect --ledger $S/ledger_claude_c.jsonl --prompts $B \
  --out-dir $S/responses_claude_c --wait 60
#    ... then runs 2-8 in one batch, submitted at once so they read the cache within the hour
#    (the collector refuses runs 2+ of a set until its run 1 is collected)
uv run python $H/collect_claude.py submit --ledger $S/ledger_claude_c.jsonl --prompts $B \
  --out-dir $S/responses_claude_c --arms c_set_a,c_set_b,c_set_a_redacted,c_set_a_nameonly \
  --waves 2,3,4,5,6,7,8 --items $ITEMS --max-cost 250
uv run python $H/collect_claude.py collect --ledger $S/ledger_claude_c.jsonl --prompts $B \
  --out-dir $S/responses_claude_c --wait 60
# 5. judge the document arms, then spend
uv run python $H/answers12.py tasks && eval "$J"
uv run python $H/spend.py
```

## Pilot re-plan under the new set B rule (2026-12-01, offline except 11 new pages)

The pilot's document arms read `data/raw/pilot/docsets/` (old rule, 6,000 cap), which stays as
it was. The re-plans write elsewhere:

```bash
H=experiments/012-source-churn-vs-shortlist/harness
P=experiments/012-source-churn-vs-shortlist/data/raw/pilot
for v in v2:exclude_common:lowest_overlap v2_domains:exclude_common_domains:lowest_overlap \
         v2_feasible:exclude_common:feasible v2_domains_feasible:exclude_common_domains:feasible; do
  IFS=: read d r pr <<< "$v"
  uv run python $H/docsets.py --docsets-dir $P/docsets_$d --pages-dir $P/pages_replan plan --setb $r --pair-rule $pr
  uv run python $H/docsets.py --docsets-dir $P/docsets_$d --pages-dir $P/pages_replan fetch --firecrawl-cap 107
  uv run python $H/docsets.py --docsets-dir $P/docsets_$d --pages-dir $P/pages_replan build --cap 12000
  uv run python $H/docsets.py --docsets-dir $P/docsets_$d --pages-dir $P/pages_replan overlap
done
```

## 010 judge bridge

```bash
uv run python $H/bridge010.py tasks
cd /Users/jcw/projects/spyglasses/.claude/worktrees/judge-012-bb89c11/packages/core && \
  node_modules/.bin/tsx /Users/jcw/projects/aeo-experiments/$H/judge_runner.mts \
  --tasks /Users/jcw/projects/aeo-experiments/experiments/012-source-churn-vs-shortlist/data/raw/bridge/tasks_bridge010.jsonl \
  --out /Users/jcw/projects/aeo-experiments/experiments/012-source-churn-vs-shortlist/data/raw/bridge/judged_bridge010.jsonl; cd -
uv run python $H/bridge010.py report     # -> results/judge_bridge.md
```

Every collector is idempotent: re-running a submit with the same ledger sends nothing that is
already submitted or collected (failed calls may be retried), and the judge skips tasks already
judged OK.

## Judge worktree

`/Users/jcw/projects/spyglasses/.claude/worktrees/judge-012-bb89c11`, detached at spyglasses
`origin/main` `bb89c11a9` (created with `git worktree add --detach`), with `node_modules` and
`packages/core/node_modules` symlinked from the main checkout. It is kept for reuse. The runner
refuses to run if the pinned judge files differ from `judge_pin.json` or if the worktree has
local changes under `packages/core/src`.
