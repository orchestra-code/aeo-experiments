"""Experiment 012: shared paths, loaders and small helpers for the harness.

Everything 012 reuses from the published studies is imported, never copied
or edited:

- 009 ``harness/``: the Messages API request builder (``arms.build_params``),
  the Batches collector helpers (``collect_anthropic``), the prompt
  generator (``make_prompts``), the client (``anthropic_client``).
- 009 ``pipeline/brands.py``: lexicon loading and extraction.
- 010 ``harness/instrument.py``: lexicon v3 (hash-pinned) and the
  citation-link-stripping extraction.
- 010 ``pipeline/common.py``: ``build_rows`` / ``derive`` (the shortlist set
  ``R``) and the pooled Dice conventions.
- 002 ``pipeline/common.py``: ``registered_domain``.

Keys: every 012 script reads its keys from this repo's ``.env.local``
(``ENV_FILE``) and never from the spyglasses checkout. Keys are never printed.

Raw data (prompt text, answers, URLs, page text) lives only under the
gitignored ``data/raw/``. Tracked files carry codes and aggregates.
"""

from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import os
import re
import sys
import threading
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

HARNESS = Path(__file__).resolve().parent
EXP = HARNESS.parent
EXPERIMENTS = EXP.parent
REPO = EXPERIMENTS.parent
RAW = EXP / "data" / "raw"
PILOT = RAW / "pilot"
RESULTS = EXP / "results"

E09 = EXPERIMENTS / "009-claude-model-fidelity"
E10 = EXPERIMENTS / "010-shortlist-stability"
E02 = EXPERIMENTS / "002-prompt-consistency"
E08 = EXPERIMENTS / "008-brand-domain-knowledge"
E05 = EXPERIMENTS / "005-subintent-matched-panels"

#: The only key file 012 reads (rule: never the spyglasses .env.local).
ENV_FILE = REPO / ".env.local"

PILOT_SEED = 20261201  # pilot prompt selection (Jim, 2026-12-01)
STUDY_SEED = 20261103  # spec header, proposed; b2b_new profiles + consumer sample
PILOT_N = 5

#: Pilot spend caps (Jim, 2026-12-01).
PILOT_USD_CAP = 25.0
PILOT_FIRECRAWL_CREDITS = 500

#: Study caps (spec budget table: $175 hard cap; Firecrawl 10,000 credits).
STUDY_USD_CAP = 175.0
STUDY_FIRECRAWL_CREDITS = 10_000

#: Which data tree the harness reads and writes. ``pilot`` (default):
#: ``data/raw/pilot``, the pilot's ledgers, prompts and caps, unchanged.
#: ``study``: ``data/raw/study``, the confirmatory collection (b2b_new +
#: consumer panels, the study caps). Set ``EXP012_PHASE=study``; run_wave.py
#: sets it for every collector it calls.
PHASE = os.environ.get("EXP012_PHASE", "pilot")
if PHASE not in ("pilot", "study"):
    raise SystemExit(f"EXP012_PHASE must be pilot or study, not {PHASE!r}")
STUDY = RAW / "study"
DATA = STUDY if PHASE == "study" else PILOT
USD_CAP = STUDY_USD_CAP if PHASE == "study" else PILOT_USD_CAP
FIRECRAWL_CAP = STUDY_FIRECRAWL_CREDITS if PHASE == "study" else PILOT_FIRECRAWL_CREDITS

#: Per-document token cap for Part C (Jim, 2026-12-01: 12,000; the pilot ran 6,000).
DOC_TOKEN_CAP = 12_000
#: Part C prompts drawn from b2b_new (spec: 30). A constant the power simulation may change.
PART_C_N = 30

B2B_NEW_CSV = RAW / "prompts_b2b_new.csv"
CONSUMER_CSV = RAW / "prompts_consumer.csv"

#: Not a source: Gemini shopping cards link to google.com/search (explore.py).
EXCLUDE_DOMAINS = {"google.com"}

