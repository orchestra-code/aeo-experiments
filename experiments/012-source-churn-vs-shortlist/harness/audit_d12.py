"""Audit D (spec §2): the domain map's blind check.

A person labels 100 held-back, appearance-weighted (category, domain) pairs
blind; precision and recall of the map's vendor label against those labels must
both reach 0.90 (``pipeline/common.AUDIT_D_MIN``) before any metric is computed.

Draw 1 (seed STUDY_SEED) failed on 2026-12-08 (precision 0.60, recall 0.86): the
vendor keys took every name the judge returned, cited sources included (fixed in
``answers12.vendor_keys``). Its labels became human labels (spec, Deviations).

Draw 2 (seed STUDY_SEED + 1) also missed (precision 0.95, recall 0.75): its sheet showed a
domain and two URLs, which cannot say whether the answers offered the company, so the
labels followed a broader reading. Draw 3 (seed STUDY_SEED + 2, pairs in neither earlier
draw) adds each category's option list to the sheet and is the Audit D check.

Commands (study phase, after ``answers12.py frame``), each with ``--draw N``:

  sample   Draw 100 held-back pairs (seeded, weight = cited + retrieved appearances,
           without replacement, earlier draws excluded). Writes the draw
           (``audit_d_heldout[_N].csv``) and the blind sheet (``audit_d_blind[_N].csv``,
           no label shown); draw 1 also writes ``audit_d_category_brands.csv``.
           Each draw is made once.
  review   Every pair outside the draws, most appearances first, with the current
           label, for the correction pass (``audit_d_corrections.csv``).
  score    Rebuild the map (``answers12.frame``), apply ``final_labels`` into
           ``domain_map_signed.csv``, score the draw's filled sheet and write
           ``audit_d_signoff.json`` with the map's sha256.

Vendor (spec §2): the site of a company named as a brand in answers in the same
category. Every file here names domains and stays under ``data/raw`` (never
committed).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import answers12 as a12  # noqa: E402
import common12 as c  # noqa: E402

N_HELDOUT = 100
DRAW_SEEDS = {1: c.STUDY_SEED, 2: c.STUDY_SEED + 1, 3: c.STUDY_SEED + 2, 4: c.STUDY_SEED + 3}
#: Draws whose labels join the map. Draw 2's do not: 11 of its labels followed a broader
#: reading of "vendor" (any competing product, named or not) that the sheet invited.
FOLDED_DRAWS = {1, 2}  # draw 2 joined once the definition matched the labeler's (deviation 4);
#: draw 3 never joins: it was labeled against the option list, a rule since replaced
#: From draw 3 the sheet comes with each category's option list (the definition's input,
#: not the map's output): brands the judge placed as options, with answer counts.
OPTIONS = c.DATA / "audit_d_category_options.csv"
BRANDS = c.DATA / "audit_d_category_brands.csv"
REVIEW = c.DATA / "audit_d_review.csv"
SIGNED = c.DATA / "domain_map_signed.csv"
SIGNOFF = c.DATA / "audit_d_signoff.json"
#: The correction pass (2026-12-08): ``category`` (or ``*`` for every category),
#: ``domain``, ``vendor`` (0/1), ``reason``. Made only from the review list, which
#: leaves drawn pairs out; a ``*`` row reaches a drawn pair only through a decision
#: made on the domain elsewhere, never by looking at the pair.
CORRECTIONS = c.DATA / "audit_d_corrections.csv"
#: Every pair the correction pass judged, with its label then, locked so the
#: automatic rule only decides pairs nobody reviewed.
REVIEWED = c.DATA / "audit_d_reviewed.csv"
#: A person's own later decisions that bring an earlier blind label to the rule (the
#: blind sheets stay as labeled); these win over everything.
ADJUDICATED = c.DATA / "audit_d_adjudicated.csv"
#: Deviation 4 (Jim, 2026-12-08): vendor = the site of a company whose product competes in
#: the category, named by the answers or not. Labels from the relabel pass (two reviewers,
#: categories split, neither saw any blind sheet). The earlier "named in the answers"
#: label is kept per pair as ``vendor_named`` for the robustness check.
ADJUDICATED_NAMED = c.DATA / "audit_d_adjudicated_named_rule.csv"
COMPETE_LABELS = [c.DATA / "compete2_labels_a.csv", c.DATA / "compete2_labels_b.csv"]
#: Domains whose map label the labeler saw in conversation; kept out of draw 4.
NAMED_IN_CHAT = c.DATA / "audit_d_named_in_chat.txt"


def heldout_path(n: int) -> Path:
    return c.DATA / ("audit_d_heldout.csv" if n == 1 else f"audit_d_heldout_{n}.csv")


def blind_path(n: int) -> Path:
    return c.DATA / ("audit_d_blind.csv" if n == 1 else f"audit_d_blind_{n}.csv")


def lexicon_keys() -> dict[str, set[str]]:
    """category -> normalized canonical names and aliases from the panel lexicon only."""
    _, aliases, _, _ = c.lexicon_v3()
    out: dict[str, set[str]] = defaultdict(set)
    for (cat, canon), al in aliases.items():
        out[cat].add(c.norm(canon))
        out[cat].update(c.norm(x) for x in al)
    for canon, al in c.headphone_lexicon().items():
        out[c.CONSUMER_CATEGORY].add(c.norm(canon))
        out[c.CONSUMER_CATEGORY].update(c.norm(x) for x in al)
    return out


def corrections() -> dict[tuple[str, str], tuple[int, str]]:
    if not CORRECTIONS.exists():
        return {}
    return {(r["category"], r["domain"]): (int(r["vendor"]), r["reason"])
            for r in c.read_csv(CORRECTIONS)}


def drawn(below: int) -> set[tuple[str, str]]:
    """Pairs in the draws numbered below ``below``."""
    out = set()
    for n in range(1, below):
        if heldout_path(n).exists():
            out |= {(r["category"], r["domain"]) for r in c.read_csv(heldout_path(n))}
    return out


def human_labels(below: int) -> dict[tuple[str, str], int]:
    """A person's blind labels from the draws numbered below ``below``."""
    out = {}
    for n in range(1, below):
        if n in FOLDED_DRAWS and blind_path(n).exists():
            for r in c.read_csv(blind_path(n)):
                if r["vendor"].strip() in ("0", "1"):
                    out[(r["category"], r["domain"])] = int(r["vendor"])
    return out


