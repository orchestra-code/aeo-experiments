"""Experiment 012 Part A, Gemini (DataForSEO task API) with the Hydrogen rule.

Rule (Jim, 2026-12-01): Gemini is analyzed on the Hydrogen model only. Google
is moving Gemini to the 4 line, and in the pilot DataForSEO's Gemini scraper
answered with ``4 Hydrogen`` on 12 of 15 tasks and ``3.5 Flash-Lite`` on 3,
interleaved within one minute (per-request routing). An answer whose reported
model is anything else is transition noise: it is kept in the ledger and on
disk, and the (item, run) is resent, up to ``MAX_RESENDS`` (3) times. An
(item, run) whose every attempt reports another model is dropped.

Model match (:func:`is_hydrogen`): the ``model`` field of the task result,
case-insensitive, contains the word ``hydrogen`` (``\\bhydrogen\\b``). The
pilot's strings were exactly ``4 Hydrogen`` and ``3.5 Flash-Lite``; matching the
word rather than the whole string keeps a cosmetic change (``Gemini 4
Hydrogen``, ``4-hydrogen``) from dropping every answer, and ``status`` lists
every distinct model string seen, so a new variant is visible at once.

Request: the same task as scripts/llm_scraper.py sends for Gemini
(``aeo_research.dataforseo``, imported unchanged: United States, English,
desktop, priority queue, no ``force_web_search``, which Gemini rejects). Polls
``task_get`` by our own task ids only, never ``tasks_ready``.

Ledger (append-only JSONL, ``aeo_research.dataforseo.Ledger``, latest record
per DataForSEO task id): the llm_scraper fields plus ``attempt`` (0 = the
scheduled send, 1 to 3 = resends) and ``attempt_key``
(``<item>|w<run>|a<attempt>``), so a resend never overwrites the original;
on collection ``model`` and ``hydrogen``. A failed task (DataForSEO error, no
answer) is retried under the same attempt number; it does not use a resend.
Idempotent: an attempt that is submitted or collected is never sent again.
Response files: ``<out-dir>/w<run>/<task_id>.json`` (llm_scraper's layout).

Subcommands (keys from this repo's .env.local only):
  submit   send what is due for the given runs: attempt 0 where nothing was
           sent, a retry where the latest attempt failed, a resend where every
           collected attempt reported another model (up to 3 resends)
  collect  poll pending tasks (``--wait`` seconds between sweeps)
  status   per run: item-runs, accepted, resent, dropped, pending; attempts by
           reported model; the resend and drop rates

Usage (repo root):
  H=experiments/012-source-churn-vs-shortlist/harness
  EXP012_PHASE=study uv run python $H/collect_gemini.py submit --prompts <csv> --intent b2b \
      --waves 1 --ledger <ledger> --tag-prefix aeo-exp012
  EXP012_PHASE=study uv run python $H/collect_gemini.py collect --ledger <ledger> \
      --out-dir <dir> --wait 60
  EXP012_PHASE=study uv run python $H/collect_gemini.py status --ledger <ledger>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common12 as c  # noqa: E402
import spend  # noqa: E402
from aeo_research.dataforseo import Ledger, TaskSpec, get_task, post_tasks  # noqa: E402

PLATFORM = "gemini"
MAX_RESENDS = 3
USD_PER_TASK = 0.0024  # DataForSEO priority queue, measured in the pilot
HYDROGEN = re.compile(r"\bhydrogen\b", re.I)
POLL_SLEEP_S = 0.3
STATUS_RANK = {"collected": 3, "submitted": 2, "failed": 1}


def is_hydrogen(model: str | None) -> bool:
    return bool(model) and bool(HYDROGEN.search(str(model)))


def attempt_key(item: str, wave: int, attempt: int) -> str:
    return f"{item}|w{wave}|a{attempt}"


def attempts(ledger: Ledger) -> dict[tuple[str, int], dict[int, dict]]:
    """(item, run) -> attempt -> best record (collected > submitted > failed)."""
    latest: dict[str, dict] = {}
    for r in ledger.records():
        latest.setdefault(r["task_id"], {}).update(r)
    out: dict[tuple[str, int], dict[int, dict]] = defaultdict(dict)
    for r in latest.values():
        k = (r["item_id"], int(r["wave"]))
        a = int(r.get("attempt") or 0)
        prev = out[k].get(a)
        if prev is None or STATUS_RANK.get(r.get("status"), 0) > STATUS_RANK.get(
                prev.get("status"), 0):
            out[k][a] = r
    return out


def resolve(att: dict[int, dict]) -> tuple[str, int | None, dict | None]:
    """(state, next attempt to send or None, accepted record or None).

    States: accepted, pending, retry (latest attempt failed), resend (every
    attempt collected, none Hydrogen, resends left), dropped, unsent.
    """
    if not att:
        return "unsent", 0, None
    for a in sorted(att):
        r = att[a]
        if r.get("status") == "collected" and is_hydrogen(r.get("model")):
            return "accepted", None, r
    if any(r.get("status") == "submitted" for r in att.values()):
        return "pending", None, None
    last = max(att)
    if att[last].get("status") == "failed":
        return "retry", last, None
    if last >= MAX_RESENDS:
        return "dropped", None, None
    return "resend", last + 1, None


def accepted(ledger_path: Path) -> dict[tuple[str, int], dict]:
    """(item, run) -> the accepted (first Hydrogen) attempt's ledger record."""
    out = {}
    for k, att in attempts(Ledger(ledger_path)).items():
        state, _, rec = resolve(att)
        if state == "accepted":
            out[k] = rec
    return out


