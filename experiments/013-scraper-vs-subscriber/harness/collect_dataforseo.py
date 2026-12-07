"""``gm_free``: the free Gemini app through DataForSEO's Gemini LLM scraper (task API).

Settings are 004's and 010's (spec, arm table): ``aeo_research.dataforseo.TaskSpec``
defaults, which are the Spyglasses production payload (English, US 2840, desktop,
windows, priority queue 2), with ``force_web_search=False`` because the Gemini endpoint
rejects the field. Tag ``aeo-exp013-<day>``. Prompts go in the seeded
``exp013.auto_order(day, "gemini")``, in one POST.

Ledger ``raw/ledger_gm_free.jsonl``, written through ``aeo_research.dataforseo.Ledger``
with 004's record shape (``task_id, tag, wave, item_id, intent, platform, arm,
keyword_sha256, status, submitted_at, cost``; on collection ``collected_at, model,
result_path``), so ``scripts/llm_scraper.py status --ledger ...`` reads it. ``wave`` is
the day name (``pilot``, ``w1d1`` ...; ``exp013.day_wave_slot`` gives its wave). Raw results: ``raw/responses/gm_free/<day>/<task_id>.json``.

HARD RULE: results are collected by ``task_get`` on our own stored task ids only. Never
``tasks_ready``: it is account-wide and shared with a production poller.

Resubmission (spec, wave procedure 2; 004 deviation 7): a task that fails, or whose
answer is the app's error wording, is no answer and is resubmitted the same day, at
most 3 submissions per (day, prompt), first included.

Cost guard: spend = the task cost DataForSEO reports at submission, summed over the
study ledger (every task, error answers and failures included: they are billed). A
submission that would take spend plus ``len(tasks) x exp013.GM_FREE_PRIOR_USD`` past
``exp013.COST_CAP_USD`` is refused. The smoke ledger is separate.

The key comes from the main checkout's ``.env.local`` only (``exp013.env_value``).
"""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exp013  # noqa: E402
import exports  # noqa: E402  (stdlib-only; holds 004's error-answer rule)


def _dfs():
    """``aeo_research.dataforseo``, imported on first use: the package pulls in pandas and
    matplotlib (about 1.5 s), and ``e013.py tick`` reads this module's ledger views every
    10 minutes without needing them."""
    from aeo_research import dataforseo

    return dataforseo

PLATFORM = "gemini"
ARM = "gm_free"
INTENT = "b2b"
STALE_AFTER = timedelta(hours=48)
POLL_SLEEP_S = 0.3
#: ``run``: poll every minute for up to 45 minutes (004's UI collection loop).
WAIT_S = 60
MAX_WAIT_S = 45 * 60
LIVE = ("submitted", "collected")


class CostCapRefused(SystemExit):
    pass


def ledger_path(smoke: bool = False) -> Path:
    raw = exp013.raw_dir()
    return raw / "smoke" / "ledger_gm_free.jsonl" if smoke else raw / "ledger_gm_free.jsonl"


def responses_dir(day: str, smoke: bool = False) -> Path:
    raw = exp013.raw_dir()
    base = raw / "smoke" / "responses" / ARM if smoke else raw / "responses" / ARM
    return base / day


def ledger(smoke: bool = False):
    """The ledger as ``aeo_research.dataforseo.Ledger`` (004's record shape)."""
    return _dfs().Ledger(ledger_path(smoke))


def tag_for(day: str) -> str:
    return f"{exp013.TAG}-{day}"


def _key() -> str:
    return exp013.env_value("DATAFORSEO_API_KEY")


# ---------------------------------------------------------------- ledger views (no pandas)


def latest_by_task(smoke: bool = False) -> dict[str, dict]:
    """task_id -> the task's fields merged in file order (the latest record wins)."""
    out: dict[str, dict] = {}
    for r in exp013.read_jsonl(ledger_path(smoke)):
        if r.get("task_id"):
            out.setdefault(r["task_id"], {}).update(r)
    return out


