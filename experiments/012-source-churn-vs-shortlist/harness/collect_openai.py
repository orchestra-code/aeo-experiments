"""Experiment 012 Part B, OpenAI API: search on and search off.

The request is experiment 008's (``harness/collect_openai.py``: Responses API,
``tools: [{"type": "web_search"}]``, ``input`` = the raw prompt,
``include: ["web_search_call.action.sources"]``), on the model the
production ChatGPT pin names today. Checked 2026-12-01 at spyglasses
``origin/main`` bb89c11a9, ``packages/core/src/config/llm-platforms.ts``:
``openai.model = "gpt-5.6-terra"`` (the same pin 008 used). ``--check-pin``
re-reads it from the spyglasses repo (``git show origin/main:...``, read-only).

| arm             | request                                                        |
|-----------------|----------------------------------------------------------------|
| openai_search   | 008's body, unchanged                                          |
| openai_nosearch | 008's body without ``tools`` and without ``include`` (the      |
|                 | include asks for web_search_call sources, so it goes with the  |
|                 | tool)                                                          |

No reasoning effort, temperature or instructions are sent (008 sent none).
Realtime calls (the Responses API has no batch discount for web search).
Ledger-driven and idempotent on (arm, item, wave), prompt text never in the
ledger. Cost per call from the response ``usage`` and the count of
``web_search_call`` items (spend.openai_cost); the phase-wide guard runs
before any call.

Usage (repo root):
  uv run python experiments/012-source-churn-vs-shortlist/harness/collect_openai.py \
      --arms openai_search,openai_nosearch --waves 1,2,3
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common12 as c  # noqa: E402
import spend  # noqa: E402

MODEL = "gpt-5.6-terra"  # spyglasses origin/main llm-platforms.ts, checked 2026-12-01
PIN_SOURCE = "packages/core/src/config/llm-platforms.ts"
SPYGLASSES = c.REPO.parent / "spyglasses"
ARMS = ("openai_search", "openai_nosearch")
LEDGER = c.DATA / "ledger_openai.jsonl"  # data/raw/<phase>/ (EXP012_PHASE)
OUT = c.DATA / "responses_openai"
PRIOR_USD = {"openai_search": 0.08, "openai_nosearch": 0.04}
CONCURRENCY = 4
RETRIES = 3
BACKOFF_S = 8.0
_lock = threading.Lock()


def check_pin() -> str:
    src = subprocess.run(["git", "-C", str(SPYGLASSES), "show", f"origin/main:{PIN_SOURCE}"],
                         capture_output=True, text=True, check=True).stdout
    seg = src[src.index("openai: {"):]
    model = seg.split('model: "', 1)[1].split('"', 1)[0]
    return model


def body_for(arm: str, text: str) -> dict:
    body = {"model": MODEL, "tools": [{"type": "web_search"}], "input": text,
            "include": ["web_search_call.action.sources"]}
    if arm == "openai_nosearch":
        body.pop("tools")
        body.pop("include")
    return body


def post(key: str, body: dict) -> dict:
    last: Exception | None = None
    for attempt in range(RETRIES):
        req = urllib.request.Request(
            "https://api.openai.com/v1/responses", data=json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            method="POST")
        try:
            with urllib.request.urlopen(req, timeout=300) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:300]
            if e.code < 500 and e.code != 429:
                raise RuntimeError(f"HTTP {e.code}: {detail}") from e
            last = e
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = e
        time.sleep(BACKOFF_S * (attempt + 1))
    raise RuntimeError(f"gave up after {RETRIES} attempts: {last}")


def normalize(payload: dict) -> dict:
    """Answer text, cited URLs (url_citation), retrieved URLs (action.sources)."""
    answer, cited, retrieved, queries = [], [], [], []
    actions: dict[str, int] = {}
    for item in payload.get("output") or []:
        if item.get("type") == "web_search_call":
            act = item.get("action") or {}
            kind = act.get("type") or "unknown"
            actions[kind] = actions.get(kind, 0) + 1
            if act.get("query"):
                queries.append(act["query"])
            queries += [q for q in act.get("queries") or [] if q]
            retrieved += [s.get("url") for s in act.get("sources") or [] if s.get("url")]
            if kind == "open_page" and act.get("url"):
                retrieved.append(act["url"])
        elif item.get("type") == "message":
            for part in item.get("content") or []:
                if part.get("type") == "output_text":
                    answer.append(part.get("text") or "")
                    cited += [a.get("url") for a in part.get("annotations") or []
                              if a.get("type") == "url_citation" and a.get("url")]

    def uniq(xs):
        seen, out = set(), []
        for x in xs:
            if x not in seen:
                seen.add(x)
                out.append(x)
        return out

    return {"answer_text": "".join(answer), "cited_urls": uniq(cited),
            "evaluated_urls": uniq(retrieved), "search_queries": queries,
            "n_search_calls": sum(actions.values()), "search_actions": actions,
            "model": payload.get("model"), "status": payload.get("status"),
            "reasoning": payload.get("reasoning")}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--arms", default=",".join(ARMS))
    ap.add_argument("--waves", default="1,2,3")
    ap.add_argument("--prompts", default=str(c.PILOT_PROMPTS) if c.PHASE == "pilot" else None,
                    required=c.PHASE != "pilot")
    ap.add_argument("--items", default=None)
    ap.add_argument("--max-cost", type=float, default=5.0, help="cap on this ledger's spend")
    ap.add_argument("--check-pin", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    if a.check_pin:
        pinned = check_pin()
        print(f"spyglasses origin/main ChatGPT pin: {pinned}")
        if pinned != MODEL:
            raise SystemExit(f"pin moved: {pinned} != {MODEL}; update MODEL deliberately")
    arms = [x.strip() for x in a.arms.split(",")]
    if set(arms) - set(ARMS):
        raise SystemExit(f"unknown arms {set(arms) - set(ARMS)}")
    prompts = {r["item_id"]: r for r in c.read_csv(Path(a.prompts))}
    items = a.items.split(",") if a.items else list(prompts)
    waves = [int(w) for w in a.waves.split(",")]
    recs = c.latest_records(LEDGER)
    live = {(r["arm"], r["item_id"], int(r["wave"])) for r in recs.values()
            if r.get("status") in ("submitted", "collected")}
    todo = [(arm, prompts[i], w) for w in waves for arm in arms for i in items
            if (arm, i, w) not in live]
    print(f"{len(todo)} calls to make, {len(arms) * len(items) * len(waves) - len(todo)} done")
    if not todo:
        return
    spent = sum(float(r.get("cost_usd") or 0) for r in recs.values())
    est = sum(PRIOR_USD[arm] for arm, _, _ in todo)
    if spent + est > a.max_cost:
        raise SystemExit(f"refusing: ledger ${spent:.2f} + estimate ${est:.2f} > ${a.max_cost}")
    spend.guard(est, what=f"OpenAI ({len(todo)} calls)")
    if a.dry_run:
        return
    key = c.env_value("OPENAI_API_KEY")
    if not key:
        raise SystemExit("no OPENAI_API_KEY in the aeo-experiments .env.local")

    def work(job) -> None:
        arm, row, w = job
        body = body_for(arm, row["text"])
        base = {"task_id": f"{arm}__{row['item_id']}__w{w}", "arm": arm,
                "item_id": row["item_id"], "wave": w, "category": row.get("category"),
                "prompt_intent": row.get("prompt_intent") or row.get("intent"),
                "model_requested": MODEL, "tools": [t["type"] for t in body.get("tools", [])],
                "keyword_sha256": hashlib.sha256(row["text"].encode()).hexdigest(),
                "submitted_at": c.now_iso()}
        t0 = time.time()
        try:
            payload = post(key, body)
        except Exception as e:  # noqa: BLE001 (recorded, not fatal)
            with _lock:
                c.append_jsonl(LEDGER, base | {"status": "failed", "error": str(e)[:300]})
            print(f"  FAILED {arm} {row['item_id']} w{w}: {str(e)[:200]}")
            return
        norm = normalize(payload)
        cost = spend.openai_cost(payload.get("model") or MODEL, payload.get("usage") or {},
                                 norm["n_search_calls"])
        path = OUT / f"w{w}" / arm / f"{row['item_id']}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"request_meta": {k: v for k, v in body.items() if k != "input"},
                                    "response": payload, "normalized": norm, "cost": cost},
                                   indent=1, ensure_ascii=False))
        usage = payload.get("usage") or {}
        with _lock:
            c.append_jsonl(LEDGER, base | {
                "status": "collected", "collected_at": c.now_iso(), "model": norm["model"],
                "response_status": norm["status"], "usage": usage,
                "n_search_calls": norm["n_search_calls"], "search_actions": norm["search_actions"],
                "n_cited": len(norm["cited_urls"]), "n_evaluated": len(norm["evaluated_urls"]),
                "answer_chars": len(norm["answer_text"]), "cost_usd": cost["total"],
                "cost_breakdown": cost, "elapsed_s": round(time.time() - t0, 1),
                "result_path": str(path)})
        print(f"  {arm:16} {row['item_id']} w{w} searches={norm['n_search_calls']} "
              f"cited={len(norm['cited_urls'])} retrieved={len(norm['evaluated_urls'])} "
              f"${cost['total']:.4f}")

    with cf.ThreadPoolExecutor(max_workers=CONCURRENCY) as pool:
        list(pool.map(work, todo))
    recs = c.latest_records(LEDGER)
    print(f"ledger spend ${sum(float(r.get('cost_usd') or 0) for r in recs.values()):.4f}")


if __name__ == "__main__":
    main()
