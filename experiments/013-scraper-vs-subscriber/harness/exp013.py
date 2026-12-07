"""Shared constants and paths for experiment 013 (public collection vs paying subscriber).

Spec: ``experiments/013-scraper-vs-subscriber/spec.md``. The collectors
(``collect_serpapi.py``, ``collect_dataforseo.py``), the export checker (``exports.py``)
and the ``e013.py`` driver import from here. ``exports.py`` and ``check_exports.py`` do
not: they ship in the collector's kit and are stdlib-only.

Raw data lives in the MAIN checkout's ``experiments/013-scraper-vs-subscriber/data/raw``
(gitignored), so it survives worktree removal and branch switches, as in 004.
``EXP013_RAW`` overrides it (tests and synthetic dry runs only).
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import subprocess
import threading
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
EXP_NAME = EXP.name  # "013-scraper-vs-subscriber"
SPEC = EXP / "spec.md"


def main_checkout() -> Path:
    """The main checkout: parent of git's common dir (worktrees share it)."""
    out = subprocess.run(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
        cwd=HERE, capture_output=True, text=True, check=True,
    ).stdout.strip()
    return Path(out).parent


def repo_root() -> Path:
    """This checkout's root (the worktree when run from one)."""
    out = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=HERE, capture_output=True, text=True, check=True,
    ).stdout.strip()
    return Path(out)


def raw_dir() -> Path:
    override = os.environ.get("EXP013_RAW")
    if override:
        return Path(override)
    return main_checkout() / "experiments" / EXP_NAME / "data" / "raw"


#: Keys come only from this repo's .env.local (never the spyglasses one, never the
#: process environment).
def env_file() -> Path:
    return main_checkout() / ".env.local"


KEY_NAMES = ("SERPAPI_API_KEY", "DATAFORSEO_API_KEY")


def env_value(name: str, path: Path | None = None) -> str:
    """One key from the main checkout's ``.env.local``, or stop. Never printed.

    Copied from 004's ``exp004.env_value``. ``aeo_research.dataforseo.load_api_key``
    is not used because it prefers the process environment, and 013's keys must come
    from this file only.
    """
    path = path or env_file()
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip().startswith(f"{name}="):
                value = line.split("=", 1)[1].strip().strip('"').strip("'")
                if value:
                    return value
    raise SystemExit(f"no {name} in {path}; 013 keys come only from that file")


def keys_present(path: Path | None = None) -> dict[str, bool]:
    """Which study keys the env file defines (names only; values are never returned)."""
    out = {}
    for name in KEY_NAMES:
        try:
            env_value(name, path)
            out[name] = True
        except SystemExit:
            out[name] = False
    return out


#: 009's 40 prompts, public and committed, so a fresh clone has them.
PROMPTS = EXP.parent / "009-claude-model-fidelity" / "data" / "public" / "claude-api-vs-claude-ai-prompts.csv"
PROMPTS_SHA256 = "5e807cecadec83e3f07d8c65cc99d8fb7831838d926d3d9ccd1d6c1b931432c4"

#: Fixed at the draft (spec header), before any 013 data. Orders the sheets and the
#: automated arms. The bootstrap seed is the freeze date and is set at the freeze.
SHEET_SEED = 20261117

#: Shared lexicon release pinned by this study (spec §5; experiments/000-shared-lexicon).
#: r1 = 004's frozen v1. Gitignored (it names brands); lives in the main checkout.
SHARED_LEXICON_RELEASE = "r1"
SHARED_LEXICON_SHA256 = "89aa6ac0b401e7826a6506c2fc847927cc7e18b1bf178482e3d504e9869e0089"


def shared_lexicon_path() -> Path:
    return (main_checkout() / "experiments" / "000-shared-lexicon" / "data" / "raw" / "releases"
            / f"{SHARED_LEXICON_RELEASE}.csv")

#: 004's pilot items: one per category pair, alternating first and second prompt.
PILOT_ITEMS = tuple(f"b2b_{n:02d}" for n in (1, 6, 9, 14, 17, 22, 25, 30, 33, 38))