def submissions(day: str, smoke: bool = False) -> dict[str, int]:
    """item_id -> number of tasks submitted for it on ``day``."""
    out: dict[str, int] = {}
    for r in exp013.read_jsonl(ledger_path(smoke)):
        if r.get("status") == "submitted" and str(r.get("wave")) == day:
            out[r["item_id"]] = out.get(r["item_id"], 0) + 1
    return out


def open_items(day: str, items: list[str] | None = None, smoke: bool = False) -> list[str]:
    """Items with no live task (submitted or collected) and fewer than 3 submissions."""
    order = items if items is not None else exp013.auto_order(day, PLATFORM)
    live = {t["item_id"] for t in latest_by_task(smoke).values()
            if str(t.get("wave")) == day and t.get("status") in LIVE}
    tries = submissions(day, smoke)
    return [i for i in order if i not in live and tries.get(i, 0) < exp013.MAX_ATTEMPTS]


def pending(smoke: bool = False) -> list[dict]:
    return [t for t in latest_by_task(smoke).values() if t.get("status") == "submitted"]


def collected(day: str, smoke: bool = False) -> dict[str, dict]:
    """item_id -> its collected task (an answer, not an error answer) on ``day``."""
    out = {}
    for t in latest_by_task(smoke).values():
        if str(t.get("wave")) == day and t.get("status") == "collected":
            out[t["item_id"]] = t
    return out


def spend(smoke: bool = False) -> float:
    return sum(float(t.get("cost") or 0) for t in latest_by_task(smoke).values())


def guard(planned: int, log=print) -> float:
    spent = spend()
    total = spent + planned * exp013.GM_FREE_PRIOR_USD
    if total > exp013.COST_CAP_USD:
        raise CostCapRefused(f"gm_free cost cap: spent ${spent:.4f} + {planned} tasks would pass "
                             f"${exp013.COST_CAP_USD:.2f}; refusing to submit")
    log(f"gm_free cost guard: spent ${spent:.4f} + planned ${total - spent:.4f} "
        f"<= ${exp013.COST_CAP_USD:.2f}")
    return total


# ---------------------------------------------------------------- submit and collect


def submit(day: str, items: list[str] | None = None, texts: dict[str, str] | None = None,
           smoke: bool = False, opener=None, log=print) -> int:
    """Submit the day's open items (in the seeded order). Returns how many were accepted."""
    if not smoke and day not in exp013.DAYS:
        raise SystemExit(f"unknown day {day!r}")
    texts = texts if texts is not None else exp013.prompt_texts()
    todo = open_items(day, items, smoke)
    if not todo:
        log(f"gm_free {day}: nothing to submit")
        return 0
    if not smoke:
        guard(len(todo), log)
    tag = tag_for(day)
    dfs = _dfs()
    specs = [dfs.TaskSpec(keyword=texts[i], tag=tag, force_web_search=False) for i in todo]
    subs = dfs.post_tasks(_key(), specs, platform=PLATFORM, opener=opener)
    led, accepted = ledger(smoke), 0
    for item, sub in zip(todo, subs):
        if sub.accepted:
            accepted += 1
            led.append({"task_id": sub.task_id, "tag": tag, "wave": day, "day": day,
                        "item_id": item, "intent": INTENT, "platform": PLATFORM, "arm": ARM,
                        "keyword_sha256": exp013.sha256_text(texts[item]),
                        "status": "submitted", "submitted_at": exp013.now_iso(),
                        "cost": sub.cost})
        else:
            log(f"  REJECTED gm_free {day} {item}: {sub.status_code} {sub.status_message}")
    log(f"gm_free {day}: submitted {accepted}/{len(todo)} (tag {tag})")
    return accepted


