"""Experiment 013 sheets: the rules in spec.md that a bug in the checklist could silently break."""

import hashlib
import html
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "experiments" / "013-scraper-vs-subscriber" / "harness"
sys.path.insert(0, str(HARNESS))

spec = importlib.util.spec_from_file_location("exp013_make_sheets", HARNESS / "make_sheets.py")
ms = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = ms
spec.loader.exec_module(ms)
exp013 = ms.exp013


def test_prompt_file_is_pinned():
    assert hashlib.sha256(exp013.PROMPTS.read_bytes()).hexdigest() == exp013.PROMPTS_SHA256
    prompts = exp013.load_prompts()
    assert len(prompts) == 40
    assert set(exp013.PILOT_ITEMS) <= {p["item_id"] for p in prompts}


EXPECTED_SLOTS = {
    1: ("b2b_02", "b2b_03", "b2b_05", "b2b_07", "b2b_12", "b2b_18", "b2b_30", "b2b_39"),
    2: ("b2b_09", "b2b_14", "b2b_20", "b2b_21", "b2b_24", "b2b_25", "b2b_27", "b2b_34"),
    3: ("b2b_01", "b2b_11", "b2b_16", "b2b_17", "b2b_29", "b2b_32", "b2b_36", "b2b_38"),
    4: ("b2b_04", "b2b_06", "b2b_08", "b2b_13", "b2b_19", "b2b_23", "b2b_33", "b2b_40"),
    5: ("b2b_10", "b2b_15", "b2b_22", "b2b_26", "b2b_28", "b2b_31", "b2b_35", "b2b_37"),
}


def test_slot_allocation_is_fixed_and_balanced():
    slots = exp013.slot_items()
    assert slots == EXPECTED_SLOTS  # seeded with SHEET_SEED; offset 3
    prompts = {p["item_id"]: p for p in exp013.load_prompts()}
    used = [i for items in slots.values() for i in items]
    assert sorted(used) == sorted(prompts) and len(used) == 40  # all 40, once each
    for items in slots.values():
        intents = [prompts[i]["intent"] for i in items]
        assert intents.count("shortlist") == 4 and intents.count("evaluate") == 4
        assert len({prompts[i]["category"] for i in items}) == 8
    for wave in exp013.WAVES:
        for slot in range(1, 6):
            assert tuple(sorted(exp013.items_for(f"{wave}d{slot}"))) == EXPECTED_SLOTS[slot]


def test_orders_are_seeded_permutations():
    for day in exp013.DAYS:
        n = 10 if day == "pilot" else 8
        for platform in exp013.PLATFORMS:
            hand = exp013.sheet_order(day, platform)
            assert hand == exp013.sheet_order(day, platform)  # deterministic
            assert sorted(hand) == sorted(exp013.items_for(day)) and len(hand) == n
            assert exp013.auto_order(day, platform) != hand  # drawn independently


def test_wave_days_have_one_order_for_both_apps_reshuffled_each_wave():
    import random

    for day in exp013.WAVE_DAYS:
        order = exp013.sheet_order(day, "copilot")
        assert order == exp013.sheet_order(day, "gemini")
        expected = sorted(exp013.items_for(day))
        random.Random(f"{exp013.SHEET_SEED}:{day}:hand").shuffle(expected)
        assert order == expected
    for slot in range(1, 6):
        orders = {tuple(exp013.sheet_order(f"{w}d{slot}", "copilot")) for w in exp013.WAVES}
        assert len(orders) == 3  # the same 8 prompts, a new order each wave
    # the pilot kept its own order per app (its exports were checked against it)
    assert exp013.sheet_order("pilot", "copilot") != exp013.sheet_order("pilot", "gemini")
    assert exp013.sheet_order("pilot", "copilot")[:3] == ["b2b_01", "b2b_38", "b2b_17"]
    with pytest.raises(ValueError):
        exp013.sheet_order("w1d1", "chatgpt")


