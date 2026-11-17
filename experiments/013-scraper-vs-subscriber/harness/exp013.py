"""Shared constants and paths for experiment 013 (public collection vs paying subscriber).

Spec: ``experiments/013-scraper-vs-subscriber/spec.md``. The collectors, ingest and the
``e013.py`` driver are built after STOP 0 and import from here.

Raw data lives in the MAIN checkout's ``experiments/013-scraper-vs-subscriber/data/raw``
(gitignored), so it survives worktree removal and branch switches, as in 004.
``EXP013_RAW`` overrides it (tests and synthetic dry runs only).
"""

from __future__ import annotations

import csv
import os
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
EXP_NAME = EXP.name  # "013-scraper-vs-subscriber"


def main_checkout() -> Path:
    """The main checkout: parent of git's common dir (worktrees share it)."""
    out = subprocess.run(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
        cwd=HERE, capture_output=True, text=True, check=True,
    ).stdout.strip()
    return Path(out).parent


def raw_dir() -> Path:
    override = os.environ.get("EXP013_RAW")
    if override:
        return Path(override)
    return main_checkout() / "experiments" / EXP_NAME / "data" / "raw"


#: Keys come only from this repo's .env.local (never the spyglasses one).
def env_file() -> Path:
    return main_checkout() / ".env.local"


#: 009's 40 prompts, public and committed, so a fresh clone has them.
PROMPTS = EXP.parent / "009-claude-model-fidelity" / "data" / "public" / "claude-api-vs-claude-ai-prompts.csv"
PROMPTS_SHA256 = "5e807cecadec83e3f07d8c65cc99d8fb7831838d926d3d9ccd1d6c1b931432c4"

#: Fixed at the draft (spec header), before any 013 data. Orders the sheets and the
#: automated arms. The bootstrap seed is the freeze date and is set at the freeze.
SHEET_SEED = 20261117

#: 004's pilot items: one per category pair, alternating first and second prompt.
PILOT_ITEMS = tuple(f"b2b_{n:02d}" for n in (1, 6, 9, 14, 17, 22, 25, 30, 33, 38))

PLATFORMS = ("copilot", "gemini")
DAYS = ("pilot-a", "pilot-b", "w1", "w2", "w3")
#: Hand blocks alternate which platform goes first (spec, wave procedure).
BLOCK_ORDER = {
    "pilot-a": ("copilot", "gemini"),
    "pilot-b": ("gemini", "copilot"),
    "w1": ("copilot", "gemini"),
    "w2": ("gemini", "copilot"),
    "w3": ("copilot", "gemini"),
}

#: Arm registry (spec, arm table). ``hand`` arms come from the collector's exports.
ARMS = {
    "cp_paid": {"platform": "copilot", "how": "hand", "role": "reference"},
    "cp_search": {"platform": "copilot", "how": "serpapi", "role": "primary"},
    "gm_paid": {"platform": "gemini", "how": "hand", "role": "reference"},
    "gm_free": {"platform": "gemini", "how": "dataforseo", "role": "primary"},
    "gm_api": {"platform": "gemini", "how": "gemini_api", "role": "secondary"},
}
HAND_ARM = {"copilot": "cp_paid", "gemini": "gm_paid"}
GEMINI_API_MODEL = "gemini-4-hydrogen"

#: Study caps (spec, allocation). Pilot included.
SERPAPI_SEARCH_CAP = 200
COST_CAP_USD = 30.0
TAG = "aeo-exp013"

#: What each surface is expected to show; the pilot confirms and the freeze records it.
EXPECTED_GEMINI_LABEL = "4 Hydrogen"


def items_for(day: str) -> list[str]:
    if day not in DAYS:
        raise ValueError(f"unknown day {day!r}; expected one of {DAYS}")
    if day.startswith("pilot"):
        return list(PILOT_ITEMS)
    return [p["item_id"] for p in load_prompts()]


def sheet_order(day: str, platform: str) -> list[str]:
    """The collector's prompt order for one hand block (seeded per day and platform)."""
    import random

    items = sorted(items_for(day))
    random.Random(f"{SHEET_SEED}:{day}:{platform}:hand").shuffle(items)
    return items


def auto_order(day: str, platform: str) -> list[str]:
    """Submission order for the platform's automated arms (independent of the sheet)."""
    import random

    items = sorted(items_for(day))
    random.Random(f"{SHEET_SEED}:{day}:{platform}:auto").shuffle(items)
    return items


def load_prompts(path: Path = PROMPTS) -> list[dict]:
    """The 40 prompts as dicts with ``item_id``, ``category``, ``intent``, ``text``."""
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f))
    return [
        {"item_id": r["item_id"], "category": r["category"], "intent": r["intent"],
         "text": r["prompt_text"]}
        for r in rows
    ]