PLATFORMS = ("copilot", "gemini")
#: The three waves. Each wave is collected over 5 collection days ("slots") of 8 prompts,
#: because Microsoft 365 Copilot allows only about 7 to 9 chats a day (pilot, 2026-11-19).
WAVES = ("w1", "w2", "w3")
N_SLOTS = 5
SLOT_SIZE = 8
#: Collection days: the pilot (done 2026-11-19), then ``w1d1`` .. ``w3d5``. Slot s holds
#: the same 8 prompts in every wave (:func:`slot_items`).
WAVE_DAYS = tuple(f"{w}d{s}" for w in WAVES for s in range(1, N_SLOTS + 1))
DAYS = ("pilot", *WAVE_DAYS)


def day_wave_slot(day: str) -> tuple[str, int | None]:
    """``("pilot", None)`` for the pilot; ``("w2", 3)`` for ``w2d3``. ValueError otherwise."""
    if day == "pilot":
        return "pilot", None
    if day in WAVE_DAYS:
        return day[:2], int(day[3:])
    raise ValueError(f"unknown day {day!r}; expected one of {DAYS}")


def is_wave_day(day: str) -> bool:
    return day in WAVE_DAYS


def wave_days(wave: str) -> tuple[str, ...]:
    """The 5 collection days of one wave, slot order."""
    return tuple(d for d in WAVE_DAYS if d.startswith(wave + "d"))


def _block_order(day: str) -> tuple[str, str]:
    """Which app goes first. Pilot: Copilot. Wave days: Copilot when slot + wave number
    (both 1-based) is even, so w1d1 starts with Copilot, w1d2 with Gemini, w2d1 with
    Gemini, and each slot alternates from wave to wave."""
    wave, slot = day_wave_slot(day)
    if slot is None:
        return ("copilot", "gemini")
    return ("copilot", "gemini") if (slot + int(wave[1:])) % 2 == 0 else ("gemini", "copilot")


BLOCK_ORDER = {d: _block_order(d) for d in DAYS}

#: What the collector pastes, from the page's own copy button, when an app asks a
#: question back instead of answering (collection protocol).
FOLLOWUP_TEXT = "No preference. Please give me your recommendations."

#: Arm registry (spec, arm table). ``hand`` arms come from the collector's exports.
ARMS = {
    "cp_paid": {"platform": "copilot", "how": "hand", "role": "reference"},
    "cp_search": {"platform": "copilot", "how": "serpapi", "role": "primary"},
    "gm_paid": {"platform": "gemini", "how": "hand", "role": "reference"},
    "gm_free": {"platform": "gemini", "how": "dataforseo", "role": "primary"},
}
HAND_ARM = {"copilot": "cp_paid", "gemini": "gm_paid"}
AUTO_ARM = {"copilot": "cp_search", "gemini": "gm_free"}

#: Study caps (spec, allocation). SerpApi: every attempt on the study ledger counts,
#: pilot included; the smoke ledger does not. The cost cap covers DataForSEO only
#: (SerpApi is a monthly plan, capped by searches).
SERPAPI_SEARCH_CAP = 200
COST_CAP_USD = 15.0
#: Prior USD per DataForSEO Gemini task for the cost guard: the priority-queue rate 004
#: used (``exp004.PRIOR_USD["gm_ui"]``, and ``scripts/llm_scraper.py``'s $0.0024). Spent
#: money is the task cost the API reports at submission (ledger ``cost``).
GM_FREE_PRIOR_USD = 0.0024
#: Submissions or attempts per (day, prompt), first included (spec, wave procedure 2).
MAX_ATTEMPTS = 3
TAG = "aeo-exp013"

#: What each surface is expected to show; the pilot confirms and the freeze records it.
EXPECTED_GEMINI_LABEL = "4 Hydrogen"

#: The non-study prompt for smoke tests. Never one of the 40.
SMOKE_PROMPT = "What is the tallest building in Pittsburgh?"

#: The study's home time zone: the study computer's clock, used for display and as the
#: ingest fallback for a day that is not booked. Bookings carry their own zone.
STUDY_TZ = "America/New_York"


def items_for(day: str) -> list[str]:
    """The day's item ids: the 10 pilot items, or the 8 prompts of the day's slot."""
    _wave, slot = day_wave_slot(day)
    if slot is None:
        return list(PILOT_ITEMS)
    return list(slot_items()[slot])


_SLOTS: dict[int, tuple[str, ...]] = {}


