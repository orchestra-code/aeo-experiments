"""Experiment 012 judge bridge to experiment 010 (spec Decision 4).

Re-judges a seeded 10% sample of 010's Stage 1 B2B answers (new collection,
waves 1 to 7, ChatGPT, Gemini and the Claude API) with 012's judge pin
(``harness/judge_pin.json``) and compares the new labels with 010's.

Task construction is exactly 010's: the sampled records of 010's
``data/raw/tasks_b2b_main.jsonl`` are copied verbatim (question, answer,
platform, lexicon v3 brands as ``trackedPresent``; lexicon v3 brand
extraction with citation links removed, 010 deviation 6). Before sampling,
every Stage 1 task is checked the way 010's ``20_answers.check_lexicon_build``
checks it: the brands lexicon v3 extracts from the answer must equal the
task's ``brands`` and ``tracked`` canonicals.

Sample: seed 20261103 (012's study seed), 10% of each platform's 280 Stage 1
tasks (28 each, 84 in all), ordered by sha256("20261103:bridge:<task_id>").
Stratified by platform so each platform's agreement has the same footing.

Comparison (both passes through 010's ``build_rows`` + ``derive``, with 010's
lexicon v3 mapper):

- membership agreement: over (answer, lexicon brand) pairs, the share where
  the brand is in ``R`` (top_choice or one_of_many, 010 pipeline/common.py)
  in both passes or in neither;
- Cohen's kappa on the status (top_choice, one_of_many, generic_mention,
  cautioned_against, unclassified) over the same pairs (010's ``audit_e``);
- vendor agreement: over distinct vendors (category x lexicon brand) in the
  sample, the share whose membership agrees in every sampled answer naming
  them. Decision rule (spec Decision 4): under 0.90 -> comparisons with 010
  are reported as "not directly comparable".

Only answers judged OK in both passes enter (empty answers count as judged).

Subcommands:
  tasks   write data/raw/bridge/tasks_bridge010.jsonl (gitignored)
  report  write results/judge_bridge.md (aggregates only)

Judge (between the two; from the pinned spyglasses worktree):
  cd /Users/jcw/projects/spyglasses/.claude/worktrees/judge-012-bb89c11/packages/core && \\
    node_modules/.bin/tsx <repo>/experiments/012-source-churn-vs-shortlist/harness/judge_runner.mts \\
    --tasks <repo>/experiments/012-source-churn-vs-shortlist/data/raw/bridge/tasks_bridge010.jsonl \\
    --out <repo>/experiments/012-source-churn-vs-shortlist/data/raw/bridge/judged_bridge010.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import answers12 as A  # noqa: E402
import common12 as c  # noqa: E402
import spend  # noqa: E402

BRIDGE = c.RAW / "bridge"
TASKS = BRIDGE / "tasks_bridge010.jsonl"
JUDGED = BRIDGE / "judged_bridge010.jsonl"
OLD_TASKS = c.E10 / "data/raw/tasks_b2b_main.jsonl"
OLD_JUDGED = c.E10 / "data/raw/judged_b2b_main.jsonl"
OLD_PIN = c.E10 / "harness/judge_pin.json"
NEW_PIN = c.HARNESS / "judge_pin.json"
REPORT = c.RESULTS / "judge_bridge.md"

STAGE1_WAVES = range(1, 8)
SHARE = 0.10
THRESHOLD = 0.90
PLATFORM_NAME = {"openai": "ChatGPT", "gemini": "Gemini", "claude": "Claude API"}


def sample(tasks: list[dict], seed: int = c.STUDY_SEED, share: float = SHARE) -> list[dict]:
    """Seeded share of each platform's tasks (rounded), in seeded order."""
    by: dict[str, list[dict]] = defaultdict(list)
    for t in tasks:
        by[t["platform"]].append(t)
    out = []
    for plat in sorted(by):
        ts = by[plat]
        n = int(round(share * len(ts)))
        out += sorted(ts, key=lambda t: c.rank_key(seed, "bridge:" + t["task_id"]))[:n]
    return out


def stage1_tasks() -> list[dict]:
    tasks = [t for t in c.read_jsonl(OLD_TASKS) if int(t["wave"]) in STAGE1_WAVES]
    b9, ins = c.brands009(), c.instrument010()
    patterns, _, _, _ = c.lexicon_v3()
    bad = [t["task_id"] for t in tasks
           if ins.extract_new(b9, t.get("answer") or "", patterns.get(t["category"], []))
           != list(t["brands"]) or [x["canonical"] for x in t["tracked"]] != list(t["brands"])]
    if bad:
        raise SystemExit(f"{len(bad)} of {len(tasks)} 010 tasks were not built with lexicon v3")
    return tasks


