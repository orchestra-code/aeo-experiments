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
from test_exp013_exports import answer, cp_chat, cp_md, csv_bytes, make_docx, rich_answer  # noqa: E402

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
    assert exp013.DAYS == ("pilot", "w1", "w2", "w3")
    assert set(exp013.ARMS) == {"cp_paid", "cp_search", "gm_paid", "gm_free"}
    assert exp013.AUTO_ARM == {"copilot": "cp_search", "gemini": "gm_free"}
    assert [exp013.BLOCK_ORDER[d][0] for d in exp013.DAYS] == ["copilot", "copilot", "gemini", "copilot"]
    assert exp013.items_for("pilot") == list(exp013.PILOT_ITEMS)


# ---------------------------------------------------------------- booking rules


def test_pilot_booking_has_no_window_but_needs_block_order():
    assert e013.validate_booking("pilot", entry("2026-11-19", "08:00", "09:30"), {}, False) == []
    errs = e013.validate_booking("pilot", entry("2026-11-19", "12:00", "11:00"), {}, False)
    assert any("starts with the copilot block" in e for e in errs)
    errs = e013.validate_booking("w2", entry("2026-11-30", "10:00", "11:15"),
                                 {"w1": entry("2026-11-24", "10:00", "11:15")}, True)
    assert any("starts with the gemini block" in e for e in errs)


def test_waves_refused_until_frozen():
    errs = e013.validate_booking("w1", entry("2026-11-24", "10:30", "11:45"), {}, False)
    assert any("frozen" in e for e in errs)
    assert e013.validate_booking("w1", entry("2026-11-24", "10:30", "11:45"), {}, True) == []


@pytest.mark.parametrize("start,ok", [("09:59", False), ("10:00", True), ("14:00", True),
                                      ("14:01", False)])
def test_wave_window_is_10_to_14_eastern(start, ok):
    later = "15:30"
    errs = e013.validate_booking("w1", entry("2026-11-24", start, later), {}, True)
    assert (errs == []) is ok, errs


def test_wave_window_converts_other_zones():
    # 09:30 Chicago = 10:30 Eastern: allowed; 13:30 Chicago = 14:30 Eastern: refused
    assert e013.validate_booking("w1", entry("2026-11-24", "09:30", "10:45", "America/Chicago"),
                                 {}, True) == []
    errs = e013.validate_booking("w1", entry("2026-11-24", "13:30", "14:45", "America/Chicago"),
                                 {}, True)
    assert any("Eastern" in e for e in errs)


def test_no_consecutive_or_same_day_waves_and_14_day_span():
    w1 = {"pilot": entry("2026-11-19", "10:00", "11:00"), "w1": entry("2026-11-24", "10:00", "11:15")}
    nxt = e013.validate_booking("w2", entry("2026-11-25", "11:15", "10:00"), w1, True)
    assert any("next to w1" in e for e in nxt)
    same = e013.validate_booking("w2", entry("2026-11-24", "11:15", "10:00"), w1, True)
    assert any("on or next to" in e for e in same)
    assert e013.validate_booking("w2", entry("2026-11-26", "11:15", "10:00"), w1, True) == []
    both = w1 | {"w2": entry("2026-11-30", "11:15", "10:00")}
    assert e013.validate_booking("w3", entry("2026-12-08", "10:00", "11:15"), both, True) == []
    far = e013.validate_booking("w3", entry("2026-12-09", "10:00", "11:15"), both, True)
    assert any("more than 14 days" in e for e in far)
    first = e013.validate_booking("w2", entry("2026-11-30", "11:15", "10:00"),
                                  {"pilot": w1["pilot"]}, True)
    assert any("book w1 first" in e for e in first)
    before_pilot = e013.validate_booking("w1", entry("2026-11-18", "10:00", "11:00"),
                                         {"pilot": w1["pilot"]}, True)
    assert any("after the pilot" in e for e in before_pilot)
    # re-booking w1 later re-checks the waves already booked against it
    moved = e013.validate_booking("w1", entry("2026-11-29", "10:00", "11:00"),
                                  {"w2": entry("2026-11-30", "11:15", "10:00")}, True)
    assert any("next to w2" in e for e in moved)


