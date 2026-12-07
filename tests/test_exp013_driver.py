"""Experiment 013 driver (harness/e013.py): booking rules, the tick's decisions, the kit."""

import json
import os
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "experiments" / "013-scraper-vs-subscriber" / "harness"
sys.path.insert(0, str(HARNESS))
sys.path.insert(0, str(ROOT / "tests"))

import e013  # noqa: E402
import exp013  # noqa: E402
from test_exp013_exports import (  # noqa: E402
    answer, cp_chat, cp_md, csv_bytes, make_docx, rich_answer, simple_answer)

ET = ZoneInfo("America/New_York")


@pytest.fixture
def raw(tmp_path, monkeypatch):
    monkeypatch.setenv("EXP013_RAW", str(tmp_path / "raw"))
    (tmp_path / "raw").mkdir()
    return tmp_path / "raw"


def entry(d, copilot, gemini, tz="America/New_York"):
    return {"date": d, "tz": tz, "copilot": copilot, "gemini": gemini}


# ---------------------------------------------------------------- spec freeze


def test_is_frozen_reads_the_header(tmp_path):
    spec = tmp_path / "spec.md"
    spec.write_text("# x\n\n**Frozen commit:** not yet\n")
    assert not exp013.is_frozen(spec)
    spec.write_text("# x\n\n**Frozen commit:** `a1b2c3d` (2026-11-23)\n")
    assert exp013.is_frozen(spec)
    assert not exp013.is_frozen(tmp_path / "missing.md")
    assert not exp013.is_frozen(exp013.SPEC)  # the draft is not frozen


def test_days_and_arms_after_the_redesign():
    assert exp013.WAVES == ("w1", "w2", "w3")
    assert exp013.DAYS == ("pilot", "w1d1", "w1d2", "w1d3", "w1d4", "w1d5", "w2d1", "w2d2",
                           "w2d3", "w2d4", "w2d5", "w3d1", "w3d2", "w3d3", "w3d4", "w3d5")
    assert exp013.day_wave_slot("pilot") == ("pilot", None)
    assert exp013.day_wave_slot("w2d3") == ("w2", 3)
    with pytest.raises(ValueError):
        exp013.day_wave_slot("w1")
    assert set(exp013.ARMS) == {"cp_paid", "cp_search", "gm_paid", "gm_free"}
    assert exp013.AUTO_ARM == {"copilot": "cp_search", "gemini": "gm_free"}
    assert exp013.items_for("pilot") == list(exp013.PILOT_ITEMS)
    assert all(len(exp013.items_for(d)) == 8 for d in exp013.WAVE_DAYS)


# ---------------------------------------------------------------- booking rules
# Dates: pilot Thu 2026-11-19; wave 1 Mon 2026-12-07 to Fri 12-11. Times in the collector's
# zone (Los Angeles) unless a test says otherwise.

LA = "America/Los_Angeles"
PILOT = {"pilot": entry("2026-11-19", "10:00", "11:00")}


def la(d, copilot, gemini):
    return entry(d, copilot, gemini, LA)


def book(day, e, existing, frozen=True):
    return e013.validate_booking(day, e, existing, frozen)


W1D1 = PILOT | {"w1d1": la("2026-12-07", "10:00", "10:45")}


def test_pilot_booking_has_no_window_but_needs_block_order():
    assert book("pilot", entry("2026-11-19", "08:00", "09:30"), {}, False) == []
    errs = book("pilot", entry("2026-11-19", "12:00", "11:00"), {}, False)
    assert any("starts with the copilot block" in e for e in errs)
    # w1d2 starts with Gemini
    errs = book("w1d2", la("2026-12-08", "10:00", "10:45"), W1D1)
    assert any("starts with the gemini block" in e for e in errs)
    assert book("w1d2", la("2026-12-08", "10:45", "10:00"), W1D1) == []


def test_wave_days_refused_until_frozen():
    errs = book("w1d1", la("2026-12-07", "10:00", "10:45"), PILOT, frozen=False)
    assert any("frozen" in e for e in errs)
    assert book("w1d1", la("2026-12-07", "10:00", "10:45"), PILOT) == []


@pytest.mark.parametrize("start,ok", [("08:59", False), ("09:00", True), ("15:00", True),
                                      ("15:01", False)])