def test_block_order_parity():
    assert exp013.BLOCK_ORDER["pilot"] == ("copilot", "gemini")
    for day in exp013.WAVE_DAYS:
        wave, slot = exp013.day_wave_slot(day)
        first = "copilot" if (slot + int(wave[1:])) % 2 == 0 else "gemini"
        assert exp013.BLOCK_ORDER[day][0] == first
    firsts = "".join(exp013.BLOCK_ORDER[d][0][0] for d in exp013.WAVE_DAYS)
    assert firsts == "cgcgc" "gcgcg" "cgcgc"  # w1d1 Copilot, w1d2 Gemini, w2d1 Gemini
    assert all(sorted(v) == ["copilot", "gemini"] for v in exp013.BLOCK_ORDER.values())


def test_page_copies_exact_prompt_text():
    prompts = ms.check_prompts()
    page = ms.page_for("w1d1", prompts)
    blob = re.search(r"const PROMPTS = (\{.*?\});\n", page).group(1)
    exact = json.loads(blob.replace("<\\/", "</"))
    assert len(exact) == 16
    for key, text in exact.items():
        assert text == prompts[key.split(":")[1]]["text"]
    followup = re.search(r"const FOLLOWUP = (\".*?\");\n", page).group(1)
    assert json.loads(followup) == exp013.FOLLOWUP_TEXT
    # blocks appear in the day's order
    assert page.index('data-block="copilot"') < page.index('data-block="gemini"')
    page2 = ms.page_for("w1d2", prompts)
    assert page2.index('data-block="gemini"') < page2.index('data-block="copilot"')


def test_wave_page_lists_the_same_rows_in_both_blocks():
    page = ms.page_for("w2d3", ms.check_prompts())
    rows = re.findall(r'data-platform="(\w+)" data-order="(\d+)" data-item="(b2b_\d+)"', page)
    by = {p: [(o, i) for q, o, i in rows if q == p] for p in exp013.PLATFORMS}
    assert by["copilot"] == by["gemini"] and len(by["copilot"]) == 8
    assert [i for _o, i in by["gemini"]] == exp013.sheet_order("w2d3", "gemini")
    assert "Both blocks below are the SAME 8 prompts in the SAME order." in page
    assert "Wave 2, day 3 of 5." in page
    assert page.count('class="copy-followup"') == 2
    assert html.escape(exp013.FOLLOWUP_TEXT) in page
    # the pilot page (per-app orders) has no such note
    assert "SAME 8 prompts" not in ms.page_for("pilot", ms.check_prompts())


def test_page_step_text_per_surface():
    page = ms.page_for("pilot", ms.check_prompts())
    assert "https://copilot.cloud.microsoft/" in page
    assert "switch at the top is on <b>Chat</b> (not Cowork)" in page
    assert "Expected: 4 Hydrogen, Thinking off." in page
    assert "export button at the <b>top right of the chat window</b>" in page
    assert "Not \u201cExport to Docs\u201d under the answer" in page
    assert "Copy follow-up" in page and "daily limit" in page
    assert 'id="copy-notes"' in page and "localStorage" in page


def test_write_day_layout_and_log_never_overwritten(tmp_path):
    prompts = ms.check_prompts()
    notes = ms.write_day("w1d2", tmp_path, prompts)
    assert notes == ["wrote pages/w1d2.html", "wrote logs/w1d2_log.md"]
    assert not list(tmp_path.rglob("*.csv"))  # no CSV sheets any more
    log_path = tmp_path / "logs" / "w1d2_log.md"
    log = log_path.read_text()
    assert "## Block 1: Gemini (Google Workspace)" in log and "Experiment 013 > w1 > w1d2" in log
    log_path.write_text("filled in\n")
    page = tmp_path / "pages" / "w1d2.html"
    page.write_text("stale")
    notes = ms.write_day("w1d2", tmp_path, prompts)
    assert "kept logs/w1d2_log.md" in notes
    assert log_path.read_text() == "filled in\n"
    assert page.read_text().startswith("<!doctype html>")  # the page holds no state
