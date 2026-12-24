# When AI's sources change, its shortlist holds: study spec

**Status:** FROZEN 2026-12-01. Pilot (`results/pilot_report.md`), 010 judge bridge
(`results/judge_bridge.md`) and power simulation (`results/power.md`) done before freeze.
**Frozen commit:** `cae0557f8812d63ba93c6b4eaca921c2f5b353c5`
**Frozen date / seed:** 2026-12-01 / 20261103
**Experiment slug:** `012-source-churn-vs-shortlist`
**Start condition:** after experiment 010 Stage 2 and experiment 011 are finished, and after Jim approves this spec.

> Freeze rule: §4 (hypotheses) and §5 (model and decision rules) are fixed before
> wave 1 is collected. Frozen with the spec: the prompt panels, the collection
> schedule, the arm registry, the judge pin and the analysis code. The domain map
> and the lexicon extension are instrument data, built from the pilot and Part A and frozen
> before any confirmatory metric is computed. Any later change is logged under
> Deviations.

---

## A. Pre-freeze findings (2026-11-03)

All exploratory, from experiment 010 Stage 1 answers. Tables:
`results/exploration.md`. Code: `exploration/explore.py`. 010's Stage 2 waves were
not read. The 40 B2B prompts behind these findings are therefore not used for the
confirmatory test (§ Data).

| Share repeated between two runs (pooled Dice) | Shortlist | All cited | Third party cited | Third party retrieved |
|---|---|---|---|---|
| ChatGPT | 0.81 | 0.60 | 0.19 | 0.36 |
| Claude API | 0.78 | 0.52 | 0.46 | 0.53 |
| claude.ai | 0.75 | 0.25 | 0.22 | 0.30 |
| Gemini | 0.64 | 0.25 | 0.24 | no data |

What this changes in the design:

1. **Vendor echo.** 83% of ChatGPT's cited domains are vendor sites (43%, 44% and
   30% on the Claude API, Gemini and claude.ai), and 91% of ChatGPT's belong to a
   vendor named in the same answer. All-domain overlap partly restates the
   shortlist. Tests therefore use third-party sites.
2. **List length.** Thinning the shortlist at random to each answer's third-party
   count takes it to 0.20 on ChatGPT and 0.43 on the Claude API, level with cited
   third-party overlap. Comparing against short citation lists is not size-safe.
   The primary test uses retrieved lists, which are about as long as the shortlist.
3. **Weak coupling.** Within a prompt, the 10th to 90th percentile change in
   third-party overlap moves shortlist Jaccard by -0.01 to +0.06. Pairs sharing no
   third-party site differ by -0.02 to -0.07.
4. **Observation cannot explain why.** A stable shortlist fits model priors and
   also interchangeable sources, which imply opposite advice. Only changing the
   sources can separate them. This is the reason for a new study.
5. **Instrument error found during exploration.** Out-of-lexicon brands are stored
   with an `x:` prefix, which broke exact name matching, and alias-mapped brands
   were missed. Automatic domain labels needed 41 corrections out of 1,076 domains.
   Labels need a person's sign-off here (Audit D).

## 0. One-paragraph summary

We test whether the AI shortlist depends on the sources behind it, in three parts.
Part A repeats the observation on new prompts and adds same-day repeats. Part B compares search on with search off. Part C gives Claude controlled
sets of pages, including sets with a vendor's name removed, and measures what changes.
We expect sources to churn more than the shortlist (A), a shortlist that mostly
survives without search (B), and a small but real drop when a vendor's name is
removed from the pages (C).

## 1. The claim we can and cannot make

**What this design measures:** how much the set of vendors AI recommends changes when
its sources change on their own (A), are removed (B), or are swapped or edited by us (C).

**What this design does NOT measure:** long-run influence. A model's prior knowledge
was itself formed from the web, so a shortlist that survives without search does not
mean past coverage is worthless. Parts B and C measure the effect of sources at answer
time only. They also say nothing about buyer behavior.

**Defensible claim, if the results hold:** "At answer time, changing the sources AI sees
moves its shortlist by X, while removing a vendor from those sources lowers that vendor's
chance of being shortlisted by Y."

**Indefensible claim:** "Sources do not matter", "earned media does not work" or "AI
ignores what it reads."

### Mechanistic prior

For well-known B2B categories, models hold strong priors from training data, and search
results list many of the same market leaders. So we expect the shortlist to depend less
on any one page than the citation list does. We expect the dependence to be larger for
lesser-known vendors, which have weaker priors, and that is the most useful practical
question here (H6).

