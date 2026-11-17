# Public collection names the same brands a paying Copilot or Gemini user sees: study spec

**Status:** DRAFT, not frozen. STOP 0 decisions recorded 2026-11-17 (§10). No study
prompt has been run on any arm.
**Frozen commit:** not yet
**Frozen date / bootstrap seed:** not yet
**Sheet order seed:** 20261117 (fixed at this draft, before any 013 data)
**Experiment slug:** `013-scraper-vs-subscriber`

> Freeze rule: §4 (hypotheses) and §5 (model and decision rules) are fixed before
> wave 1 is collected. Frozen with the spec: the prompt panel (009's 40 prompts,
> public), the arm table, the request settings, the hand collection protocol
> (`harness/collection_protocol.md`) and the analysis code. The brand lexicon is
> instrument data, not a hypothesis: it is checked against wave 1 answers and frozen
> before any confirmatory metric is computed (§5). The pilot criteria in §A are fixed
> before the pilot runs. Any later change is logged under Deviations.
>
> This spec replaces the 2026-11-06 draft of 013 (a Copilot chat scraper against
> signed-out Copilot). That draft never ran. The vendor's Copilot dataset refused
> collection, and Copilot chat asked for sign-in, so neither its test arm nor its
> reference could be collected (§A0).

---

## A0. Pre-draft findings (2026-11-08 to 2026-11-17)

None of these used a study prompt.

- **No Copilot chat scraper is in reach.** On 2026-11-08 Bright Data's Copilot dataset
  answered "This dataset does not support collection" (HTTP 400), and one other vendor
  had dropped its Copilot endpoint. SerpApi's `bing_copilot` engine returned 4 of 4
  test answers from Bing's Copilot Search page (`bing.com/copilotsearch`), in 17 to 38
  seconds, with answer blocks, a reference list and direct URLs. It caches results
  for an hour unless `no_cache=true` is sent, and it accepts a city as `location`.
  Copilot Search is a search-results page with an AI answer. It is not Copilot chat.
- **Copilot chat asks for sign-in.** On 2026-11-08 `copilot.microsoft.com` asked for
  sign-in, so a signed-out reference is not available. Microsoft 365 subscribers use
  Copilot signed in, at `copilot.cloud.microsoft` or `copilot.com`. Its page has a
  switch between **Chat** and **Cowork** (an agent mode). This study uses Chat.
- **The Gemini scraper reports Flash-Lite.** DataForSEO's Gemini LLM scraper, on 009's
  40 prompts in 004's main waves (2026-11-06, -08, -10), reported `3.5 Flash-Lite` on
  117 of 121 tasks and `3.6 Flash` on 4. That matches Google's free tier (Flash-Lite,
  with Auto routing that sometimes picks a larger model).
- **The paid Gemini default changed.** Google's Gemini app moved its default to the
  Gemini 4 family. We expect a signed-in Workspace user's default to show as
  "4 Hydrogen", with Thinking off. The pilot records what the picker shows.
- **Exports.** Gemini in Workspace has no bulk export. Each chat can be exported to a
  Google Doc, and that Doc holds the chat's URL, the prompt, the answer and a numbered
  sources list with URLs. A Drive folder of these Docs downloads as one zip with one
  Word file per chat; the Word file keeps the same parts, with the sources as real
  links. Copilot's record is the "Copilot Chat activity history" download on the
  account's privacy page: one CSV of every chat on the account
  (`CreatedAt, MessageContent, Author, ChatName`), with no date filter, so the Copilot
  account is used for nothing but this study. Times are UTC with an offset. Per chat it
  holds the prompt, a placeholder ("Searching for solutions..."), and the answer in
  Markdown. Citations show only as inline markers, with no links, and there is no chat
  id, only the chat's automatic name. (The other export link in that box, for
  Microsoft 365 apps, came back with a header and no rows.) Each Copilot answer can
  also be exported to a Word file in OneDrive, and Word for the web downloads it as
  Markdown: the answer with its source links (shortened titles and full URLs), but no
  prompt and no time. On the one real pair (2026-11-17) the Markdown's text matched
  the CSV answer exactly once links and markers were set aside, and its 2 source links
  matched the CSV's 2 citation markers.

## A. Pilot criteria (fixed before the pilot runs)

