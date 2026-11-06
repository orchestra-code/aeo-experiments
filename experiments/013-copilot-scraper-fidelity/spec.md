# A commercial Copilot scraper names the same brands as a person using Copilot: study spec

**Status:** DRAFT, not frozen. Nothing has been collected.
**Frozen commit:** not yet
**Frozen date / seed:** not yet
**Experiment slug:** `013-copilot-scraper-fidelity`

> Freeze rule: §4 (hypotheses) and §5 (model and decision rules) are fixed before
> wave 1 is collected. Frozen with the spec: the prompt panel (009's 40 prompts,
> public), the arm registry, the vendor request settings, the hand collection
> protocol and the analysis code. The brand lexicon is instrument data, not a
> hypothesis: it is extended from wave 1 answers and frozen before any confirmatory
> metric is computed (§5). The pilot criteria in §A are fixed before the pilot runs.
> Any later change is logged under Deviations.

---

## A. Pilot criteria (fixed before the pilot runs)

The pilot is 10 prompts (every fourth item of 009's panel, `b2b_01`, `b2b_05`, ...,
`b2b_37`) on one day, through every arm in the arm table, plus `ui_signed_in` (below).
None of it enters the confirmatory analysis. Each criterion passes or fails as written.

- **G0, hand collection works.** 10 signed-out chats in one session, with no sign-in
  wall and no daily cap message. If a wall or cap appears, record the prompt count at
  which it appeared and the exact message. A cap below 40 chats a day means the
  signed-out reference cannot be collected as designed, and STOP 1 decides the
  reference.
- **G1, the scraper returns answers.** `bd_copilot` returns a usable answer (Audit A)
  on the first attempt for at least 8 of 10 prompts, and for 10 of 10 within 3 attempts.
  If it fails, the study stops after the pilot. The reliability result is reported on
  its own, because it answers part of the question.
- **G2, the parsers read what was shown.** For all 10 answers per arm, the parsed answer
  text and the parsed source links match the page as the collector saw it (hand
  collection) or the vendor's own HTML field (vendors). Checked by hand.
- **G3, the scraper reaches Copilot chat.** Every `bd_copilot` record's `url` field is on
  `copilot.microsoft.com`, and no answer is a Bing results page or a sign-in page.
