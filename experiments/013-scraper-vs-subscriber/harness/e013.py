"""Experiment 013 driver: the single entry point on the study computer.

Usage (repo root):
    E013="uv run python experiments/013-scraper-vs-subscriber/harness/e013.py"
    $E013 status [--offline]
    $E013 config --serpapi-location "Pittsburgh,Pennsylvania,United States"
    $E013 schedule --day D [D ...] --date YYYY-MM-DD [...] --tz ZONE --first HH:MM [--second HH:MM]
    $E013 schedule --day D --date YYYY-MM-DD --tz ZONE --copilot HH:MM [--gemini HH:MM]
    $E013 run --day D --platform copilot|gemini [--allow-unscheduled]
    $E013 tick                       # launchd runs this every 10 minutes
    $E013 ingest --day D [--platform copilot|gemini] [--date YYYY-MM-DD [YYYY-MM-DD]]
    $E013 kit                        # builds raw/kit/e013-kit/ and raw/kit/e013-kit.zip
    $E013 launchd-plist              # prints the launchd job (never installs it)
    $E013 smoke --arm cp_search|gm_free [--location L]   # one NON-study prompt

Days: ``pilot`` (10 prompts, done 2026-11-19) and 15 wave days ``w1d1`` .. ``w3d5`` (8
prompts each: wave 1 to 3, slot 1 to 5; slot s has the same 8 prompts in every wave,
``exp013.slot_items``). Each day has two blocks, one per platform, in
``exp013.BLOCK_ORDER``, with one prompt order for both apps on wave days. When a block starts, the platform's automated
arm starts on the study computer: ``cp_search`` (SerpApi, ``collect_serpapi.py``) for
Copilot and ``gm_free`` (DataForSEO, ``collect_dataforseo.py``) for Gemini. ``tick`` does
that at the booked start time, on the booked date only.

Files, all in the main checkout's ``data/raw/`` (``exp013.raw_dir()``): ``config.json``
(SerpApi location), ``schedule.json`` (bookings), ``tick_state.json`` (which blocks have
started), ``tick.log`` (one line per tick action), ``tick.lock``, the ledgers and raw
responses of both arms, ``ui_exports/<day>/`` (the collector's files, as uploaded) and
``answers/<arm>/<day>/<item>.json`` (ingested hand answers).
"""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import shutil
import subprocess
import sys
import zipfile
from datetime import date, datetime, time, timezone
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import exp013  # noqa: E402

LAUNCHD_LABEL = "io.spyglasses.aeo-exp013"
TICK_INTERVAL_S = 600
#: Wave-day rules (spec, wave procedure). The first block starts 09:00 to 15:00 in the
#: booking's own time zone (the collector's).
WAVE_WINDOW_LOCAL = (time(9, 0), time(15, 0))
#: The same slot's waves (w1dS, w2dS, w3dS) are 5 to 14 calendar days apart, in order.
SLOT_GAP_DAYS = (5, 14)
#: Every wave day falls within this many days of w1d1.
WAVE_SPAN_DAYS = 42
#: When only one block's time is given, the other is this many minutes away.
DEFAULT_GAP_MIN = 45
#: Docs copied into the kit when they exist (written separately; a missing one warns).
KIT_DOCS = {
    "kit_start_here.md": "START HERE.md",
    "cowork_guide.md": "guide/cowork_guide.md",
    "collection_protocol.md": "guide/collection_protocol.md",
}
KIT_TOOLS = ("exports.py", "check_exports.py")
#: Days with a page, a log and an exports folder in the kit. The pilot (done 2026-11-19)
#: is left out of kits built after it; its id stays in ``kit_config.json`` so the
#: checker still accepts it.
KIT_DAYS = exp013.WAVE_DAYS


# ---------------------------------------------------------------- schedule rules


def parse_hhmm(s: str) -> time:
    try:
        hh, mm = s.strip().split(":")
        return time(int(hh), int(mm))
    except (ValueError, AttributeError):
        raise ValueError(f"time must be HH:MM (24-hour), not {s!r}") from None


def block_start(entry: dict, platform: str) -> datetime:
    """The booked start of one block as an aware datetime."""
    tz = ZoneInfo(entry["tz"])
    return datetime.combine(date.fromisoformat(entry["date"]), parse_hhmm(entry[platform]), tzinfo=tz)