def test_wave_window_is_9_to_15_in_the_bookings_own_zone(start, ok):
    errs = book("w1d1", la("2026-12-07", start, "16:30"), PILOT)
    assert (errs == []) is ok, errs


def test_wave_window_is_not_eastern_any_more():
    # 07:00 Los Angeles is 10:00 Eastern: refused; 14:30 LA is 17:30 ET: allowed
    errs = book("w1d1", la("2026-12-07", "07:00", "07:45"), PILOT)
    assert any("between 09:00 and 15:00 in the booking's time zone" in e for e in errs)
    assert book("w1d1", la("2026-12-07", "14:30", "15:15"), PILOT) == []
    # the window follows whatever zone the booking carries
    assert book("w1d1", entry("2026-12-07", "09:30", "10:15", "America/Chicago"), PILOT) == []


def test_one_wave_day_per_date_and_after_the_pilot():
    same = book("w1d2", la("2026-12-07", "13:00", "12:00"), W1D1)
    assert any("same date as w1d1" in e for e in same)
    # consecutive dates are fine now
    assert book("w1d2", la("2026-12-08", "10:45", "10:00"), W1D1) == []
    early = book("w1d1", la("2026-11-19", "10:00", "10:45"), PILOT)
    assert any("after the pilot" in e for e in early)


@pytest.mark.parametrize("w2d1,ok", [("2026-12-11", False), ("2026-12-12", True),
                                     ("2026-12-21", True), ("2026-12-22", False),
                                     ("2026-12-06", False)])
def test_same_slot_waves_are_5_to_14_days_apart_and_in_order(w2d1, ok):
    errs = book("w2d1", la(w2d1, "10:45", "10:00"), W1D1)  # w2d1 starts with Gemini
    assert (errs == []) is ok, errs
    if w2d1 == "2026-12-06":
        assert any("must come after w1d1" in e for e in errs)
    elif not ok:
        assert any("must be 5 to 14 days apart" in e for e in errs)


def test_slot_spacing_across_a_missing_wave_and_on_rebooking():
    # w3d1 with w2d1 not booked: 10 to 28 days after w1d1, so w2d1 still fits between
    errs = book("w3d1", la("2026-12-16", "10:00", "10:45"), W1D1)
    assert any("10 to 28 days apart" in e for e in errs)
    assert book("w3d1", la("2026-12-17", "10:00", "10:45"), W1D1) == []
    # moving w1d1 re-checks the same slot's waves already booked
    booked = W1D1 | {"w2d1": la("2026-12-14", "10:45", "10:00")}
    moved = book("w1d1", la("2026-12-10", "10:00", "10:45"), booked)
    assert any("must be 5 to 14 days apart" in e for e in moved)
    # other slots are not compared with each other
    assert book("w2d2", la("2026-12-09", "10:00", "10:45"), W1D1) == []


def test_w1d1_first_and_the_42_day_span():
    errs = book("w1d2", la("2026-12-08", "10:45", "10:00"), PILOT)
    assert any("book w1d1 first" in e for e in errs)
    assert book("w3d5", la("2027-01-18", "10:00", "10:45"), W1D1) == []  # 42 days
    far = book("w3d5", la("2027-01-19", "10:00", "10:45"), W1D1)
    assert any("more than 42 days from w1d1" in e for e in far)


def test_fill_times_from_one_time_or_the_first_block():
    assert e013.fill_times("w1d1", "10:00", None) == {"copilot": "10:00", "gemini": "10:45"}
    # w1d2 starts with Gemini: a lone Copilot time is the second block
    assert e013.fill_times("w1d2", "10:00", None) == {"copilot": "10:00", "gemini": "09:15"}
    assert e013.fill_times("w1d2", None, "9:30") == {"copilot": "10:15", "gemini": "09:30"}
    assert e013.fill_times("w1d2", None, None, first="10:00") == {"copilot": "10:45", "gemini": "10:00"}
    assert e013.fill_times("w1d1", None, None, "11:00", "12:00") == {"copilot": "11:00", "gemini": "12:00"}
    assert e013.fill_times("pilot", "9:05", "10:30") == {"copilot": "09:05", "gemini": "10:30"}
    with pytest.raises(ValueError):
        e013.fill_times("w1d1", None, None)
    with pytest.raises(ValueError):
        e013.fill_times("w1d1", "10:00", None, first="10:00")
    with pytest.raises(ValueError):
        e013.fill_times("w1d1", "23:30", None)  # the second block would be tomorrow


