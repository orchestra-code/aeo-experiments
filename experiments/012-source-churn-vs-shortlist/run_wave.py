#!/usr/bin/env python3
"""Run driver for experiment 012 Parts A and B (modeled on 010's run_wave.py).

Schedule (``collection_schedule.json``, fixed at freeze): 6 runs over 3 days at
about 09:00 and 21:00 America/New_York from the start date. ``first_slot``
picks run 1's time: 0 = day 0 09:00 (run 6 = day 2 21:00); 1 = day 0 21:00
(run 6 = day 3 09:00), the frozen schedule (start 2026-12-01, Jim's go at
09:45 ET that day). ``--start`` overrides the date for dry runs. Called hourly
by launchd (``harness/io.spyglasses.aeo-exp012.plist``); every call is
idempotent, so the hourly calls also collect Claude batches promptly.

Every call (safe to run any number of times):

1. collects: ended Claude batches, DataForSEO tasks (ChatGPT, Gemini);
2. re-submits FAILED calls of runs already submitted (every collector skips
   what is submitted or collected, so this only retries) and sends Gemini
   resends that are due (Hydrogen rule, ``harness/collect_gemini.py``);
3. if the next run's scheduled time has arrived and it is not yet submitted,
   submits it on every route: Claude first (one batch per panel; on b2b_new
   the Part A search-on arm and the Part B search-off arm share the batch),
   then ChatGPT and Gemini (DataForSEO task API), then the OpenAI API (Part B,
   search on and off, realtime). Then it waits for the DataForSEO priority
   queue, collects, and runs up to 3 Gemini resend rounds (resend, wait,
   collect). Claude results are collected by the next call. One run per call:
   a missed run is never doubled up with the next one;
4. a run submitted more than ``late_after_minutes`` after its scheduled time is
   logged LATE (a spec deviation to record) in
   ``data/raw/study/late_submissions.jsonl`` and in the log;
5. when all 6 runs are collected on every route: one notification.

Routes, panels and ledgers (all under the gitignored ``data/raw/study/``;
``EXP012_PHASE=study`` is set for every collector):

| route   | panel    | arms                          | collector                           |
|---------|----------|-------------------------------|-------------------------------------|
| claude  | b2b_new  | opus55_plain, opus55_nosearch | harness/collect_claude.py (Batches) |
| claude  | consumer | opus55_plain                  | harness/collect_claude.py           |
| chatgpt | both     | (DataForSEO)                  | scripts/llm_scraper.py (unchanged)  |
| gemini  | both     | (DataForSEO, Hydrogen only)   | harness/collect_gemini.py           |
| openai  | b2b_new  | openai_search, openai_nosearch| harness/collect_openai.py           |

Spend guards: each route's own cap from the schedule (``--max-cost`` per Claude
and OpenAI ledger, ``--max-total-tasks`` per DataForSEO ledger), and the study
guard every 012 collector runs (``harness/spend.py``: all study ledgers plus
the estimate must stay under $175). Keys come only from this repo's
``.env.local``: API-key variables are removed from the collectors' environment,
so nothing inherited from a shell can be used.

Part C is not scheduled here; its staged commands are in harness/README.md.

Usage:
  uv run python experiments/012-source-churn-vs-shortlist/run_wave.py --dry-run --start 2026-12-14
  uv run python experiments/012-source-churn-vs-shortlist/run_wave.py --status
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

EXP = Path(__file__).resolve().parent
REPO = EXP.parents[1]
HARNESS = EXP / "harness"
SCHEDULE_FILE = EXP / "collection_schedule.json"
ENV_FILE = REPO / ".env.local"
UV = shutil.which("uv") or "/opt/homebrew/bin/uv"
LLM_SCRAPER = "scripts/llm_scraper.py"
TAG_PREFIX = "aeo-exp012"
LABEL = "io.spyglasses.aeo-exp012"

os.environ["EXP012_PHASE"] = "study"  # before the harness imports below
sys.path.insert(0, str(HARNESS))
import collect_gemini  # noqa: E402
import common12 as c  # noqa: E402

STUDY = c.STUDY
LATE_LOG = STUDY / "late_submissions.jsonl"
DONE_MARKER = STUDY / "parts_ab_complete_notified"
LIVE = ("submitted", "collected")


def log(msg: str) -> None:
    print(f"[{datetime.now().isoformat(timespec='seconds')}] {msg}", flush=True)


def notify(msg: str) -> None:
    try:
        subprocess.run(["osascript", "-e",
                        f'display notification "{msg}" with title "AEO experiment 012"'],
                       check=False, capture_output=True)
    except OSError:
        pass


# ------------------------------------------------------------------ schedule


def load_schedule(start: str | None) -> dict:
    s = json.loads(SCHEDULE_FILE.read_text())
    if start:
        s["start"] = start
    try:
        date.fromisoformat(s["start"])
    except ValueError:
        raise SystemExit(f"collection_schedule.json start is {s['start']!r} (fixed at freeze); "
                         "pass --start YYYY-MM-DD for a dry run") from None
    return s


def run_times(s: dict) -> dict[int, datetime]:
    tz = ZoneInfo(s["timezone"])
    start = date.fromisoformat(s["start"])
    first = int(s.get("first_slot", 0))  # index into run_times for run 1
    out = {}
    for k in range(1, s["runs"] + 1):
        day, slot = divmod(k - 1 + first, len(s["run_times"]))
        hh, mm = (int(x) for x in s["run_times"][slot].split(":"))
        d = start + timedelta(days=day)
        out[k] = datetime(d.year, d.month, d.day, hh, mm, tzinfo=tz)
    return out


# ------------------------------------------------------------------ ledgers


def latest(path: Path) -> dict[str, dict]:
    return c.latest_records(path) if path.exists() else {}


def panel_items(s: dict, panel: str, route: str | None = None) -> list[str]:
    """Items a route sends: DataForSEO routes skip prompts over its keyword limit."""
    if route in ("chatgpt", "gemini"):
        return c.dfs_items(panel)
    return [r["item_id"] for r in c.read_csv(EXP / s["panels"][panel]["prompts"])]


def route_state(s: dict, r: dict, run: int) -> tuple[int, int, int]:
    """(expected, submitted-or-collected, collected) answers of one route and run."""
    items = panel_items(s, r["panel"], r["route"])
    path = STUDY / r["ledger"]
    if r["route"] == "gemini":
        att = collect_gemini.attempts(collect_gemini.Ledger(path))
        states = [collect_gemini.resolve(att.get((i, run), {}))[0] for i in items]
        sent = sum(st != "unsent" for st in states)
        done = sum(st in ("accepted", "dropped") for st in states)
        return len(items), sent, done
    arms = r.get("arms") or [None]
    best: dict[tuple, str] = {}
    rank = {"collected": 3, "submitted": 2, "failed": 1}
    for rec in latest(path).values():
        if int(rec["wave"]) != run:
            continue
        k = (rec.get("arm"), rec["item_id"]) if r.get("arms") else (None, rec["item_id"])
        st = rec.get("status", "failed")
        if rank.get(st, 0) > rank.get(best.get(k, ""), 0):
            best[k] = st
    keys = [(a, i) for a in arms for i in items]
    return (len(keys), sum(best.get(k) in LIVE for k in keys),
            sum(best.get(k) == "collected" for k in keys))


def run_status(s: dict, run: int) -> dict[str, tuple[int, int, int]]:
    return {f"{r['route']}:{r['panel']}": route_state(s, r, run) for r in s["routes"]}


def submitted(st: dict[str, tuple[int, int, int]]) -> bool:
    return all(sent >= exp for exp, sent, _ in st.values())


def collected(st: dict[str, tuple[int, int, int]]) -> bool:
    return all(done >= exp for exp, _, done in st.values())


# ------------------------------------------------------------------ commands


def env() -> dict:
    e = {k: v for k, v in os.environ.items()
         if not (k.endswith("_API_KEY") or k.startswith(("ANTHROPIC", "OPENAI", "DATAFORSEO",
                                                         "FIRECRAWL")))}
    e["EXP012_PHASE"] = "study"
    return e


def sh(args: list[str], dry: bool = False) -> int:
    if dry:
        log("  $ " + " ".join(str(x) for x in args))
    return subprocess.run([UV, "run", "python", *[str(x) for x in args]], cwd=REPO,
                          env=env()).returncode


def dfs_csv(s: dict, panel: str) -> Path:
    return c.dfs_prompts_csv(panel, STUDY)


def submit_cmds(s: dict, r: dict, run: int, dry: bool, no_resend: bool = False) -> list[list]:
    p = s["panels"][r["panel"]]
    ledger = STUDY / r["ledger"]
    if r["route"] == "claude":
        cmd = [HARNESS / "collect_claude.py", "submit", "--ledger", ledger,
               "--prompts", EXP / p["prompts"], "--out-dir", STUDY / f"responses_claude_{r['panel']}",
               "--arms", ",".join(r["arms"]), "--waves", run, "--max-cost", r["max_cost_usd"]]
    elif r["route"] == "chatgpt":
        cmd = [LLM_SCRAPER, "submit", "--prompts", dfs_csv(s, r["panel"]), "--intent",
               p["dfs_intent"], "--wave", run, "--ledger", ledger, "--platform", "chatgpt",
               "--tag-prefix", TAG_PREFIX, "--max-total-tasks", r["max_total_tasks"],
               "--env-file", ENV_FILE]
    elif r["route"] == "gemini":
        cmd = [HARNESS / "collect_gemini.py", "submit", "--prompts", dfs_csv(s, r["panel"]),
               "--intent", p["dfs_intent"], "--waves", run, "--ledger", ledger,
               "--tag-prefix", TAG_PREFIX, "--max-total-tasks", r["max_total_tasks"]]
        if no_resend:
            cmd.append("--no-resend")
    elif r["route"] == "openai":
        if r["ledger"] != "ledger_openai.jsonl":
            raise SystemExit("collect_openai.py writes data/raw/study/ledger_openai.jsonl only")
        cmd = [HARNESS / "collect_openai.py", "--arms", ",".join(r["arms"]), "--waves", run,
               "--prompts", EXP / p["prompts"], "--max-cost", r["max_cost_usd"]]
    else:
        raise SystemExit(f"unknown route {r['route']}")
    if dry:
        cmd.append("--dry-run")
    return [cmd]


def collect_cmds(s: dict, r: dict, wait: int = 0) -> list[list]:
    ledger = STUDY / r["ledger"]
    if not ledger.exists():
        return []
    p = s["panels"][r["panel"]]
    if r["route"] == "claude":
        return [[HARNESS / "collect_claude.py", "collect", "--ledger", ledger,
                 "--prompts", EXP / p["prompts"],
                 "--out-dir", STUDY / f"responses_claude_{r['panel']}"]]
    if r["route"] == "chatgpt":
        return [[LLM_SCRAPER, "collect", "--ledger", ledger, "--out-dir",
                 STUDY / f"responses_chatgpt_{r['panel']}", "--env-file", ENV_FILE,
                 "--wait", wait]]
    if r["route"] == "gemini":
        return [[HARNESS / "collect_gemini.py", "collect", "--ledger", ledger, "--out-dir",
                 STUDY / f"responses_gemini_{r['panel']}", "--wait", wait]]
    return []  # OpenAI is realtime


def calls_per_run(s: dict, r: dict) -> dict[str, float]:
    n = s["panels"][r["panel"]]["n"]
    out = {}
    for arm, usd in r["usd_per_call"].items():
        calls = n * (1 + r.get("expected_resend_share", 0.0))
        out[arm] = calls
        out[arm + ":usd"] = calls * usd
    return out


def print_plan(s: dict, times: dict[int, datetime], now: datetime) -> None:
    print(f"\nSchedule ({s['timezone']}; start {s['start']}; LATE after "
          f"{s['late_after_minutes']} min):")
    for k, t in times.items():
        st = run_status(s, k)
        flag = ("collected" if collected(st) else "submitted" if submitted(st)
                else "due" if now >= t else "scheduled")
        print(f"  run {k}: {t:%a %Y-%m-%d %H:%M %Z}  {flag}")
    print("\nPer run, by route (pilot per-call costs; Gemini includes the expected resends):")
    tot_calls = tot_usd = 0.0
    for r in s["routes"]:
        cp = calls_per_run(s, r)
        usd = sum(v for k, v in cp.items() if k.endswith(":usd"))
        calls = sum(v for k, v in cp.items() if not k.endswith(":usd"))
        cap = (f"max ${r['max_cost_usd']}" if "max_cost_usd" in r
               else f"max {r['max_total_tasks']} tasks")
        arms = ",".join(k for k in cp if not k.endswith(":usd"))
        print(f"  {r['route']:8} {r['panel']:9} {arms:32} {calls:6.0f} calls  ${usd:6.2f}"
              f"   x{s['runs']} = ${usd * s['runs']:6.2f}  ({cap}; ledger {r['ledger']})")
        tot_calls += calls
        tot_usd += usd
    print(f"  {'TOTAL':52} {tot_calls:6.0f} calls  ${tot_usd:6.2f}   x{s['runs']} = "
          f"${tot_usd * s['runs']:6.2f}  (study cap ${s['study_usd_cap']:.0f}, shared with "
          "Part C and the judge)")


def late_check(s: dict, run: int, sched: datetime, now: datetime, dry: bool) -> bool:
    minutes = (now - sched).total_seconds() / 60
    late = minutes > s["late_after_minutes"]
    logged = LATE_LOG.exists() and any(
        json.loads(x).get("run") == run for x in LATE_LOG.read_text().splitlines() if x.strip())
    if late and not logged:
        log(f"run {run} is LATE: scheduled {sched:%Y-%m-%d %H:%M %Z}, submitting "
            f"{minutes:.0f} min after")
        if not dry:
            c.append_jsonl(LATE_LOG, {"run": run, "scheduled": sched.isoformat(),
                                      "submitted_at": now.isoformat(timespec="seconds"),
                                      "minutes_late": round(minutes)})
    return late


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true",
                    help="print the schedule, costs and the commands; send nothing")
    ap.add_argument("--status", action="store_true", help="print the schedule state only")
    ap.add_argument("--start", default=None, help="override the start date (YYYY-MM-DD)")
    ap.add_argument("--now", default=None,
                    help="pretend the time is this ISO datetime (dry runs only)")
    a = ap.parse_args()
    s = load_schedule(a.start)
    if not a.dry_run and not a.status and a.start:
        raise SystemExit("--start is for dry runs; fix the start in collection_schedule.json")
    if a.now and not a.dry_run:
        raise SystemExit("--now is for dry runs only")
    tz = ZoneInfo(s["timezone"])
    now = datetime.fromisoformat(a.now).astimezone(tz) if a.now else datetime.now(tz)
    times = run_times(s)
    STUDY.mkdir(parents=True, exist_ok=True) if not a.dry_run else None
    print_plan(s, times, now)
    if a.status:
        return
    dry = a.dry_run

    # 1-2. collect, then retry failed calls and send due Gemini resends of runs already sent
    sent_runs = [k for k in times if any(sent for _, sent, _ in run_status(s, k).values())]
    if not dry:
        for r in s["routes"]:
            for cmd in collect_cmds(s, r):
                sh(cmd)
        for k in sent_runs:
            if not collected(run_status(s, k)):
                log(f"run {k}: retrying failed calls / due Gemini resends")
                for r in s["routes"]:
                    for cmd in submit_cmds(s, r, k, dry=False):
                        sh(cmd)
    status = {k: run_status(s, k) for k in times}
    if all(collected(st) for st in status.values()):
        log("all runs collected on every route")
        if not dry and not DONE_MARKER.exists():
            DONE_MARKER.write_text(now.isoformat())
            notify("Parts A and B: all 6 runs collected.")
        return

    # A run that has gone out but is still incomplete STUCK_AFTER after its time
    # (e.g. a call the API rejects every time) stops blocking the next run; its
    # retries continue above, and the stall is logged and notified once.
    stuck_after = timedelta(minutes=s.get("stuck_after_minutes", 120))
    for k in times:
        st = status[k]
        if (not submitted(st) and any(sent for _, sent, _ in st.values())
                and now >= times[k] + stuck_after):
            marker = STUDY / f"stuck_run{k}_notified"
            if not dry and not marker.exists():
                marker.write_text(now.isoformat())
                msg = (f"run {k} incomplete {stuck_after} after its time: " + "; ".join(
                    f"{rk} {sent}/{exp}" for rk, (exp, sent, _) in st.items() if sent < exp))
                log(msg)
                notify(msg)
    nxt = next((k for k in times
                if not submitted(status[k])
                and not (any(sent for _, sent, _ in status[k].values())
                         and now >= times[k] + stuck_after)), None)
    if nxt is None:
        log("every run submitted; waiting for stragglers")
        return
    if now < times[nxt]:
        log(f"run {nxt} is scheduled for {times[nxt]:%Y-%m-%d %H:%M %Z}; nothing to submit now")
        if not dry:
            return
        log(f"dry run: the commands run {nxt} would send at its time:")
    late = late_check(s, nxt, times[nxt], now, dry) if now >= times[nxt] else False
    log(f"{'(dry run) ' if dry else ''}submitting run {nxt} "
        f"(scheduled {times[nxt]:%Y-%m-%d %H:%M %Z}{', LATE' if late else ''})")
    order = ("claude", "chatgpt", "gemini", "openai")
    for route in order:
        for r in [x for x in s["routes"] if x["route"] == route]:
            for cmd in submit_cmds(s, r, nxt, dry=dry, no_resend=True):
                rc = sh(cmd, dry=dry)
                if rc != 0:
                    msg = f"run {nxt} {route}:{r['panel']} submission FAILED (rc={rc})"
                    log(msg)
                    if not dry:
                        notify(msg)
    if dry:
        log(f"dry run: then wait {s['dataforseo_queue_wait_s']} s, collect DataForSEO, and up to "
            f"{s['gemini_resend_rounds']} Gemini resend rounds (resend, wait, collect)")
        return
    dfs = [r for r in s["routes"] if r["route"] in ("chatgpt", "gemini")]
    log(f"waiting {s['dataforseo_queue_wait_s']} s for the DataForSEO priority queue")
    time.sleep(s["dataforseo_queue_wait_s"])
    for r in dfs:
        for cmd in collect_cmds(s, r, wait=60):
            sh(cmd)
    for rnd in range(1, s["gemini_resend_rounds"] + 1):
        gem = [r for r in s["routes"] if r["route"] == "gemini"]
        due = sum(collect_gemini.resolve(att)[0] in ("resend", "retry")
                  for r in gem
                  for (i, w), att in collect_gemini.attempts(
                      collect_gemini.Ledger(STUDY / r["ledger"])).items() if w == nxt)
        if not due:
            break
        log(f"Gemini resend round {rnd}: {due} item-runs to resend or retry")
        for r in gem:
            for cmd in submit_cmds(s, r, nxt, dry=False):
                sh(cmd)
        time.sleep(s["dataforseo_queue_wait_s"])
        for r in gem:
            for cmd in collect_cmds(s, r, wait=60):
                sh(cmd)
    st = run_status(s, nxt)
    msg = (f"Run {nxt}/{s['runs']}: " + "; ".join(f"{k} {done}/{exp}"
                                                  for k, (exp, _, done) in st.items()
                                                  if not k.startswith("claude")))
    log(msg + "; Claude batches submitted" + (" (LATE)" if late else ""))
    notify(msg)


if __name__ == "__main__":
    main()