- **G4, the lexicon covers the answers.** Names the lexicon cannot place make up no more
  than 2% of names per arm (009's rule).
- **G5, the scraper answers in time.** At least 9 of 10 first-attempt `bd_copilot`
  answers arrive within 30 minutes of submission.

The pilot also records, without a pass mark: what the Copilot page shows about mode or
model; the latency distribution; how sources appear in each arm; and the signed-out
against signed-in brand overlap on the 10 prompts.

## 0. One-paragraph summary

Microsoft Copilot (copilot.microsoft.com, also in Edge and Windows) has no public API
that returns its answers. Copilot also routes requests across models from more than one
provider, adds its own instructions and searches Bing, and it does not show which model
answered. So an API call to any one model, even with Bing grounding, measures something
else. Tools that track brands in Copilot therefore use scrapers that drive the consumer
page. We test whether a commercial Copilot scraper (Bright Data) returns usable answers
reliably, and whether those answers name the same brands as a person typing the same
prompt into Copilot, compared with how much Copilot varies from day to day on its own.
As a secondary question, we test whether Bing's Copilot Search, scraped through SerpApi,
names the same brands as Copilot chat. 40 synthetic B2B software prompts from 009 run on
3 non-consecutive days. One published comparison by a competing vendor reports Bright
Data returning answers on 0.3% to 16% of Copilot requests, so we expect reliability,
not brand overlap, to be the harder test.

## 1. The claim we can and cannot make

**What this design measures:** for 40 synthetic B2B software buying prompts with no
location in them, on three days, from one collector in the United States: how often the
scraper returns a usable Copilot answer and how long it takes; and how closely the
brands in its answers match a signed-out person's Copilot answers, relative to how
closely Copilot matches itself across days.

**What this design does NOT measure:**
- **Signed-in, personalized Copilot.** The reference is a signed-out session (unless STOP
  1 changes it). People who use Copilot signed in, with history and memory, may see
  different answers. The pilot's 10-prompt signed-in comparison gives a first look and
  nothing more.
- **Microsoft 365 Copilot**, the work version. It is a different product, grounded on
  an organization's own data as well as the web, with its own API.
- **Which model answered.** Copilot does not say, and the router may choose differently
  per request or per day. The day-to-day reference floor absorbs that variation; it does
  not identify it.
- **The searches Copilot runs.** Neither the scraper nor the Copilot page exposes them.
  This study does not measure search queries or search rankings.
- Location-dependent prompts, other languages, other categories, other scraping vendors,
  and human buyer phrasing (the prompts are synthetic, as in 009).
- Whether automated collection from Copilot is allowed under Microsoft's or a vendor's
  terms. That is not an empirical question and this study does not address it.

**Defensible claim:** "Across N answers evaluated in this study, a commercial Copilot
scraper returned a usable answer for X% of requests, and its answers named the same
brands as signed-out Copilot [within / X points outside] Copilot's own day-to-day
variation, for B2B software prompts with no location in them."

**Indefensible claims:** "The scraper shows what Copilot users see" (signed-in users are
not measured); any claim about a model inside Copilot; any claim about other vendors,
other dates or Microsoft 365 Copilot; any claim that a reliability figure holds after
the study window, because scrapers change when the page changes.

### Mechanistic prior

If the scraper drives the same signed-out page a person sees, its answers come from the
same router, the same instructions and the same Bing searches. Brand overlap should then
sit close to Copilot's own day-to-day floor, as 009 and 011 found for Claude surfaces
that share a search backend. Two things could widen the gap: the vendor's sessions may
come from data-center or proxy addresses that Copilot treats differently, and a vendor
may time out on slow answers and keep only the fast ones. Bing Copilot Search is a
different page with a different answer format, built into search results, so we expect
a larger gap there.

## Arms, allocation and wave procedure

| Arm | Surface | How | Settings | Role |
|---|---|---|---|---|
| `ui_signed_out` | copilot.microsoft.com, signed out | by hand, fresh private window per chat | default mode, nothing changed | **reference** |
| `bd_copilot` | copilot.microsoft.com | Bright Data Copilot scraper, async trigger | `country: US`, nothing else set | **primary** |
| `serp_copilot_search` | Bing Copilot Search | SerpApi, `engine=bing_copilot` | US settings if the API offers them (pilot checks) | secondary |
| `ui_signed_in` | copilot.microsoft.com, signed in | by hand, personal Microsoft account, memory and personalization off | default mode | **pilot only**, descriptive |

`bd_copilot` is submitted twice per prompt per wave (`r1` and `r2`, 10 minutes apart).
`r1` enters every gap. `r2` doubles the reliability sample and gives the scraper a
within-day floor. The vendor's internal retries are not visible to us; our own retries
are logged as attempts.

**Allocation.** 40 prompts x 3 waves. Hand collection: 120 signed-out chats, plus 20
pilot chats. Bright Data: 240 records plus retries and the pilot, hard cap 600 records on
the ledger, within the vendor's free monthly allowance. SerpApi: 120 searches plus the
pilot, hard cap 200. Keys come only from this repo's `.env.local` (`BRIGHTDATA_API_TOKEN`,
`SERPAPI_API_KEY`, not yet added).

**Wave procedure** (non-consecutive days; one collector, one browser profile, one place):
1. Start of the session: trigger `bd_copilot` `r1` for all 40 prompts in the order drawn
   from the seed, then `r2` 10 minutes later; run `serp_copilot_search` for all 40.
2. The collector runs 40 signed-out chats in randomized order under
   `harness/ui_collection_protocol.md`: a new private window per chat, paste the prompt
   unchanged, wait for the answer to finish, expand the sources, save the page
   ("Webpage, Complete") as `e013-w<wave>-ui_signed_out-<item>.html`. Never use Copilot's
   share link, which creates a public page.