def _schedule(*args):
    return e013.cmd_schedule(e013.build_parser().parse_args(["schedule", *args]))


def test_schedule_command_writes_and_refuses(raw, capsys):
    assert _schedule("--day", "pilot", "--date", "2026-11-19", "--copilot", "9:05",
                     "--gemini", "10:30", "--tz", "America/New_York") == 0
    saved = json.loads((raw / "schedule.json").read_text())
    assert saved["days"]["pilot"]["copilot"] == "09:05"
    assert saved["days"]["pilot"]["tz"] == "America/New_York"
    assert _schedule("--day", "w1d1", "--date", "2026-12-07", "--first", "10:00", "--tz", LA) == 1
    assert "w1d1" not in json.loads((raw / "schedule.json").read_text())["days"]  # not frozen
    with pytest.raises(SystemExit):  # --tz is required
        e013.build_parser().parse_args(["schedule", "--day", "pilot", "--date", "2026-11-19",
                                        "--first", "10:00"])


def test_schedule_books_several_days_all_or_nothing(raw, monkeypatch, capsys):
    monkeypatch.setattr(exp013, "is_frozen", lambda *a: True)
    assert _schedule("--day", "pilot", "--date", "2026-11-19", "--first", "10:00", "--tz", LA) == 0
    week1 = ["2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11"]
    # w1d3 on w1d2's date: nothing is booked
    bad = week1[:2] + [week1[1]] + week1[3:]
    assert _schedule("--day", *exp013.wave_days("w1"), "--date", *bad, "--first", "10:00",
                     "--tz", LA) == 1
    out = capsys.readouterr().out
    assert "not booked: w1d3" in out and "nothing was booked" in out
    assert list(json.loads((raw / "schedule.json").read_text())["days"]) == ["pilot"]
    assert _schedule("--day", *exp013.wave_days("w1"), "--date", *week1, "--first", "10:00",
                     "--tz", LA) == 0
    days = json.loads((raw / "schedule.json").read_text())["days"]
    assert days["w1d1"] | {"updated_at": None} == {"date": "2026-12-07", "tz": LA, "copilot": "10:00",
                                                   "gemini": "10:45", "updated_at": None}
    assert (days["w1d2"]["gemini"], days["w1d2"]["copilot"]) == ("10:00", "10:45")
    out = capsys.readouterr().out
    assert "booked w1d1, w1d2, w1d3, w1d4, w1d5" in out
    assert "w2d1-w2d5 not booked" in out and "w1d2   Tue 2026-12-08" in out
    assert _schedule("--day", "w2d1", "w2d2", "--date", "2026-12-14", "--first", "10:00",
                     "--tz", LA) == 1  # unpaired
    # a wave 2 day 3 days after its wave 1 day is refused
    assert _schedule("--day", "w2d1", "--date", "2026-12-10", "--first", "10:00", "--tz", LA) == 1


# ---------------------------------------------------------------- tick decisions

SCHED = {"days": {"pilot": entry("2026-11-19", "10:30", "11:45"),
                  "w1d2": entry("2026-11-30", "11:45", "10:30")}}


def at(s):
    return datetime.fromisoformat(s).replace(tzinfo=ET)


def kinds(actions):
    return [(a["action"], a.get("day"), a["platform"]) for a in actions]


def test_due_actions_start_only_from_the_booked_time_on_the_booked_date():
    empty = {"started": {}}
    assert e013.due_actions(SCHED, empty, at("2026-11-19 10:29")) == []
    assert kinds(e013.due_actions(SCHED, empty, at("2026-11-19 10:30"))) == [
        ("start", "pilot", "copilot")]
    # a missed tick catches up the same day, in block order
    assert kinds(e013.due_actions(SCHED, empty, at("2026-11-19 16:00"))) == [
        ("start", "pilot", "copilot"), ("start", "pilot", "gemini")]
    # never on another date
    assert e013.due_actions(SCHED, empty, at("2026-11-20 10:31")) == []
    assert e013.due_actions(SCHED, empty, at("2026-11-18 23:59")) == []
    # w1d2 starts with gemini
    assert kinds(e013.due_actions(SCHED, empty, at("2026-11-30 10:31"))) == [("start", "w1d2", "gemini")]


