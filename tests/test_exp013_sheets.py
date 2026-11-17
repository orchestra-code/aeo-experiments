"""Experiment 013 sheets: the rules in spec.md that a bug in the checklist could silently break."""

import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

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


def test_orders_are_seeded_permutations():
    for day in exp013.DAYS:
        n = 10 if day == "pilot" else 40
        for platform in exp013.PLATFORMS:
            hand = exp013.sheet_order(day, platform)
            assert hand == exp013.sheet_order(day, platform)  # deterministic
            assert sorted(hand) == sorted(exp013.items_for(day)) and len(hand) == n
            assert exp013.auto_order(day, platform) != hand  # drawn independently
    assert exp013.sheet_order("w1", "copilot") != exp013.sheet_order("w2", "copilot")
    assert exp013.sheet_order("w1", "copilot") != exp013.sheet_order("w1", "gemini")


def test_block_order_alternates():
    firsts = [exp013.BLOCK_ORDER[d][0] for d in ("pilot", "w1", "w2", "w3")]
    assert firsts == ["copilot", "copilot", "gemini", "copilot"]
    assert exp013.DAYS == ("pilot", "w1", "w2", "w3")
    assert all(sorted(v) == ["copilot", "gemini"] for v in exp013.BLOCK_ORDER.values())


def test_page_copies_exact_prompt_text():
    prompts = ms.check_prompts()
    page = ms.page_for("w1", prompts)
    blob = re.search(r"const PROMPTS = (\{.*?\});\n", page).group(1)
    exact = json.loads(blob.replace("<\\/", "</"))
    assert len(exact) == 80
    for key, text in exact.items():
        assert text == prompts[key.split(":")[1]]["text"]
    # blocks appear in the day's order
    assert page.index('data-block="copilot"') < page.index('data-block="gemini"')
    page2 = ms.page_for("w2", prompts)
    assert page2.index('data-block="gemini"') < page2.index('data-block="copilot"')


def test_page_step_text_per_surface():
    page = ms.page_for("pilot", ms.check_prompts())
    assert "https://copilot.cloud.microsoft/" in page
    assert "switch at the top is on <b>Chat</b> (not Cowork)" in page
    assert "Expected: 4 Hydrogen, Thinking off." in page
    assert "Share &amp; export &gt; Export to Docs" in page
    assert 'id="copy-notes"' in page and "localStorage" in page


def test_write_day_layout_and_log_never_overwritten(tmp_path):
    prompts = ms.check_prompts()
    notes = ms.write_day("pilot", tmp_path, prompts)
    assert notes == ["wrote pages/pilot.html", "wrote logs/pilot_log.md"]
    assert not list(tmp_path.rglob("*.csv"))  # no CSV sheets any more
    log_path = tmp_path / "logs" / "pilot_log.md"
    assert "## Block 1: Microsoft 365 Copilot" in log_path.read_text()
    log_path.write_text("filled in\n")
    page = tmp_path / "pages" / "pilot.html"
    page.write_text("stale")
    notes = ms.write_day("pilot", tmp_path, prompts)
    assert "kept logs/pilot_log.md" in notes
    assert log_path.read_text() == "filled in\n"
    assert page.read_text().startswith("<!doctype html>")  # the page holds no state