## Data, arms and collection

**Panels.**

- `b2b_new`: 40 new prompts from 009's generator (`harness/make_prompts.py`), same 20
  categories x 2 intents, new seed, no overlap with the 40 prompts used in exploration.
  Primary.
- `consumer`: 40 human headphone prompts sampled by seed 20261103 from 002's panel, drawn
  only from prompts that 012's exploration did not use, for comparability with
  consumer-based reports. If fewer than 40 are eligible, all eligible prompts are used and
  the count is reported. Generalization only. Prompt text stays unpublished.

**Part A, observation.** Schedule: 6 runs at about 09:00 and 21:00 Eastern, which gives
same-day and next-day pairs: 2026-12-01 21:00, 12-02 09:00 and 21:00, 12-03 09:00 and 21:00,
12-04 09:00 (`collection_schedule.json`, `run_wave.py`, called hourly by launchd). A run
submitted more than 60 minutes late is logged as a deviation.

| Platform | Route | Cited list | Retrieved list |
|---|---|---|---|
| ChatGPT | DataForSEO task API, as in 010 | `sources[]` | `search_results[]` (may be unread) |
| Gemini | DataForSEO task API, as in 010 | `sources[]` | none |
| Claude | Batches API, `claude-opus-5-5`, web search tool, as in 010 | `cited_urls` | `evaluated_urls` |

Each route is an API or scraper path. Claude here is not its consumer app. Perplexity is out
of scope for this study (Jim, 2026-11-03).

**Gemini model rule.** Gemini is analyzed on its Gemini 4 "Hydrogen" model only. The pilot saw
Hydrogen on 12 of 15 answers and 3.5 Flash-Lite on 3, interleaved within a minute: Google is
moving Gemini to the 4 line and Hydrogen is the model going forward (Jim, 2026-12-01).
DataForSEO cannot choose the model, so an answer that reports any other model is resent, up to
3 resends per prompt and run, and dropped if no attempt reports Hydrogen. Every attempt stays in
the ledger with its reported model, and Audit F reports the resend and drop rates.

**ChatGPT retrieved lists.** ChatGPT's `search_results` is sometimes empty (seen 2026-09-01; the
pilot had it on 15 of 15). An answer without it drops out of H1's retrieved-list contrast. A
prompt with fewer than 4 of 6 runs carrying the list drops out of that contrast. If too few
prompts remain (threshold fixed in the analysis code at freeze), ChatGPT's H1 is reported as not
tested.

**Part B, search on vs off.** `b2b_new`, 6 runs per arm on Part A's schedule. Claude's search-on arm is Part A's Claude arm.

- Claude: `claude-opus-5-5` with and without the web search tool. Effort fixed and
  stated. All other parameters identical.
- ChatGPT: OpenAI API with and without its web search tool, from 008's collector. No
  consumer route offers search off, so this arm describes the API.

Arms are run in the same batch and day. Answers with search off that claim to have
searched are flagged (Audit A).

**Part C, controlled sources.** Claude API only. 30 `b2b_new` prompts, 8 runs per arm,
batched. Citations on, via `document` blocks with `citations: {enabled: true}`, no search
tool. Effort stays fixed. Each prompt's two document sets come from Part A: pick its two
Claude runs with the lowest third-party overlap, then fetch up to 10 pages cited or
retrieved in each (cited first, then retrieved).

- **Set B excludes shared pages.** A page in set A is taken out of set B, and set B is filled
  back up from its own run, preferring domains not in set A. In the pilot the two runs'
  sets shared 26% of URLs, which made the swap partial.
- **Run pair and prompt eligibility.** The two runs are the lowest third-party-overlap pair
  among the pairs whose sets can both be built within 2 documents of each other (Audit H;
  harness `--pair-rule feasible`). A prompt with no such pair is not eligible for Part C,
  and Part C's prompts are drawn by seed from the eligible prompts only. Eligibility depends
  on which pages exist, never on any outcome. On 010's Claude data (6 runs, 40 prompts) 32
  of 40 prompts were eligible under this rule (Jim, 2026-12-01). Eligibility is judged on
  planned set sizes before anything is fetched. A drawn prompt that then fails Audit H's
  70% fetch coverage drops out of Part C and is not replaced.
