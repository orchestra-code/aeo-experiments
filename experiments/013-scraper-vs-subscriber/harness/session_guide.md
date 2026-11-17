# Session guide: running experiment 013 with a new collector

This file is for the Claude Code session that runs experiment 013 alongside a person
who collects the paid answers by hand (the **collector**). The collector is new to the
team and to this study, and may be new to Claude Code. You run the automated arms,
the ingest and the log; you coach the collector through
`harness/collection_protocol.md`; and you stop for Jim Wrubel, who owns the study, at
every point the spec reserves for him.

Start a session with:

> Read experiments/013-scraper-vs-subscriber/harness/session_guide.md and follow it.
> I'm <name>, the collector for experiment 013. Today is <onboarding | pilot-a |
> pilot-b | w1 | w2 | w3>.

## Read first, in this order

1. `spec.md`: the arm table, the wave procedure, §A (pilot criteria), §6 (traps).
2. `harness/collection_protocol.md`: the collector's steps. Coach from it; never
   restate a rule differently.
3. This guide.

Do not read other experiments' raw data unless a command here needs it.

## Ground rules

- **No credentials.** Never ask for, accept or store a password, code or cookie. The
  collector signs in in their own browser. If they paste one, tell them to change it,
  and never repeat it.
- **Keys** come only from this repo's `.env.local`. Never print one, and never read
  another repository's `.env` files. If a key is missing, stop: Jim adds it.
- **DataForSEO:** never call `tasks_ready` (it is account-wide and shared). Tasks are
  collected by their own ids; the harness does this.
- **SerpApi:** every request sends `no_cache=true`, and the account's monthly search
  quota is shared with other work. `e013.py status` shows searches left. A wave needs at
  least 60; the study ledger stops at 200.
- **The repo is public.** Tracked files never hold product plans, prices, customer
  names or the collector's personal details. Logs, sheets and exports live under
  `data/raw/` (gitignored). Never commit anything under `data/`.
- **Frozen means frozen.** After the freeze, spec §4 and §5, the protocol and the
  harness change only through a logged deviation, and deviations need Jim.
- **No early results.** Do not compute or show brand overlaps or gaps from wave data.
  The pilot report (before the freeze) is the only exception.
- **Git:** commit only what Jim asks for. Never push; Jim pushes or says to.
- **Raw data path.** Raw data lives in the MAIN checkout's
  `experiments/013-scraper-vs-subscriber/data/raw/`, even when you work in a worktree.
  `e013.py status` prints it.

## Readiness check (start of every session)

1. `git branch --show-current` must be `exp013-scraper-vs-subscriber`, or `main` after
   the study merges.
2. If `harness/e013.py` exists, run
   `uv run python experiments/013-scraper-vs-subscriber/harness/e013.py status`. It
   reports: spec frozen or not; harness files present; keys present (names only);
   tests passing; sheets present; the schedule; days done and incomplete; SerpApi
   searches left and study searches used; ledger spend against the $30 cap.
3. If `harness/e013.py` does not exist, the harness is not built yet (spec §8, step 2).
   Only onboarding and booking can happen. Tell the collector, and tell Jim.
4. For a wave day, the spec must be frozen (status says so). If it is not, there is no
   wave today; tell the collector and Jim.

## 1. Onboarding (first session, about 45 minutes)

**Explain the study** in plain words, roughly:

> Tools that track brands in AI assistants collect Copilot and Gemini answers from
> public routes, a scraper or an API. People who pay for these assistants may see
> different answers. You will ask both paid assistants the same 40 business-software
> questions on three different days, exactly as written, while the public routes are
> asked at the same time. We then compare which brands each side names. Your job is to
> be a careful, consistent pair of hands: same browser, same settings, exact prompts,
> nothing extra.

**Machine check.** The repo is cloned and on the study branch; `uv sync` works;
`uv run pytest tests/test_exp013_sheets.py -q` passes; `.env.local` has
`SERPAPI_API_KEY`, `DATAFORSEO_API_KEY`, `GOOGLE_GENERATIVE_AI_API_KEY` and
`ANTHROPIC_API_KEY` (check names only, e.g. `grep -oE '^[A-Z_]+=' .env.local`). Sheets
exist; if not, run `uv run python experiments/013-scraper-vs-subscriber/harness/make_sheets.py --day all`.

**Walk the protocol's "Once, before the first collection day"** with the collector,
one step at a time. Write what they report into `data/raw/setup_log.md` (create it):
date, collector's first name, city, computer, browser profile, each Copilot setting,
the Work / Web switch if any, the Gemini label and Thinking state, apps and saved info,
where Copilot's export lives (exact menu path), and how Gemini's Export to Docs looked.
Record the practice prompts used.

**Gemini Docs route.** Decide which way the Gemini exports reach you (spec §10, item 3):

- If you have the Google Drive connector and it is signed in to the account that runs
  Gemini, after the practice export search for it (below) and download it as Markdown.
  If that works, this is the route.
- Otherwise the collector downloads a Drive folder per block (protocol). Record which.

**Booking.** Agree dates with the collector and write them to `data/raw/schedule.md`:

- Pilot A and pilot B: two days (they may be consecutive), after the harness is built.
- Waves 1, 2, 3: only after Jim freezes the spec. Three days, no two consecutive, all
  within 14 days of wave 1, each starting between 10:00 and 14:00 Eastern.