def test_due_actions_never_start_twice():
    state = {"started": {"pilot": {"copilot": {"at": "x"}, "gemini": {"at": "y"}}},
             "cp_search_open": {"pilot": 0}, "gm_free_open": {"pilot": 0}, "gm_free_pending": 0}
    assert e013.due_actions(SCHED, state, at("2026-11-19 12:00")) == []


def test_due_actions_retries_and_collection():
    state = {"started": {"pilot": {"copilot": {"at": "x"}, "gemini": {"at": "y"}}},
             "cp_search_open": {"pilot": 2}, "gm_free_open": {"pilot": 1}, "gm_free_pending": 3}
    assert kinds(e013.due_actions(SCHED, state, at("2026-11-19 12:00"))) == [
        ("retry", "pilot", "copilot"), ("collect", None, "gemini"), ("resubmit", "pilot", "gemini")]
    # the next day: collecting pending tasks only, never a retry or resubmission
    assert kinds(e013.due_actions(SCHED, state, at("2026-11-20 12:00"))) == [
        ("collect", None, "gemini")]


def test_tick_is_quiet_without_a_schedule(raw, capsys):
    assert e013.cmd_tick(None) == 0
    assert capsys.readouterr().out == ""
    assert not (raw / "tick.log").exists()


def test_tick_runs_due_actions_once(raw, monkeypatch, capsys):
    (raw / "schedule.json").write_text(json.dumps(SCHED))
    calls = []
    monkeypatch.setattr(e013, "execute", lambda act, log=print: calls.append(act) or "ok")

    class FixedNow(datetime):
        @classmethod
        def now(cls, tz=None):
            return at("2026-11-19 10:35").astimezone(tz)

    monkeypatch.setattr(e013, "datetime", FixedNow)
    assert e013.cmd_tick(None) == 0
    assert kinds(calls) == [("start", "pilot", "copilot")]
    assert "start pilot copilot: ok" in (raw / "tick.log").read_text()


def test_lock_is_exclusive(raw):
    a, b = e013.Lock(), e013.Lock()
    assert a.acquire()
    try:
        assert not b.acquire()
    finally:
        a.release()
    assert b.acquire()
    b.release()


# ---------------------------------------------------------------- launchd


def test_plist_example_is_in_sync_and_well_formed():
    import plistlib

    text = e013.plist_text(**e013.EXAMPLE_ARGS)
    assert e013.EXAMPLE_PLIST.read_text() == text
    plist = plistlib.loads(text.encode())
    assert plist["Label"] == "io.spyglasses.aeo-exp013"
    assert plist["ProgramArguments"][1:4] == ["run", "python", e013.EXAMPLE_ARGS["e013_py"]]
    assert plist["ProgramArguments"][-1] == "tick"
    assert plist["StartInterval"] == 600 and plist["RunAtLoad"] is True
    assert plist["StandardOutPath"] == plist["StandardErrorPath"] == e013.EXAMPLE_ARGS["log_path"]
    assert plist["EnvironmentVariables"]["PATH"] == "/ABSOLUTE/PATH/TO:/usr/bin:/bin"


# ---------------------------------------------------------------- kit


def _pythons():
    found = {}
    for exe in (shutil.which("python3"), "/usr/bin/python3"):
        if exe and os.path.exists(exe):
            found.setdefault(os.path.realpath(exe), exe)
    return list(found.values())


@pytest.fixture(scope="module")
def kit(tmp_path_factory):
    out = tmp_path_factory.mktemp("kitroot")
    zpath = e013.build_kit(out, log=lambda *_: None)
    return out / "e013-kit", zpath


