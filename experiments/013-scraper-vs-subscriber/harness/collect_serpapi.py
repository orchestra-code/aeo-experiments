"""``cp_search``: Bing Copilot Search through SerpApi (``engine=bing_copilot``).

Spec, arm table: ``no_cache=true`` on every request (SerpApi caches identical searches
for an hour otherwise), ``location`` = the collector's city, stored once by
``e013.py config`` in ``raw/config.json`` (``serpapi_location``). The prompt is sent as
``q`` byte for byte.

One study run (``run_day``) works the day's prompts in the seeded
``exp013.auto_order(day, "copilot")`` with 4 worker threads. Every attempt is saved
whole under ``raw/responses/cp_search/<day>/<item>_a<n>.json`` and gets one ledger line
in ``raw/ledger_cp_search.jsonl``. An attempt is usable when the HTTP status is 200,
``search_metadata.status`` is ``Success``, the text extracted from ``text_blocks`` is
not empty and it is not the app's error wording (004's rule). Up to 3 attempts per
(day, prompt); a prompt with a usable attempt is never searched again.

Guards before any search: the study ledger (every attempt, pilot included; the smoke
ledger is separate and not counted) must stay within ``exp013.SERPAPI_SEARCH_CAP``, and
SerpApi's free ``account.json`` must show at least the planned searches + 10 left. The
account's quota is shared with other work.

The key comes from the main checkout's ``.env.local`` only and is never logged: the
request URL holds it, so no URL, exception text or account field other than the counts
is ever written anywhere.
"""

from __future__ import annotations

import concurrent.futures as cf
import re
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exp013  # noqa: E402
import exports  # noqa: E402  (stdlib-only; holds 004's error-answer rule)

SEARCH_URL = "https://serpapi.com/search.json"
ACCOUNT_URL = "https://serpapi.com/account.json"
LOCATIONS_URL = "https://serpapi.com/locations.json"
ENGINE = "bing_copilot"
WORKERS = 4
TIMEOUT_S = 180
#: Searches kept in reserve on the account beyond the ones about to be made.
ACCOUNT_RESERVE = 10
#: Seconds between retry passes inside one run.
RETRY_PAUSE_S = 30


class SerpApiRefused(SystemExit):
    """A guard refused to start (cap, quota, missing location)."""


# ---------------------------------------------------------------- paths


def ledger_path(smoke: bool = False) -> Path:
    raw = exp013.raw_dir()
    return raw / "smoke" / "ledger_cp_search.jsonl" if smoke else raw / "ledger_cp_search.jsonl"


def response_path(day: str, item: str, attempt: int, smoke: bool = False) -> Path:
    raw = exp013.raw_dir()
    base = raw / "smoke" / "responses" / "cp_search" if smoke else raw / "responses" / "cp_search"
    return base / day / f"{item}_a{attempt}.json"


# ---------------------------------------------------------------- HTTP