def final_labels(dmap: list[dict], draw: int) -> list[dict]:
    """Deviation 4 labels: adjudication, then a person's folded blind labels, then the
    relabel pass; ``named`` keeps the earlier definition's label (``named_labels``)."""
    named_labels(dmap, draw)
    adj = ({(r["category"], r["domain"]): (int(r["vendor"]), r["reason"])
            for r in c.read_csv(ADJUDICATED)} if ADJUDICATED.exists() else {})
    hum = human_labels(draw)
    comp = {}
    for f in COMPETE_LABELS:
        if f.exists():
            comp.update({(r["category"], r["domain"]): (int(r["vendor"]), r["reason"])
                         for r in c.read_csv(f)})
    missing = []
    for r in dmap:
        key = (r["category"], r["domain"])
        if key in adj:
            r["final"], r["why"] = adj[key][0], f"adjudicated: {adj[key][1]}"
        elif key in hum:
            r["final"], r["why"] = hum[key], "person, earlier blind draw"
        elif key in comp:
            r["final"], r["why"] = comp[key][0], f"relabel: {comp[key][1]}"
        else:
            missing.append(key)
            r["final"], r["why"] = r["named"], "named rule (not relabeled)"
    if comp and missing:
        print(f"WARNING: {len(missing)} pairs have no relabel-pass label, e.g. {missing[:3]}")
    return dmap


def named_labels(dmap: list[dict], draw: int) -> list[dict]:
    """The earlier definition ("named in the answers"): attach ``named`` and ``why_named``;
    the first match wins:

    0. a person's adjudication under that rule (``audit_d_adjudicated_named_rule.csv``);
    1. a person's blind label from an earlier draw;
    2. a correction (category, then ``*``);
    3. the correction pass's locked label (``audit_d_reviewed.csv``);
    4. rule R1, applied blind to every pair: the judge named the site by its domain (the
       matched key is the whole domain) and the panel lexicon has no such name;
    5. the map's label (automatic rule plus the global ``domain_overrides.csv``).
    """
    lex, corr, hum = lexicon_keys(), corrections(), human_labels(min(draw, 2))
    rev = ({(r["category"], r["domain"]): int(r["vendor"]) for r in c.read_csv(REVIEWED)}
           if REVIEWED.exists() else {})
    adj = ({(r["category"], r["domain"]): (int(r["vendor"]), r["reason"])
            for r in c.read_csv(ADJUDICATED_NAMED)} if ADJUDICATED_NAMED.exists() else {})
    for r in dmap:
        k, key = r["matched_key"], (r["category"], r["domain"])
        hit = corr.get(key) or corr.get(("*", r["domain"]))
        if key in adj:
            r["named"], r["why_named"] = adj[key][0], f"adjudicated: {adj[key][1]}"
        elif key in hum:
            r["named"], r["why_named"] = hum[key], "person, earlier blind draw"
        elif hit:
            r["named"], r["why_named"] = hit[0], f"correction: {hit[1]}"
        elif key in rev:
            r["named"], r["why_named"] = rev[key], "reviewed"
        elif (r["vendor"] == "1" and not r["override"] and k
              and k == c.norm(r["domain"]) and k not in lex.get(r["category"], set())):
            r["named"], r["why_named"] = 0, "R1: judge named the domain"
        else:
            r["named"], r["why_named"] = int(r["vendor"]), "map"
    return dmap