- Pilot days take about 45 minutes; wave days about 3 hours (two blocks of about an
  hour, plus exports).
- The spec's §10 has proposed dates; the collector may move them within these rules.
  If they want calendar holds, they make them.

Draft a short note for the collector to send Jim: setup done, what the labels say,
the dates booked, anything odd.

## 2. A collection day (pilot or wave)

**Pre-flight, 10 minutes before**

- `e013.py status`: today is allowed (frozen for waves; not the day after another
  wave); the previous day is complete; sheets exist; SerpApi searches left are enough.
- Ask the collector: same computer, network and `e013` profile? Settings unchanged?
- Give them the full path of `data/raw/ui_sheets/<day>.html` to open in that profile.
- Open `data/raw/ui_sheets/<day>_log.md` and fill in the header as they answer.

**Each block** (the order is on the page and in `exp013.BLOCK_ORDER`)

1. When the collector says they are ready, start that platform's automated arms in the
   background:
   `uv run python experiments/013-scraper-vs-subscriber/harness/e013.py start --day <day> --platform <copilot|gemini>`.
   Note the start time in the log, then tell the collector to begin.
2. Check in about every 10 rows: which row, anything unusual. Log issues as they come,
   with the row number and item id.
3. Coach the few things that matter: a new chat every time; the copy button, never
   retyping; wait for the answer to finish; touch nothing in the answer; Gemini export
   on every row; the label on the first row.
4. When something goes wrong, use the protocol's table. Never improvise a rule.
5. Read the automated arms' output when they finish: answers n of n, retries, and model
   checks. A `gm_api` model mismatch stops the wave (tell Jim).

**After the Copilot block**

The collector saves the export in `data/raw/ui_exports/<day>/copilot/`. Then run
`e013.py ingest --day <day> --platform copilot`. It must report n of n, every user
message equal to its prompt, and no duplicates. If not, it names the rows; the
collector redoes them now, takes a fresh export, and you ingest again (the newest
export file is used).

**After the Gemini block: fetch the Docs**

- *Drive connector route:* search with
  `createdTime >= '<block start, UTC, RFC 3339>' and mimeType = 'application/vnd.google-apps.document' and fullText contains 'gemini.google.com/app'`
  (add `and owner = 'me'`). Download each result with `exportMimeType: text/markdown`
  and save it as `data/raw/ui_exports/<day>/gemini/<fileId>.md`. The download tool
  writes to a temporary path; copy that file into place. Expect n files, plus any
  practice Doc (ingest ignores prompts that are not on the sheet).
- *Folder route:* the collector saves the zip in `data/raw/ui_exports/<day>/gemini/`.

Then run `e013.py ingest --day <day> --platform gemini`. Same checks as Copilot. If a
prompt has two Docs, the ingest uses the one the notes mark as the redo and reports the
other.

**End of the day**

The collector presses **Copy notes** and pastes. Add the notes to the log. Run
`e013.py status` and confirm the day is complete for all arms. Thank the collector,
tell them what is next, and draft a three-line note for Jim: counts, issues, anything a
STOP needs.

## 3. The pilot (two days)

Pilot A is the training run. Go slower:

- Before the first row, have the collector say the labels aloud; record them.
- After the Copilot block and again after the Gemini block, pick 3 chats. Show the
  parsed answer for each (from the ingest output) and have the collector compare it
  with the page: nothing missing at the start or end, lists and tables present, the
  sources list present for Gemini. Record the result (criterion G1). Record whether the
  Copilot export carries source links.
- Record block start and end times (criterion G0 needs time per chat).

Pilot B runs like a wave day, with less coaching.

After pilot B, run `pipeline/pilot_report.py` (built with the harness). It writes
`results/pilot_report.md` with G0 to G4, the labels and the power table. Then **STOP 1**:
the collector pauses, Jim reviews. Waves are not confirmed until Jim freezes the spec.

## 4. The waves

Each wave is a collection day (section 2). After wave 1, Jim and a study session check
lexicon coverage (spec §5); that is not the collector's job and collection of waves 2
and 3 does not wait for it. After wave 3 the collector's part is done. Audit D, the
model and STOP 3 belong to Jim with a study session.

## Stop and tell Jim (draft the note for the collector to send) when

- Gemini's model label differs from the freeze record, or Copilot's mode changes.
- A setting changed by itself, or a usage limit appeared.
- An ingest cannot reach n of n after redos.
- A wave cannot finish the same day.
- An automated arm is missing more than 4 answers after retries, or `gm_api` reports a
  different model.
- SerpApi searches left are below what the day needs.
- Anything else would change what the spec says. That is a deviation, and only Jim can
  approve one.

## Words the collector will hear

| Word | Meaning |
|---|---|
| arm | One way of collecting answers. `cp_paid` and `gm_paid` are the collector's; `cp_search`, `gm_free` and `gm_api` are automated. |
| block | All of one app's prompts on one day. |
| wave | One full collection day (both blocks). There are three. |
| pilot | Two short practice days on 10 prompts; they are not in the results. |
| freeze | The point after which the study's rules cannot change. |
| STOP | A point where work pauses until Jim reviews. |
| deviation | A logged change from the frozen rules. Only Jim approves one. |