- **Per-document cap: 12,000 tokens.** Pilot pages had a median of 11.9k tokens; at the
  pilot's 6k cap, 87% were cut. At 12k about half stay whole.
- **Request.** The user turn is the documents, then the unchanged prompt text. No system
  prompt and no instruction to use the documents: the model's natural behavior is the
  object of study.
- **Batching.** For each document set, run 1 goes in one batch and runs 2 to 8 in a second
  batch within the hour, so they read run 1's 1-hour cache write.
- **Target's own pages** stay in `set_a_redacted`, with the name, aliases and domain replaced
  like any other page.

| Arm | Documents | Purpose |
|---|---|---|
| `none` | no documents | prior only |
| `set_a` | pages from run A | baseline |
| `set_b` | pages from run B | swapped sources |
| `set_a_redacted` | set A with one target vendor's name and domain replaced by a neutral label, and the sentences naming it removed | direct effect of being covered |
| `set_a_nameonly` | set A with only the target's name, aliases and domain replaced by the neutral label; no sentence removed | robustness form: being named vs being described |

The `none` arm is kept as its own request inside Part C's batches, even though it matches
Part B's Claude search-off request.

Target vendors: one per prompt, drawn by seed, stratified across prompts into a
well-known group (in the `none` arm's shortlist in at least 6 of 8 runs) and a lesser-known
group (named in set A, in the `none` shortlist in at most 2 of 8). The `none` arm therefore
runs first, and targets are fixed before any other Part C arm.

Fetched text stays in gitignored `data/raw` and is never released. Fetching starts with
plain HTTP. Firecrawl is the fallback, capped at 10,000 credits (Jim, 2026-11-03). Production
draws on the same credits, so the run logs its spend. Part C needs at most 600 pages (30 prompts x
2 sets x 10 pages), plus set B backfill. In the pilot, 92% of pages came over plain HTTP and the
rest took 1 Firecrawl credit each (about 50 credits projected). PDFs are capped by page count.

**Budget, from the pilot's measured per-call costs** (`results/pilot_report.md` §6; Part C at
30 prompts x 8 runs, from `results/power.md`).

| Item | Calls | Per call | Projected |
|---|---|---|---|
| Part A, DataForSEO (plus Gemini resends) | 960+ | $0.0024 | $2.50 |
| Part A, Claude | 480 | $0.066 | $32 |
| Part B, Claude search off (on arm reuses Part A) | 240 | $0.024 | $6 |
| Part B, OpenAI search on | 240 | $0.104 | $25 |
| Part B, OpenAI search off | 240 | $0.028 | $7 |
| Part C, Claude `none` | 240 | $0.024 | $6 |
| Part C, Claude document arms (4 arms, 12k cap) | 960 | cache write on run 1 | $74 |
| Part C, Firecrawl fallback | up to about 700 pages | | about 50 credits, cap 10,000 |
| Judge, including the 010 bridge | about 3,000 | $0.0007 | $2 |
| **Total** | | | **about $155** |
| Budget | | | $175, a planning figure, not a stop rule: the study is never paused for spend (Jim, 2026-12-05) |

## 2. Data-quality audits (run before the model)

- **Audit A, refusals and empty results.** 010's rules. A search-on answer with no search,
  and a search-off answer claiming a search, are flagged and reported by arm.
- **Audit B, what citation fields mean.** Quote each route's parsing code. Confirm whether
  cited lists match in-text links (0.97 Jaccard on ChatGPT and Gemini in exploration).
  Remove non-source links, such as Gemini shopping cards that link to `google.com/search`.
- **Audit C, independence.** Prompts are clusters. Report repeated domains across prompts.
- **Audit D, domain map.** Build it from pilot and Part A answers, then a person signs off on labels.
  Vendor means a company named as a brand in answers in the same category. Precision and
  recall on 100 appearance-weighted domains, held back and blind, must reach 0.90 before
  any metric is computed.
- **Audit E, judge repeatability.** 10% of answers re-judged, as in 010.
- **Audit F, model changes.** Reported model per answer. A mid-study change means analyzing
  each model separately, as in 010. Gemini: Hydrogen only (§ Data), with resend and drop
  rates reported per run.
- **Audit G, redaction.** Target vendor's names and aliases must be absent from all
  `set_a_redacted` documents, checked by rule. A sample of 30 is read by a person for
  leftover clues.
- **Audit H, fetch coverage.** Share of target pages fetched by arm. Part C needs at least
  70% for a prompt to stay in, and sets A and B must be within 2 documents of each other.