def _map() -> list[dict]:
    if not a12.DOMAIN_MAP.exists():
        raise SystemExit(f"no domain map at {a12.DOMAIN_MAP}; run answers12.py frame first")
    rows = c.read_csv(a12.DOMAIN_MAP)
    for r in rows:
        r["appearances"] = int(r["n_cited"]) + int(r["n_retrieved"])
    return rows


def weighted_draw(rows: list[dict], n: int, seed: int) -> list[dict]:
    """Efraimidis-Spirakis: key u**(1/w), the n largest; ties broken by (category, domain)."""
    rng = random.Random(seed)
    keyed = []
    for r in sorted(rows, key=lambda x: (x["category"], x["domain"])):
        w = r["appearances"]
        keyed.append((rng.random() ** (1.0 / w) if w > 0 else 0.0, r))
    keyed.sort(key=lambda kr: (-kr[0], kr[1]["category"], kr[1]["domain"]))
    return [r for _, r in keyed[:n]]


def example_urls() -> dict[tuple[str, str], list[str]]:
    out: dict[tuple[str, str], Counter] = defaultdict(Counter)
    for a in a12.load_all():
        for u in list(a["cited_urls"]) + list(a["retrieved_urls"]):
            if u:
                out[(a["category"], c.registered_domain(u))][u] += 1
    return {k: [u for u, _ in v.most_common(2)] for k, v in out.items()}


def category_brands(rows: list[dict]) -> list[dict]:
    cnt: dict[str, Counter] = defaultdict(Counter)
    for r in rows:
        for b in r["all_order"]:
            cnt[r["category"]][str(b).removeprefix("x:")] += 1
    return [{"category": cat, "brand": b, "n_answers": n}
            for cat in sorted(cnt) for b, n in cnt[cat].most_common()]


def category_options(rows: list[dict]) -> list[dict]:
    cnt: dict[str, Counter] = defaultdict(Counter)
    for r in rows:
        for b in r["all_order"]:
            if r["all_cats"].get(b) in a12.OPTION_CATS:
                cnt[r["category"]][str(b).removeprefix("x:")] += 1
    return [{"category": cat, "brand": b, "n_answers_as_option": n}
            for cat in sorted(cnt) for b, n in cnt[cat].most_common()]


def cmd_sample(n: int) -> None:
    if heldout_path(n).exists():
        raise SystemExit(f"{heldout_path(n).name} exists: each draw is made once")
    rows = a12.frame()  # rewrites the automatic map (deterministic) and needs the judge
    dmap = _map()
    earlier = drawn(n)
    shown = set()
    if n >= 4 and NAMED_IN_CHAT.exists():
        shown = {x.strip() for x in NAMED_IN_CHAT.read_text().splitlines()
                 if x.strip() and not x.startswith("#")}
    pool = [r for r in dmap if (r["category"], r["domain"]) not in earlier
            and r["domain"] not in shown]
    draw = weighted_draw(pool, N_HELDOUT, DRAW_SEEDS[n])
    urls = example_urls()
    order = sorted(draw, key=lambda r: (r["category"], r["domain"]))
    c.write_csv(heldout_path(n), [{"category": r["category"], "domain": r["domain"],
                                   "appearances": r["appearances"]} for r in order])
    sheet = []
    for i, r in enumerate(order, 1):
        ex = urls.get((r["category"], r["domain"]), [])
        sheet.append({"id": i, "category": r["category"], "domain": r["domain"],
                      "appearances": r["appearances"],
                      "example_url_1": ex[0] if ex else "",
                      "example_url_2": ex[1] if len(ex) > 1 else "",
                      "vendor": "", "note": ""})
    c.write_csv(blind_path(n), sheet)
    if n == 1:
        c.write_csv(BRANDS, category_brands(rows))
    if n >= 3:
        c.write_csv(OPTIONS, category_options(rows))
    tot = sum(r["appearances"] for r in dmap)
    cov = sum(r["appearances"] for r in draw)
    print(f"draw {n}: held back {len(draw)} of {len(pool)} (category, domain) pairs, "
          f"seed {DRAW_SEEDS[n]}; they carry {cov}/{tot} appearances ({cov / tot:.0%})")
    print(f"blind sheet -> {blind_path(n).relative_to(c.REPO)}")


