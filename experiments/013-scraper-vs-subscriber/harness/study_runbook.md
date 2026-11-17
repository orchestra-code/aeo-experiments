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
   and `w3`. Put `e013-kit.zip` in it. Share the folder with the collector as an editor.
3. Give the collector the Microsoft 365 sign-in yourself. It never passes through Claude.

Rebuild and re-share the kit only if the harness changes before the pilot. After the
freeze the kit does not change.

## 2. After onboarding (the collector's note arrives)

1. SerpApi location = the collector's city: `$E013 config --serpapi-location "<city>"`.
   It checks the name against SerpApi's location list and stores the canonical one.
2. Book the pilot:
   `$E013 schedule --day pilot --date 2026-11-19 --copilot HH:MM --gemini HH:MM --tz <zone>`.
3. Install the scheduler (once):
   ```
   $E013 launchd-plist > ~/Library/LaunchAgents/io.spyglasses.aeo-exp013.plist
   launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/io.spyglasses.aeo-exp013.plist
   ```
   The plist points at the checkout you run it from (today, the `exp013` worktree), so
   generate it from a checkout that stays in place until wave 3 is done.
   It runs `e013.py tick` every 10 minutes. `tick` starts each block's automated arm at
   its booked time, retries failures and collects DataForSEO tasks. It never submits on
   a date other than the booked one, so this computer must be awake on collection days
   (a run missed while asleep catches up on wake, the same day only). `status` shows
   whether the job is loaded; `data/raw/tick.log` shows what it did.
4. Keep the collector's setup note: the labels it reports go into the freeze record.

## 3. Each collection day

1. Nothing to start. After each block's booked time, `status` should show its arm
   running or done.
2. When the collector has uploaded, download the day's Drive folder (right-click
   Experiment 013 > `<day>` > Download) and put the zip, unopened, in
   `data/raw/ui_exports/<day>/`. Ingest reads inside it, zips within zips included: the
   Copilot activity file, the Copilot Markdown files, the Gemini zip and the log. Loose
   copies of the same files are fine too (a Claude session here can fetch them one by
   one with the Google Drive connector).
3. `$E013 ingest --day <day>`. Its report must match the collector's checker result.
4. An automated arm still missing more than 4 answers after its retries reruns those
   prompts the next day: `$E013 run --day <day> --platform <copilot|gemini> --allow-unscheduled`,
   logged as a deviation in the spec.

The SerpApi account's monthly quota is shared with other work. `status` shows searches
left; a wave needs about 60.

## 4. After the pilot

`pipeline/pilot_report.py` (built before the pilot report is due) writes
`results/pilot_report.md` with G0 to G4. **STOP 1.** Once the pilot is approved: freeze
the spec (header, commit, push with Jim's OK), then book the waves with
`$E013 schedule --day w1 ...`. `schedule` refuses wave days until the spec is frozen,
and enforces the wave rules (no two in a row, within 14 days, first block 10:00 to
14:00 ET).

## 5. After wave 3

```
launchctl bootout gui/$(id -u)/io.spyglasses.aeo-exp013
rm ~/Library/LaunchAgents/io.spyglasses.aeo-exp013.plist
```

Then the lexicon check, Audit D, the model and STOP 3, as in the spec.