## 3. Data schema

One row per answer.

| Field | Type | Source | Publishable? | Notes |
|---|---|---|---|---|
| prompt code, category, intent | string | panel | yes | no prompt text for `consumer` |
| platform, arm, wave, run time, model | mixed | ledger | yes | |
| shortlist vendors | list | judge + lexicon | codes only | reuse 010's codes |
| cited and retrieved domain counts, by class | int | responses | yes | |
| cited and retrieved domains, URLs | list | responses | never | matches 010 |
| fetched page text, documents | text | Part C | never | |
| search counts | int | responses | yes | |

### Derived variables

The shortlist set `R` (010 §3), third-party sets, and pooled Dice retention. Jaccard is
reported alongside it for outside comparisons.

## 4. Pre-registered hypotheses

### Primary family (Holm)

- **H1, sources change more than the shortlist.** `R` retention minus retrieved third-party
  retention exceeds 0.10 within prompt, on `b2b_new`, for ChatGPT and the Claude API.
  Two tests.
- **H3, the shortlist without search.** Claude API: retention between two search-on answers
  minus retention between a search-on and a search-off answer. Tested against the ±0.10
  band, in both directions.
- **H5, swapped sources.** Part C: retention between `set_a` runs minus retention between
  `set_a` and `set_b` runs, tested against the ±0.10 band.
- **H6, being covered matters.** Part C: the target vendor's shortlist rate in `set_a` minus
  `set_a_redacted`. One-sided, greater than 0, on all targets. The outcome is the target's
  real name (its lexicon key) in the shortlist `R`. A shortlisted neutral label does not
  count here (see H6c).

### Secondary (no multiplicity correction)

- **H2, weak coupling.** Within a prompt, no-shared minus shared third-party Jaccard,
  within ±0.10, on each platform.
- **H3b.** H3 on the OpenAI API.
- **H6b.** H6 is larger for lesser-known targets than well-known ones.
- **H6c, named vs described.** In `set_a_redacted` and `set_a_nameonly`, the rate at which the
  neutral label is shortlisted (the "described" outcome), reported beside the real-name rate,
  and `set_a` minus `set_a_nameonly` on the real name. Descriptive, with intervals. The pilot
  showed why: with only the name replaced, the model still shortlisted the described product
  under its label in 7 of 20 answers, and never restored the real name.
- **H7, time gap.** Same-day minus next-day source retention, within ±0.05, by platform.
- **H8, prior share.** The share of `set_a` shortlist appearances also in the same prompt's
  `none` shortlist. Descriptive, with interval.
- **H9, source support.** The share of `set_a` shortlist vendors not named in any supplied
  document. Descriptive. Because we know exactly what the model saw, this is a direct
  measure of knowledge from outside the documents.

### Controls

- **H_pos, positive control.** Within-prompt `R` retention minus cross-category retention is
  at least 0.10 with an interval above 0, on each platform. Also for third-party cited sites.
  If it fails, the study stops.
- **H_pos_C, manipulation check.** In `set_a`, document citations make up at least 80% of all
  sources the answer points to (document citations plus URLs written from memory), and the
  cited-domain overlap between `set_a` and `set_b` answers is below 0.30. If it fails,
  Part C stops.
- **H_pla, placebo.** The H1 gap on two random prompt halves, drawn within intent, within
  ±0.10, as in 010.

## 5. Model and decision rule

**Model:** nonparametric, as in 010. Pooled Dice retention, prompt-level cluster bootstrap,
2,000 draws, seed fixed at freeze, 90% percentile intervals, contrasts draw by draw. H6 uses
the same bootstrap over target vendors, clustered by prompt.

**SESOI:** ±0.10 on retention, as in 010. It equals about 1 vendor in 10, the smallest change
that would alter a shortlist claim. H6's smallest effect of interest is 0.10 in shortlist rate.

**Decision rule:**

| Result | Conclusion |
|---|---|
| Interval inside the band | Practically equivalent: publishable null |
| Interval excludes 0, extends beyond the band | Real effect: report it, revise the thesis |
| Interval excludes 0, inside the band | Detectable but negligible |
| Interval wider than the band and includes 0 | Inconclusive: do not claim a null |

**What each outcome means.**