def validate_booking(day: str, entry: dict, existing: dict, frozen: bool) -> list[str]:
    """Problems with booking ``entry`` ({date, tz, copilot, gemini}) for ``day``, given the
    other bookings ``existing`` (day -> entry). Empty list = OK. Pure (spec rules):

    - both blocks are on the date, and the block order is ``exp013.BLOCK_ORDER[day]``
      (the first block starts earlier). The pilot has no other rule.
    - wave days (``w1d1`` .. ``w3d5``): only once the spec is frozen; the first block
      starts 09:00 to 15:00 in the booking's own time zone; at most one wave day per
      date; after the pilot; the same slot's waves in order (w1 before w2 before w3),
      5 to 14 calendar days apart (10 to 28 for w1 and w3 when w2 is not booked yet);
      every wave day within 42 days of w1d1, which is booked first.
    """
    errors: list[str] = []
    if day not in exp013.DAYS:
        return [f"unknown day {day!r}; expected one of {', '.join(exp013.DAYS)}"]
    try:
        the_date = date.fromisoformat(entry["date"])
    except (ValueError, KeyError, TypeError):
        return [f"date must be YYYY-MM-DD, not {entry.get('date')!r}"]
    try:
        ZoneInfo(entry["tz"])
    except (ZoneInfoNotFoundError, KeyError, ValueError):
        return [f"unknown time zone {entry.get('tz')!r}"]
    try:
        starts = {p: block_start(entry, p) for p in exp013.PLATFORMS}
    except ValueError as e:
        return [str(e)]
    first, second = exp013.BLOCK_ORDER[day]
    if not starts[first] < starts[second]:
        errors.append(f"{day} starts with the {first} block: --{first} must be earlier than "
                      f"--{second}")
    if not exp013.is_wave_day(day):
        return errors
    if not frozen:
        errors.append("wave days can be booked only after the spec is frozen (spec header "
                      "'Frozen commit' is 'not yet')")
    lo, hi = WAVE_WINDOW_LOCAL
    local = starts[first].time()
    if not (lo <= local <= hi):
        errors.append(f"a wave day's first block must start between {lo:%H:%M} and {hi:%H:%M} "
                      f"in the booking's time zone ({entry['tz']}); {local:%H:%M} was given")
    booked = {d: date.fromisoformat(e["date"]) for d, e in existing.items()
              if exp013.is_wave_day(d) and d != day}
    booked[day] = the_date
    for other, d in sorted(booked.items()):
        if other != day and d == the_date:
            errors.append(f"{day} is on the same date as {other} ({d}); one wave day per date")
    wave, slot = exp013.day_wave_slot(day)
    same_slot = [(w, f"{w}d{slot}") for w in exp013.WAVES if f"{w}d{slot}" in booked]
    lo_gap, hi_gap = SLOT_GAP_DAYS
    for i, (wa, da) in enumerate(same_slot):
        for wb, db in same_slot[i + 1:]:
            if day not in (da, db):
                continue
            k = int(wb[1:]) - int(wa[1:])
            gap = (booked[db] - booked[da]).days
            if gap <= 0:
                errors.append(f"{db} ({booked[db]}) must come after {da} ({booked[da]})")
            elif not (lo_gap * k <= gap <= hi_gap * k):
                errors.append(f"{da} ({booked[da]}) and {db} ({booked[db]}) are {gap} days "
                              f"apart; the same slot's waves must be {lo_gap * k} to "
                              f"{hi_gap * k} days apart")
    if "w1d1" not in booked:
        errors.append(f"book w1d1 first; every wave day must be within {WAVE_SPAN_DAYS} days "
                      "of w1d1")
    else:
        anchor = booked["w1d1"]
        for other, d in sorted(booked.items()):
            if other == "w1d1" or (day != "w1d1" and other != day):
                continue
            if abs((d - anchor).days) > WAVE_SPAN_DAYS:
                errors.append(f"{other} ({d}) is more than {WAVE_SPAN_DAYS} days from w1d1 "
                              f"({anchor})")
    pilot = existing.get("pilot")
    if pilot and the_date <= date.fromisoformat(pilot["date"]):
        errors.append(f"{day} ({the_date}) must come after the pilot ({pilot['date']})")
    return sorted(set(errors), key=errors.index)


def fill_times(day: str, copilot: str | None, gemini: str | None, first: str | None = None,
               second: str | None = None, gap_min: int = DEFAULT_GAP_MIN) -> dict:
    """``{"copilot": HH:MM, "gemini": HH:MM}`` for ``day`` from what was given.

    Either both app times (``--copilot``, ``--gemini``), or block times in the day's
    order (``--first``, optionally ``--second``), or one app time. A missing time is
    ``gap_min`` minutes after the first block (when the second is missing) or before the
    second (when the first is missing). ValueError when nothing or too much is given."""
    from datetime import timedelta

    a, b = exp013.BLOCK_ORDER[day]
    if first or second:
        if copilot or gemini:
            raise ValueError("give --first/--second or --copilot/--gemini, not both")
        given = {a: first, b: second}
    else:
        given = {"copilot": copilot, "gemini": gemini}
    if not given[a] and not given[b]:
        raise ValueError("give a start time: --first HH:MM, or --copilot / --gemini HH:MM")
    gap = timedelta(minutes=gap_min)

    def shift(hhmm: str, delta) -> str:
        t = datetime.combine(date(2000, 1, 2), parse_hhmm(hhmm)) + delta
        if t.date() != date(2000, 1, 2):
            raise ValueError(f"{hhmm} {'+' if delta > timedelta(0) else '-'} {gap_min} minutes "
                             "is on another date")
        return t.strftime("%H:%M")

    out = {p: parse_hhmm(v).strftime("%H:%M") for p, v in given.items() if v}
    if a not in out:
        out[a] = shift(out[b], -gap)
    if b not in out:
        out[b] = shift(out[a], gap)
    return {"copilot": out["copilot"], "gemini": out["gemini"]}


# ---------------------------------------------------------------- tick rules


