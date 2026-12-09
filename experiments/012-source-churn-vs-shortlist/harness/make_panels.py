"""Experiment 012: the pilot selection and the two confirmatory panels.

Subcommands (all write only under the gitignored ``data/raw/``):

- ``pilot``: 5 prompts from experiment 009's panel, seed 20261201, five
  different categories, both intents. Writes ``pilot/pilot_items.json`` (item
  ids only) and ``pilot/prompts_pilot.csv`` (010's ``prompts_b2b.csv`` shape:
  ``item_id, intent=b2b, text, category, prompt_intent``, so the DataForSEO
  CLI and 009's request builder take it unchanged). These are exploration-era
  prompts, already excluded from the confirmatory test.
- ``b2b-new``: 40 new prompts with 009's generator logic (``make_prompts``:
  same 20 categories x 2 intents, same system prompt, briefs, validation and
  retry rule, ``claude-haiku-4-5``). Only the shortlist company profiles are
  new: drawn by the study seed (20261103) from 009's size and industry lists,
  never 009's own (size, industry) pair for that category. Item ids
  ``b2bn_01..40``. Then a duplicate check against 009's 40 (and within the new
  40) on normalized text: exact match, token Jaccard >= 0.6, or difflib ratio
  >= 0.85 fails. Failing items are regenerated (up to 3 rounds). Writes
  ``prompts_b2b_new.csv`` and ``generator/b2b_new_run.json``.
- ``consumer``: 40 human headphone prompts from 002's panel (``is_dup`` False)
  that 012's exploration did NOT read (explore.py's rule over 010's Stage 1
  answer frame; redraw approved by Jim 2026-12-01), ranked by
  sha256(seed:item_id) with the study seed, first 40 (all eligible if fewer).
  Writes ``prompts_consumer.csv`` (the first draw is kept as
  ``prompts_consumer_v0.csv``) and ``generator/consumer_draw.json``.

Usage (repo root):
  uv run python experiments/012-source-churn-vs-shortlist/harness/make_panels.py pilot
  uv run python .../make_panels.py b2b-new
  uv run python .../make_panels.py consumer
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common12 as c  # noqa: E402

NEW_CSV = c.RAW / "prompts_b2b_new.csv"
NEW_LOG = c.RAW / "generator" / "b2b_new_run.json"
CONSUMER_CSV = c.RAW / "prompts_consumer.csv"
CONSUMER_V0 = c.RAW / "prompts_consumer_v0.csv"
CONSUMER_LOG = c.RAW / "generator" / "consumer_draw.json"
CONSUMER_N = 40
DUP_JACCARD = 0.6
DUP_RATIO = 0.85
MAX_ROUNDS = 3


# ------------------------------------------------------------------ pilot


def select_pilot(prompts: list[dict], seed: int = c.PILOT_SEED, n: int = c.PILOT_N) -> list[str]:
    """n categories by seeded rank; intents alternate in a seeded order."""
    cats = sorted({p["category"] for p in prompts}, key=lambda x: c.rank_key(seed, x))[:n]
    intents = sorted({p["intent"] for p in prompts}, key=lambda x: c.rank_key(seed, "intent:" + x))
    by = {(p["category"], p["intent"]): p["item_id"] for p in prompts}
    return [by[(cat, intents[i % len(intents)])] for i, cat in enumerate(cats)]


def cmd_pilot(_a) -> None:
    prompts = c.read_csv(c.E09 / "data/raw/prompts.csv")
    items = select_pilot(prompts)
    rows = {p["item_id"]: p for p in prompts}
    c.PILOT.mkdir(parents=True, exist_ok=True)
    c.PILOT_ITEMS.write_text(json.dumps({
        "seed": c.PILOT_SEED, "source": "experiment 009 data/raw/prompts.csv",
        "rule": "5 categories by sha256(seed:category); intents alternate in sha256 order",
        "items": items,
        "categories": [rows[i]["category"] for i in items],
        "intents": [rows[i]["intent"] for i in items],
    }, indent=1))
    c.write_csv(c.PILOT_PROMPTS, [
        {"item_id": i, "intent": "b2b", "text": rows[i]["text"], "category": rows[i]["category"],
         "prompt_intent": rows[i]["intent"]} for i in items],
        ["item_id", "intent", "text", "category", "prompt_intent"])
    print(f"pilot items: {items}")


# ------------------------------------------------------------------ b2b_new


def norm_text(t: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", t.lower()))


def near_dup(a: str, b: str) -> tuple[bool, float, float]:
    na, nb = norm_text(a), norm_text(b)
    ta, tb = set(na.split()), set(nb.split())
    jac = len(ta & tb) / len(ta | tb) if ta | tb else 1.0
    ratio = difflib.SequenceMatcher(None, na, nb).ratio()
    return (na == nb or jac >= DUP_JACCARD or ratio >= DUP_RATIO), jac, ratio


def dup_problems(new: list[dict], old: list[dict]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for i, r in enumerate(new):
        for o in old:
            hit, jac, ratio = near_dup(r["text"], o["text"])
            if hit:
                out.setdefault(r["item_id"], []).append(
                    f"near-dup of 009 {o['item_id']} (jaccard {jac:.2f}, ratio {ratio:.2f})")
        for s in new[:i]:
            hit, jac, ratio = near_dup(r["text"], s["text"])
            if hit:
                out.setdefault(r["item_id"], []).append(
                    f"near-dup of {s['item_id']} (jaccard {jac:.2f}, ratio {ratio:.2f})")
    return out


def new_plan(mp) -> list[dict]:
    """009's item plan with new ids and seeded profiles that differ from 009's."""
    plan = []
    for row in mp.item_plan():
        new = dict(row)
        n = int(row["item_id"].split("_")[1])
        new["item_id"] = f"b2bn_{n:02d}"
        if row["intent"] == "shortlist":
            options = [(s, ind) for s in mp.SIZES for ind in mp.INDUSTRIES
                       if (s, ind) != (row["size"], row["industry"])]
            s, ind = min(options, key=lambda o: c.rank_key(c.STUDY_SEED,
                                                           f"{row['category']}|{o[0]}|{o[1]}"))
            new["size"], new["industry"] = s, ind
        plan.append(new)
    return plan


def cmd_b2b_new(a) -> None:
    mp = c.load_module(c.E09 / "harness/make_prompts.py", "exp009_make_prompts")
    from anthropic_client import make_client  # 009's client; key from the aeo .env.local

    if NEW_CSV.exists() and not a.force:
        raise SystemExit(f"{NEW_CSV} exists; pass --force to regenerate")
    old = c.read_csv(c.E09 / "data/raw/prompts.csv")
    plan = new_plan(mp)
    client = make_client(str(c.ENV_FILE))
    started = c.now_iso()
    results, log, failures, spent = mp.run_items(client, plan)
    rounds = []
    for rnd in range(1, MAX_ROUNDS + 1):
        dups = dup_problems(results, old)
        rounds.append({"round": rnd, "duplicates": dups})
        if not dups:
            break
        redo = [p for p in plan if p["item_id"] in dups]
        print(f"round {rnd}: regenerating {sorted(dups)}")
        more, more_log, more_fail, more_spent = mp.run_items(client, redo)
        spent += more_spent
        log += more_log
        failures += more_fail
        fresh = {r["item_id"]: r for r in more}
        results = [fresh.get(r["item_id"], r) for r in results]
    final_dups = dup_problems(results, old)
    NEW_LOG.parent.mkdir(parents=True, exist_ok=True)
    NEW_LOG.write_text(json.dumps({
        "model": mp.MODEL, "started_at": started, "finished_at": c.now_iso(),
        "generator": "experiment 009 harness/make_prompts.py (imported, unchanged)",
        "profile_seed": c.STUDY_SEED, "dup_rule": {"jaccard": DUP_JACCARD, "ratio": DUP_RATIO},
        "cost_usd": round(spent, 4), "failures": failures, "dup_rounds": rounds,
        "final_duplicates": final_dups,
        "plan": [{k: p[k] for k in ("item_id", "category", "intent", "size", "industry")}
                 for p in plan],
        "items": log,
    }, indent=1))
    c.write_csv(NEW_CSV, results, ["item_id", "category", "intent", "text"])
    print(f"{len(results)} prompts -> {NEW_CSV.relative_to(c.REPO)}; spend ${spent:.4f}; "
          f"failures {failures}; remaining duplicates {sorted(final_dups)}")
    if failures or final_dups:
        raise SystemExit(1)


# ------------------------------------------------------------------ consumer


def exploration_consumer_items() -> set[str]:
    """Headphone prompts 012's exploration read (exploration/explore.py, same rule).

    explore.py keeps a ``chatgpt_consumer`` row of 010's Stage 1 answer frame
    (``data/interim/stage1_answers.jsonl``) when it is usable (010's
    ``usable``: judged, not empty, not a refusal) and a 002/003/005
    ``responses.csv`` row (arm ``hum``) exists for (study, item, wave).
    """
    import csv

    cm = c.load_module(c.E10 / "pipeline/common.py", "exp010_common")
    have = set()
    for exp in ("002-prompt-consistency", "003-synthetic-prompt-coverage",
                "005-subintent-matched-panels"):
        csv.field_size_limit(sys.maxsize)
        with (c.EXPERIMENTS / exp / "data/interim/responses.csv").open(newline="") as fh:
            for r in csv.DictReader(fh):
                if (r.get("arm") or "hum") == "hum" and r["intent"] == "headphones":
                    have.add((exp[:3], r["item_id"], int(r["wave"])))
    used = set()
    for a in cm.read_jsonl(c.E10 / "data/interim/stage1_answers.jsonl"):
        if (a["dataset"] == "chatgpt_consumer" and cm.usable(a)
                and (a["source_exp"], a["item_id"], int(a["wave"])) in have):
            used.add(a["item_id"])
    return used


def draw_consumer(rows: list[dict], exclude: set[str], n: int = CONSUMER_N,
                  seed: int = c.STUDY_SEED) -> list[dict]:
    """Seeded draw of n prompts (all eligible if fewer), sorted by item id."""
    eligible = [r for r in rows if r["item_id"] not in exclude]
    pick = sorted(eligible, key=lambda r: c.rank_key(seed, r["item_id"]))[:n]
    return sorted(pick, key=lambda r: r["item_id"])


def cmd_consumer(_a) -> None:
    """Redraw (Jim, 2026-12-01): only prompts 012's exploration did not use.

    The first draw (29 of 40 used in exploration) is kept as
    ``prompts_consumer_v0.csv``.
    """
    rows = [r for r in c.read_csv(c.E02 / "data/raw/prompts.csv")
            if r["intent"] == "headphones" and r.get("is_dup", "False") != "True"]
    used = exploration_consumer_items()
    pick = draw_consumer(rows, used)
    n_eligible = sum(r["item_id"] not in used for r in rows)
    if CONSUMER_CSV.exists() and not CONSUMER_V0.exists():
        CONSUMER_CSV.rename(CONSUMER_V0)
        print(f"kept the first draw as {CONSUMER_V0.relative_to(c.REPO)}")
    c.write_csv(CONSUMER_CSV, [{"item_id": r["item_id"], "category": "headphones",
                                "intent": "headphones", "text": r["text"]} for r in pick],
                ["item_id", "category", "intent", "text"])
    split = {r["item_id"]: r["split"] for r in c.read_csv(c.E10 / "split.csv")
             if r["dataset"] == "chatgpt_consumer"}
    in_010_explore = sum(split.get(r["item_id"]) == "explore" for r in pick)
    log = {"seed": c.STUDY_SEED, "drawn_at": c.now_iso(),
           "rule": "002 headphone prompts, is_dup False, not in 012's exploration panel; "
                   "first n by sha256(seed:item_id)",
           "non_duplicate": len(rows), "used_in_012_exploration": len(used),
           "eligible": n_eligible, "drawn": len(pick),
           "drawn_in_010_exploration_split": in_010_explore,
           "items": [r["item_id"] for r in pick]}
    CONSUMER_LOG.parent.mkdir(parents=True, exist_ok=True)
    CONSUMER_LOG.write_text(json.dumps(log, indent=1))
    print(f"consumer: {len(pick)} drawn of {n_eligible} eligible ({len(rows)} non-duplicate "
          f"headphone prompts, {len(used)} used in 012's exploration); {in_010_explore} of the "
          f"drawn are in 010's exploration split -> {CONSUMER_CSV.relative_to(c.REPO)}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("pilot").set_defaults(fn=cmd_pilot)
    b = sub.add_parser("b2b-new")
    b.add_argument("--force", action="store_true")
    b.set_defaults(fn=cmd_b2b_new)
    sub.add_parser("consumer").set_defaults(fn=cmd_consumer)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