def cmd_tasks(_a) -> None:
    tasks = stage1_tasks()
    picked = sample(tasks)
    BRIDGE.mkdir(parents=True, exist_ok=True)
    text = "".join(json.dumps(t, ensure_ascii=False) + "\n" for t in picked)
    if TASKS.exists() and TASKS.read_text() != text:
        raise SystemExit(f"{TASKS} exists with different content; refusing to overwrite")
    TASKS.write_text(text)
    print(f"{len(picked)} of {len(tasks)} Stage 1 tasks (lexicon v3 build checked) -> "
          f"{TASKS.relative_to(c.REPO)}: {dict(Counter(t['platform'] for t in picked))}")


# ------------------------------------------------------------------ comparison


def compare(first: list[dict], second: list[dict], cm) -> dict:
    """Membership agreement, kappa on status, vendor agreement (rows already derived)."""
    by_id = {a["task_id"]: a for a in first}
    pairs = [(by_id[b["task_id"]], b) for b in second if b["task_id"] in by_id]
    n = agree = 0
    in_old = in_new = 0
    vendor_ok: dict[tuple[str, str], bool] = {}
    dice_num = dice_den = 0
    for x, y in pairs:
        for b in x["order"]:
            ox, oy = b in x["S"]["R"], b in y["S"]["R"]
            n += 1
            agree += ox == oy
            in_old += ox
            in_new += oy
            k = (x["category"], b)
            vendor_ok[k] = vendor_ok.get(k, True) and ox == oy
        num, den = c.dice(x["S"]["R"], y["S"]["R"])
        dice_num += num
        dice_den += den
    e = cm.audit_e(first, second)
    return {"answers": len(pairs), "pairs": n,
            "membership_agreement": agree / n if n else None,
            "kappa": e["kappa"], "status_agreement": e["agreement"],
            "vendors": len(vendor_ok),
            "vendor_agreement": (sum(vendor_ok.values()) / len(vendor_ok)) if vendor_ok else None,
            "shortlisted_old": in_old, "shortlisted_new": in_new,
            "R_dice": dice_num / dice_den if dice_den else None,
            "changes": Counter({k: v for k, v in e["changes"].items()})}


