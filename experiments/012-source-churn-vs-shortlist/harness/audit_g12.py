"""Audit G (spec §2), the human read: 30 ``set_a_redacted`` documents read for leftover
clues that identify the target vendor.

  sample  Seeded draw (STUDY_SEED): one document from every Part C prompt with a target,
          then the rest at random from all remaining documents, up to 30. Writes
          ``audit_g_sample.md`` (target, then each document as sent) and
          ``audit_g_sheet.csv`` (fill ``leftover_clue`` with yes/no, optional ``note``).
  sign    Reads the filled sheet and writes ``audit_g_signoff.json``
          (``pipeline/common.audit_g_signoff``).

Every file here names vendors and stays under ``data/raw`` (never committed).
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common12 as c  # noqa: E402

N = 30
DOCSETS = c.DATA / "docsets"
MD = c.DATA / "audit_g_sample.md"
SHEET = c.DATA / "audit_g_sheet.csv"
SIGNOFF = c.DATA / "audit_g_signoff.json"


def candidates() -> dict[str, list[tuple[int, dict, dict]]]:
    """Prompts still in Part C (Audit H pass) with a target and redacted documents."""
    summary = json.loads((DOCSETS / "summary.json").read_text())["items"]
    out = {}
    for f in sorted(DOCSETS.glob("b2bn_*.json")):
        d = json.loads(f.read_text())
        docs = d["sets"].get("set_a_redacted") or []
        if d.get("target") and docs and summary.get(d["item_id"], {}).get("audit_h_pass"):
            out[d["item_id"]] = [(i, x, d) for i, x in enumerate(docs, 1)]
    return out


def cmd_sample() -> None:
    if SHEET.exists():
        raise SystemExit(f"{SHEET.name} exists: the sample is drawn once")
    cand = candidates()
    rng = random.Random(c.STUDY_SEED)
    picked = [rng.choice(cand[i]) for i in sorted(cand)]
    rest = [x for i in sorted(cand) for x in cand[i] if x not in picked]
    rng.shuffle(rest)
    picked += rest[: max(0, N - len(picked))]
    picked.sort(key=lambda x: (x[2]["item_id"], x[0]))
    md = ["# Audit G: 30 redacted documents (exp 012, private)", "",
          "For each document: could a reader still tell who the target vendor is (product "
          "names, founders, distinctive taglines, the vendor's own voice, unique facts)? "
          "Record yes/no in `audit_g_sheet.csv`.", ""]
    rows = []
    for n, (i, doc, d) in enumerate(picked, 1):
        md += [f"## {n}. {d['item_id']} ({d['category']}), document {i}", "",
               f"Target: **{d['target']}** ({d.get('target_class')}). Title as sent: "
               f"{doc.get('title', '')}; domain as sent: {doc.get('domain', '')}", "",
               "```text", doc.get("text", ""), "```", ""]
        rows.append({"n": n, "item_id": d["item_id"], "doc_index": i, "target": d["target"],
                     "leftover_clue": "", "note": ""})
    MD.write_text("\n".join(md))
    c.write_csv(SHEET, rows)
    print(f"{len(rows)} documents from {len({r['item_id'] for r in rows})} prompts -> "
          f"{MD.relative_to(c.REPO)}, {SHEET.relative_to(c.REPO)}")


def cmd_sign(signed_by: str, when: str) -> None:
    rows = c.read_csv(SHEET)
    bad = [r["n"] for r in rows if r["leftover_clue"].strip().lower() not in ("yes", "no")]
    if bad:
        raise SystemExit(f"sheet: {len(bad)} rows without yes/no: {', '.join(bad[:10])}")
    docs = [{"item_id": r["item_id"], "doc_index": int(r["doc_index"]),
             "leftover_clue": r["leftover_clue"].strip().lower() == "yes", "note": r["note"]}
            for r in rows]
    SIGNOFF.write_text(json.dumps({"signed_by": signed_by, "date": when, "documents": docs},
                                  indent=1) + "\n")
    print(f"{len(docs)} documents, {sum(d['leftover_clue'] for d in docs)} with a clue -> "
          f"{SIGNOFF.relative_to(c.REPO)}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sample")
    s = sub.add_parser("sign")
    s.add_argument("--signed-by", required=True)
    s.add_argument("--date", default=date.today().isoformat())
    a = ap.parse_args()
    if c.PHASE != "study":
        raise SystemExit("set EXP012_PHASE=study")
    cmd_sample() if a.cmd == "sample" else cmd_sign(a.signed_by, a.date)


if __name__ == "__main__":
    main()