| H3 | H5 | H6 | Reading |
|---|---|---|---|
| Null | Null | Null | Priors dominate at answer time, for these categories |
| Real | Null | Real | Sources matter, and different pages say similar things |
| Real | Real | Real | Particular sources matter, and exploration was misleading |
| Null | Null | Real | Priors dominate overall, but being covered still helps a given vendor |

**Power.** From exploration, on 40 prompts: the 90% half-width is 0.036 to 0.040 at 7 runs and
0.049 at 3 runs on the H1 contrast, and about 0.03 on a stand-in arm contrast at 3 runs per
arm. Parts A and B are adequately sized against ±0.10. Part C is the risk: 20 prompts gave a
half-width of 0.056 to 0.072 at 7 runs, so 30 prompts at 4 runs is expected to be near 0.07 and
leaves little room. **Before freeze,** run a synthetic power simulation for Part C and for H6
at target level, with the pipeline returning null on a zero effect and real on an effect above
the SESOI. Increase prompts or runs if the simulation calls for it.

**Power simulation result (2026-12-01, `results/power.md`).** 300 simulated studies per cell.
Parts A and B are adequate at 40 prompts x 6 runs (H1 half-width about 0.04, H3 0.01 to 0.03).
H5 is adequate at every Part C size tried. H6 is the binding test: its spread comes from
targets, whose shortlist rates sit near 0 or 1, and Part C cannot go much past 30 prompts
(Audit H), so runs per arm are the lever. At the H6 SESOI, REAL is returned in 63% of studies at
30 x 4, 74% at 30 x 6, 83% at 30 x 8 and 91% at 30 x 10, when read at the 95% level H6 gets in
that world; at the strictest Holm level (98%), 51%, 66%, 76% and 85%. H6b is underpowered at
every size (about 15 targets per class) and stays secondary. **Chosen: 30 prompts x 8 runs**
(Jim, 2026-12-01): the smallest size meeting zero-effect not REAL in at least 95% and SESOI
REAL in at least 80% for H5 and H6. If fewer than 30 prompts are eligible, Part C runs on the
eligible ones and the realized power is reported.

### 5a. Implementation rules, fixed with the analysis code

These settle points the text above leaves open. The analysis code (`pipeline/`) implements
them, and `pipeline/check_synthetic.sh` verifies them on planted worlds.

1. **Retrieved-list rule** (§ Data) applies to H1 on both platforms. An answer without a
   retrieved list leaves both sides of the contrast, so the shortlist and the retrieved list
   are compared on the same pairs. A prompt needs at least 4 of 6 runs with a list; with fewer
   than 20 prompts left, that platform's H1 is "not tested".
2. **Holm.** Family alpha 0.05, one-sided, over H1 x 2, H3, H5 and H6. p-values: H1 the share of
   bootstrap draws at or below 0.10; H3 and H5 the TOST p; H6 the share of draws at or below 0.
   The test at rank k reads its verdict from the interval at level 1 - 2 x 0.05 / (m - k + 1).
   A "not tested" member leaves the family and m shrinks.
3. **H6 and H6b** use the four-way table at 0.10, plus OPPOSITE when the interval lies wholly
   below 0. The H6 bootstrap resamples prompts, stratified by target class.
4. **Cross-arm pairs** for H3, H3b and H5 use all run pairs, not only same-run pairs.
5. **H_pos_C** is judged on point estimates; intervals are reported beside them.
6. **H_pla** fails only when the half-difference is REAL. With 20-prompt halves the
   interval (half-width 0.06 to 0.09) is often inconclusive, which is not a failure (as in 010).