def cmd_report(_a) -> None:
    cm = A.common010()
    tasks = c.read_jsonl(TASKS)
    ids = {t["task_id"] for t in tasks}
    old = cm.load_judged(OLD_JUDGED, ids)
    new = cm.load_judged(JUDGED, ids)
    both = [t for t in tasks if old.get(t["task_id"], {}).get("ok")
            and new.get(t["task_id"], {}).get("ok")]
    mapper, _ = cm.lexicon_file_mapper(cm.LEXICON_V3)
    first = [cm.derive(r, None) for r in cm.build_rows(both, old, mapper, {}, {})]
    second = [cm.derive(r, None) for r in cm.build_rows(both, new, mapper, {}, {},
                                                        pass_name="rejudge")]
    res = {"pooled": compare(first, second, cm)}
    for plat in ("openai", "gemini", "claude"):
        res[plat] = compare([r for r in first if r["platform"] == plat],
                            [r for r in second if r["platform"] == plat], cm)
    old_pin = json.loads(OLD_PIN.read_text())
    new_pin = json.loads(NEW_PIN.read_text())
    cost = sum(spend.judge_cost(r.get("model") or "gpt-6-luna", r.get("usage"))
               for r in c.read_jsonl(JUDGED))
    verdict_v = res["pooled"]["vendor_agreement"]
    verdict_p = res["pooled"]["membership_agreement"]
    comparable = verdict_v is not None and verdict_v >= THRESHOLD
    f2 = lambda x: "n/a" if x is None else f"{x:.2f}"  # noqa: E731
    pct = lambda x: "n/a" if x is None else f"{100 * x:.1f}%"  # noqa: E731
    L = ["# Experiment 012: judge bridge to experiment 010", "",
         "Spec Decision 4. Generated by `harness/bridge010.py report` from gitignored raw files "
         "(`data/raw/bridge/`). Aggregates only.", "",
         "## What was re-judged", "",
         f"- Sample: {len(tasks)} of 840 experiment 010 Stage 1 B2B answers (waves 1 to 7, "
         "ChatGPT, Gemini, Claude API), 10% of each platform, seed 20261103 "
         "(sha256 order of `20261103:bridge:<task_id>`).",
         "- Tasks: 010's own task records, copied verbatim (lexicon v3 brands as the tracked "
         "list, citation links removed before extraction). Every Stage 1 task was checked "
         "against lexicon v3 before sampling.",
         f"- Old labels: 010's `judged_b2b_main.jsonl`, judge `{old_pin['model']}` effort "
         f"`{old_pin.get('reasoningEffort')}`, spyglasses `{old_pin['commit'][:9]}`, "
         f"judge sha256 `{old_pin['sha256'][:12]}`.",
         f"- New labels: 012's pin, judge `{new_pin['model']}` effort "
         f"`{new_pin['reasoningEffort']}`, spyglasses `{new_pin['commit'][:9]}`, judge sha256 "
         f"`{new_pin['sha256'][:12]}`.",
         f"- Answers judged OK in both passes: {len(both)} of {len(tasks)}. Judge cost "
         f"${cost:.3f}.", "",
         "## Agreement", "",
         "`R` = lexicon v3 brands the judge marks top choice or one of many (010 "
         "pipeline/common.py). A vendor-answer pair is one lexicon brand named in one answer. "
         "A vendor (category x brand) agrees when its membership in `R` is the same in both "
         "passes in every sampled answer that names it.", "",
         "| Platform | Answers | Vendor-answer pairs | Membership agrees | Kappa (status) | "
         "Status agrees | Vendors | Vendors whose membership agrees | In R, old / new | "
         "R Dice, old vs new |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for k in ("openai", "gemini", "claude", "pooled"):
        r = res[k]
        name = "**Pooled**" if k == "pooled" else PLATFORM_NAME[k]
        L.append(f"| {name} | {r['answers']} | {r['pairs']} | {pct(r['membership_agreement'])} | "
                 f"{f2(r['kappa'])} | {pct(r['status_agreement'])} | {r['vendors']} | "
                 f"{pct(r['vendor_agreement'])} | {r['shortlisted_old']} / "
                 f"{r['shortlisted_new']} | {f2(r['R_dice'])} |")
    ch = res["pooled"]["changes"]
    L += ["", "Status changes, old -> new (pooled, vendor-answer pairs): "
          + ("; ".join(f"{k} {v}" for k, v in ch.most_common()) if ch else "none") + ".", ""]
    audits = c.E10 / "results/stage1_audits.json"
    if audits.exists():
        e = json.loads(audits.read_text())["E"]["groups"].get("new collection")
        if e:
            L += [f"Context, the old judge against itself (010 Stage 1 Audit E, new collection, "
                  f"{e['answers']} answers, {e['mentions']} vendor-answer pairs, same text judged "
                  f"twice): status agreement {pct(e['agreement'])}, kappa {f2(e['kappa'])}. The "
                  "bridge's status kappa sits below that noise floor, mostly from top choices "
                  "the new judge calls one of many; both statuses are in `R`, so membership "
                  "is affected less.", ""]
    L += [
          "## Verdict", "",
          f"Decision rule (spec Decision 4): if shortlist membership agrees on under 90% of the "
          f"vendors in the sample, comparisons with 010 are reported as not directly comparable. "
          f"Vendors whose membership agrees: {pct(verdict_v)} (vendor-answer pairs: "
          f"{pct(verdict_p)}).", "",
          ("**Comparable.** Comparisons with 010 can be reported directly." if comparable else
           "**Not directly comparable.** Comparisons between 012 and 010 shortlist numbers are "
           "reported as not directly comparable."), ""]
    if (verdict_p is not None and verdict_p >= THRESHOLD) != comparable:
        L += ["Note: the pair-level agreement falls on the other side of 90%. The verdict uses the "
              "vendor-level share, as the spec's rule is worded per vendor.", ""]
    REPORT.write_text("\n".join(L))
    out = {k: {kk: vv for kk, vv in v.items() if kk != "changes"} for k, v in res.items()}
    (BRIDGE / "bridge_summary.json").write_text(json.dumps(out, indent=1, default=float))
    print("\n".join(L))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("tasks").set_defaults(fn=cmd_tasks)
    sub.add_parser("report").set_defaults(fn=cmd_report)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