def cmd_submit(a) -> None:
    ledger = Ledger(a.ledger)
    rows = [r for r in c.read_csv(Path(a.prompts)) if r["intent"] == a.intent]
    if not rows:
        raise SystemExit(f"no prompts with intent={a.intent!r} in {a.prompts}")
    waves = [int(w) for w in a.waves.split(",")]
    att = attempts(ledger)
    todo = []
    for w in waves:
        for r in rows:
            state, nxt, _ = resolve(att.get((r["item_id"], w), {}))
            if nxt is not None and (state != "resend" or not a.no_resend):
                todo.append((r, w, nxt, state))
    print(f"gemini runs {waves} intent={a.intent}: {len(todo)} to send "
          f"({dict(Counter(s for *_, s in todo))})")
    if not todo:
        return
    n_tasks = len({rec["task_id"] for rec in ledger.records()})
    if n_tasks + len(todo) > a.max_total_tasks:
        raise SystemExit(f"cost cap: ledger would grow to {n_tasks + len(todo)} tasks "
                         f"(cap {a.max_total_tasks})")
    spend.guard(len(todo) * USD_PER_TASK, what=f"Gemini ({len(todo)} tasks)")
    if a.dry_run:
        print("dry run: nothing sent")
        return
    key = c.env_value("DATAFORSEO_API_KEY")
    if not key:
        raise SystemExit("no DATAFORSEO_API_KEY in the aeo-experiments .env.local")
    specs = [TaskSpec(keyword=r["text"], tag=f"{a.tag_prefix}-w{w}" + (f"-r{n}" if n else ""),
                      force_web_search=False) for r, w, n, _ in todo]
    sent = post_tasks(key, specs, platform=PLATFORM)
    ok = bad = 0
    for (r, w, n, state), sub in zip(todo, sent):
        if not sub.accepted:
            bad += 1
            print(f"  REJECTED {r['item_id']} w{w} a{n}: {sub.status_code} {sub.status_message}")
            continue
        ok += 1
        ledger.append({"task_id": sub.task_id, "tag": sub.tag, "wave": w, "item_id": r["item_id"],
                       "intent": a.intent, "platform": PLATFORM, "attempt": n,
                       "attempt_key": attempt_key(r["item_id"], w, n), "send_reason": state,
                       "keyword_sha256": hashlib.sha256(r["text"].encode()).hexdigest(),
                       "status": "submitted", "submitted_at": c.now_iso(), "cost": sub.cost})
    print(f"submitted {ok}, rejected {bad}")