def due_actions(schedule: dict, state: dict, now: datetime) -> list[dict]:
    """What ``tick`` should do now. Pure.

    ``schedule``: ``{"days": {day: {date, tz, copilot, gemini}}}``.
    ``state``: ``{"started": {day: {platform: {...}}}, "cp_search_open": {day: n},
    "gm_free_open": {day: n}, "gm_free_pending": n}`` (open = prompts with no answer and
    attempts left; pending = DataForSEO tasks submitted and not yet collected).
    ``now``: an aware datetime.

    Rules: start a block's arm when ``now`` is at or after its booked start, on the
    booked date only, if it has not been started; retry ``cp_search`` and resubmit
    ``gm_free`` prompts still open for blocks already started, on the booked date only;
    collect pending ``gm_free`` tasks on any day (collecting is not submitting).
    """
    started = state.get("started") or {}
    starts, retries, resubmits = [], [], []
    for day in exp013.DAYS:
        entry = (schedule.get("days") or {}).get(day)
        if not entry:
            continue
        tz = ZoneInfo(entry["tz"])
        on_date = now.astimezone(tz).date() == date.fromisoformat(entry["date"])
        if not on_date:
            continue
        for platform in exp013.BLOCK_ORDER[day]:
            at = block_start(entry, platform)
            if platform not in (started.get(day) or {}):
                if now >= at:
                    starts.append((at, {"action": "start", "day": day, "platform": platform}))
            elif platform == "copilot" and (state.get("cp_search_open") or {}).get(day, 0) > 0:
                retries.append({"action": "retry", "day": day, "platform": "copilot"})
            elif platform == "gemini" and (state.get("gm_free_open") or {}).get(day, 0) > 0:
                resubmits.append({"action": "resubmit", "day": day, "platform": "gemini"})
    out = [a for _at, a in sorted(starts, key=lambda x: x[0])] + retries
    if (state.get("gm_free_pending") or 0) > 0:
        out.append({"action": "collect", "day": None, "platform": "gemini"})
    return out + resubmits


def load_tick_state() -> dict:
    state = exp013.read_json(exp013.tick_state_path(), {}) or {}
    state.setdefault("started", {})
    return state


def mark_started(day: str, platform: str, by: str) -> None:
    state = load_tick_state()
    state["started"].setdefault(day, {})[platform] = {"at": exp013.now_iso(), "by": by}
    exp013.write_json(exp013.tick_state_path(), state)


def current_state(schedule: dict) -> dict:
    """The ``state`` argument of :func:`due_actions`, from the ledgers (fast: no pandas)."""
    import collect_dataforseo as cd
    import collect_serpapi as cs

    ts = load_tick_state()
    state = {"started": ts["started"], "cp_search_open": {}, "gm_free_open": {},
             "gm_free_pending": len(cd.pending())}
    for day in schedule.get("days") or {}:
        done = ts["started"].get(day) or {}
        if "copilot" in done:
            state["cp_search_open"][day] = len(cs.open_items(day))
        if "gemini" in done:
            state["gm_free_open"][day] = len(cd.open_items(day))
    return state


