"""Experiment 012 Claude collector (Batches API) for every 012 Claude arm.

A thin wrapper over experiment 009's collector (``harness/collect_anthropic.py``,
imported, never edited): the same ledger (idempotent on (arm, item, wave);
``submitted`` or ``collected`` is never sent again, ``failed`` may be retried),
the same response files (``<out-dir>/w<wave>/<arm>/<item>.json`` with every
turn and the normalized answer), the same pricing and the same pause_turn
continuation. What differs:

- the request comes from ``arms12.build_params`` (009's opus55_plain plus the
  012 edits), so Part C document arms can carry their document set;
- batch manifests go to 012's ``data/raw/<phase>/batches/`` (009's own
  collector would write them into 009's data folder);
- the spend guard is the phase-wide one (``spend.guard``: every route's ledger
  plus this call's estimate must stay under the $25 pilot cap, or the $175
  study cap with ``EXP012_PHASE=study``), on top of a per-ledger ``--max-cost``;
- Part C cache order: a document arm's runs 2+ are refused until its run 1 is
  collected, so the runs share run 1's 1-hour cache write
  (``--ignore-cache-order`` overrides).

Usage (repo root; keys from this repo's .env.local):
  H=experiments/012-source-churn-vs-shortlist/harness
  uv run python $H/collect_claude.py submit --ledger <ledger> --arms opus55_plain --waves 1,2,3
  uv run python $H/collect_claude.py collect --ledger <ledger> [--wait 60]
  uv run python $H/collect_claude.py status --ledger <ledger>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arms12  # noqa: E402
import common12 as c  # noqa: E402
import spend  # noqa: E402

ca = c.load_module(c.E09 / "harness/collect_anthropic.py", "exp009_collect_anthropic")

DEFAULT_USER_LOCATION = ca.DEFAULT_USER_LOCATION  # Pittsburgh, as 009 and 010
TAG = "aeo-exp012"
DOCSETS = c.DATA / "docsets"

for _arm, (_tot, _search) in spend.CLAUDE_PRIORS.items():
    ca.PRIOR_USD.setdefault(_arm, _tot)  # in-process only; 009's file is untouched
    ca.SEARCH_SHARE_USD.setdefault(_arm, _search)


def load_prompts(path: str) -> dict[str, dict]:
    return {r["item_id"]: r for r in c.read_csv(Path(path))}


def load_docs(item_id: str, arm: str) -> tuple[list[arms12.Doc], str]:
    path = DOCSETS / f"{item_id}.json"
    if not path.exists():
        raise SystemExit(f"no document set for {item_id}; run docsets.py first")
    d = json.loads(path.read_text())
    docs = [arms12.Doc(x["title"], x["domain"], x["text"]) for x in d["sets"][arms12.DOCSET_OF[arm]]]
    sha = c.sha256(json.dumps([[x.title, x.domain, x.text] for x in docs]))
    return docs, sha


def params_for(arm: str, row: dict, run_date: date, loc: dict | None) -> tuple[dict, str | None]:
    docs, docsha = (load_docs(row["item_id"], arm) if arm in arms12.DOC_ARMS else (None, None))
    return arms12.build_params(arm, row["text"], run_date, loc, docs), docsha


def base_record(arm: str, row: dict, wave: int, run_date: date, loc: dict | None,
                params: dict, docsha: str | None) -> dict:
    return {
        "task_id": ca.custom_id(arm, row["item_id"], wave),
        "tag": f"{TAG}-w{wave}",
        "wave": wave,
        "item_id": row["item_id"],
        "arm": arm,
        "prompt_intent": row.get("prompt_intent") or row.get("intent"),
        "category": row.get("category"),
        "model": params["model"],
        "mode": "batch",
        "keyword_sha256": hashlib.sha256(row["text"].encode()).hexdigest(),
        "submitted_at": c.now_iso(),
        "run_date": run_date.isoformat(),
        "user_location": json.dumps(loc) if (loc and arm in arms12.SEARCH_ARMS) else None,
        "web_search_version": "20250305" if arm in arms12.SEARCH_ARMS else None,
        "leak_variant": None,
        "system_sha256": None,
        "docset_sha256": docsha,
        "request_sha256": arms12.request_sha(params),
    }


def rebuild(rec, prompts: dict) -> dict:
    run_date = date.fromisoformat(rec.run_date)
    loc = json.loads(rec.user_location) if isinstance(rec.user_location, str) else None
    params, _ = params_for(rec.arm, prompts[rec.item_id], run_date, loc)
    if arms12.request_sha(params) != rec.request_sha256:
        raise SystemExit(f"{rec.task_id}: rebuilt request differs from the submitted one")
    return params


def cmd_submit(a) -> None:
    ledger = ca.SafeLedger(a.ledger)
    prompts = load_prompts(a.prompts)
    arms = [x.strip() for x in a.arms.split(",") if x.strip()]
    bad = [x for x in arms if x not in arms12.ARMS]
    if bad:
        raise SystemExit(f"unknown arms {bad}; 012 arms are {arms12.ARMS}")
    items = [i.strip() for i in a.items.split(",")] if a.items else list(prompts)
    waves = [int(w) for w in a.waves.split(",")]
    done = ca.done_keys(ledger)
    df = ca.latest(ledger)
    collected = set() if df.empty else {
        (r.arm, r.item_id, int(r.wave)) for r in df[df["status"] == "collected"].itertuples()}
    todo = []
    for arm in arms:
        for item in items:
            for w in waves:
                if (arm, item, w) in done:
                    continue
                if (arm in arms12.DOC_ARMS and w > 1 and (arm, item, 1) not in collected
                        and not a.ignore_cache_order):
                    print(f"  hold {arm} {item} w{w}: run 1 not collected yet (cache order)")
                    continue
                todo.append((arm, prompts[item], w))
    print(f"{len(todo)} calls to submit")
    if not todo:
        return
    # wave-aware: Part C document runs 2+ read run 1's cache (spend.DOC_CACHED_PRIOR)
    est = sum(spend.claude_batch_prior(arm, w) for arm, _, w in todo)
    spent, pend = ca.ledger_spend(ledger)
    if spent + pend + est > a.max_cost:
        raise SystemExit(f"refusing: ledger ${spent + pend:.2f} + estimate ${est:.2f} "
                         f"> --max-cost ${a.max_cost:.2f}")
    spend.guard(est, what=f"Claude batch ({len(todo)} calls)")
    run_date = date.fromisoformat(a.run_date) if a.run_date else date.today()
    loc = ca.parse_user_location(a.user_location)
    requests, bases = [], []
    for arm, row, w in todo:
        params, docsha = params_for(arm, row, run_date, loc)
        base = base_record(arm, row, w, run_date, loc, params, docsha)
        requests.append({"custom_id": base["task_id"], "params": params})
        bases.append(base)
    if a.dry_run:
        print("dry run: nothing sent")
        return
    client = ca.make_client(str(c.ENV_FILE))
    batch = client.messages.batches.create(requests=requests)
    manifest = c.DATA / "batches" / f"{batch.id}.json"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps({"batch_id": batch.id, "created_at": c.now_iso(),
                                    "ledger": str(a.ledger),
                                    "custom_ids": [b["task_id"] for b in bases]}, indent=1))
    for base in bases:
        ledger.append(base | {"status": "submitted", "batch_id": batch.id})
    print(f"submitted batch {batch.id} with {len(requests)} requests")


KEEP = ("task_id", "tag", "wave", "item_id", "arm", "prompt_intent", "category", "model",
        "mode", "keyword_sha256", "submitted_at", "run_date", "user_location",
        "web_search_version", "leak_variant", "system_sha256", "batch_id", "docset_sha256",
        "request_sha256")


def _clean(v):
    return None if isinstance(v, float) and v != v else v


def collect_once(a, client, prompts) -> int:
    ledger = ca.SafeLedger(a.ledger)
    batches = ca.pending_batches(ledger)
    out_dir = Path(a.out_dir)
    still = 0
    for bid, recs in batches.items():
        b = client.messages.batches.retrieve(bid)
        if b.processing_status != "ended":
            print(f"{bid}: {b.processing_status} ({b.request_counts.succeeded} done)")
            still += len(recs)
            continue
        by_id = {r.task_id: r for r in recs}
        n_ok = n_bad = 0
        for result in client.messages.batches.results(bid):
            rec = by_id.get(result.custom_id)
            if rec is None:
                continue
            base = {k: _clean(getattr(rec, k, None)) for k in KEEP}
            base["wave"] = int(base["wave"])
            if result.result.type != "succeeded":
                err = getattr(getattr(result.result, "error", None), "error", None)
                ledger.append(base | {"status": "failed",
                                      "error": f"batch {result.result.type}: {err}"[:400]})
                n_bad += 1
                continue
            msg = result.result.message
            params = rebuild(rec, prompts)
            turns, sources = [msg], ["batch"]
            if msg.stop_reason == "pause_turn":
                more, _ = ca.continue_paused(client, params, msg)
                turns += more
                sources += ["realtime"] * len(more)
            ca.record_result(ledger, out_dir, base, params, turns, sources, None,
                             extra={"paused_in_batch": msg.stop_reason == "pause_turn"})
            n_ok += 1
        print(f"{bid}: collected {n_ok}, failed {n_bad}")
    return still


def cmd_collect(a) -> None:
    prompts = load_prompts(a.prompts)
    client = ca.make_client(str(c.ENV_FILE))
    while True:
        still = collect_once(a, client, prompts)
        if not still or not a.wait:
            break
        time.sleep(a.wait)
    ca.spend_by_arm(ca.SafeLedger(a.ledger))


def cmd_status(a) -> None:
    ledger = ca.SafeLedger(a.ledger)
    ca.spend_by_arm(ledger)


def main() -> None:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--ledger", required=True)
    common.add_argument("--prompts", default=str(c.PILOT_PROMPTS) if c.PHASE == "pilot" else None,
                        required=c.PHASE != "pilot")
    common.add_argument("--out-dir", default=str(c.DATA / "responses_claude"))
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("submit", parents=[common])
    s.add_argument("--arms", required=True)
    s.add_argument("--waves", required=True, help="comma-separated run numbers")
    s.add_argument("--items", default=None)
    s.add_argument("--run-date", default=None)
    s.add_argument("--user-location", default=DEFAULT_USER_LOCATION)
    s.add_argument("--max-cost", type=float, default=15.0)
    s.add_argument("--ignore-cache-order", action="store_true")
    s.add_argument("--dry-run", action="store_true")
    s.set_defaults(fn=cmd_submit)
    col = sub.add_parser("collect", parents=[common])
    col.add_argument("--wait", type=int, default=0)
    col.set_defaults(fn=cmd_collect)
    sub.add_parser("status", parents=[common]).set_defaults(fn=cmd_status)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