def held(n: int) -> set[tuple[str, str]]:
    if not heldout_path(n).exists():
        raise SystemExit(f"make draw {n} first (audit_d12.py sample --draw {n})")
    return {(r["category"], r["domain"]) for r in c.read_csv(heldout_path(n))}


def cmd_review(top: int, n: int) -> None:
    h = drawn(n + 1)  # every draw so far stays out of the review list
    rest = [r for r in final_labels(_map(), n + 1) if (r["category"], r["domain"]) not in h]
    rest.sort(key=lambda r: (-r["appearances"], r["category"], r["domain"]))
    c.write_csv(REVIEW, rest[:top] if top else rest,
                ["category", "domain", "appearances", "n_cited", "n_retrieved", "auto_vendor",
                 "matched_key", "override", "vendor", "final", "why"])
    tot = sum(r["appearances"] for r in rest)
    shown = sum(r["appearances"] for r in (rest[:top] if top else rest))
    print(f"{min(top or len(rest), len(rest))} of {len(rest)} pairs outside the draws "
          f"({shown}/{tot} appearances) -> {REVIEW.relative_to(c.REPO)}")


def broad(r: dict) -> int:
    """Spec Audit D design note: the "broad" label set counts a pair the relabel pass
    called a different (adjacent) job as a vendor; a person's or adjudicated label stands."""
    if r["why"].startswith("relabel:") and "different category" in r["why"]:
        return 1
    return int(r["final"])


def cmd_score(signed_by: str, when: str, n: int) -> None:
    h = held(n)
    a12.frame()  # rebuild with the current overrides
    labels = c.read_csv(blind_path(n))
    blank = [r["id"] for r in labels if r["vendor"].strip() not in ("0", "1")]
    if blank:
        raise SystemExit(f"blind sheet: {len(blank)} rows without a 0/1 vendor label: "
                         f"{', '.join(blank[:10])}")
    if {(r["category"], r["domain"]) for r in labels} != h:
        raise SystemExit("blind sheet rows do not match the held-back draw")
    rows = final_labels(_map(), n)
    c.write_csv(SIGNED, [{**r, "map_vendor": r["vendor"], "vendor_named": r["named"],
                          "vendor_broad": broad(r), "vendor": r["final"]} for r in rows],
                ["category", "domain", "n_cited", "n_retrieved", "auto_vendor", "matched_key",
                 "override", "map_vendor", "vendor_named", "vendor_broad", "vendor", "why"])
    dmap = {(r["category"], r["domain"]): int(r["final"]) for r in rows}
    tp = fp = fn = tn = 0
    errors = []
    for r in labels:
        truth, pred = int(r["vendor"]), dmap[(r["category"], r["domain"])]
        tp += truth and pred
        fp += (not truth) and pred
        fn += truth and not pred
        tn += (not truth) and not pred
        if truth != pred:
            errors.append({"id": r["id"], "person": truth, "map": pred})
    prec = tp / (tp + fp) if tp + fp else None
    rec = tp / (tp + fn) if tp + fn else None
    sig = {"signed_by": signed_by, "date": when, "draw": n, "seed": DRAW_SEEDS[n],
           "n_domains": len(labels), "precision": prec, "recall": rec,
           "tp": tp, "fp": fp, "fn": fn, "tn": tn, "disagreements": errors,
           "domain_map_sha256": hashlib.sha256(SIGNED.read_bytes()).hexdigest(),
           "domain_map_rows": len(dmap)}
    SIGNOFF.write_text(json.dumps(sig, indent=1) + "\n")
    ok = prec is not None and rec is not None and prec >= 0.90 and rec >= 0.90
    print(f"draw {n}: precision {prec}, recall {rec} (tp {tp}, fp {fp}, fn {fn}, tn {tn}) -> "
          f"{'PASS' if ok else 'FAIL'}; {SIGNOFF.relative_to(c.REPO)}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    draws = sorted(DRAW_SEEDS)
    s = sub.add_parser("sample")
    s.add_argument("--draw", type=int, choices=draws, required=True)
    r = sub.add_parser("review")
    r.add_argument("--draw", type=int, choices=draws, required=True, help="latest draw made")
    r.add_argument("--top", type=int, default=0, help="0 = every pair")
    sc = sub.add_parser("score")
    sc.add_argument("--draw", type=int, choices=draws, required=True)
    sc.add_argument("--signed-by", required=True)
    sc.add_argument("--date", default=date.today().isoformat())
    a = ap.parse_args()
    if c.PHASE != "study":
        raise SystemExit("Audit D runs on the study tree: set EXP012_PHASE=study")
    if a.cmd == "sample":
        cmd_sample(a.draw)
    elif a.cmd == "review":
        cmd_review(a.top, a.draw)
    else:
        cmd_score(a.signed_by, a.date, a.draw)


if __name__ == "__main__":
    main()