7. **H2** uses cited third-party sites, on pairs where both answers have a third-party site
   and a shortlist, as the mean of per-prompt differences (the exploration's definition).
8. **H7** uses cited third-party sites. Same day = equal run dates, next day = one day apart;
   pairs two days apart are left out.
9. **H8** compares with the union of the prompt's `none` shortlists. **H9** extracts lexicon v3
   brands from each supplied document's title and text.
10. **Audit consequences.** An Audit H failure removes the prompt from all of Part C. An Audit G
    rule failure removes the prompt from H6 only. A clue left behind in Audit G's human read
    triggers a robustness refit without the prompt. Audit E (judge agreement at least 0.90) is
    reported and does not block the analysis. A search-on answer with no search is flagged
    and kept, except where the retrieved-list rule removes it.
11. **Consumer panel.** It is one category, so the cross-category H_pos cannot be computed
    there; the panel reports H1 only, as generalization.
12. **Sign-off files** the confirmatory run requires under `data/raw/study/`:
    `domain_map_signed.csv`, `audit_d_signoff.json`, `audit_g_signoff.json` and
    `judged_rejudge_study.jsonl`. The analysis stops with an error if any is missing.

## 6. Known traps for this design

- **Prior contamination.** The model's knowledge comes from the web, so search off is not
  "no sources ever".
- **Selection in search.** In observational data, the model chooses when to search. Part B
  assigns it.
- **Replay is not retrieval.** Part C supplies pages in a way no product does. Its results
  may not transfer. Part B and Part A anchor the comparison, and we report `set_a` against
  the matching search-on answers.
- **Redaction is a blunt edit.** Removing sentences changes more than a name, and pages can
  read oddly. Audit G limits this. Removing only the name, as a second redaction form, is a
  robustness check.
- **Echo in reverse.** A vendor site might be cited because it was named, or named because
  it was retrieved. H1 and H2 use third-party sets to reduce this, but do not resolve it.
- **Bounded by list length.** All comparisons against short lists need the size-matched check.
- **Concentrated markets.** Well-known categories favor our hypothesis. Report by category
  and by the between-prompt baseline.
- **Fresh prompts in old categories.** The new prompts share categories with exploration, so
  this tests new prompts in familiar markets, not new markets.

## 7. Robustness checks

1. Positive controls first. If they fail, stop.
2. Placebo must be null.
3. Size-matched shortlist on every H1 comparison.
4. Chance-corrected retention, using the between-prompt baseline.
5. Vendor labels: reviewed map against automatic.
6. All named brands instead of lexicon brands.
7. Only pairs where both answers cite something.
8. Per-category and per-intent refits. Watch power.
9. Per-model refits, if Audit F finds a change.
10. Mention set instead of `R`, in case of a judge change.

## 8. Deliverables and sequence

1. **Backlog clears.** 010 Stage 2 and 011.
2. **Pilot** of 5 prompts on all routes and arms: OpenAI search-off,
   real costs, fetch success. STOP for Jim's go/no-go, with the budget updated. Done
   2026-12-01: 5 of 009's prompts (exploration prompts, so the confirmatory panel stays
   unused), $10.46, report in `results/pilot_report.md`.
3. **Freeze** after the power simulation and pilot. Two commits, per `docs/workflow.md`.
   Done 2026-12-01.
4. **Part A** collection, then build and sign the domain map (Audit D). STOP.
5. **Part B** alongside Part A, then **Part C** after its document sets are built. STOP before
   Part C spending.
6. **Pipeline and audits**, then results. STOP for Jim's review.
7. **Article, dataset through the release gate, companion blog post.**

## 9. Notes for the write-up

- Lead figure: shortlist retention by arm, from search on through search off, swapped and
  redacted.
- Framing: what changes when sources change. The practical result is H6b: whether lesser-known
  vendors depend more on being named.
- Sample size is reported as "N citations evaluated (in this study)".
- Publish the equivalence bounds. Keep the point that search off still reflects past web content.
- The research note `ai-sources-vs-shortlist` is exploratory and cites this spec. Update it with
  a link when results publish.

## Decisions (Jim, 2026-11-03)

1. **OpenAI API arm:** included in Part B. Its result stays secondary (H3b), and it describes the
   API, not ChatGPT.
2. **Firecrawl:** allowed as Part C's fallback, capped at 10,000 credits.
3. **Perplexity:** not included.
4. **Judge:** pin the production judge current at freeze in a new `harness/judge_pin.json`, recording
   its commit, model, reasoning effort and file hashes. Do not reuse 010's pin (`gpt-5.6-luna`), since
   production has moved on. Re-judge a seeded 10% sample of 010 Stage 1 answers with the new pin and
   report agreement with the old labels. Every 012 answer uses the one pin, so 012's own comparisons
   do not depend on the bridge. If shortlist membership agrees on under 90% of the vendors in the
   sample, comparisons with 010 are reported as not directly comparable.

## Decisions (Jim, 2026-12-01, after the pilot)

1. **Judge pin.** `gpt-6-luna`, reasoning effort `none`, the production value on Vercel, at
   spyglasses `bb89c11a9`, recorded in `harness/judge_pin.json`. The 010 bridge still runs.
2. **Per-document cap** 12,000 tokens.
3. **Set B** excludes pages shared with set A, then backfills. Run pairs are chosen among
   feasible pairs, and Part C draws its prompts from eligible prompts only (§ Part C).
