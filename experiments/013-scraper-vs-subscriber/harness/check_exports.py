#!/usr/bin/env python3
"""Check one block's exports in the experiment 013 kit, the same day they are made.

STDLIB ONLY: it ships in the collector's kit as ``tools/check_exports.py`` and runs with a
plain ``python3`` (3.8 or newer), from any folder. It reads ``tools/kit_config.json``
(next to it) and the files in ``exports/<day>/`` of the kit, where both apps' files sit
together: for Copilot the newest ``.csv`` (the Chat activity history) and every Copilot
``.md`` (one per answer, for its sources); for Gemini every Gemini ``.docx`` and ``.md``,
loose or in ``.zip`` files.

Usage, from the kit folder:
    python3 tools/check_exports.py <day> copilot [--date YYYY-MM-DD]
    python3 tools/check_exports.py <day> gemini
    python3 tools/check_exports.py <day> <copilot|gemini> --show <row>

``<day>`` is a collection day as named on its page: ``w1d1`` to ``w1d5``, ``w2d1`` to
``w2d5``, ``w3d1`` to ``w3d5`` (wave, then day of the wave), or ``pilot``.

``--date`` is the collection date (default: today, on this computer). Copilot's export
holds every chat on the account, so only that date's chats are checked. Give two dates
(``--date 2026-12-07 2026-12-08``) when the day's Copilot rows ran over to the next day
because of Copilot's daily limit. ``--show`` prints
everything parsed for one row of the day's page, to compare with the app on screen.

Exit code: 0 when the block is complete (or, with ``--show``, the row was found); 1
otherwise; 2 for a mistake in the command.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import exports  # noqa: E402  (tools/exports.py, next to this file)


def load_config(path=None) -> dict:
    with open(path or os.path.join(HERE, "kit_config.json"), encoding="utf-8") as f:
        return json.load(f)


def run(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Check one block's exports (experiment 013).")
    ap.add_argument("day", help="the day on the page, for example w1d1 (w1d1 to w3d5, or pilot)")
    ap.add_argument("platform", choices=["copilot", "gemini"])
    ap.add_argument("--date", default=None, nargs="+", metavar="YYYY-MM-DD",
                    help="collection date (default today); give two dates when the day's "
                         "Copilot rows ran over to the next day")
    ap.add_argument("--show", type=int, default=None, metavar="ROW",
                    help="print the parsed chat for this row number of the page")
    args = ap.parse_args(argv)
    cfg = load_config()
    if args.day not in cfg["days"]:
        print(f"Unknown day {args.day!r}. Use one of: {', '.join(cfg['days'])}.")
        return 2
    day_dates = args.date or [date.today().isoformat()]
    for d in day_dates:
        try:
            date.fromisoformat(d)
        except ValueError:
            print(f"--date must look like 2026-11-24, not {d!r}.")
            return 2
    sheet = cfg["sheet_order"][args.day][args.platform]
    folder = os.path.join(KIT, "exports", args.day)
    report = exports.check_folder(args.platform, args.day, folder, cfg["prompts"], sheet,
                                  day_date=day_dates if args.platform == "copilot" else None,
                                  followup_text=cfg.get("followup_text"))
    report["folder"] = f"exports/{args.day}/"
    if args.show is not None:
        print(exports.format_row(report, args.show))
        rows = report["rows"]
        return 0 if 1 <= args.show <= len(rows) and rows[args.show - 1]["found"] else 1
    print(exports.format_report(report))
    return 0 if report["complete"] else 1


if __name__ == "__main__":
    sys.exit(run())