def test_schedule_command_writes_and_refuses(raw, capsys):
    a = e013.build_parser().parse_args(["schedule", "--day", "pilot", "--date", "2026-11-19",
                                        "--copilot", "9:05", "--gemini", "10:30"])
    assert e013.cmd_schedule(a) == 0
    saved = json.loads((raw / "schedule.json").read_text())
    assert saved["days"]["pilot"]["copilot"] == "09:05"
    a = e013.build_parser().parse_args(["schedule", "--day", "w1", "--date", "2026-11-24",
                                        "--copilot", "10:30", "--gemini", "11:45"])
    assert e013.cmd_schedule(a) == 1  # the draft spec is not frozen
    assert "w1" not in json.loads((raw / "schedule.json").read_text())["days"]


# ---------------------------------------------------------------- tick decisions

SCHED = {"days": {"pilot": entry("2026-11-19", "10:30", "11:45"),
                  "w2": entry("2026-11-30", "11:45", "10:30")}}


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
    # w2 starts with gemini
    assert kinds(e013.due_actions(SCHED, empty, at("2026-11-30 10:31"))) == [("start", "w2", "gemini")]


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
    for day in exp013.DAYS:
        assert (root / "pages" / f"{day}.html").exists()
        assert (root / "logs" / f"{day}_log.md").exists()
        assert (root / "exports" / day / ".keep").exists()
    for name in ("logs/setup_log.md", "logs/schedule.md", "tools/exports.py",
                 "tools/check_exports.py", "tools/kit_config.json"):
        assert (root / name).exists(), name
    cfg = json.loads((root / "tools" / "kit_config.json").read_text())
    assert cfg["days"] == list(exp013.DAYS)
    assert cfg["sheet_order"]["w2"]["gemini"] == exp013.sheet_order("w2", "gemini")
    assert cfg["prompts"] == exp013.prompt_texts()
    assert cfg["block_order"]["w2"] == ["gemini", "copilot"]
    assert cfg["git_commit"]
    names = zipfile.ZipFile(zpath).namelist()
    assert "e013-kit/exports/w3/.keep" in names and "e013-kit/tools/check_exports.py" in names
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
    sheet = exp013.sheet_order("pilot", "copilot")
    rows, day_dir = [], work / "exports" / "pilot"
    for n, item in enumerate(sheet):
        rows += cp_chat(f"Chat {n}", f"11/19 15:{n:02d}", texts[item], answer(item))
        (day_dir / f"Chat {n} 1.md").write_bytes(cp_md(answer(item)))
    export = day_dir / "copilot-chat-activity.csv"
    export.write_bytes(csv_bytes(rows))
    ok = _run(py, work, "pilot", "copilot", "--date", "2026-11-19")
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "Copilot, pilot: 10 of 10 chats found." in ok.stdout
    assert "Markdown files: 10 of 10 answers have theirs." in ok.stdout
    shown = _run(py, work, "pilot", "copilot", "--date", "2026-11-19", "--show", "3")
    assert shown.returncode == 0 and f"({sheet[2]})" in shown.stdout
    assert answer(sheet[2]) in shown.stdout and "https://www.g2.com/categories/crm" in shown.stdout
    wrong_day = _run(py, work, "pilot", "copilot", "--date", "2026-11-20")
    assert wrong_day.returncode == 1 and "--date YYYY-MM-DD" in wrong_day.stdout
    export.write_bytes(csv_bytes(rows[4:]))  # row 1's chat is gone
    bad = _run(py, work, "pilot", "copilot", "--date", "2026-11-19")
    assert bad.returncode == 1 and f"Missing: row 1 ({sheet[0]})" in bad.stdout
    assert _run(py, work, "pilot", "copilot", "--date", "2026-11-19", "--show", "1").returncode == 1
    export.write_bytes(csv_bytes(rows))
    (day_dir / "Chat 1 1.md").unlink()  # row 2's Markdown file is missing
    nodoc = _run(py, work, "pilot", "copilot", "--date", "2026-11-19")
    assert nodoc.returncode == 1 and f"No Markdown file for row 2 ({sheet[1]}, chat" in nodoc.stdout
    (day_dir / "Chat 1 1.md").write_bytes(cp_md(answer(sheet[1])))
    # Gemini: a Drive zip of all 10 Docs
    gsheet = exp013.sheet_order("pilot", "gemini")
    with zipfile.ZipFile(work / "exports" / "pilot" / "gemini docs-20261119.zip", "w") as z:
        for n, item in enumerate(gsheet):
            z.writestr(f"gemini docs/{item}.docx",
                       make_docx([(texts[item], rich_answer(), [])], chat_id=f"g{n}"))
    g = _run(py, work, "pilot", "gemini")
    assert g.returncode == 0, g.stdout + g.stderr
    assert "Gemini, pilot: 10 of 10 chats found." in g.stdout
    assert _run(py, work, "w9", "gemini").returncode == 2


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