4. **Gemini** on Hydrogen only, with resends.
5. **H6 label rule.** Real name is the primary outcome; the shortlisted label is the
   secondary "described" outcome (H6c). `set_a_nameonly` stays as the robustness arm.
6. **Consumer panel** drawn from prompts the exploration did not use.
7. **ChatGPT H1** drops answers without `search_results`, under the rule in § Data.
8. **Manipulation check** as defined in H_pos_C.
9. **`none` arm** kept separate from Part B's search-off arm.
10. **Lesser-known targets** as first specified; no `set_a` eligibility rule, which would
    need set A run before targets are fixed.
11. **Target's own pages** kept in `set_a_redacted`, redacted.
12. **Request framing** and **staged batching** as in § Part C.
13. **Dependencies.** trafilatura and pypdf added to `pyproject.toml`.
14. **Audit G (pilot).** Jim read every redacted pilot document. The one question, whether
    one target's short name was confused with a longer vendor name that starts with it, was
    checked: they are separate lexicon entries, the redaction removed only the whole word,
    and the other vendor's mention counts were unchanged.

15. **Part C size** 30 prompts x 8 runs per arm (power simulation); target classes scale to
    6 of 8 and 2 of 8.
16. **Start.** Part A run 1 at 2026-12-01 21:00 ET (go given at 09:45 ET that day), so no run
    is late by design.

## Deviations from the frozen spec

1. **One consumer prompt is not sent through DataForSEO** (Jim, 2026-12-05). DataForSEO's
   `keyword` field takes at most 2,000 characters; one consumer prompt is 2,341 and was
   rejected on every attempt (`40501 Invalid Field: 'keyword'`). It is dropped on the ChatGPT
   and Gemini routes only and stays on Claude. Prompts are never truncated. The harness now
   also encodes `%` as `%25` and `+` as `%2B`, which DataForSEO would otherwise decode (no
   other prompt in either panel contains them, so nothing sent so far was altered).
2. **Part A restarted** (Jim, 2026-12-05). The driver waited for that rejected prompt, so run 1
   (2026-12-01 21:00, on time) was never marked complete and runs 2 to 6 were never sent. No
   call was paid twice. Collection restarts with six fresh runs on the frozen pattern:
   2026-12-05 21:00, 12-06 09:00 and 21:00, 12-07 09:00 and 21:00, 12-08 09:00. The first
   attempt's run 1 is kept as "run 0" in `data/raw/run0_20261201/`, is not part of the
   confirmatory analysis, and may be added back as a robustness check. The driver now
   (a) stops blocking the next run when a run is still incomplete 2 hours after its time
   (retries continue, and a notification fires once), and (b) logs each late run once.
3. **Domain map: an instrument fix and three Audit D draws** (Jim, 2026-12-08).
   - *Draw 1* (100 pairs, seed 20261103) failed: precision 0.60, recall 0.86 (B2B 0.90 /
     0.88; headphones 0.05). The automatic rule built its vendor name list from every name
     the judge returned, including names the judge itself marked as passing mentions; in
     consumer answers those are mostly cited sources (review sites, publishers). The fix
     keeps only names the judge placed as options (top choice, one of many, cautioned
     against), in every category (`answers12.vendor_keys`). The correction pass's labels,
     made without seeing any draw, were locked; draw 1's human labels joined the map.
   - *Draw 2* (seed 20261104, pairs not in draw 1) missed: precision 0.95, recall 0.75.
     The sheet showed a domain and two URLs, which cannot tell a labeler whether the
     answers offered a company, so most disagreements were small software companies the
     answers never name, labeled vendor on a broader reading ("any competing product").
     Draw 2's labels did not join the map.
   - *The rule, made operational*: vendor = the company's own site (or a regional or
     alternate domain) when the answers in that category present the company as an
     option on any run or platform; everything else is third party. Before draw 3 was
     labeled, the whole map was swept against each category's option list (106 labels
     changed, in both directions); draw 1 labels that conflict with the rule stay as
     the person decided.
   - *Draw 3* (seed 20261105, pairs in neither earlier draw) gives the labeler each
     category's option list (the definition's input, not the map's output) and is the
     Audit D check, with the same 0.90 thresholds.
   The automatic labels the robustness check compares against use the fixed rule. No
   hypothesis or decision rule changes.