3. Ingest: `ui_signed_out` must reach 40 of 40. A `bd_copilot` request with no usable
   answer 30 minutes after submission is retried, up to 3 attempts in total, all logged.
   Requests still missing at the end of the day stay missing.

## 2. Data-quality audits (run before the model)

- **Audit A: usable answers.** Per arm x wave: errors, timeouts, empty answers, sign-in
  or cap pages, answers under 300 characters, answers not in English, refusals, replies
  that only ask a question back, truncated answers (ends mid-sentence or under half the
  reference's length for the same prompt and wave). An answer is usable if it is none of
  these. Clarifying-question replies are scored on the first reply (009, deviation 1).
  Answers with zero extracted brands are reported but stay usable.
- **Audit B: what the labels mean.** "Brand named" = lexicon alias match in the answer
  text for the prompt's category, with any labeled sources block stripped
  (`pipeline/brands.py`, copied from 011). "Source" = a link Copilot shows as a source
  for the answer: the sources panel on the saved page; Bright Data's `sources` items
  with `cited: true`; SerpApi's `references`. The three capture the same thing in
  different forms, so domain results are descriptive.
- **Audit C: independence.** 40 prompts, 2 per category. Inference is a prompt-level
  cluster bootstrap; R5 resamples categories.
- **Audit D: extraction validity** (signed by Jim Wrubel). A 30-answer random spot
  check, arm-blind, stratified across arms, read by hand: brand precision at least 0.95
  and recall at least 0.90, else refine the lexicon, log it and re-check. The same
  sample checks that each parser kept the whole answer.

## 3. Data schema

One row per answer (prompt x arm x wave x replicate).

| Field | Type | Source | Publishable? | Notes |
|---|---|---|---|---|
| item_id, category, intent | str | 009 prompts | yes | |
| prompt text | str | 009 | yes (already public) | synthetic |
| arm, wave, replicate, run_date | str/int | ledger | yes | |
| answer text, answer HTML | str | saved page / vendor | **never** | data/raw only |
| brands (ordered) | str[] | lexicon | yes (public facts) | |
| sources | str[] | saved page / vendor | derived-only | domains publish |
| usable, failure_reason, attempts | bool/str/int | Audit A / ledger | yes | |
| submitted_at, returned_at, latency_s | ts/float | ledger | yes | vendor arms |
| chars, n_brands, n_sources | int | derived | yes | |
| mode_shown | str | collector notes / page | yes | whatever the page displays |
| vendor record id, vendor url | str | vendor | **never** | the url is a chat on Copilot |

### Derived variables

Jaccard with empty-vs-empty = NaN; truncated normalized RBO (p = 0.9) on brand order;
registered-domain heuristic as in 009. All from `aeo_research.overlap`.

## 4. Pre-registered hypotheses

Pair conditions: **within:ui** = same prompt, `ui_signed_out`, different waves (3 pairs
per prompt). **cross:arm|ui** = same prompt, same wave, arm (`r1`) vs `ui_signed_out`
(3 pairs per prompt). Gap = mean(within:ui) - mean(cross:arm|ui). Positive means the arm
is further from Copilot than Copilot is from itself.

**Primary (one test, no multiplicity correction): H1, brand-set Jaccard gap** for
`bd_copilot`: equivalent to 0 within +/-0.10.

**Coverage condition on H1.** H1 is computed on prompt-waves where `bd_copilot` returned
a usable answer within 3 attempts. If that is under 80% of the 120 prompt-waves, H1 is
reported as INCONCLUSIVE, because the answers that came back may not represent the ones
that did not (§6).

**Reliability (descriptive, with a pre-registered summary):** first-attempt usable rate
and usable-within-3-attempts rate for `bd_copilot`, each with a 90% interval (Wilson,
then a prompt-level cluster bootstrap as a check), per wave and pooled, over all `r1`
and `r2` requests. Latency median, 90th and 99th percentiles. Failure reasons by count.

**Secondary (no multiplicity correction, labeled as such):**
- **H2, Copilot Search against Copilot chat:** H1's gap for `serp_copilot_search`,
  TOST +/-0.10.
- **Brand order:** RBO gap for both arms.
- **Scraper repeat floor:** `bd_copilot` `r1` vs `r2` same-wave overlap, against its
  across-wave overlap. Descriptive.

**Descriptive (no verdict):** cited-domain gaps; sources per answer; brands per answer;
answer length.

**H_pos (positive control; the study stops if it fails):** same-prompt cross-arm brand
Jaccard (both arms vs `ui_signed_out`, pooled) exceeds cross-category cross-arm brand
Jaccard by at least 0.10, with a 90% CI excluding 0. It catches a broken join or
extraction.

**H_pla (placebo):** the H1 gap on odd vs even prompt numbers, TOST +/-0.10. It does not
gate the analysis, because the split doubles the interval width (009, deviation 8). A
REAL placebo gap is reported as a caveat on H1.

## 5. Model and decision rule

**Model:** nonparametric, as in 009 and 011. Pair-mean contrasts via
`aeo_research.overlap.cluster_boot` (prompt-level cluster bootstrap, 2,000 draws, 90%
percentile CI, seed = freeze date as YYYYMMDD).

**SESOI:** 0.10 absolute Jaccard, the house band, the same as 009 and 011 so results
compare directly: about one brand swapped in roughly half of a 5 to 10 brand answer.

**Decision rule (TOST, absolute scale):**

| Result | Conclusion |
|---|---|
| CI entirely inside +/-SESOI, includes 0 | Practically equivalent: passes |
| CI inside +/-SESOI, excludes 0 | Detectable but negligible: passes |
| CI excludes 0, extends beyond band | Real gap: report its size |
| CI wider than band, includes 0 | **Inconclusive: do not claim a null** |

**Power:** to be simulated before the freeze (`pipeline/power_sim.py`), from the pilot's
per-prompt overlaps resampled to 40 prompts and shifted to planted gaps of 0, 0.03,
0.055, 0.075, 0.10 and 0.125, with the coverage condition applied at 100%, 90% and 80%.
Copilot's own day-to-day variation is unknown until the pilot, so the table is filled at
STOP 1. If the pass rate at a true gap of 0 is under 0.80, STOP 1 considers more prompts.

**Lexicon protocol.** Start from 011's frozen `lexicon_v1` (sha256 `72879474…f87a`,
a superset of 010's v3 and 009's v2.1) because the prompts are the same. Haiku 4.5
proposes brand names from all wave 1 answers. Curation follows
`009/harness/lexicon_rules.md` and the two rules in 011's freeze record (source-only
mentions dropped; retired products dropped). A person reviews flagged rows and rows
matching five or more answers. The sha256 is recorded here before any confirmatory
metric. Waves 2 and 3 are checked the same way as in 011 (extend if more than 2% of names
are missing). Audit D validates it.

