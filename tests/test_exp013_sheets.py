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
        n = 10 if day.startswith("pilot") else 40
        for platform in exp013.PLATFORMS:
            hand = exp013.sheet_order(day, platform)
            assert hand == exp013.sheet_order(day, platform)  # deterministic
            assert sorted(hand) == sorted(exp013.items_for(day)) and len(hand) == n
            assert exp013.auto_order(day, platform) != hand  # drawn independently
    assert exp013.sheet_order("w1", "copilot") != exp013.sheet_order("w2", "copilot")
    assert exp013.sheet_order("w1", "copilot") != exp013.sheet_order("w1", "gemini")


def test_block_order_alternates():
    firsts = [exp013.BLOCK_ORDER[d][0] for d in ("w1", "w2", "w3")]
    assert firsts == ["copilot", "gemini", "copilot"]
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


def test_existing_csv_and_log_are_never_overwritten(tmp_path):
    prompts = ms.check_prompts()
    ms.write_day("pilot-a", tmp_path, prompts)
    csv_path = tmp_path / "pilot-a_copilot.csv"
    log_path = tmp_path / "pilot-a_log.md"
    csv_path.write_text(csv_path.read_text() + "collector note\n")
    log_path.write_text("filled in\n")
    notes = ms.write_day("pilot-a", tmp_path, prompts)
    assert "kept pilot-a_copilot.csv" in notes and "kept pilot-a_log.md" in notes
    assert csv_path.read_text().endswith("collector note\n")
    assert log_path.read_text() == "filled in\n"
