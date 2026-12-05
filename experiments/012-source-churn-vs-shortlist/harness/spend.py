"""Experiment 012 spend: every route's ledger in one table, and the guard.

Pilot cap (Jim, 2026-12-01): $25 across Anthropic + OpenAI + DataForSEO + the
judge (+ the b2b_new generator), and 500 Firecrawl credits. Study
(``EXP012_PHASE=study``, ``data/raw/study``): the spec's $175 hard cap and
10,000 Firecrawl credits, over the study ledgers only. Every 012
collector calls :func:`guard` with its estimate before it sends anything, and
the guard refuses when ledger spend (collected cost, plus a prior for calls
still pending in a batch) plus the estimate would cross the cap.

Prices:
- Claude: ``aeo_research.pricing`` per response (batch halves tokens; cache
  multipliers stack; $0.01 per search), recorded in each ledger row.
- OpenAI ``gpt-5.6-terra`` (Responses API, standard tier, per 1M tokens):
  input $2.00, cached input $0.20, output $12.00; web search $10 per 1,000
  calls, search content tokens billed as input (OpenAI pricing page,
  2026-12-01). Recorded per row by collect_openai.py.
- Judge ``gpt-6-luna``: input $0.10, cached $0.01, output $0.50 per 1M.
- DataForSEO: the ``cost`` task_post returns, per task.

Usage: uv run python experiments/012-source-churn-vs-shortlist/harness/spend.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common12 as c  # noqa: E402

#: Claude priors, (realtime USD per call, web-search share); batch halves the
#: token share (009's rule). Used for the guard's estimate and pending calls.
CLAUDE_PRIORS = {
    "opus55_plain": (0.30, 0.05),  # 009's prior
    "opus55_nosearch": (0.08, 0.0),
    "c_none": (0.08, 0.0),
    # Measured in the pilot's run 1 (2026-12-01): a cold 1-hour write of
    # 40k-52k document tokens plus output cost $0.18-0.25 per batch call. A
    # cache write costs more than uncached input, so $0.25 batch (0.50
    # realtime) bounds a call whose cache missed. (Was 0.60 before measuring.)
    # At the study's 12,000-token cap a set is about 97k tokens (pilot report
    # section 6), twice the pilot's, so the prior doubles: $0.50 batch bounds a
    # cold write (2026-12-01, cap decision).
    "c_set_a": (1.00, 0.0),
    "c_set_b": (1.00, 0.0),
    "c_set_a_redacted": (1.00, 0.0),
    "c_set_a_nameonly": (1.00, 0.0),
}
OPENAI_PRICES = {"gpt-5.6-terra": {"input": 2.00, "cached": 0.20, "output": 12.00}}
OPENAI_SEARCH_USD = 0.01
JUDGE_PRICES = {"gpt-6-luna": {"input": 0.10, "cached": 0.01, "output": 0.50},
                "gpt-5.6-luna": {"input": 0.20, "cached": 0.02, "output": 1.20}}

FIRECRAWL_LEDGER = c.DATA / "firecrawl_ledger.jsonl"
JUDGED = c.DATA / f"judged_{c.PHASE}.jsonl"


#: Part C document arms, runs 2+: they read run 1's 1-hour cache. Measured in the
#: pilot at $0.033 per batch call (47.5k cached tokens); at the 12,000 cap a set is
#: about twice as long, and output dominates, so $0.10 batch is a safe bound.
DOC_CACHED_PRIOR = (0.20, 0.0)


def claude_batch_prior(arm: str, wave: int = 1) -> float:
    if wave > 1 and arm.startswith("c_set"):
        total, search = DOC_CACHED_PRIOR
    else:
        total, search = CLAUDE_PRIORS.get(arm, (0.60, 0.05))
    return (total - search) * 0.5 + search


def openai_cost(model: str, usage: dict, n_search_calls: int) -> dict:
    p = OPENAI_PRICES.get(model) or OPENAI_PRICES["gpt-5.6-terra"]
    inp = int(usage.get("input_tokens") or 0)
    cached = int((usage.get("input_tokens_details") or {}).get("cached_tokens") or 0)
    out = int(usage.get("output_tokens") or 0)
    tok = ((inp - cached) * p["input"] + cached * p["cached"] + out * p["output"]) / 1e6
    srch = n_search_calls * OPENAI_SEARCH_USD
    return {"tokens": round(tok, 6), "web_search": round(srch, 6), "total": round(tok + srch, 6)}


def judge_cost(model: str, usage: dict | None) -> float:
    if not usage:
        return 0.0
    p = JUDGE_PRICES.get(model) or JUDGE_PRICES["gpt-6-luna"]
    inp = int(usage.get("inputTokens") or 0)
    cached = int(usage.get("cachedInputTokens") or 0)
    out = int(usage.get("outputTokens") or 0)
    return ((inp - cached) * p["input"] + cached * p["cached"] + out * p["output"]) / 1e6


def by_route() -> dict[str, dict]:
    """route -> {usd, pending, calls}."""
    out: dict[str, dict] = {}

    def add(route, usd=0.0, pending=0.0, calls=0):
        r = out.setdefault(route, {"usd": 0.0, "pending": 0.0, "calls": 0})
        r["usd"] += usd
        r["pending"] += pending
        r["calls"] += calls

    for path in sorted(c.DATA.glob("ledger_claude_*.jsonl")):
        route = "anthropic:" + path.stem.removeprefix("ledger_claude_")
        for r in c.latest_records(path).values():
            if r.get("status") == "collected":
                add(route, float(r.get("cost_usd") or 0), calls=1)
            elif r.get("status") == "submitted":
                add(route, pending=claude_batch_prior(r["arm"], int(r.get("wave") or 1)))
    for path in sorted(c.DATA.glob("ledger_openai*.jsonl")):
        for r in c.latest_records(path).values():
            if r.get("status") == "collected":
                add(f"openai:{r['arm']}", float(r.get("cost_usd") or 0), calls=1)
    for plat in ("chatgpt", "gemini"):
        # pilot: ledger_<plat>.jsonl; study: ledger_<plat>_<panel>.jsonl (Gemini
        # resends are separate tasks, so each one's cost counts)
        for path in sorted(c.DATA.glob(f"ledger_{plat}*.jsonl")):
            for r in c.latest_records(path).values():
                add(f"dataforseo:{plat}", float(r.get("cost") or 0),
                    calls=int(r.get("status") == "collected"))
    for r in c.read_jsonl(JUDGED):
        add("judge", judge_cost(r.get("model") or "gpt-6-luna", r.get("usage")),
            calls=int(bool(r.get("ok"))))
    # Run 0 (deviation 2): the stalled first attempt, archived but still spent.
    if c.PHASE == "study":
        for f in sorted((c.RAW / "run0_20261201").glob("ledger_*.jsonl")):
            usd = sum(float(r.get("cost_usd") or r.get("cost") or 0) for r in c.read_jsonl(f))
            add("run0_archive", usd, calls=0)
    gen = c.RAW / "generator" / "b2b_new_run.json"
    if gen.exists() and c.PHASE == "pilot":
        add("anthropic:b2b_new_generator", float(json.loads(gen.read_text())["cost_usd"]),
            calls=1)
    return out


def total_usd() -> float:
    return sum(r["usd"] + r["pending"] for r in by_route().values())


def firecrawl_credits() -> int:
    return sum(int(r.get("credits") or 0) for r in c.read_jsonl(FIRECRAWL_LEDGER))


def guard(estimate: float, what: str = "", cap: float = c.USD_CAP) -> None:
    now = total_usd()
    print(f"{c.PHASE} spend guard: ${now:.2f} so far + ${estimate:.2f} for {what} "
          f"= ${now + estimate:.2f} (cap ${cap:.2f})")
    if now + estimate > cap:
        if c.PHASE == "study":
            # Budget, not a study construct (Jim, 2026-12-05): never pause the study for it.
            print(f"NOTE: the study budget of ${cap:.2f} is exceeded; continuing")
            return
        raise SystemExit(f"refusing: the {c.PHASE} cap of ${cap:.2f} would be crossed")


def main() -> None:
    routes = by_route()
    print(f"{'route':40} {'calls':>6} {'usd':>9} {'pending':>8}")
    for k, r in sorted(routes.items()):
        print(f"{k:40} {r['calls']:>6} {r['usd']:>9.4f} {r['pending']:>8.2f}")
    print(f"{'TOTAL':40} {sum(r['calls'] for r in routes.values()):>6} "
          f"{sum(r['usd'] for r in routes.values()):>9.4f} "
          f"{sum(r['pending'] for r in routes.values()):>8.2f}")
    print(f"phase {c.PHASE}; firecrawl credits: {firecrawl_credits()} (cap {c.FIRECRAWL_CAP})")


if __name__ == "__main__":
    main()