## 6. Known traps for this design

- **Selection by failure.** If slow or heavily researched answers fail more often, the
  answers that come back are a biased sample. One vendor's published latency data for
  Copilot (median about 63 seconds, 99th percentile about 21 minutes) says slow answers
  exist. The coverage condition (§4), R6 and the 30-minute retry rule address this, and
  the write-up reports which prompts failed.
- **A black-box instrument.** We cannot see whether the vendor runs signed in or out,
  from what kind of address, in which mode, or with what retries. Any change it makes
  mid-study is invisible unless the output format changes. R3 drops each wave in turn.
  Every vendor response is stored whole in data/raw so a format change can be found
  later.
- **A moving target.** Copilot's router can change models without notice. Both arms
  query the same day, and the reference floor is measured the same way, so day effects
  hit all arms. They are not identified.
- **Different capture.** The hand arm is a saved page; the vendors return their own
  text and HTML. Brands come from plain text in all arms after the same stripping, and
  G2 and Audit D check that each parser keeps the whole answer.
- **Signed-out limits.** Copilot may cap signed-out chats per day or show a sign-in
  wall partway through a session. G0 tests this. The protocol never works around a cap
  (no extra profiles or addresses); a capped wave finishes the next calendar day and is
  logged.
- **Location.** The collector's address is in the United States (Pittsburgh). The
  vendor is set to the United States and cannot be set to a city. The prompts contain
  no location, as in 009, so this should matter little, but it is a difference.
