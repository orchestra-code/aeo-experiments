"""Exploratory, not pre-registered (added 2026-12-09, after the results): page coverage
and prior knowledge together.

For every Part C prompt and every lexicon vendor named on at least one ``set_a`` page,
three numbers: the share of ``set_a`` pages that name the vendor (its lexicon name or an
alias, whole word, case-insensitive, title and text), its shortlist rate in the ``none``
arm (prior knowledge), and its shortlist rate in the ``set_a`` arm. The table crosses
prior (known: none-arm rate at least 6/8; unknown: at most 2/8; the Part C target-class
thresholds) with page coverage (1 page; 2 or more pages but under half; half or more).
Description only, no test.

Writes ``results/page_coverage.md`` (counts and rates only). Vendor names stay in
memory; nothing private is written.
"""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C

KNOWN, UNKNOWN = 0.75, 0.25  # 6 of 8 and 2 of 8, as the target classes
PRIOR = ("known", "middle", "unknown")
COVER = ("1 page", "2 or more, under half", "half or more")


def lexicon() -> dict[tuple[str, str], set[str]]:
    sys.path.insert(0, str(C.HARNESS))
    import common12

    return common12.lexicon_v3()[1]


def prior_band(p: float) -> str:
    return "known" if p >= KNOWN else ("unknown" if p <= UNKNOWN else "middle")


def cover_band(n: int, total: int) -> str:
    return "1 page" if n == 1 else ("half or more" if n / total >= 0.5 else
                                    "2 or more, under half")


def main() -> None:
    shortlists: dict[tuple[str, str], list[set]] = defaultdict(list)
    for line in (C.INTERIM / "main" / "answers.jsonl").read_text().splitlines():
        r = json.loads(line)
        if r["usable"] and r["arm"] in ("c_set_a", "c_none"):
            shortlists[(r["item_id"], r["arm"])].append(set(r["R"]))

    aliases = lexicon()
    rows = []
    for f in sorted((C.MAIN_RAW / "docsets").glob("b2bn_*.json")):
        d = json.loads(f.read_text())
        docs = d["sets"].get("set_a") or []
        a, n = shortlists.get((d["item_id"], "c_set_a")), shortlists.get((d["item_id"], "c_none"))
        if not docs or not a or not n:
            continue
        texts = [f"{x.get('title', '')} {x.get('text', '')}" for x in docs]
        for (cat, canon), al in aliases.items():
            if cat != d["category"]:
                continue
            pats = [re.compile(r"(?<![A-Za-z0-9])" + re.escape(x) + r"(?![A-Za-z0-9])", re.IGNORECASE)
                    for x in {*al, canon} if len(x) >= 3]
            hits = sum(any(p.search(t) for p in pats) for t in texts)
            if not hits:
                continue
            key = canon.lower()
            rows.append({"prior": sum(key in s for s in n) / len(n),
                         "set_a": sum(key in s for s in a) / len(a),
                         "share": hits / len(texts), "pages": hits, "total": len(texts),
                         "target": key == d.get("target"), "cls": d.get("target_class")})

    cells: dict[tuple[str, str], list[float]] = defaultdict(list)
    for r in rows:
        cells[(prior_band(r["prior"]), cover_band(r["pages"], r["total"]))].append(r["set_a"])

    def cell(p: str, c: str) -> str:
        v = cells.get((p, c), [])
        return f"{sum(v) / len(v):.2f} ({len(v)})" if v else "n/a"

    picked = sorted(r["share"] for r in rows if r["set_a"] >= 0.5)
    tgt = {cls: [r["share"] for r in rows if r["target"] and r["cls"] == cls]
           for cls in ("well_known", "lesser_known")}

    def mean(v: list[float]) -> str:
        return f"{sum(v) / len(v):.2f}" if v else "n/a"

    md = ["# Experiment 012: page coverage and prior knowledge (exploratory)", "",
          ("Not pre-registered: added after the results (2026-12-09). Description only, no "
           "test. Claude API, Part C. A vendor is named on a page when its lexicon name or an "
           "alias appears as a whole word (case-insensitive) in the page's title or text. "
           "Prior = the vendor's shortlist rate in the `none` arm (known: at least 6 of 8; "
           "unknown: at most 2 of 8). Cells: mean `set_a` shortlist rate over vendor-prompt "
           "pairs (number of pairs)."), "",
          f"Vendor-prompt pairs named on at least one `set_a` page: {len(rows)}.", "",
          "| Prior knowledge | " + " | ".join(COVER) + " |",
          "|---|---|---|---|"]
    for p in PRIOR:
        md.append(f"| {p} | " + " | ".join(cell(p, c) for c in COVER) + " |")
    md += ["",
           f"- Vendors shortlisted in at least half of `set_a` runs: {len(picked)}; median "
           f"share of pages naming them {picked[len(picked) // 2]:.2f}; share named on at "
           f"least half the pages {sum(s >= 0.5 for s in picked) / len(picked):.2f}.",
           f"- Targets, mean share of `set_a` pages naming them: well-known "
           f"{mean(tgt['well_known'])} ({len(tgt['well_known'])}), lesser-known "
           f"{mean(tgt['lesser_known'])} ({len(tgt['lesser_known'])}).", ""]
    out = C.RESULTS / "page_coverage.md"
    out.write_text("\n".join(md))
    print(f"25_page_coverage: {len(rows)} pairs -> {out.relative_to(C.REPO)}")


if __name__ == "__main__":
    main()
