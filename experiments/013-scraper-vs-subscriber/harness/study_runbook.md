# Study computer runbook (experiment 013)

The study computer holds the keys (`.env.local` in this repo's main checkout), runs the
automated arms (`cp_search`, `gm_free`) at the booked block times, and ingests the
collector's exports. The collector works elsewhere, in Claude Cowork, from a kit built
here (`harness/cowork_guide.md`, `harness/collection_protocol.md`). Commands run from
the repo root; raw data lives in the main checkout's
`experiments/013-scraper-vs-subscriber/data/raw/` (gitignored).

```
E013="uv run python experiments/013-scraper-vs-subscriber/harness/e013.py"
$E013 status          # readiness, schedule, counts per day and arm, quotas, scheduler
```

## 1. Before the collector's onboarding

1. Build the kit: `$E013 kit`. It writes `data/raw/kit/e013-kit.zip`.
2. In Google Drive, make a folder **Experiment 013** with subfolders `pilot`, `w1`, `w2`
   and `w3`. The collector makes one folder per day inside the wave's folder
   (Experiment 013 > w1 > w1d1). Put `e013-kit.zip` in it. Share the folder with the
   collector as an editor.
3. Give the collector the Microsoft 365 sign-in yourself. It never passes through Claude.

Rebuild and re-share the kit only if the harness changes before wave 1. After the
freeze the kit does not change. Kits built after the pilot have no pilot page; the
checker still accepts `pilot`.

## 2. After onboarding (the collector's note arrives)

1. SerpApi location = the collector's city: `$E013 config --serpapi-location "<city>"`.
   It checks the name against SerpApi's location list and stores the canonical one.
2. Book the pilot:
   `$E013 schedule --day pilot --date 2026-11-19 --copilot HH:MM --gemini HH:MM --tz <zone>`.
   `--tz` is required: the collector's zone (America/Los_Angeles), never assumed.
3. Install the scheduler (once):
   ```
   $E013 launchd-plist > ~/Library/LaunchAgents/io.spyglasses.aeo-exp013.plist
   launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/io.spyglasses.aeo-exp013.plist
   ```
   The plist points at the checkout you run it from (today, the `exp013` worktree), so
   generate it from a checkout that stays in place until the last wave day is done.
   It runs `e013.py tick` every 10 minutes. `tick` starts each block's automated arm at
   its booked time, retries failures and collects DataForSEO tasks. It never submits on
   a date other than the booked one, so this computer must be awake on collection days
   (a run missed while asleep catches up on wake, the same day only). `status` shows
   whether the job is loaded; `data/raw/tick.log` shows what it did.
4. Keep the collector's setup note: the labels it reports go into the freeze record.

## 3. Each collection day

Days are `w1d1` .. `w3d5`: wave 1 to 3, day ("slot") 1 to 5. A slot has the same 8
prompts in every wave (`exp013.slot_items()`), and both apps get one prompt order per
day. Block order alternates by slot and wave (`exp013.BLOCK_ORDER`).

1. Nothing to start. After each block's booked time, `status` should show its arm
   running or done.
2. When the collector has uploaded, download that day's Drive folder (right-click
   Experiment 013 > `<wave>` > `<day>` > Download) and put the zip, unopened, in
   `data/raw/ui_exports/<day>/` (for example `ui_exports/w1d1/`). Ingest reads inside
   it, zips within zips included: the Copilot activity file, the Copilot Markdown
   files, the Gemini zip and the log. Loose copies of the same files are fine too (a
   Claude session here can fetch them one by one with the Google Drive connector).
   The Copilot activity file holds every chat on the account; ingest keeps the booked
   date's chats only, in the booking's time zone.
3. `$E013 ingest --day <day>`. Its report must match the collector's checker result.
   Rows the app asked back and the collector answered are fine ("Asked back and
   answered"; the final answer is ingested, with `followups` and `first_reply` in the
   record). Rows whose reply was not the fixed follow-up text are named; note them for
   R7.
4. An automated arm still missing more than 4 answers after its retries reruns those
   prompts the next day: `$E013 run --day <day> --platform <copilot|gemini> --allow-unscheduled`,
   logged as a deviation in the spec.
5. If the collector cannot do a booked day, rebook it (`schedule` again for that day).
   When a day's Copilot rows ran over to the next date because of the daily limit,
   ingest with both dates (`--date 2026-12-07 2026-12-08`) and log it as a deviation.
   The automated arms still ran on the booked date only.

The SerpApi account's monthly quota is shared with other work. `status` shows searches
left; a collection day needs about 12, a wave about 60.

## 4. After the pilot

`pipeline/pilot_report.py` (built before the pilot report is due) writes
`results/pilot_report.md` with G0 to G4. **STOP 1.** Once the pilot is approved: freeze
the spec (header, commit, push with Jim's OK), rebuild the kit (`$E013 kit`) and
re-share it, then book the wave days. Several days go in one command, all or nothing,
with the same times each day:

```
$E013 schedule --tz America/Los_Angeles --first 10:00 \
  --day w1d1 w1d2 w1d3 w1d4 w1d5 \
  --date 2026-12-07 2026-12-08 2026-12-09 2026-12-10 2026-12-11
```

`--first` is the start of each day's first block (whichever app goes first that day);
the second starts 45 minutes later unless `--second` is given. `--copilot HH:MM
--gemini HH:MM` still works, and either may be left out (it is then 45 minutes after
the first block, or before the second). `schedule` refuses wave days until the spec is
frozen, and enforces the rules: the first block starts 09:00 to 15:00 in the booking's
own zone; at most one wave day per date; after the pilot; w1d1 is booked first; every
wave day within 42 days of w1d1; the same slot's waves in order and 5 to 14 days apart.

## 5. After the last wave day

```
launchctl bootout gui/$(id -u)/io.spyglasses.aeo-exp013
rm ~/Library/LaunchAgents/io.spyglasses.aeo-exp013.plist
```

Then the lexicon check, Audit D, the model and STOP 3, as in the spec.