def collect_once(a, ledger: Ledger, key: str) -> int:
    latest: dict[str, dict] = {}
    for r in ledger.records():
        latest.setdefault(r["task_id"], {}).update(r)
    pending = [r for r in latest.values() if r.get("status") == "submitted"]
    still = 0
    keep = ("task_id", "tag", "wave", "item_id", "intent", "platform", "attempt", "attempt_key",
            "send_reason", "keyword_sha256", "submitted_at", "cost")
    for r in pending:
        out = get_task(key, r["task_id"], platform=PLATFORM)
        base = {k: r.get(k) for k in keep}
        if out.state == "done":
            path = Path(a.out_dir).resolve() / f"w{r['wave']}" / f"{r['task_id']}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(out.result, indent=1))
            model = (out.result or {}).get("model")
            ledger.append(base | {"status": "collected", "collected_at": c.now_iso(),
                                  "model": model, "hydrogen": is_hydrogen(model),
                                  "result_path": str(path)})
            print(f"  collected {r['item_id']} w{r['wave']} a{r.get('attempt', 0)}: {model}")
        elif out.state == "failed":
            ledger.append(base | {"status": "failed",
                                  "error": f"{out.status_code} {out.status_message}"})
            print(f"  FAILED {r['item_id']} w{r['wave']}: {out.status_code}")
        else:
            still += 1
        time.sleep(POLL_SLEEP_S)
    return still


def cmd_collect(a) -> None:
    ledger = Ledger(a.ledger)
    key = c.env_value("DATAFORSEO_API_KEY")
    if not key:
        raise SystemExit("no DATAFORSEO_API_KEY in the aeo-experiments .env.local")
    while True:
        still = collect_once(a, ledger, key)
        print(f"pending: {still}")
        if not still or not a.wait:
            break
        time.sleep(a.wait)
    print(json.dumps(summary(ledger), indent=1))


def summary(ledger: Ledger) -> dict:
    att = attempts(ledger)
    by_wave: dict[int, Counter] = defaultdict(Counter)
    models: Counter = Counter()
    for (_, w), a in att.items():
        state, _, _ = resolve(a)
        by_wave[w][state] += 1
        by_wave[w]["item_runs"] += 1
        by_wave[w]["resent"] += max(a) > 0
        for r in a.values():
            if r.get("status") == "collected":
                models[str(r.get("model"))] += 1
    tot = sum(by_wave.values(), Counter())
    done = tot["accepted"] + tot["dropped"]
    first = [a.get(0) for a in att.values()]
    first_c = [r for r in first if r and r.get("status") == "collected"]
    return {"by_run": {str(w): dict(v) for w, v in sorted(by_wave.items())},
            "total": dict(tot),
            "attempts_by_model": dict(models.most_common()),
            "hydrogen_rate_first_attempt": (sum(is_hydrogen(r.get("model")) for r in first_c)
                                            / len(first_c)) if first_c else None,
            "resend_rate": tot["resent"] / tot["item_runs"] if tot["item_runs"] else None,
            "drop_rate": tot["dropped"] / done if done else None}


def cmd_status(a) -> None:
    print(json.dumps(summary(Ledger(a.ledger)), indent=1))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("submit")
    s.add_argument("--prompts", required=True)
    s.add_argument("--intent", required=True)
    s.add_argument("--waves", required=True, help="comma-separated run numbers")
    s.add_argument("--ledger", required=True)
    s.add_argument("--tag-prefix", default="aeo-exp012")
    s.add_argument("--max-total-tasks", type=int, default=40 * 6 * (1 + MAX_RESENDS))
    s.add_argument("--no-resend", action="store_true", help="send attempt 0 and retries only")
    s.add_argument("--dry-run", action="store_true")
    s.set_defaults(fn=cmd_submit)
    col = sub.add_parser("collect")
    col.add_argument("--ledger", required=True)
    col.add_argument("--out-dir", required=True)
    col.add_argument("--wait", type=int, default=0)
    col.set_defaults(fn=cmd_collect)
    st = sub.add_parser("status")
    st.add_argument("--ledger", required=True)
    st.set_defaults(fn=cmd_status)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