def collect_once(smoke: bool = False, opener=None, log=print) -> int:
    """One sweep over pending tasks via task_get by id. Returns how many are still pending."""
    todo = pending(smoke)
    if not todo:
        return 0
    key, led, still = _key(), ledger(smoke), 0
    keep = ("task_id", "tag", "wave", "day", "item_id", "intent", "platform", "arm",
            "keyword_sha256", "submitted_at", "cost")
    for t in todo:
        base = {k: t.get(k) for k in keep}
        try:
            outcome = _dfs().get_task(key, t["task_id"], platform=PLATFORM, opener=opener)
        except Exception as e:  # noqa: BLE001  network trouble: stay pending, retry next sweep
            log(f"  poll error gm_free {t.get('wave')} {t.get('item_id')}: {type(e).__name__}")
            still += 1
            continue
        if outcome.state == "done":
            path = responses_dir(str(t.get("wave")), smoke) / f"{t['task_id']}.json"
            exp013.write_json(path, outcome.result)
            markdown = (outcome.result or {}).get("markdown") or ""
            error = exports.is_error_answer(markdown)
            led.append(base | {"status": "error_answer" if error else "collected",
                               "collected_at": exp013.now_iso(),
                               "model": (outcome.result or {}).get("model"),
                               "chars": len(markdown), "result_path": str(path)})
            log(f"  {'ERROR ANSWER' if error else 'collected'} gm_free {t.get('wave')} "
                f"{t.get('item_id')} (model {(outcome.result or {}).get('model')})")
        elif outcome.state == "failed":
            led.append(base | {"status": "failed",
                               "error": f"{outcome.status_code} {outcome.status_message}"})
            log(f"  FAILED gm_free {t.get('wave')} {t.get('item_id')}: {outcome.status_code}")
        else:
            submitted_at = datetime.fromisoformat(t["submitted_at"])
            if datetime.now(timezone.utc) - submitted_at > STALE_AFTER:
                led.append(base | {"status": "failed", "error": "stale >48h"})
            else:
                still += 1
        time.sleep(POLL_SLEEP_S)
    return still


def run_day(day: str, wait_s: float = WAIT_S, max_wait_s: float = MAX_WAIT_S, opener=None,
            log=print) -> dict:
    """Submit, then poll every ``wait_s`` for up to ``max_wait_s``, resubmitting failures
    and error answers (3 submissions per prompt at most)."""
    submit(day, opener=opener, log=log)
    deadline = time.monotonic() + max_wait_s
    while True:
        time.sleep(wait_s)
        still = collect_once(opener=opener, log=log)
        if open_items(day):
            submit(day, opener=opener, log=log)
            still = len(pending())
        if (still == 0 and not open_items(day)) or time.monotonic() > deadline:
            break
    summary = {"day": day, "collected": len(collected(day)),
               "expected": len(exp013.items_for(day)), "pending": len(pending()),
               "open": len(open_items(day))}
    log(f"gm_free {day}: {summary['collected']}/{summary['expected']} collected, "
        f"{summary['pending']} pending, {summary['open']} open")
    return summary


def smoke(prompt: str = exp013.SMOKE_PROMPT, wait_s: float = 30, max_wait_s: float = 20 * 60,
          opener=None, log=print) -> dict:
    """One task on a NON-study prompt into ``raw/smoke/`` (not the study ledger)."""
    study = {exports.normalize_prompt(t) for t in exp013.prompt_texts().values()}
    if exports.normalize_prompt(prompt) in study:
        raise SystemExit("smoke refused: that is a study prompt")
    led = latest_by_task(smoke=True)
    if not any(t.get("status") == "submitted" for t in led.values()):
        submit("smoke", items=["smoke"], texts={"smoke": prompt}, smoke=True, opener=opener,
               log=log)
    t0 = time.monotonic()
    while collect_once(smoke=True, opener=opener, log=log) and time.monotonic() - t0 < max_wait_s:
        time.sleep(wait_s)
    tasks = sorted(latest_by_task(smoke=True).values(), key=lambda t: t.get("submitted_at", ""))
    last = tasks[-1] if tasks else {}
    out = {k: last.get(k) for k in ("task_id", "status", "model", "cost", "chars",
                                    "submitted_at", "collected_at", "result_path")}
    out["waited_s"] = round(time.monotonic() - t0)
    if last.get("result_path"):
        result = json.loads(Path(last["result_path"]).read_text())
        out["n_sources"] = len(result.get("sources") or [])
    return out