class Lock:
    """Non-blocking ``raw/tick.lock`` (fcntl), held by ``tick`` and ``run``."""

    def __init__(self):
        self.path = exp013.raw_dir() / "tick.lock"
        self.fh = None

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.fh = self.path.open("a")
        try:
            fcntl.flock(self.fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            self.fh.close()
            self.fh = None
            return False

    def release(self) -> None:
        if self.fh:
            fcntl.flock(self.fh, fcntl.LOCK_UN)
            self.fh.close()
            self.fh = None


def tick_log(msg: str) -> None:
    line = f"{exp013.now_iso()} {msg}"
    print(line, flush=True)
    path = exp013.raw_dir() / "tick.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(line + "\n")


def execute(action: dict, log=print) -> str:
    """Run one tick action; returns a one-line result."""
    import collect_dataforseo as cd
    import collect_serpapi as cs

    kind, day, platform = action["action"], action.get("day"), action["platform"]
    if kind == "start":
        mark_started(day, platform, "tick")
    if platform == "copilot":
        s = cs.run_day(day, log=log)
        return f"{s['usable']}/{s['expected']} usable, {s['open']} open"
    if kind == "collect":
        still = cd.collect_once(log=log)
        return f"{still} still pending"
    n = cd.submit(day, log=log)
    return f"{n} submitted"


# ---------------------------------------------------------------- commands


def cmd_tick(a) -> int:
    raw = exp013.raw_dir()
    if not raw.exists():
        return 0
    lock = Lock()
    if not lock.acquire():
        return 0  # a run or another tick is busy; the next tick picks up
    try:
        schedule = exp013.load_schedule()
        if not schedule["days"]:
            return 0
        actions = due_actions(schedule, current_state(schedule), datetime.now(timezone.utc))
        for act in actions:
            what = f"{act['action']} {act.get('day') or 'all'} {act['platform']}"
            try:
                tick_log(f"{what}: {execute(act)}")
            except SystemExit as e:  # a guard refused (cap, quota, missing config)
                tick_log(f"{what}: REFUSED {e}")
            except Exception as e:  # noqa: BLE001  keep going; the next tick retries
                tick_log(f"{what}: ERROR {type(e).__name__}: {str(e)[:300]}")
        return 0
    finally:
        lock.release()


def cmd_schedule(a) -> int:
    """Book one or more days. ``--day`` and ``--date`` take one value each or several
    (paired by position); the times apply to every day listed. All or nothing: each
    booking is checked against the schedule plus the ones before it in the list, and
    nothing is written if any is refused."""
    if len(a.day) != len(a.date):
        print(f"not booked: {len(a.day)} days but {len(a.date)} dates (pair them in order)")
        return 1
    if len(set(a.day)) != len(a.day):
        print("not booked: a day is listed twice")
        return 1
    sched = exp013.load_schedule()
    days = dict(sched["days"])
    new, failed = {}, False
    for day, the_date in zip(a.day, a.date):
        try:
            times = fill_times(day, a.copilot, a.gemini, a.first, a.second)
        except ValueError as e:
            print(f"not booked: {day}\n  - {e}")
            failed = True
            continue
        entry = {"date": the_date, "tz": a.tz, **times}
        existing = {d: e for d, e in days.items() if d != day}
        errors = validate_booking(day, entry, existing, exp013.is_frozen())
        if errors:
            print(f"not booked: {day}")
            for e in errors:
                print(f"  - {e}")
            failed = True
            continue
        entry["updated_at"] = exp013.now_iso()
        days[day] = new[day] = entry
    if failed:
        if len(a.day) > 1:
            print("nothing was booked; fix the days above and run the whole command again")
        return 1
    sched["days"] = days
    exp013.write_json(exp013.schedule_path(), sched)
    started = load_tick_state()["started"]
    for day in new:
        if started.get(day):
            print(f"note: {day} already has started blocks ({', '.join(started[day])}); those "
                  "are not started again")
    print(f"booked {', '.join(new)}")
    print_schedule(sched)
    return 0


def print_schedule(sched: dict) -> None:
    """The bookings, the pilot first, then each wave's 5 days (an unbooked wave on one line)."""
    started = load_tick_state()["started"]
    et = ZoneInfo(exp013.STUDY_TZ)

    def line(day: str) -> str:
        e = sched["days"].get(day)
        if not e:
            return f"  {day:6} not booked"
        parts = []
        for p in exp013.BLOCK_ORDER[day]:
            mark = " (started)" if p in (started.get(day) or {}) else ""
            parts.append(f"{p} {e[p]}{mark}")
        first_et = block_start(e, exp013.BLOCK_ORDER[day][0]).astimezone(et)
        weekday = date.fromisoformat(e["date"]).strftime("%a")
        return (f"  {day:6} {weekday} {e['date']} {e['tz']}: " + ", then ".join(parts)
                + (f"  [{first_et:%H:%M} ET]" if e["tz"] != exp013.STUDY_TZ else ""))

    print(line("pilot"))
    for wave in exp013.WAVES:
        wdays = exp013.wave_days(wave)
        if not any(d in sched["days"] for d in wdays):
            print(f"  {wave}d1-{wave}d5 not booked")
            continue
        for d in wdays:
            print(line(d))


def cmd_config(a) -> int:
    import collect_serpapi as cs

    row = cs.find_location(a.serpapi_location)
    canonical = row["canonical_name"]
    cfg = exp013.load_config()
    used = {r.get("location") for r in exp013.read_jsonl(cs.ledger_path())}
    if used and used != {canonical} and not a.force:
        print(f"refused: study searches already used {sorted(used)}; the location must not "
              "change during the study (pass --force only for a logged deviation)")
        return 1
    cfg.update({"serpapi_location": canonical, "serpapi_location_id": row.get("id"),
                "serpapi_location_checked_at": exp013.now_iso()})
    exp013.write_json(exp013.config_path(), cfg)
    print(f"serpapi_location = {canonical} (reach {row.get('reach')})")
    return 0


def _today_in(entry: dict) -> date:
    return datetime.now(ZoneInfo(entry["tz"])).date()


def cmd_run(a) -> int:
    sched = exp013.load_schedule()["days"]
    entry = sched.get(a.day)
    if entry is None and not a.allow_unscheduled:
        print(f"refused: {a.day} is not in schedule.json (book it, or pass --allow-unscheduled)")
        return 1
    if exp013.is_wave_day(a.day) and not exp013.is_frozen():
        print("refused: wave days run only after the spec is frozen")
        return 1
    if entry and _today_in(entry) != date.fromisoformat(entry["date"]):
        print(f"WARNING: {a.day} is booked for {entry['date']}, not today. A run on another "
              "date is a deviation; log it in the spec.")
    lock = Lock()
    if not lock.acquire():
        print("refused: a tick or another run is busy; try again in a few minutes")
        return 1
    try:
        mark_started(a.day, a.platform, "run")
        if a.platform == "copilot":
            import collect_serpapi as cs

            cs.run_day(a.day)
        else:
            import collect_dataforseo as cd

            cd.run_day(a.day)
    finally:
        lock.release()
    return 0


def cmd_ingest(a) -> int:
    import exports

    day = a.day
    entry = exp013.load_schedule()["days"].get(day)
    day_date = a.date or ([entry["date"]] if entry else None)
    tz = entry["tz"] if entry else exp013.STUDY_TZ
    folder = exp013.ui_exports_dir(day)
    if not folder.exists():
        print(f"no folder {folder}; copy the day's files from Drive there first")
        return 1
    if not day_date:
        print(f"WARNING: {day} is not booked and no --date given; Copilot chats are not "
              "filtered by date")
    prompts = exp013.prompt_texts()
    platforms = [a.platform] if a.platform else list(exp013.BLOCK_ORDER[day])
    all_complete = True
    for platform in platforms:
        arm = exp013.HAND_ARM[platform]
        sheet = exp013.sheet_order(day, platform)
        report = exports.check_folder(platform, day, folder, prompts, sheet,
                                      day_date=day_date if platform == "copilot" else None,
                                      tz_name=tz, followup_text=exp013.FOLLOWUP_TEXT)
        print(exports.format_report(report))
        print()
        out = exp013.answers_dir(arm, day)
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(parents=True)
        files = report.get("files") or {}
        n = 0
        for row in report["rows"]:
            if not row["found"]:
                continue
            exp013.write_json(out / f"{row['item_id']}.json",
                              answer_record(arm, day, platform, row, files))
            n += 1
        exp013.write_json(exp013.raw_dir() / "ingest" / f"{day}_{platform}.json",
                          {k: v for k, v in report.items() if k != "rows"}
                          | {"rows": [{k: v for k, v in r.items() if k != "chat"}
                                      for r in report["rows"]],
                             "ingested_at": exp013.now_iso(), "answers_written": n})
        print(f"{arm} {day}: wrote {n} answers to {out}")
        all_complete &= bool(report["complete"])
    return 0 if all_complete else 1


def answer_record(arm: str, day: str, platform: str, row: dict, files: dict) -> dict:
    c = row["chat"]
    wave, slot = exp013.day_wave_slot(day)
    rec = {
        "arm": arm, "day": day, "wave": wave, "slot": slot, "platform": platform,
        "item_id": row["item_id"],
        "row": row["row"], "text": c["response_text"], "sources": c.get("sources") or [],
        # Question back: the collector's replies, and the app's first reply (the question).
        # ``text`` is then the final answer.
        "followups": c.get("followups") or [], "first_reply": c.get("first_reply"),
        "match": row["match"], "flags": row["flags"], "prompt_found": c["prompt"],
        "time_raw": c.get("time_raw"), "time": c.get("time"),
        "duplicates": [{k: d.get(k) for k in ("conversation", "chat_url", "time_raw", "file",
                                               "inner_path", "sha256") if d.get(k) is not None}
                       for d in row["duplicates"]],
        "ingested_at": exp013.now_iso(),
    }
    if platform == "copilot":
        # text: the CSV answer with citation markers removed; text_raw: as exported.
        # sources: from the Markdown file joined to this chat (source_doc), if any.
        rec.update(conversation=c.get("conversation"), answer_time_raw=c.get("answer_time_raw"),
                   user_author=c.get("user_author"), answer_author=c.get("answer_author"),
                   source_file=(files.get("used") or [None])[0], sha256=files.get("sha256"),
                   csv_line=c.get("line"), text_raw=c.get("response_raw"),
                   cite_refs=c.get("cite_refs") or [], n_cite_refs=c.get("n_cite_refs", 0),
                   placeholders=c.get("placeholders") or [],
                   answer_links=c.get("answer_links") or [],
                   source_doc=row.get("doc"))
    else:
        rec.update(chat_url=c.get("chat_url"), chat_id=c.get("chat_id"), title=c.get("title"),
                   n_turns=c.get("n_turns"), answer_links=c.get("answer_links") or [],
                   source_file=c.get("file"), inner_path=c.get("inner_path"),
                   sha256=c.get("sha256"), file_time=c.get("file_time"))
    return rec


# ---------------------------------------------------------------- kit

SETUP_LOG = """# Experiment 013: setup log

Your Cowork session fills this in during onboarding, from what you tell it.

- Date:
- Collector (first name):
- City and time zone:
- Computer:

## Browser

- Chrome profile `e013` made:
- Signed in to Microsoft 365 Copilot (copilot.cloud.microsoft):
- Signed in to Gemini (gemini.google.com):

## Copilot settings, as read

- Customize Copilot:
- Saved memories:
- Chat history (use past chats to personalize):
- One shared experience:
- Advanced > Web search:
- Chat / Cowork switch at the top:
- Mode label shown:

## Gemini settings, as read

- Model label and Thinking:
- Apps or extensions on:
- Saved info or instructions:
- Personal context or memory setting:

## Practice

- Practice prompt(s) used:
- Copilot export to Word, where the button is:
- Word > File > Export > Download as Markdown worked, file name:
- Copilot activity history download, exact path:
- Copilot activity file name:
- Minutes until the practice chat showed up in the activity file:
- Gemini export from the button at the top right of the chat window worked:
- Drive steps worked (folder made, Doc moved, zip downloaded):
- Checker run on the practice files:

## Notes
"""

SCHEDULE_MD = """# Experiment 013: booked days

Write the date and both block start times for each day, with your time zone, and send
them to Jim. The study computer starts the public routes at these times.

Rules:

- There are 15 collection days: 5 in each wave (w1d1 to w1d5, w2d1 to w2d5, w3d1 to
  w3d5). Each day is 8 prompts in Copilot and the same 8 in Gemini, about an hour.
- At most one collection day per date.
- The first block starts between 9:00 and 15:00 (3 pm) **in your own time zone**. The
  second block starts about 45 minutes later, or whenever the first one is done.
- Day 1 of wave 2 has the same prompts as day 1 of wave 1, and so on. The same day
  number must be 5 to 14 days apart from one wave to the next: for example w1d1 on a
  Monday, w2d1 the Monday after, w3d1 the Monday after that.
- Every day is within 6 weeks of w1d1.
- Block order is fixed: {order}.
- Wave days happen only after Jim approves the pilot.

Time zone:

| Day | Date | First block | Start | Second block | Start |
|---|---|---|---|---|---|
{rows}
"""


def kit_config(prompts: dict[str, str]) -> dict:
    def git(*args):
        try:
            return subprocess.run(["git", *args], cwd=HERE, capture_output=True, text=True,
                                  check=True).stdout.strip()
        except (subprocess.CalledProcessError, OSError):
            return None

    return {
        "experiment": exp013.EXP_NAME,
        "days": list(exp013.DAYS),
        "kit_days": list(KIT_DAYS),
        "day_wave_slot": {d: list(exp013.day_wave_slot(d)) for d in exp013.DAYS},
        "platforms": list(exp013.PLATFORMS),
        "pilot_items": list(exp013.PILOT_ITEMS),
        "slots": {str(k): list(v) for k, v in exp013.slot_items().items()},
        "block_order": {d: list(v) for d, v in exp013.BLOCK_ORDER.items()},
        "followup_text": exp013.FOLLOWUP_TEXT,
        "prompts": prompts,
        "prompts_sha256": exp013.PROMPTS_SHA256,
        "sheet_order": {d: {p: exp013.sheet_order(d, p) for p in exp013.PLATFORMS}
                        for d in exp013.DAYS},
        "built_at": exp013.now_iso(),
        "git_commit": git("rev-parse", "HEAD"),
        "git_dirty": bool(git("status", "--porcelain", "--", str(exp013.EXP))),
    }


def build_kit(out_root: Path, log=print) -> Path:
    """A fresh kit in ``out_root/e013-kit`` and ``out_root/e013-kit.zip``. Returns the zip.

    Built from scratch every time: it never holds a collector's filled logs (those live
    on the collector's computer and come back through Drive)."""
    import make_sheets

    kit = out_root / "e013-kit"
    zpath = out_root / "e013-kit.zip"
    if kit.exists():
        shutil.rmtree(kit)
    if zpath.exists():
        zpath.unlink()
    prompts_full = make_sheets.check_prompts()
    for day in KIT_DAYS:
        make_sheets.write_day(day, kit, prompts_full)
    (kit / "logs" / "setup_log.md").write_text(SETUP_LOG)
    firsts = {p: [d for d in KIT_DAYS if exp013.BLOCK_ORDER[d][0] == p] for p in exp013.PLATFORMS}
    order = "; ".join(f"{p.title()} first on {', '.join(ds)}" for p, ds in firsts.items())
    rows = "\n".join(f"| {d} |  | {exp013.BLOCK_ORDER[d][0].title()} |  | "
                     f"{exp013.BLOCK_ORDER[d][1].title()} |  |" for d in KIT_DAYS)
    (kit / "logs" / "schedule.md").write_text(SCHEDULE_MD.format(order=order, rows=rows))
    for day in KIT_DAYS:
        d = kit / "exports" / day
        d.mkdir(parents=True, exist_ok=True)
        (d / ".keep").write_text("")
    tools = kit / "tools"
    tools.mkdir(parents=True, exist_ok=True)
    for name in KIT_TOOLS:
        shutil.copy2(HERE / name, tools / name)
    texts = {item: p["text"] for item, p in prompts_full.items()}
    (tools / "kit_config.json").write_text(json.dumps(kit_config(texts), indent=1,
                                                      ensure_ascii=False) + "\n")
    for src, dest in KIT_DOCS.items():
        if (HERE / src).exists():
            (kit / dest).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(HERE / src, kit / dest)
        else:
            log(f"WARNING: harness/{src} not found; the kit has no {dest}")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(kit.rglob("*")):
            if path.is_file():
                z.write(path, Path("e013-kit") / path.relative_to(kit))
    return zpath


def cmd_kit(a) -> int:
    out_root = exp013.raw_dir() / "kit"
    zpath = build_kit(out_root)
    kit = out_root / "e013-kit"
    for path in sorted(kit.rglob("*")):
        if path.is_file():
            print(f"  {path.relative_to(kit)}")
    with zipfile.ZipFile(zpath) as z:
        n = len(z.namelist())
    print(f"kit: {kit}")
    print(f"zip: {zpath} ({n} files, {zpath.stat().st_size // 1024} KB)")
    return 0


# ---------------------------------------------------------------- launchd


def plist_text(uv: str, e013_py: str, workdir: str, log_path: str, home: str) -> str:
    """The launchd job that runs ``tick`` every 10 minutes (never installed from here)."""
    path_env = f"{os.path.dirname(uv)}:/usr/bin:/bin"
    args = [uv, "run", "python", e013_py, "tick"]
    arg_xml = "\n".join(f"\t\t<string>{xml_escape(x)}</string>" for x in args)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
\t<key>Label</key>
\t<string>{LAUNCHD_LABEL}</string>
\t<key>ProgramArguments</key>
\t<array>
{arg_xml}
\t</array>
\t<key>WorkingDirectory</key>
\t<string>{xml_escape(workdir)}</string>
\t<key>StartInterval</key>
\t<integer>{TICK_INTERVAL_S}</integer>
\t<key>RunAtLoad</key>
\t<true/>
\t<key>StandardOutPath</key>
\t<string>{xml_escape(log_path)}</string>
\t<key>StandardErrorPath</key>
\t<string>{xml_escape(log_path)}</string>
\t<key>EnvironmentVariables</key>
\t<dict>
\t\t<key>PATH</key>
\t\t<string>{xml_escape(path_env)}</string>
\t\t<key>HOME</key>
\t\t<string>{xml_escape(home)}</string>
\t</dict>
</dict>
</plist>
"""


EXAMPLE_PLIST = HERE / "launchd" / f"{LAUNCHD_LABEL}.plist.example"
EXAMPLE_ARGS = {
    "uv": "/ABSOLUTE/PATH/TO/uv",
    "e013_py": "/ABSOLUTE/PATH/TO/aeo-experiments/experiments/013-scraper-vs-subscriber/harness/e013.py",
    "workdir": "/ABSOLUTE/PATH/TO/aeo-experiments",
    "log_path": "/ABSOLUTE/PATH/TO/aeo-experiments/experiments/013-scraper-vs-subscriber/data/raw/launchd.log",
    "home": "/Users/YOU",
}


def cmd_launchd_plist(a) -> int:
    uv = shutil.which("uv")
    if not uv:
        print("uv not found on PATH", file=sys.stderr)
        return 1
    # Not resolved: Homebrew's /opt/homebrew/bin/uv survives upgrades; its Cellar target does not.
    print(plist_text(str(Path(uv).absolute()), str(Path(__file__).resolve()),
                     str(exp013.repo_root()), str(exp013.raw_dir() / "launchd.log"),
                     str(Path.home())), end="")
    EXAMPLE_PLIST.parent.mkdir(parents=True, exist_ok=True)
    EXAMPLE_PLIST.write_text(plist_text(**EXAMPLE_ARGS))
    return 0


def launchd_loaded() -> bool | None:
    try:
        r = subprocess.run(["launchctl", "list", LAUNCHD_LABEL], capture_output=True, text=True)
    except OSError:
        return None
    return r.returncode == 0


# ---------------------------------------------------------------- status


def hand_count(arm: str, day: str) -> int:
    d = exp013.answers_dir(arm, day)
    if not d.exists():
        return 0
    n = 0
    for path in d.glob("*.json"):
        try:
            if "error_answer" not in (json.loads(path.read_text()).get("flags") or []):
                n += 1
        except ValueError:
            continue
    return n


def cmd_status(a) -> int:
    import collect_dataforseo as cd
    import collect_serpapi as cs

    raw = exp013.raw_dir()
    print(f"exp 013 status, {datetime.now().astimezone():%Y-%m-%d %H:%M %Z}")
    print(f"raw dir: {raw}")
    print(f"spec frozen: {'yes' if exp013.is_frozen() else 'no (Frozen commit: not yet)'}")
    keys = exp013.keys_present()
    print(f"keys in {exp013.env_file()}: "
          + ", ".join(f"{k} {'present' if v else 'MISSING'}" for k, v in keys.items()))
    cfg = exp013.load_config()
    print(f"serpapi_location: {cfg.get('serpapi_location') or 'NOT SET (e013.py config --serpapi-location ...)'}")
    print("schedule:")
    sched = exp013.load_schedule()
    print_schedule(sched)
    print("answers (usable / expected):")
    arms = list(exp013.ARMS)
    print("  " + f"{'day':6}" + "".join(f"{arm:>11}" for arm in arms))

    def counts(day: str) -> dict:
        return {"cp_paid": hand_count("cp_paid", day), "gm_paid": hand_count("gm_paid", day),
                "cp_search": cs.usable_count(day), "gm_free": len(cd.collected(day))}

    def show(label: str, got: dict, n: int) -> None:
        print("  " + f"{label:6}" + "".join(f"{f'{got[arm]}/{n}':>11}" for arm in arms))

    show("pilot", counts("pilot"), len(exp013.items_for("pilot")))
    for wave in exp013.WAVES:
        total = dict.fromkeys(arms, 0)
        for day in exp013.wave_days(wave):
            got = counts(day)
            show(day, got, len(exp013.items_for(day)))
            total = {arm: total[arm] + got[arm] for arm in arms}
        show(f"{wave} all", total, sum(len(exp013.items_for(d)) for d in exp013.wave_days(wave)))
    pend = cd.pending()
    by_day = {}
    for t in pend:
        by_day[str(t.get("wave"))] = by_day.get(str(t.get("wave")), 0) + 1
    print(f"gm_free pending tasks: {len(pend)}"
          + (f" ({', '.join(f'{d}: {n}' for d, n in sorted(by_day.items()))})" if by_day else ""))
    models = {}
    for t in cd.latest_by_task().values():
        if t.get("status") in ("collected", "error_answer"):
            models[t.get("model")] = models.get(t.get("model"), 0) + 1
    if models:
        print(f"gm_free models reported: {models}")
    used = cs.study_searches_used()
    line = f"SerpApi: study searches {used} / {exp013.SERPAPI_SEARCH_CAP} cap"
    if a.offline:
        line += "; account check skipped (--offline)"
    elif keys.get("SERPAPI_API_KEY"):
        try:
            line += f"; account searches left {cs.account_searches_left():,}"
        except SystemExit as e:
            line += f"; account check failed ({e})"
    print(line)
    print(f"DataForSEO: estimated study spend ${cd.spend():.4f} / ${exp013.COST_CAP_USD:.2f} cap")
    loaded = launchd_loaded()
    print(f"launchd job {LAUNCHD_LABEL}: "
          + {True: "loaded", False: "not loaded", None: "unknown (no launchctl)"}[loaded])
    log = raw / "tick.log"
    if log.exists():
        lines = log.read_text().splitlines()
        if lines:
            print(f"last tick action: {lines[-1]}")
    kit_cfg = raw / "kit" / "e013-kit" / "tools" / "kit_config.json"
    if kit_cfg.exists():
        k = json.loads(kit_cfg.read_text())
        print(f"kit: built {k.get('built_at')} from {str(k.get('git_commit'))[:10]}"
              f"{' (uncommitted changes)' if k.get('git_dirty') else ''}: {raw / 'kit' / 'e013-kit.zip'}")
    else:
        print("kit: not built (e013.py kit)")
    return 0


# ---------------------------------------------------------------- smoke


def cmd_smoke(a) -> int:
    if a.arm == "cp_search":
        import collect_serpapi as cs

        loc = a.location
        if loc:
            loc = cs.find_location(loc)["canonical_name"]
        rec = cs.smoke(location=loc)
    else:
        import collect_dataforseo as cd

        rec = cd.smoke()
    print(json.dumps(rec, indent=1))
    return 0


# ---------------------------------------------------------------- main


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("status", help="readiness, schedule, counts, quotas, scheduler")
    s.add_argument("--offline", action="store_true", help="skip the SerpApi account call")
    s.set_defaults(fn=cmd_status)

    s = sub.add_parser("config", help="store the SerpApi location (validated)")
    s.add_argument("--serpapi-location", required=True)
    s.add_argument("--force", action="store_true", help="change it after study searches (deviation)")
    s.set_defaults(fn=cmd_config)

    s = sub.add_parser(
        "schedule", help="book the block start times of one or more days",
        description="Book one or more days. Times are in --tz (the collector's zone). Give "
                    "--first HH:MM (the day's first block; the second is "
                    f"{DEFAULT_GAP_MIN} minutes later unless --second is given), or "
                    "--copilot and --gemini HH:MM (one of them may be left out: it is then "
                    f"{DEFAULT_GAP_MIN} minutes after the first block, or before the second). "
                    "Several days: --day w1d1 w1d2 --date 2026-12-07 2026-12-08 (paired in "
                    "order; the same times for each; all or nothing).")
    s.add_argument("--day", required=True, nargs="+", choices=exp013.DAYS, metavar="DAY")
    s.add_argument("--date", required=True, nargs="+", metavar="YYYY-MM-DD")
    s.add_argument("--first", metavar="HH:MM", help="start of the day's first block")
    s.add_argument("--second", metavar="HH:MM", help="start of the day's second block")
    s.add_argument("--copilot", metavar="HH:MM")
    s.add_argument("--gemini", metavar="HH:MM")
    s.add_argument("--tz", required=True, help="IANA zone, e.g. America/Los_Angeles")
    s.set_defaults(fn=cmd_schedule)

    s = sub.add_parser("run", help="start one platform's automated arm now")
    s.add_argument("--day", required=True, choices=exp013.DAYS)
    s.add_argument("--platform", required=True, choices=exp013.PLATFORMS)
    s.add_argument("--allow-unscheduled", action="store_true")
    s.set_defaults(fn=cmd_run)

    s = sub.add_parser("tick", help="for launchd: start due blocks, retry, collect")
    s.set_defaults(fn=cmd_tick)

    s = sub.add_parser("ingest", help="parse raw/ui_exports/<day>/ into raw/answers/")
    s.add_argument("--day", required=True, choices=exp013.DAYS)
    s.add_argument("--platform", choices=exp013.PLATFORMS)
    s.add_argument("--date", default=None, nargs="+", metavar="YYYY-MM-DD",
                   help="override the booked date; give several when the day's Copilot rows "
                        "ran over to another date")
    s.set_defaults(fn=cmd_ingest)

    s = sub.add_parser("kit", help="build the collector's kit folder and zip")
    s.set_defaults(fn=cmd_kit)

    s = sub.add_parser("launchd-plist", help="print the launchd job (does not install it)")
    s.set_defaults(fn=cmd_launchd_plist)

    s = sub.add_parser("smoke", help="one NON-study prompt through one automated arm")
    s.add_argument("--arm", required=True, choices=["cp_search", "gm_free"])
    s.add_argument("--location", default=None, help="SerpApi location (cp_search)")
    s.set_defaults(fn=cmd_smoke)
    return ap


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    return a.fn(a) or 0


if __name__ == "__main__":
    sys.exit(main())