def test_kit_contents(kit):
    root, zpath = kit
    assert e013.KIT_DAYS == exp013.WAVE_DAYS  # the pilot is done; its page is not in the kit
    for day in e013.KIT_DAYS:
        assert (root / "pages" / f"{day}.html").exists()
        assert (root / "logs" / f"{day}_log.md").exists()
        assert (root / "exports" / day / ".keep").exists()
    assert not (root / "pages" / "pilot.html").exists() and not (root / "exports" / "pilot").exists()
    for name in ("logs/setup_log.md", "logs/schedule.md", "tools/exports.py",
                 "tools/check_exports.py", "tools/kit_config.json"):
        assert (root / name).exists(), name
    cfg = json.loads((root / "tools" / "kit_config.json").read_text())
    assert cfg["days"] == list(exp013.DAYS)  # the checker still accepts the pilot
    assert cfg["kit_days"] == list(exp013.WAVE_DAYS)
    assert cfg["sheet_order"]["w1d2"]["gemini"] == cfg["sheet_order"]["w1d2"]["copilot"] \
        == exp013.sheet_order("w1d2", "gemini")
    assert cfg["prompts"] == exp013.prompt_texts()
    assert cfg["block_order"]["w1d2"] == ["gemini", "copilot"]
    assert cfg["followup_text"] == exp013.FOLLOWUP_TEXT
    assert cfg["day_wave_slot"]["w3d4"] == ["w3", 4]
    assert cfg["git_commit"]
    schedule = (root / "logs" / "schedule.md").read_text()
    assert "| w3d5 |  | Copilot |  | Gemini |  |" in schedule and "| pilot |" not in schedule
    names = zipfile.ZipFile(zpath).namelist()
    assert "e013-kit/exports/w3d5/.keep" in names and "e013-kit/tools/check_exports.py" in names
    assert all(n.startswith("e013-kit/") for n in names)
    for src, dest in e013.KIT_DOCS.items():
        assert (root / dest).exists() == (HARNESS / src).exists()


def _run(py, root, *args):
    # run from another folder: the tool must find its kit from its own path
    return subprocess.run([py, str(root / "tools" / "check_exports.py"), *args],
                          cwd=str(root.parent), capture_output=True, text=True, timeout=60)


@pytest.mark.parametrize("py", _pythons())
def test_check_exports_runs_from_the_kit(kit, py, tmp_path):
    root, _ = kit
    work = tmp_path / "e013-kit"
    shutil.copytree(root, work)
    texts = exp013.prompt_texts()
    sheet = exp013.sheet_order("w1d1", "copilot")
    assert sheet == exp013.sheet_order("w1d1", "gemini") and len(sheet) == 8
    rows, day_dir = [], work / "exports" / "w1d1"
    for n, item in enumerate(sheet):
        if n == 1:  # row 2 asked a question back; the collector pasted the follow-up
            chat = cp_chat(f"Chat {n}", f"12/07 18:{n:02d}", texts[item], "", cite=None)
            rows += chat[:3] + [[chat[0][0].replace(":00 +", ":30 +"), exp013.FOLLOWUP_TEXT,
                                 "user", f"Chat {n}"]] + cp_chat(
                f"Chat {n}", f"12/07 18:{n + 1:02d}", "x", answer(item))[1:]
        else:
            rows += cp_chat(f"Chat {n}", f"12/07 18:{n:02d}", texts[item], answer(item))
        (day_dir / f"Chat {n} 1.md").write_bytes(cp_md(answer(item)))
    export = day_dir / "copilot-chat-activity.csv"
    export.write_bytes(csv_bytes(rows))
    ok = _run(py, work, "w1d1", "copilot", "--date", "2026-12-07")
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "Copilot, w1d1: 8 of 8 chats found." in ok.stdout
    assert "Markdown files: 8 of 8 answers have theirs." in ok.stdout
    assert f"Asked back and answered: row 2 ({sheet[1]})" in ok.stdout
    assert "Ignored" not in ok.stdout and "Error answer" not in ok.stdout
    shown = _run(py, work, "w1d1", "copilot", "--date", "2026-12-07", "--show", "3")
    assert shown.returncode == 0 and f"({sheet[2]})" in shown.stdout
    assert answer(sheet[2]) in shown.stdout and "https://www.g2.com/categories/crm" in shown.stdout
    shown2 = _run(py, work, "w1d1", "copilot", "--date", "2026-12-07", "--show", "2")
    assert f"Follow-ups sent (1): {exp013.FOLLOWUP_TEXT}" in shown2.stdout
    assert answer(sheet[1]) in shown2.stdout
    wrong_day = _run(py, work, "w1d1", "copilot", "--date", "2026-12-08")
    assert wrong_day.returncode == 1 and "--date YYYY-MM-DD" in wrong_day.stdout
    both = _run(py, work, "w1d1", "copilot", "--date", "2026-12-07", "2026-12-08")
    assert both.returncode == 0 and "chats from 2026-12-07 and 2026-12-08." in both.stdout
    assert _run(py, work, "w1d1", "copilot", "--date", "12/07/2026").returncode == 2
    export.write_bytes(csv_bytes(rows[4:]))  # row 1's chat is gone
    bad = _run(py, work, "w1d1", "copilot", "--date", "2026-12-07")
    assert bad.returncode == 1 and f"Missing: row 1 ({sheet[0]})" in bad.stdout
    assert _run(py, work, "w1d1", "copilot", "--date", "2026-12-07", "--show", "1").returncode == 1
    export.write_bytes(csv_bytes(rows))
    (day_dir / "Chat 2 1.md").unlink()  # row 3's Markdown file is missing
    nodoc = _run(py, work, "w1d1", "copilot", "--date", "2026-12-07")
    assert nodoc.returncode == 1 and f"No Markdown file for row 3 ({sheet[2]}, chat" in nodoc.stdout
    (day_dir / "Chat 2 1.md").write_bytes(cp_md(answer(sheet[2])))
    # Gemini: a Drive zip of all 8 Docs, the same rows in the same order
    with zipfile.ZipFile(day_dir / "gemini docs-20261207.zip", "w") as z:
        for n, item in enumerate(sheet):
            turns = [(texts[item], rich_answer(), [])]
            if n == 4:  # asked back, answered with the follow-up
                turns = [(texts[item], simple_answer("Which tools do you use today?"), []),
                         (exp013.FOLLOWUP_TEXT, rich_answer(), [])]
            z.writestr(f"gemini docs/{item}.docx", make_docx(turns, chat_id=f"g{n}"))
    g = _run(py, work, "w1d1", "gemini")
    assert g.returncode == 0, g.stdout + g.stderr
    assert "Gemini, w1d1: 8 of 8 chats found." in g.stdout
    assert f"Asked back and answered: row 5 ({sheet[4]})" in g.stdout
    assert _run(py, work, "w9", "gemini").returncode == 2
    assert _run(py, work, "w1", "gemini").returncode == 2  # a wave is not a day any more
    # the pilot id is still accepted (its folder is not in the kit, so nothing is found)
    assert _run(py, work, "pilot", "gemini").returncode == 1