def _get_json(url: str, params: dict, timeout: float = TIMEOUT_S, opener=None) -> tuple[int, dict | None, str]:
    """GET ``url?params``; returns (http_status, body or None, short error label).

    Never raises on HTTP or network errors and never returns text that could hold the
    URL (which carries the key)."""
    full = f"{url}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(full, headers={"Accept": "application/json"})
    open_fn = opener or urllib.request.urlopen
    try:
        with open_fn(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            raw = resp.read()
    except urllib.error.HTTPError as e:
        status = e.code
        try:
            raw = e.read()
        except Exception:  # noqa: BLE001
            raw = b""
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return 0, None, f"network: {type(e).__name__}"
    try:
        body = json.loads(raw.decode() or "null")
    except ValueError:
        return status, None, "not json"
    if not isinstance(body, dict):
        return status, None, "unexpected body"
    return status, body, ""


def _key() -> str:
    return exp013.env_value("SERPAPI_API_KEY")


def account_searches_left(opener=None) -> int:
    """``total_searches_left`` from the free account endpoint (does not use a search).

    The account response also echoes the API key; only the count is kept."""
    status, body, err = _get_json(ACCOUNT_URL, {"api_key": _key()}, timeout=30, opener=opener)
    if status != 200 or not body or "total_searches_left" not in body:
        raise SerpApiRefused(f"SerpApi account check failed (HTTP {status} {err}); not searching")
    return int(body["total_searches_left"])


def find_location(name: str, opener=None) -> dict:
    """Validate a location against ``locations.json`` (free, no key) and return the match.

    The query is the first comma-separated part (the city); the match must equal the
    whole canonical name, case-insensitively. Returns the API's row (``canonical_name``
    is what gets stored)."""
    city = name.split(",")[0].strip()
    full = f"{LOCATIONS_URL}?{urllib.parse.urlencode({'q': city, 'limit': 5})}"
    req = urllib.request.Request(full, headers={"Accept": "application/json"})
    try:
        with (opener or urllib.request.urlopen)(req, timeout=30) as resp:
            rows = json.loads(resp.read().decode())
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        raise SystemExit(f"SerpApi locations lookup failed: {type(e).__name__}") from None
    want = ",".join(p.strip() for p in name.split(",")).lower()
    for row in rows or []:
        if str(row.get("canonical_name", "")).lower() == want:
            return row
    names = [r.get("canonical_name") for r in rows or []]
    raise SystemExit(f"no SerpApi location named {name!r}. Candidates for {city!r}: {names}")


# ---------------------------------------------------------------- normalizer
# Shapes from the smoke response (2026-11-17, "What is the tallest building in
# Pittsburgh?"): ``header`` is a string; ``text_blocks`` entries are ``heading`` (snippet,
# level), ``paragraph`` (snippet, reference_indexes), ``list`` (list: [{snippet,
# reference_indexes?}]) and ``table`` (headers, table: [[cell]], formatted); ``references``
# are {index, link, title, source, snippet}, with ``index`` and ``reference_indexes``
# 0-based. A paragraph or list item with references ends with the page's citation chip:
# the first reference's ``source`` and "+N" for more ("... since then. Wikipedia+1"), or a
# bare number. The chip is a link label, not answer prose (a chip "HubSpot+2" would read
# as a brand), so ``text`` drops it; ``text_raw`` keeps the text as shown.

#: A chip follows the end of a sentence (or a closing bracket or quote).
_AFTER = r"(?<=[.!?:;)\]\"'”’])\s+"
_NUMBER_CHIP = re.compile(_AFTER + r"(\d{1,3})\s*$")


def _strip_chip(snippet: str, ref_idx: list, refs_by_index: dict) -> tuple[str, str | None]:
    """(snippet without its trailing citation chip, the chip or None).

    Only a chip that names one of the block's own references (``source``, optionally
    "+N"), or a bare number, right after the end of a sentence, is removed."""
    if not ref_idx:
        return snippet, None
    sources = {str((refs_by_index.get(i) or {}).get("source") or "").strip() for i in ref_idx}
    for label in sorted((s for s in sources if s), key=len, reverse=True):
        m = re.search(_AFTER + "(" + re.escape(label) + r"(?:\+\d+)?)\s*$", snippet)
        if m:
            return snippet[: m.start()].rstrip(), m.group(1)
    m = _NUMBER_CHIP.search(snippet)
    if m:
        return snippet[: m.start()].rstrip(), m.group(1)
    return snippet, None


def _block_lines(block: dict, refs_by_index: dict | None = None,
                 chips: list | None = None) -> list[str]:
    """Plain-text lines of one ``text_blocks`` entry. With ``refs_by_index``, trailing
    citation chips are removed (and appended to ``chips``)."""
    kind = block.get("type")
    lines: list[str] = []

    def clean(obj: dict) -> str:
        text = (obj.get("snippet") or "").strip()
        if refs_by_index is None:
            return text
        text, chip = _strip_chip(text, obj.get("reference_indexes") or [], refs_by_index)
        if chip and chips is not None:
            chips.append(chip)
        return text

    snippet = clean(block)
    if kind == "heading":
        if snippet:
            lines.append(f"## {snippet}")
    elif kind == "list":
        if snippet:
            lines.append(snippet)
        for entry in block.get("list") or []:
            if isinstance(entry, dict):
                text = clean(entry) or (entry.get("title") or "").strip()
                if text:
                    lines.append(f"- {text}")
                for sub in entry.get("list") or []:
                    if isinstance(sub, dict) and clean(sub):
                        lines.append(f"- {clean(sub)}")
            elif isinstance(entry, str) and entry.strip():
                lines.append(f"- {entry.strip()}")
    elif kind == "table":
        headers = block.get("headers") or []
        if headers:
            lines.append(" | ".join(str(h).strip() for h in headers))
        for row in block.get("table") or block.get("rows") or []:
            if isinstance(row, list):
                lines.append(" | ".join(str(c).strip() for c in row))
            elif isinstance(row, dict):
                lines.append(" | ".join(str(v).strip() for v in row.values()))
    elif kind == "code_block":
        code = (block.get("code") or "").strip()
        if code:
            lines.append(code)
    else:  # paragraph and anything new: keep its snippet
        if snippet:
            lines.append(snippet)
    return lines


def _reference_indexes(obj) -> list[int]:
    """Every ``reference_indexes`` value anywhere inside a block (lists nest)."""
    out: list[int] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "reference_indexes" and isinstance(v, list):
                out += [i for i in v if isinstance(i, int)]
            else:
                out += _reference_indexes(v)
    elif isinstance(obj, list):
        for v in obj:
            out += _reference_indexes(v)
    return out


def normalize_serpapi(resp: dict) -> dict:
    """``{text, sources: [{title, url}], cited_urls, text_raw, chips}`` from a
    bing_copilot response.

    Text: ``header`` then each ``text_blocks`` entry in order, one line per paragraph,
    heading (``## ``), list item (``- ``) or table row (`` | ``-joined), with trailing
    citation chips removed (``text_raw`` keeps them; ``chips`` lists them). Sources:
    every ``references`` entry (title, link) in order. Cited: references whose ``index``
    appears in any block's ``reference_indexes``.
    """
    resp = resp or {}
    refs = [r for r in resp.get("references") or [] if isinstance(r, dict)]
    refs_by_index = {r.get("index"): r for r in refs}
    header = resp.get("header").strip() if isinstance(resp.get("header"), str) else ""
    blocks = [b for b in resp.get("text_blocks") or [] if isinstance(b, dict)]
    lines, raw_lines, chips = [header] if header else [], [header] if header else [], []
    for block in blocks:
        lines += _block_lines(block, refs_by_index, chips)
        raw_lines += _block_lines(block)
    sources = [{"title": (r.get("title") or "").strip(), "url": r.get("link") or ""} for r in refs]
    cited_idx = set(_reference_indexes(blocks))
    cited = []
    for r in refs:
        if r.get("index") in cited_idx and r.get("link") and r["link"] not in cited:
            cited.append(r["link"])
    return {"text": "\n".join(lines), "sources": sources, "cited_urls": cited,
            "text_raw": "\n".join(raw_lines), "chips": chips}


def assess(http_status: int, body: dict | None) -> tuple[bool, str, dict]:
    """(usable, failure_reason, normalized) for one attempt (module docstring)."""
    if http_status != 200:
        return False, f"http {http_status}", {}
    if not body:
        return False, "no json body", {}
    if body.get("error"):
        return False, f"serpapi error: {str(body['error'])[:200]}", {}
    status = (body.get("search_metadata") or {}).get("status")
    if status != "Success":
        return False, f"serpapi status {status}", {}
    norm = normalize_serpapi(body)
    if not norm["text"].strip():
        return False, "empty text", norm
    if exports.is_error_answer(norm["text"]):
        return False, "error answer", norm
    return True, "", norm


# ---------------------------------------------------------------- one attempt


def search_once(day: str, item: str, text: str, attempt: int, location: str, key: str,
                smoke: bool = False, opener=None, log=print) -> dict:
    """One search; saves the raw JSON, appends the ledger line, returns the record."""
    params = {"engine": ENGINE, "q": text, "location": location, "no_cache": "true",
              "api_key": key}
    submitted = exp013.now_iso()
    t0 = time.monotonic()
    http_status, body, err = _get_json(SEARCH_URL, params, opener=opener)
    latency = round(time.monotonic() - t0, 2)
    usable, reason, norm = assess(http_status, body)
    if err and not reason:
        reason = err
    elif err:
        reason = f"{reason} ({err})"
    path = response_path(day, item, attempt, smoke)
    if body is not None:
        exp013.write_json(path, body)
    meta = (body or {}).get("search_metadata") or {}
    record = {
        "day": day, "item_id": item, "attempt": attempt, "arm": "cp_search",
        "submitted_at": submitted, "returned_at": exp013.now_iso(), "latency_s": latency,
        "http_status": http_status, "serpapi_status": meta.get("status"),
        "search_id": meta.get("id"), "usable": usable, "failure_reason": reason or None,
        "path": str(path) if body is not None else None, "location": location,
        "keyword_sha256": exp013.sha256_text(text), "chars": len(norm.get("text") or ""),
        "n_references": len(norm.get("sources") or []),
    }
    exp013.append_jsonl(ledger_path(smoke), record)
    log(f"  cp_search {day} {item} a{attempt}: {'usable' if usable else 'NOT usable: ' + str(reason)}"
        f" ({latency:.0f}s)")
    return record


# ---------------------------------------------------------------- ledger views


def attempts_by_item(day: str, smoke: bool = False) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for r in exp013.read_jsonl(ledger_path(smoke)):
        if r.get("day") == day:
            out.setdefault(r["item_id"], []).append(r)
    return out


def study_searches_used() -> int:
    """Every attempt on the study ledger, all days (the cap counts attempts, not answers)."""
    return len(exp013.read_jsonl(ledger_path()))


def open_items(day: str, items: list[str] | None = None) -> list[str]:
    """Items of ``day`` with no usable attempt and fewer than 3 attempts, in auto order."""
    by_item = attempts_by_item(day)
    order = items if items is not None else exp013.auto_order(day, "copilot")
    return [i for i in order
            if not any(r.get("usable") for r in by_item.get(i, []))
            and len(by_item.get(i, [])) < exp013.MAX_ATTEMPTS]


def usable_count(day: str) -> int:
    return sum(any(r.get("usable") for r in rs) for rs in attempts_by_item(day).values())


# ---------------------------------------------------------------- guards and runs


def require_location() -> str:
    loc = exp013.load_config().get("serpapi_location")
    if not loc:
        raise SerpApiRefused(
            "no serpapi_location in raw/config.json; run: e013.py config --serpapi-location "
            "\"City,State,United States\"")
    return loc


def guard(planned: int, opener=None, log=print) -> int:
    """Refuse when the study cap or the account quota cannot cover ``planned`` searches."""
    used = study_searches_used()
    if used + planned > exp013.SERPAPI_SEARCH_CAP:
        raise SerpApiRefused(
            f"SerpApi study cap: {used} used + {planned} planned > {exp013.SERPAPI_SEARCH_CAP}; "
            "refusing to search")
    left = account_searches_left(opener=opener)
    if left < planned + ACCOUNT_RESERVE:
        raise SerpApiRefused(
            f"SerpApi account has {left} searches left, need {planned} + {ACCOUNT_RESERVE}; "
            "refusing to search")
    log(f"cp_search guard: study {used} + {planned} <= {exp013.SERPAPI_SEARCH_CAP}; "
        f"account {left} left")
    return left


def run_pass(day: str, prompts: dict[str, str], location: str, key: str, opener=None,
             log=print) -> list[dict]:
    """One pass over the day's open items (4 workers, seeded order). Returns the records."""
    todo = open_items(day)
    if not todo:
        return []
    guard(len(todo), opener=opener, log=log)
    attempts = attempts_by_item(day)
    jobs = [(i, len(attempts.get(i, [])) + 1) for i in todo]
    log(f"cp_search {day}: {len(jobs)} searches, {WORKERS} workers")
    records = []
    with cf.ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = [pool.submit(search_once, day, item, prompts[item], n, location, key,
                               False, opener, log) for item, n in jobs]
        for fut in futures:  # submission order = the seeded order
            records.append(fut.result())
    return records


def run_day(day: str, max_passes: int = exp013.MAX_ATTEMPTS, opener=None, log=print,
            pause_s: float = RETRY_PAUSE_S) -> dict:
    """Search the day's prompts until each is usable or has 3 attempts."""
    if day not in exp013.DAYS:
        raise SystemExit(f"unknown day {day!r}")
    location = require_location()
    prompts = exp013.prompt_texts()
    key = _key()
    for n in range(max_passes):
        if not open_items(day):
            break
        if n:
            time.sleep(pause_s)
        run_pass(day, prompts, location, key, opener=opener, log=log)
    n_items = len(exp013.items_for(day))
    summary = {"day": day, "usable": usable_count(day), "expected": n_items,
               "open": len(open_items(day))}
    log(f"cp_search {day}: {summary['usable']}/{n_items} usable, {summary['open']} still open")
    return summary


def smoke(prompt: str = exp013.SMOKE_PROMPT, location: str | None = None, opener=None,
          log=print) -> dict:
    """One search on a NON-study prompt into ``raw/smoke/`` (not the study ledger)."""
    study = {exports.normalize_prompt(t) for t in exp013.prompt_texts().values()}
    if exports.normalize_prompt(prompt) in study:
        raise SystemExit("smoke refused: that is a study prompt")
    location = location or exp013.load_config().get("serpapi_location")
    if not location:
        raise SystemExit("smoke needs --location (a SerpApi canonical location)")
    before = account_searches_left(opener=opener)
    n = len(attempts_by_item("smoke", smoke=True).get("smoke", [])) + 1
    rec = search_once("smoke", "smoke", prompt, n, location, _key(), smoke=True, opener=opener,
                      log=log)
    after = account_searches_left(opener=opener)
    rec = dict(rec, account_left_before=before, account_left_after=after)
    return rec