def slot_items() -> dict[int, tuple[str, ...]]:
    """Slot (1..5) -> its 8 item ids, sorted. Fixed, seeded and independent of any data.

    The 20 categories (prompt-file order) are shuffled with ``{SHEET_SEED}:slots``, then an
    offset 1..4 is drawn from the same generator. Category i of the shuffle puts its
    ``shortlist`` prompt in slot ``i % 5`` and its ``evaluate`` prompt in slot
    ``(i + offset) % 5`` (0-based), so every slot has 4 of each intent from 8 different
    categories, and a category's two prompts are never on the same day."""
    if not _SLOTS:
        import random

        prompts = load_prompts()
        cats: list[str] = []
        by: dict[str, dict[str, str]] = {}
        for p in prompts:
            if p["category"] not in cats:
                cats.append(p["category"])
            by.setdefault(p["category"], {})[p["intent"]] = p["item_id"]
        rng = random.Random(f"{SHEET_SEED}:slots")
        order = cats[:]
        rng.shuffle(order)
        off = rng.randint(1, N_SLOTS - 1)
        slots: list[list[str]] = [[] for _ in range(N_SLOTS)]
        for i, c in enumerate(order):
            slots[i % N_SLOTS].append(by[c]["shortlist"])
            slots[(i + off) % N_SLOTS].append(by[c]["evaluate"])
        _SLOTS.update({n + 1: tuple(sorted(s)) for n, s in enumerate(slots)})
    return dict(_SLOTS)


def sheet_order(day: str, platform: str) -> list[str]:
    """The collector's prompt order for one hand block.

    Wave days: one order for both apps (seeded per day, so it is reshuffled every wave),
    so the collector works rows 1 to 8 in the same order in Copilot and in Gemini. The
    pilot kept its own order per app."""
    import random

    if platform not in PLATFORMS:
        raise ValueError(f"platform must be one of {PLATFORMS}, not {platform!r}")
    items = sorted(items_for(day))
    seed = f"{SHEET_SEED}:{day}:hand" if is_wave_day(day) else f"{SHEET_SEED}:{day}:{platform}:hand"
    random.Random(seed).shuffle(items)
    return items


def auto_order(day: str, platform: str) -> list[str]:
    """Submission order for the platform's automated arm (independent of the sheet)."""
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


def prompt_texts() -> dict[str, str]:
    """item_id -> exact prompt text, after checking the pinned sha256."""
    digest = hashlib.sha256(PROMPTS.read_bytes()).hexdigest()
    if digest != PROMPTS_SHA256:
        raise SystemExit(f"prompt file changed: sha256 {digest}, expected {PROMPTS_SHA256}")
    return {p["item_id"]: p["text"] for p in load_prompts()}


# ---------------------------------------------------------------- spec freeze

_FROZEN_LINE = re.compile(r"^\*\*Frozen commit:\*\*\s*(.*)$", re.M)


def is_frozen(spec: Path = SPEC) -> bool:
    """False while the spec header says ``**Frozen commit:** not yet`` (or has no such line)."""
    if not spec.exists():
        return False
    m = _FROZEN_LINE.search(spec.read_text())
    if not m:
        return False
    value = m.group(1).strip().strip("`").strip()
    return bool(value) and not value.lower().startswith("not yet")


# ---------------------------------------------------------------- small helpers


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


_JSONL_LOCK = threading.Lock()


def append_jsonl(path: Path, record: dict) -> None:
    """Append one JSON line (thread-safe within the process)."""
    with _JSONL_LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as f:
            f.write(json.dumps(record, sort_keys=True) + "\n")
            f.flush()


def read_jsonl(path: Path) -> list[dict]:
    """Records of a JSONL file; a line cut short by a concurrent append is skipped."""
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        if line.strip():
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out


def read_json(path: Path, default=None):
    if not path.exists():
        return default
    return json.loads(path.read_text())


def write_json(path: Path, obj) -> None:
    """Write via a temp file and rename, so a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
    tmp.replace(path)


# ---------------------------------------------------------------- raw-dir layout


def config_path() -> Path:
    return raw_dir() / "config.json"


def schedule_path() -> Path:
    return raw_dir() / "schedule.json"


def tick_state_path() -> Path:
    return raw_dir() / "tick_state.json"


def load_config() -> dict:
    return read_json(config_path(), {}) or {}


def load_schedule() -> dict:
    """``{"days": {day: {"date", "tz", "copilot", "gemini", "updated_at"}}}``."""
    data = read_json(schedule_path(), {}) or {}
    data.setdefault("days", {})
    return data


def answers_dir(arm: str, day: str) -> Path:
    return raw_dir() / "answers" / arm / day


def ui_exports_dir(day: str) -> Path:
    return raw_dir() / "ui_exports" / day