def test_ingest_writes_answers_and_replaces_them(raw, capsys):
    texts = exp013.prompt_texts()
    (raw / "schedule.json").write_text(json.dumps(
        {"days": {"pilot": entry("2026-11-19", "10:30", "11:45")}}))
    day_dir = raw / "ui_exports" / "pilot"
    day_dir.mkdir(parents=True)
    sheet = exp013.sheet_order("pilot", "copilot")
    rows = []
    for n, item in enumerate(sheet[:3]):
        rows += cp_chat(f"c{n}", f"11/19 15:0{n}", texts[item], answer(item))
    (day_dir / "export.csv").write_bytes(csv_bytes(rows))
    (day_dir / "c0 1.md").write_bytes(cp_md(answer(sheet[0])))
    a = e013.build_parser().parse_args(["ingest", "--day", "pilot", "--platform", "copilot"])
    assert e013.cmd_ingest(a) == 1  # 3 of 10
    out = raw / "answers" / "cp_paid" / "pilot"
    files = sorted(p.name for p in out.glob("*.json"))
    assert files == sorted(f"{i}.json" for i in sheet[:3])
    rec = json.loads((out / f"{sheet[0]}.json").read_text())
    assert rec["text"] == answer(sheet[0]) and rec["match"] == "exact" and rec["row"] == 1
    assert (rec["wave"], rec["slot"], rec["followups"], rec["first_reply"]) == ("pilot", None, [], None)
    assert rec["text_raw"].endswith("\ue200cite\ue202turn1search7\ue201")
    assert rec["cite_refs"] == ["turn1search7"] and rec["placeholders"] == ["Searching for solutions..."]
    assert rec["conversation"] == "c0" and rec["source_file"] == "export.csv"
    assert rec["sources"] == [{"title": "Best CRMs", "url": "https://www.g2.com/categories/crm"}]
    assert rec["source_doc"]["name"] == "c0 1" and len(rec["source_doc"]["sha256"]) == 64
    assert len(rec["sha256"]) == 64
    rec2 = json.loads((out / f"{sheet[1]}.json").read_text())
    assert rec2["sources"] == [] and rec2["source_doc"] is None and "no_source_file" in rec2["flags"]
    (day_dir / "export.csv").write_bytes(csv_bytes(rows[:4]))
    e013.cmd_ingest(a)
    assert [p.name for p in out.glob("*.json")] == [f"{sheet[0]}.json"]
    assert "Copilot, pilot: 1 of 10 chats found." in capsys.readouterr().out