for p in (REPO / "src", E09 / "harness", E10 / "harness"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def rank_key(seed: int | str, unit: str) -> str:
    """Seeded, order-free ranking key (010's ``rank_key`` convention)."""
    return hashlib.sha256(f"{seed}:{unit}".encode()).hexdigest()


_load_lock = threading.RLock()


def load_module(path: Path, name: str):
    with _load_lock:  # threads must never see a half-executed module
        if name in sys.modules:
            return sys.modules[name]
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod


def read_csv(path: Path) -> list[dict]:
    csv.field_size_limit(sys.maxsize)
    with Path(path).open(newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or (list(rows[0]) if rows else [])
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def read_jsonl(path: Path) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def append_jsonl(path: Path, rec: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def latest_records(path: Path, key: str = "task_id") -> dict[str, dict]:
    """Append-only ledger -> latest merged state per key."""
    out: dict[str, dict] = {}
    for r in read_jsonl(path):
        out.setdefault(r[key], {}).update(r)
    return out


def env_value(name: str, env_file: Path = ENV_FILE) -> str | None:
    """Last non-empty ``NAME=`` line in the aeo .env.local (as dotenv does)."""
    env_file = Path(env_file)
    if env_file.resolve() != ENV_FILE.resolve():
        # Rule 1: keys come only from the aeo-experiments .env.local.
        raise SystemExit(f"refusing to read keys from {env_file}; use {ENV_FILE}")
    value = None
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            m = re.match(rf"^\s*{re.escape(name)}\s*=\s*(.*)$", line)
            if m:
                v = m.group(1).strip().strip('"').strip("'")
                value = v or value
    return value


# ------------------------------------------------------------ domains, URLs

_reg = None


def registered_domain(url: str) -> str:
    global _reg
    if _reg is None:
        with _load_lock:
            _reg = load_module(E02 / "pipeline/common.py", "c002").registered_domain
    return _reg(url)


def urlkey(u: str) -> str:
    p = urlsplit(u)
    return p.netloc.lower().removeprefix("www.") + p.path.rstrip("/")


def norm(s: str) -> str:
    """Brand key for name matching; strips 010's ``x:`` prefix (exploration fix)."""
    return re.sub(r"[^a-z0-9]", "", str(s).lower().removeprefix("x:"))


def dice(x: set, y: set) -> tuple[int, int]:
    return 2 * len(x & y), len(x) + len(y)


def pooled_dice(pairs: list[tuple[set, set]]) -> float | None:
    num = den = 0
    for x, y in pairs:
        a, b = dice(x, y)
        num += a
        den += b
    return num / den if den else None


# ------------------------------------------------------------ lexicon v3


def brands009():
    return load_module(E09 / "pipeline/brands.py", "exp009_brands")


def instrument010():
    return load_module(E10 / "harness/instrument.py", "instrument")


def lexicon_v3():
    """(patterns by category, aliases[(category, canonical)] -> set, sha256)."""
    b9, ins = brands009(), instrument010()
    patterns, _alias_map, sha = b9.frozen_lexicon(ins.LEXICON_V3, ins.LEXICON_V3_SHA256)
    aliases: dict[tuple[str, str], set[str]] = defaultdict(set)
    cs: dict[tuple[str, str], bool] = {}
    for cat, rows in b9.lexicon_categories(ins.LEXICON_V3).items():
        for row in rows:
            if row["decision"] == "keep":
                aliases[(cat, row["canonical"])].update(
                    a.strip() for a in row["aliases"].split("|") if a.strip())
                cs[(cat, row["canonical"])] = row["match"] == "cs"
    return patterns, aliases, cs, sha


def extract_brands(text: str, category: str) -> list[str]:
    """Lexicon brands in first-mention order: lexicon v3 with citation links removed
    (010 dev. 6), or 005's headphone lexicon for the consumer category."""
    if category == CONSUMER_CATEGORY:
        return brands005().extract_brands(text, "headphones")
    patterns, _, _, _ = _lexicon_cached()
    return instrument010().extract_new(brands009(), text, patterns.get(category, []))


_LEX = None


def _lexicon_cached():
    global _LEX
    if _LEX is None:
        _LEX = lexicon_v3()
    return _LEX


# ------------------------------------------------------------ headphone lexicon (consumer)

#: The consumer panel's category. Its answers use experiment 005's frozen
#: headphone lexicon (identical to 002's and 003's), as 010 did for its
#: ``chatgpt_consumer`` tasks (010 harness/build_tasks.py ``chatgpt_tasks``:
#: ``extract_brands(answer, "headphones")`` on the raw markdown, which strips
#: link targets itself; tracked aliases = the lexicon's list; judge names mapped
#: with the same extraction, 010 pipeline/common.py ``holdout_mapper``). Every
#: other category (b2b) uses lexicon v3.
CONSUMER_CATEGORY = "headphones"
#: Freeze pin: the lexicon lives in 005's pipeline/brands.py (dict + extraction),
#: so the whole file is hashed, as lexicon v3's CSV is (010 instrument.py).
HEADPHONE_LEXICON_FILE = E05 / "pipeline/brands.py"
HEADPHONE_LEXICON_SHA256 = "f13e2bdfcfd45ff92d22fe4898bddf995aed47937011cfb884ffc669b1ed57ec"


def brands005():
    """005's brands module, refused unless the file matches the pin."""
    got = hashlib.sha256(HEADPHONE_LEXICON_FILE.read_bytes()).hexdigest()
    if got != HEADPHONE_LEXICON_SHA256:
        raise SystemExit(f"headphone lexicon {HEADPHONE_LEXICON_FILE} changed "
                         f"({got[:12]} != pinned {HEADPHONE_LEXICON_SHA256[:12]}); refusing")
    return load_module(HEADPHONE_LEXICON_FILE, "exp005_brands")


def headphone_lexicon() -> dict[str, list[str]]:
    return brands005().HEADPHONE_LEXICON


def lexicon_name(category: str) -> str:
    return "headphones_005" if category == CONSUMER_CATEGORY else "v3"


def tracked_aliases(category: str, canonical: str) -> list[str]:
    """The judge's ``tracked`` aliases for a brand, from the category's lexicon."""
    if category == CONSUMER_CATEGORY:
        return list(headphone_lexicon().get(canonical, []))
    return sorted(_lexicon_cached()[1].get((category, canonical), set()))


def category_aliases(category: str) -> dict[str, set[str]]:
    """canonical -> names (canonical + aliases) of every brand in the category's lexicon."""
    if category == CONSUMER_CATEGORY:
        return {k: {k, *v} for k, v in headphone_lexicon().items()}
    return {canon: {canon, *al} for (cat, canon), al in _lexicon_cached()[1].items()
            if cat == category}


# ------------------------------------------------------------ pilot prompts

PILOT_ITEMS = PILOT / "pilot_items.json"
PILOT_PROMPTS = PILOT / "prompts_pilot.csv"


def pilot_items() -> list[str]:
    if not PILOT_ITEMS.exists():
        raise SystemExit("no pilot_items.json; run make_panels.py pilot first")
    return json.loads(PILOT_ITEMS.read_text())["items"]


def pilot_prompts() -> dict[str, dict]:
    """item_id -> row (item_id, intent=b2b, text, category, prompt_intent)."""
    return {r["item_id"]: r for r in read_csv(PILOT_PROMPTS)}


# ------------------------------------------------------------ study panels

#: DataForSEO-shaped copies of the study panels (010's prompts_b2b.csv shape:
#: item_id, intent, text, category, prompt_intent), written by
#: :func:`dfs_prompts_csv` because scripts/llm_scraper.py filters on ``intent``.
PANELS = {"b2b_new": (B2B_NEW_CSV, "b2b"), "consumer": (CONSUMER_CSV, "headphones")}


def panel_rows(panel: str) -> list[dict]:
    """Rows of a study panel with ``prompt_intent`` (009's shortlist/evaluate, or headphones)."""
    path, intent = PANELS[panel]
    return [{"item_id": r["item_id"], "intent": intent, "text": r["text"],
             "category": r["category"], "prompt_intent": r["intent"], "panel": panel}
            for r in read_csv(path)]


#: DataForSEO ``keyword`` field rules (docs.dataforseo.com, AI-optimization LLM
#: scraper): at most 2000 characters; ``%##`` is URL-decoded and ``+`` becomes a
#: space, so a literal ``%`` is sent as ``%25`` and ``+`` as ``%2B``.
DFS_MAX_KEYWORD_CHARS = 2000


def dfs_keyword(text: str) -> str:
    """Encode a prompt for DataForSEO's ``keyword`` field (``%`` first, then ``+``)."""
    return text.replace("%", "%25").replace("+", "%2B")


def dfs_rows(panel: str) -> tuple[list[dict], list[str]]:
    """(rows to send through DataForSEO, item ids excluded as too long).

    Length is checked on the encoded keyword. An excluded prompt is not sent on
    the ChatGPT and Gemini routes at all (deviation 1, Jim 2026-12-05); it stays
    on the Claude and OpenAI routes. Prompts are never truncated.
    """
    keep, dropped = [], []
    for r in panel_rows(panel):
        kw = dfs_keyword(r["text"])
        if len(kw) > DFS_MAX_KEYWORD_CHARS:
            dropped.append(r["item_id"])
            continue
        keep.append(r | {"text": kw})
    return keep, dropped


def dfs_items(panel: str) -> list[str]:
    """Item ids the DataForSEO routes send for this panel."""
    return [r["item_id"] for r in dfs_rows(panel)[0]]


def dfs_prompts_csv(panel: str, out_dir: Path | None = None) -> Path:
    """Write (or refresh) the panel's DataForSEO CSV: encoded keywords, over-long prompts out."""
    out = Path(out_dir or STUDY) / f"prompts_{panel}_dfs.csv"
    rows, _ = dfs_rows(panel)
    write_csv(out, rows, ["item_id", "intent", "text", "category", "prompt_intent"])
    return out


def panel_prompts(phase: str | None = None) -> dict[str, dict]:
    """item_id -> prompt row for the phase (default the current one; pilot: the 5 pilot prompts)."""
    if (phase or PHASE) == "pilot":
        return pilot_prompts()
    return {r["item_id"]: r for p in PANELS for r in panel_rows(p)}


#: Written by ``docsets.py eligibility`` after Part A (study only).
ELIGIBILITY_JSON = STUDY / "docsets" / "eligibility.json"


def draw_part_c(rows: list[dict], eligible: set[str], n: int = PART_C_N,
                seed: int = STUDY_SEED) -> list[str]:
    """n eligible prompts: intents alternate (the one that sorts first takes slot 1),
    each intent's prompts in sha256(seed:partc:item) order; when one intent runs
    out the other fills; fewer than n eligible -> all of them. Sorted ids."""
    by: dict[str, list[str]] = defaultdict(list)
    for r in rows:
        if r["item_id"] in eligible:
            by[r["prompt_intent"]].append(r["item_id"])
    intents = sorted({r["prompt_intent"] for r in rows})
    queues = {k: sorted(by.get(k, []), key=lambda i: rank_key(seed, "partc:" + i))
              for k in intents}
    out: list[str] = []
    for i in range(n):
        for j in range(len(intents)):
            q = queues[intents[(i + j) % len(intents)]]
            if q:
                out.append(q.pop(0))
                break
        else:
            break
    return sorted(out)


def part_c_items(n: int = PART_C_N, seed: int = STUDY_SEED,
                 eligibility: Path | None = None) -> list[str]:
    """Part C prompts: pilot -> the pilot items; study -> n eligible b2b_new prompts by seed.

    Eligibility (Jim, 2026-12-01) comes from ``docsets.py eligibility``: some
    pair of the prompt's Part A Claude runs plans set A and set B within 2
    pages. Refuses when the eligibility file is missing.
    """
    if PHASE == "pilot":
        return pilot_items()
    path = Path(eligibility or ELIGIBILITY_JSON)
    if not path.exists():
        raise SystemExit(f"no Part C eligibility file ({path}); run docsets.py eligibility "
                         "after Part A is collected and judged")
    elig = {k for k, v in json.loads(path.read_text())["items"].items() if v["eligible"]}
    out = draw_part_c(panel_rows("b2b_new"), elig, n, seed)
    if len(out) < n:
        print(f"Part C: only {len(out)} eligible prompts (wanted {n}); using all of them",
              file=sys.stderr)
    return out