4. **Vendor redefined: a company whose own site markets a product for the category's job** (Jim,
   2026-12-08, before any metric). §2 defined a vendor as "a company named as a brand in
   answers in the same category". Draws 2 and 3 of Audit D showed that definition cannot be
   checked blind: a labeler can only apply it by seeing which brands the answers named,
   which is the information the map itself uses, and in both draws the person's blind
   labels instead followed whether the site's company sells a competing product (draw 3:
   precision 0.96, recall 0.76 against the "named" map, with every missed vendor a
   competitor the answers never offered). The new definition is also closer to the
   construct: a competitor's own content is not an independent source whether or not an
   answer names it.
   - *Definition*: vendor = the company's own site (or a regional or alternate domain)
     when that site markets a product or module for the category's job, named by the
     answers or not. Modules of large platforms and add-ons that run inside another product
     count when they are marketed for the job; a brand's own store counts. Publishers,
     review and comparison sites, multi-brand retailers (house brands included), government,
     standards bodies, consultancies, generic hosts, and companies marketing a different job
     are third party.
   - *Map*: two reviewers relabeled every pair outside draws 1 and 2 under this definition
     (categories split between them, calibrated on the person's draw 1 and 2 labels),
     without access to any blind sheet; a third pass checked every pair left in a generic
     "publisher" bucket against its homepage title and description. The person's labels
     from draws 1 and 2 join the map (one draw-2 slip, a review site, corrected by the
     person); the seven draw-1 labels adjusted toward the earlier rule are reverted.
   - *Audit D*: draw 3 was labeled against the option list, a rule since replaced, and is
     reported but neither scored as the check nor added to the map (scored against the
     relabeled map: precision 0.82, recall 0.79). Draw 4 (seed 20261106; pairs in none of
     draws 1 to 3, and leaving out every domain whose map label the person saw during the
     audit) is labeled under the final definition by the same method (domain, example URLs,
     homepage) and is the Audit D check, with the same 0.90 thresholds.
   - *Robustness*: every confirmatory metric that uses vendor or third-party sets is
     repeated with the earlier "named" labels (`vendor_named` in the signed map).
   - *Exploratory, not pre-registered*: competitors whose own content is cited in a
     category's answers while the company is never presented as an option there
     ("cited, never recommended"): how many there are, their share of cited vendor
     domains, and how that differs by platform. Reported as description, with no test.
5. **Audit D design problem: the blind check as specified could not work** (Jim,
   2026-12-08). Recorded here and in the dataset documentation; not part of the article
   or blog post (Jim). §2 asked a person to label 100 held-back domains blind and required
   precision and recall of 0.90. That design had no workable definition a blind labeler
   could apply: "named as a brand in answers" needs the answers, and showing the labeler
   the named brands tells them what the map uses. Four draws were made while the
   definition was being fixed (raw results: 0.60 / 0.86, 0.95 / 0.75, 0.82 / 0.79, and,
   under the final definition, 0.94 / 0.86). In draw 4, one disagreement was a map error
   (fixed afterwards; the recorded score is the raw one) and six were boundary calls on
   adjacent jobs, in both directions. Recall stayed below 0.90, and further draws would
   mostly test sampling luck at about 35 vendors per draw, so the draws stop here.
   - *Gate replaced*: instead of the 0.90 gate, every confirmatory result that uses vendor
     or third-party sets is computed under three label sets carried in
     `domain_map_signed.csv`: `vendor` (main), `vendor_broad` (adjacent-job tools also
     counted as vendors) and `vendor_named` (the original "named in answers" rule). Vendor
     shares of all cited and retrieved appearances: 33% main, 38% broad, 29% named. A
     conclusion is reported as holding only if it holds under all three; otherwise the
     disagreement is reported. The analysis code's Audit D gate is changed to read this
     rule (owed with the three-set analysis code, before any confirmatory run).
6. **Exploratory, after the results: page coverage and prior knowledge** (Jim, 2026-12-09).
   Added after the confirmatory results were seen, so it is description only, with no test.
   For each Part C prompt and each lexicon vendor named on at least one `set_a` page: the
   share of `set_a` pages naming it, its `none`-arm shortlist rate (prior) and its `set_a`
   shortlist rate, crossed in `pipeline/25_page_coverage.py` -> `results/page_coverage.md`.
   It asks whether vendors the model shortlists from pages are both known to it and named
   on many of the pages. It cannot separate the two: well-known vendors are also named on
   more pages.