The pilot is 10 prompts (004's pilot items: `b2b_01, 06, 09, 14, 17, 22, 25, 30, 33,
38`, one per category pair) on one day, through every arm. None of it enters the
confirmatory analysis. Each criterion passes or fails as written.

- **G0, hand collection runs.** The collector completes 10 `cp_paid` and 10 `gm_paid`
  chats with no usage-cap message, sign-in wall or error answer that survives one
  redo. Time per chat is recorded. The projected time for one 80-chat wave is 4 hours
  or less; otherwise STOP 1 considers splitting a wave over two sittings on the same
  day.
- **G1, the exports hold every chat, whole.** The Copilot activity CSV holds all 10
  pilot chats, each with its prompt as the user message and its answer, and each has
  one Markdown file joined to it by answer text (similarity at least 0.5; the real pair
  scored 1.0). All 10 Gemini Word files are found and parse into prompt, answer and
  sources. On 3 chats per platform the collector compares the parsed answer and
  sources with the page and confirms nothing is missing. The pilot records, per
  Copilot chat, the number of citation markers in the CSV against the number of source
  links in its Markdown file, and how long after the block the CSV held every chat. If
  the Markdown route fails, Copilot sources are out of scope and only brands are
  compared there.
- **G2, the automated arms return.** `cp_search`: at least 9 of 10 usable on the first
  attempt and 10 of 10 within 3 attempts. `gm_free`: 10 of 10 within 3 submissions.
  Both start on their own at the booked block times.
- **G3, the paid surfaces hold still.** `gm_paid` shows the same model label on every
  chat, and `cp_paid` shows Chat and the same mode label on every chat. The labels go
  into the freeze record.
- **G4, the lexicon covers the answers.** Names the lexicon cannot place make up no
  more than 2% of names per arm (009's rule).

The pilot also records, without a pass mark: answer length, brands and sources per
answer per arm; any sign that an answer drew on the account (chat history, files,
email); and the brand overlap of each automated arm with its paid reference, to
sanity-check the power simulation.

## 0. One-paragraph summary

AI visibility tools collect Copilot and Gemini answers from public routes: a scraper
of a public page, or an API. People who pay for these assistants use something else:
signed-in Microsoft 365 Copilot, and Gemini inside Google Workspace, which now
defaults to a larger model than the free tier. We test whether the public routes
name the same brands a paying user sees. For Copilot the public route is Bing's
Copilot Search page, scraped through SerpApi, because no scraper reaches Copilot chat.
For Gemini it is DataForSEO's scraper of the free Gemini app. 40 synthetic B2B
software prompts from 009 run on 3 non-consecutive days. One person collects the paid answers by hand on dedicated
accounts with personalization off. Each public route is compared against how much the
paid surface varies from day to day on its own.

## 1. The claim we can and cannot make

**What this design measures:** for 40 synthetic B2B software buying prompts with no
location in them, on three days, from one collector in one U.S. city on one account
per platform: how closely the brands named by each public route match the brands a
paying subscriber is shown, relative to how closely the paid surface matches itself
across days.

**What this design does NOT measure:**
- **Every paying user.** One Microsoft 365 plan and one Workspace edition, each on a
  single account with personalization off. People with history, memory, custom
  instructions, other plans or organization data may see different answers.
- **Free or signed-out users of Copilot chat.** Not collected.
- **Which model answered in Copilot.** Copilot does not say, and it may route
  differently per request or per day. The day-to-day floor absorbs that variation; it
  does not identify it.
- **The searches either assistant runs.** Not exposed by the paid surfaces. This study
  does not measure search queries or rankings.
- **Location-dependent prompts**, other languages, other categories, other vendors, and
  human buyer phrasing (the prompts are synthetic, as in 009).
- **Whether automated collection is allowed** under any vendor's or platform's terms.
  That is not an empirical question.

**Defensible claim:** "Across N answers evaluated in this study, [route]'s answers
named the same brands as a paying [platform] user's [within / X points outside] the
paid surface's own day-to-day variation, for B2B software prompts with no location in
them."

**Indefensible claims:** "Copilot Search is Copilot" or the reverse; any claim about
the model inside Copilot; any claim about personalized accounts, other plans, other
dates, or other vendors' collection; any claim that a result holds after the study
window, because both the assistants and the scrapers change without notice.

### Mechanistic prior

**Copilot.** Copilot Search and Copilot chat are different products. Search answers
sit on a results page, are written to be short and are built from the results shown.
Chat writes longer answers, may run several searches and may use a different model.
We expect brand overlap below Copilot chat's own day-to-day floor, possibly by more
than the band. The size of that gap is the finding.

**Gemini.** The free app and the Workspace app share Google's search backend but run
different default models (Flash-Lite against 4 Hydrogen, if the pilot confirms it) and
may carry different system instructions. 004 found the API on the same model as the
free app 0.10 from it in its pilot. Here the model differs, so we expect a gap. This
design cannot say whether the model or the instructions cause it.

## Arms, allocation and wave procedure

All arms get the 40 prompt texts of 009 byte for byte (the public file
`009-claude-model-fidelity/data/public/claude-api-vs-claude-ai-prompts.csv`, sha256
`5e807cec…432c4`), with no follow-up turn and no personal context.

| Arm | Surface | How | Settings | Role |
|---|---|---|---|---|
| `cp_paid` | Microsoft 365 Copilot (`copilot.cloud.microsoft`), signed in | by hand, dedicated new account | Chat (not Cowork); Customize Copilot, Saved memories, Chat history and One shared experience off; Web search on; default mode | **reference** |
| `cp_search` | Bing Copilot Search | SerpApi `engine=bing_copilot` | `no_cache=true`, `location` = the collector's city (recorded at the pilot) | **primary** |
| `gm_paid` | Gemini in Google Workspace (`gemini.google.com`), signed in | by hand, one Workspace account | default model (expected "4 Hydrogen", Thinking off); no Gems, Canvas or Deep Research | **reference** |
| `gm_free` | Gemini app, free tier | DataForSEO Gemini LLM scraper, task API, priority queue | US (2840), English, desktop; the settings of 004 and 010 | **primary** |
**Allocation.** 40 prompts x 3 waves x 4 arms = 480 answers: 240 by hand, 120 SerpApi
searches and 120 DataForSEO tasks, plus retries. Pilot: 10 prompts x 4 arms = 40
answers. SerpApi is capped at 200 searches on the study ledger (pilot included), and
the DataForSEO ledger stops the study at $15. Keys come only from this repo's
`.env.local` on the study computer and do not change during the study.

**Two computers.** The collector works on their own computer, in a browser, guided by
a Claude Cowork session that holds no keys and runs only the stdlib export checker.
The automated arms, the ingest and the analysis run on the study computer, which holds
the keys and the raw data. The collector's kit (day pages, logs, export checker) is
built from this repository (`harness/e013.py kit`), and exports reach the study
computer through a shared Google Drive folder.

**Wave procedure.** One wave per day, on three days with no two consecutive, all
within 14 days of wave 1. Each wave's first block starts between 10:00 and 14:00 ET
so time of day is similar. One collector, one browser profile used only for this
study, one network location, no VPN.

1. A wave is two hand blocks on the same day: 40 Copilot chats and 40 Gemini chats.
   Block order alternates by wave (wave 1 Copilot first, wave 2 Gemini first, wave 3
   Copilot first). Prompt order within a block is drawn from the sheet seed per wave
   and platform (`harness/exp013.py`). The collector books each block's start time in
   advance (`e013.py schedule`).
2. At each block's booked start time, the study computer starts that platform's
   automated arm on all of the day's prompts, in its own seeded order: `cp_search` for
   the Copilot block, `gm_free` for the Gemini block (`e013.py tick`, run every 10
   minutes by the scheduler). A failed or error answer is retried the same day, at most
   3 attempts per prompt. The app's own error wording counts as no answer (004,
   deviation 7). Nothing is submitted on a date other than the booked one.
3. The collector works the block's page under `harness/collection_protocol.md`: a new
   chat per prompt, paste the prompt unchanged from the page's copy button, wait for
   the finished answer, do nothing else with it. Each answer is exported as it
   finishes: Gemini's to a Google Doc; Copilot's to Word, then downloaded from Word as
   Markdown. Copilot's activity CSV is downloaded once, after the block.
4. Same-day check: the collector's session runs the kit's export checker after each
   block. Each hand arm must reach 40 of 40, with each user message equal to its
   prompt. A chat that went wrong is redone the same day in a new chat. Hand chats
   still missing at the end of the day are collected the next day and logged as a
   deviation. An automated arm missing more than 4 answers after retries reruns its
   missing prompts the next day, logged.
5. Ingest on the study computer (`e013.py ingest`) from the files in the shared folder,
   with the same parser as the checker.
6. Labels: `gm_free` keeps whatever model DataForSEO reports, as a user would get it;
   R8 drops the ones that differ from the modal model. The collector records the
   `gm_paid` model label and the `cp_paid` switch and mode label at the start of each
   block and on any change.

## 2. Data-quality audits (run before the model)

- **Audit A: usable answers.** Per arm x wave: errors, timeouts, empty answers, sign-in
  or cap pages, answers under 300 characters, refusals, replies that only ask a question
  back, truncated answers (ends mid-sentence or under half the reference's length for
  the same prompt and wave). Clarifying-question replies are scored on the first reply
  (009, deviation 1). Answers with zero extracted brands are reported but stay usable.
- **Audit B: what the labels mean.** "Brand named" = lexicon alias match in the answer
  text for the prompt's category, after removing a labeled sources block and app
  markup (follow-up chips, as in 004; Copilot's citation markers in the CSV and
  citation chips in `cp_search`). The `cp_paid` text is the CSV answer; its Markdown
  file is not used for brands. "Source" = a link the surface shows as a source:
  the Gemini export's sources list; the source links in each Copilot answer's Markdown
  file;
  SerpApi's `references`; DataForSEO's `sources`. These capture related but not
  identical things, so domain results are descriptive.
- **Audit C: independence.** 40 prompts, 2 per category. Inference is a prompt-level
  cluster bootstrap; R5 resamples categories.
- **Audit D: extraction validity** (signed by Jim Wrubel). A 30-answer random spot
  check, arm-blind, stratified across arms, read by a person: brand precision at least
  0.95 and recall at least 0.90, else refine the lexicon, log it and re-check. The same
  sample checks that each parser kept the whole answer.

## 3. Data schema

One row per answer (prompt x arm x wave).

| Field | Type | Source | Publishable? | Notes |
|---|---|---|---|---|
| item_id, category, intent | str | 009 prompts | yes | |
| prompt text | str | 009 | yes (already public) | synthetic |
| arm, platform, wave, run_date | str/int | sheets / ledgers | yes | |
| answer text | str | export / vendor | **never** | data/raw only |
| brands (ordered) | str[] | lexicon | yes (public facts) | |
| sources | str[] | export / vendor | derived only | domains publish |
| usable, failure_reason, attempts | bool/str/int | Audit A / ledgers | yes | |
| started_at, answered_at | ts | export times / ledgers | yes | hand arms: export timestamps |
| chars, n_brands, n_sources | int | derived | yes | |
| model_shown | str | collector log | yes | `gm_paid` label, `cp_paid` mode |
| model_reported | str | vendor | yes | `gm_free` |
| chat or doc id, vendor task id | str | export / vendor | **never** | joins only |

### Derived variables

Jaccard with empty-vs-empty = NaN; truncated normalized RBO (p = 0.9) on brand order;
registered-domain heuristic as in 009. All from `aeo_research.overlap`.

## 4. Pre-registered hypotheses

Pair conditions, per platform: **within:paid** = same prompt, the platform's paid arm,
different waves (3 pairs per prompt). **cross:arm|paid** = same prompt, same wave, the
arm against the paid arm (3 pairs per prompt). Gap = mean(within:paid) -
mean(cross:arm|paid). Positive means the arm is further from the paid surface than the
paid surface is from itself on another day.

**Primary (H1, brand-set Jaccard gap, equivalent to 0 within +/-0.10).** Each platform
is its own family, since each answers its own question; one test each, no correction:
- Copilot: `cp_search` against `cp_paid`.
- Gemini: `gm_free` against `gm_paid`.

**Secondary (no multiplicity correction, labeled as such):**
- **Brand order:** RBO gap for both primary arms.
- **Read-alongside:** 004's Gemini result (free app against the API on the same model)
  next to 013's, on one figure. No pooled estimate and no test across studies.

**Descriptive (no verdict):** cited-domain gaps (Gemini; Copilot if G1 passes for the
Markdown files); sources, brands and characters per answer; models and labels shown; each
automated arm's own across-day overlap; `cp_search` first-attempt usable rate and
latency.

**H_pos (positive control; the study stops if it fails), per platform:** same-prompt
cross-arm brand Jaccard (the platform's automated arm against its paid arm) exceeds cross-category cross-arm brand Jaccard by at least 0.10, with a 90% CI
excluding 0. It catches a broken join or extraction.

**H_pla (placebo):** the H1 gap on odd against even prompt numbers, TOST +/-0.10, for
each primary arm. It does not gate the analysis, because the split doubles the
interval width (009, deviation 8). A REAL placebo gap is reported as a caveat on H1.

## 5. Model and decision rule

**Model:** nonparametric, as in 009, 011 and 004. Pair-mean contrasts via
`aeo_research.overlap.cluster_boot` (prompt-level cluster bootstrap, 2,000 draws, 90%
percentile CI, seed = freeze date as YYYYMMDD).

**SESOI:** 0.10 absolute Jaccard, the house band, so the results compare directly with
009, 011 and 004: about one brand swapped in roughly half of a 5 to 10 brand answer.

**Decision rule (TOST, absolute scale):**

| Result | Conclusion |
|---|---|
| CI entirely inside +/-SESOI, includes 0 | Practically equivalent: passes |
| CI inside +/-SESOI, excludes 0 | Detectable but negligible: passes |
| CI excludes 0, extends beyond band | Real gap: report its size |
| CI wider than band, includes 0 | **Inconclusive: do not claim a null** |

**Power** (`pipeline/power_sim.py`, filled at STOP 1). The paid arms' own across-day
overlap is first observed in the waves, so the table brackets it with the across-day
floors of the nearest surfaces already measured on these 40 prompts: the free Gemini
app through DataForSEO, 0.515 (010 Stage 1), and claude.ai, 0.643 (009). The
per-prompt spread of the cross-arm overlap comes from the pilot. Planted true gaps of
0, 0.025, 0.05, 0.075, 0.10 and 0.125, 1,000 studies x 1,000 draws. The panel is fixed
at 009's 40 prompts, so the table informs the write-up; it does not change the design.

**A known limit of the interval.** The bootstrap resamples prompts and treats the 3
days as fixed, as in 009, 011 and 004. Day-to-day noise shared by all prompts is not
in the interval. R3 (each wave dropped in turn) is reported next to every H1 verdict.

**Lexicon protocol.** 013 is the first study on the shared lexicon
(`experiments/000-shared-lexicon/`): release r1 is 004's frozen v1 (sha256
`89aa6ac0…0089`), the newest frozen lexicon for these 40 prompts. 009's Haiku
pass proposes brand names from all wave 1 answers. If no arm has more than 2% of
names unplaced, r1 is used unchanged. Otherwise it is extended under
`009/harness/lexicon_rules.md` and the reviewer rules in 011's and 004's freeze records,
as a new shared release, with a person reviewing flagged rows and rows matching five
or more answers (STOP 2). The pinned release and its sha256 are recorded here before
any confirmatory metric. Curation does not read arm labels. Waves 2 and 3 are checked
against the same 2% limit before the model runs.

## 6. Known traps for this design

- **Two Copilot products.** Copilot Search and Copilot chat are different pages. The
  Copilot question is precisely whether one stands in for the other. Results for one
  are never reported as results for the other.
- **A moving default.** Gemini's paid default just changed, and Copilot routes models
  without saying. The collector records labels every block. A `gm_paid` label that
  differs from the freeze record stops the wave until Jim decides.
- **Account state.** Both paid accounts have personalization off and are used for
  nothing else during the study. The Copilot account is new. The Workspace account may
  hold older chats, and Workspace does not use them for personalization (checked
  before the draft). An answer that refers to the account (earlier chats, files,
  email) is flagged and excluded by R7.
- **Organization data and agent modes.** Gemini in Workspace can read Drive and Gmail
  when a prompt asks for it; the prompts do not ask. Copilot's page switches between
  Chat and Cowork, an agent mode. Every Copilot chat must be in Chat; a chat run in
  Cowork is redone.
- **Two computers, two clocks.** The collector's computer and the study computer may
  sit in different time zones. Booked times are stored with their zone. Copilot's
  CSV stamps each row in UTC with its offset, and the chat's date is taken in the
  collector's zone. Its dates are month first; a file whose dates can only be day
  first is read that way.
- **Hand copying.** A prompt pasted with a missing or extra character is a different
  prompt. The sheets have a copy button, and ingest requires each user message to equal
  its prompt after whitespace and Markdown-escape normalization. A mismatch caught the
  same day is redone; otherwise it is excluded and logged.
- **Time skew.** A hand block takes about an hour (Copilot's, with an export per
  answer, up to an hour and a half); its automated arms start when the block starts
  and finish sooner. Pairs are same-day, not same-minute, as in 009 and
  011.
- **Exports.** The Copilot export is all-or-nothing, so the account is dedicated and
  ingest selects chats by date and prompt. It has no chat id and no source links:
  chats are rebuilt from its rows by chat name and time order, so a prompt asked inside
  another chat with the same name cannot be told apart (the checker names rows that
  share a chat name, for the collector to check on screen); and each answer's sources
  come from its own Markdown file, joined by answer text, never by file name. The Gemini export passes through Google Docs;
  brands are matched on plain text, and G1 checks that nothing is lost.
- **Location.** The collector's city is the hand arms' location. `cp_search` is set to
  the same city (`e013.py config`). `gm_free` is set to the United States, as in 004
  and 010. The prompts contain no location.
- **Caching.** SerpApi caches identical searches for an hour; every request sends
  `no_cache=true`.
- **Public share pages.** Both apps can create a public link to a chat. The protocol
  never uses it.
- **One collector.** The same person collects both paid arms in every wave. A new
  collector partway through would be a deviation.

## 7. Robustness checks

1. H_pos first; if it fails, stop.
2. H_pla reported.
3. R1: top-10 brands instead of all brands.
4. R2: RBO on brand order.
5. R3: drop one wave at a time.
6. R4: nothing censored. Unplaced Haiku names added to each answer's brand set, both
   sides.
7. R5: category-level cluster bootstrap.
8. R6: missing counted as failure. Prompt-waves with no usable `cp_search` answer scored
   as an empty brand set (Jaccard 0).
9. R7: exclude hand chats flagged in the collector's notes.
10. R8: exclude `gm_free` answers whose reported model differs from the modal model, and
    `gm_paid` chats whose label differs from the freeze record.

## 8. Deliverables and sequence

1. **STOP 0: Jim reviews this draft**, the collection protocol and §10.
2. Harness: `harness/collect_serpapi.py`, `harness/collect_dataforseo.py`,
   `harness/exports.py` and `harness/check_exports.py` (standard library only, shared
   by the collector's checker and the ingest), and `harness/e013.py` (`status`,
   `config`, `schedule`, `run`, `tick`, `ingest`, `kit`, `launchd-plist`), with tests.
3. Smoke test of each automated arm on a non-study prompt.
4. Handoff: the collector's kit and its Cowork guide (`harness/cowork_guide.md`); the
   study computer's runbook (`harness/study_runbook.md`).
5. Pilot (§A); `pipeline/pilot_report.py` writes `results/pilot_report.md`.
6. **STOP 1: pilot review.** G0 to G4, the labels, the power table.
7. Analysis pipeline, built and dry-run on synthetic data before the freeze: planted
   equivalent and divergent arms are recovered, and `03_model.py` exits non-zero when
   H_pos fails.
8. Freeze (two commits), record the hash and seed. Push with Jim's OK.
9. Wave 1. Lexicon check; **STOP 2** if it needs extending. Collection does not wait.
10. Waves 2 and 3.
11. Audit D (signed), model, robustness suite.
12. **STOP 3: results review.**
13. Only if approved: article, release, companion blog post (EN and DE).

## 9. Notes for the write-up

- Lead with the two plain answers: does Copilot Search stand in for a paying Copilot
  user, and does the free Gemini app stand in for a paying Gemini user?
- Say plainly that Copilot Search and Copilot chat are different products, and that the
  study measures how far apart they are on brands, not whether either is "right".
- Say plainly which plan, edition and settings the paid accounts used, and that
  personalized accounts may differ.
- Sample size phrased as "N answers evaluated (in this study)". Answers are never
  published.
- Publish the equivalence bound and the power table.

## 10. STOP 0 decisions (2026-11-17, Jim Wrubel)

1. **No API arm.** The drafted `gm_api` arm (`gemini-4-hydrogen` with grounding) is
   dropped. The study compares the two public routes with paying users and nothing
   else.
2. **One pilot day.** The paid surfaces' day-to-day overlap is first measured in the
   waves; the power table brackets it (§5).
3. **The collector.** A new team member who is not a developer collects by hand on
   their own computer, guided by a Claude Cowork session, on their own Workspace
   account for Gemini. Gemini exports travel as a Drive folder download (one Word file
   per chat). Keys and automated collection stay on the study computer.
4. **Copilot Chat, not Cowork.** Every Copilot chat runs in Chat.
5. **Shared lexicon.** This study starts the shared, versioned lexicon; r1 = 004's
   frozen v1 (§5).
6. **Dates.** Pilot Thu Nov 19; STOP 1 and freeze Mon Nov 23; waves Tue Nov 24, Mon
   Nov 30 and Wed Dec 2. The collector books block times within the wave rules.
7. **Copilot export route** (later the same day, after Jim found the right download).
   The record of each Copilot chat is the "Copilot Chat activity history" CSV, and
   each answer is also exported to Word and downloaded as Markdown for its source
   links (A0, G1). The Markdown files and Gemini's zip share the day's folder; the
   checker tells them apart by content.

## Deviations from the frozen spec

None yet.