- **One browser profile's history.** Signed-out private windows hold no history, which
  is why each chat gets a new one. The signed-in pilot account has memory and
  personalization off and is used for nothing else.
- **Public share pages.** Copilot's share link creates a public page. The protocol never
  uses it.
- **Two different Copilot pages.** Copilot Search inside Bing and Copilot chat are not
  the same product. Results for one are never reported as results for the other.

## 7. Robustness checks

1. H_pos first; if it fails, stop.
2. H_pla reported.
3. R1: top-10 brands instead of all brands.
4. R2: RBO on brand order.
5. R3: drop one wave at a time.
6. R4: nothing censored. Unplaced Haiku names added to each answer's brand set, both
   sides.
7. R5: category-level cluster bootstrap.
8. R6: missing counted as failure. Prompt-waves with no usable `bd_copilot` answer scored
   as an empty brand set (Jaccard 0), so the gap shows what a user of the scraper would
   get, failures included.
9. R7: exclude hand chats flagged in collector notes.
10. R8: `r2` in place of `r1`.

## 8. Deliverables and sequence

1. **STOP 0: Jim reviews this draft**, including the open questions in §10.
2. Keys added to this repo's `.env.local` (Jim).
3. Harness: `harness/collect_brightdata.py` (trigger, local ledger, polling, record cap,
   retries), `harness/collect_serpapi.py` (ledger, cap), `harness/ingest_ui_html.py`,
   `harness/ui_collection_protocol.md`, `harness/make_ui_sheet.py`; parsers in
   `aeo_research/copilot_answers.py` with tests.
4. Pilot (§A), report in `results/pilot_report.md`.
5. **STOP 1: pilot review.** G0 to G5, the reference choice, the power table.
6. Analysis pipeline, built and dry-run on synthetic data before the freeze: planted
   equivalent and divergent arms are recovered, and `03_model.py` exits non-zero when
   H_pos fails.
7. Freeze (two commits), record the hash and seed. Push.
8. Wave 1. Lexicon candidates, curation, **STOP 2: Jim reviews the lexicon**, freeze.
9. Waves 2 and 3.
10. Audit D (signed), model, robustness suite.
11. **STOP 3: results review.**
12. Only if approved: article, release, companion blog post (EN and DE).

## 9. Notes for the write-up

- Lead with reliability: the share of requests that came back usable, by wave, with
  failure reasons. Then the brand gap against the +/-0.10 band, with Copilot's own
  day-to-day overlap as the reference.
- Say plainly that the reliability figure describes one vendor in one window, and that
  scrapers change when the page changes.
- Say plainly that the reference is signed-out Copilot, and what that leaves out.
- Sample size phrased as "N answers evaluated (in this study)". Answers are never
  published.
- Publish the equivalence bound and the power table.

## 10. Open questions for STOP 0

1. **Reference: signed out or signed in?** Signed out is the default here: it matches
   what a scraper can most plausibly reach, and it has no history to control. Signed in
   is closer to how many people use Copilot. The pilot measures both on 10 prompts, and
   G0 may force the choice.
2. **Hand capture: saved page or the copy button?** The saved page keeps the sources
   panel and the formatting, and needs a parser (G2). The copy button may drop sources.
3. **Keep the Copilot Search arm?** It costs nothing to collect and answers whether a
   cheaper, simpler scraper is a stand-in for Copilot chat. It also adds a parser.
4. **A second chat scraper?** Adding another vendor for Copilot chat would show whether
   a reliability result belongs to Copilot or to Bright Data. None is in the design yet.

## Deviations from the frozen spec

None yet.
