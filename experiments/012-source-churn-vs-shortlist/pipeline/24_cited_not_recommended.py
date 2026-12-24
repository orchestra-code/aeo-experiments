"""Exploratory, not pre-registered (spec deviation 4): "cited, never recommended".

A vendor whose own site is cited in a category's answers while the company is never
presented as an option (top choice, one of many, or cautioned against) in that
category's answers. Description only, no test.

Scope: the organic search-on answers (Part A arms and the OpenAI search arm), by panel.
"Never recommended" is checked two ways: on the same platform, and on any platform.

A cited vendor domain is tied to a company by the domain map's lexicon key, else by its
domain stem against the out-of-lexicon names the judge read in that category. A vendor
with neither was not named at all in the category, which counts as never recommended.

Writes ``results/cited_not_recommended.md`` (counts and shares only) and the private
per-domain list ``data/raw/study/cited_not_recommended.csv`` (names domains; never
committed). Label sets as in spec deviation 5.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C

ARMS = ("dfs_chatgpt", "dfs_gemini", "opus55_plain", "openai_search")
SETS = {"main": "vendor", "broad": "vendor_broad", "named": "vendor_named"}
OPTION = ("top_choice", "one_of_many", "cautioned_against")


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower().removeprefix("x:"))


def lexicon_aliases() -> dict[tuple[str, str], set[str]]:
    sys.path.insert(0, str(C.HARNESS))
    import common12

    return common12.lexicon_v3()[1]


def load_map() -> dict[tuple[str, str], dict]:
    with open(C.MAIN_RAW / "domain_map_signed.csv") as f:
        return {(r["category"], r["domain"]): r for r in csv.DictReader(f)}


def main() -> None:
    dmap = load_map()
    rows = [json.loads(line) for line in (C.INTERIM / "main" / "answers.jsonl").read_text().splitlines()]
    rows = [r for r in rows if r["usable"] and r["arm"] in ARMS]

    # options[(panel, category, platform)] = brand keys presented as options
    options: dict[tuple, set] = defaultdict(set)
    named: dict[tuple, set] = defaultdict(set)  # every brand name read, any role
    cited: dict[tuple, Counter] = defaultdict(Counter)  # (panel, cat, platform) -> domain apps
    for r in rows:
        k = (r["panel"], r["category"], r["platform"])
        opts = set(r["R_all"]) | {b for b, c in r["cats"].items() if c in OPTION}
        options[k] |= opts
        named[k] |= set(r["M_all"])
        for d in r["dom"]:
            cited[k][d] += 1

    alias_norms: dict[tuple[str, str], set[str]] = defaultdict(set)  # (cat, key) -> norms
    for (cat, canon), al in lexicon_aliases().items():
        alias_norms[(cat, canon.lower())] = {norm(canon)} | {norm(a) for a in al}

    def company_keys(cat: str, d: str, m: dict, names: set) -> set:
        """Brand keys in the category's answers that are this domain's company.

        Exact: the map's key or the domain (with or without its suffix) equals the brand
        or one of its lexicon aliases. Prefix or suffix: the domain stem (3+ characters)
        starts or ends the brand's name, which covers parents and products
        (a cloud's own domain and its warehouse product, a suite and its module).
        """
        stem = norm(d.split(".")[0])
        exact = {norm(d), stem}
        if m.get("matched_key"):
            exact.add(norm(m["matched_key"]))
        keys = set()
        for b in names:
            ns = alias_norms.get((cat, b), set()) | {norm(b)}
            if ns & exact or (len(stem) >= 3 and any(n.startswith(stem) or n.endswith(stem)
                                                     for n in ns)):
                keys.add(b)
        return keys

    out_rows = []
    summary: dict[tuple, Counter] = defaultdict(Counter)
    for (panel, cat, plat), doms in cited.items():
        opts_any = set().union(*(options[k] for k in options if k[:2] == (panel, cat)))
        names_any = set().union(*(named[k] for k in named if k[:2] == (panel, cat)))
        for d, n in doms.items():
            m = dmap.get((cat, d))
            if m is None:
                continue
            keys = company_keys(cat, d, m, names_any)
            rec_same = bool(keys & options[(panel, cat, plat)])
            rec_any = bool(keys & opts_any)
            out_rows.append({"panel": panel, "category": cat, "platform": plat, "domain": d,
                             "company_key": "|".join(sorted(keys)), "appearances": n,
                             "named_in_category": bool(keys & names_any),
                             "recommended_same_platform": rec_same,
                             "recommended_any_platform": rec_any,
                             **{f"is_{s}": int(m.get(col) or m["vendor"]) for s, col in SETS.items()}})
            for s, col in SETS.items():
                if not int(m.get(col) or m["vendor"]):
                    continue
                c = summary[(panel, plat, s)]
                c["vendor_domains"] += 1
                c["vendor_apps"] += n
                if not rec_same:
                    c["nr_same_domains"] += 1
                    c["nr_same_apps"] += n
                if not rec_any:
                    c["nr_any_domains"] += 1
                    c["nr_any_apps"] += n
                    if not keys & names_any:
                        c["nr_any_unnamed_domains"] += 1

    priv = C.MAIN_RAW / "cited_not_recommended.csv"
    with open(priv, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out_rows[0]))
        w.writeheader()
        w.writerows(sorted(out_rows, key=lambda r: (r["panel"], r["category"], r["platform"],
                                                    -r["appearances"])))

    # categories with at least one never-recommended cited vendor (main labels, any platform)
    cat_hits: dict[str, set] = defaultdict(set)
    cat_all: dict[str, set] = defaultdict(set)
    for r in out_rows:
        if r["is_main"]:
            cat_all[r["panel"]].add(r["category"])
            if not r["recommended_any_platform"]:
                cat_hits[r["panel"]].add(r["category"])

    def pct(a: int, b: int) -> str:
        return f"{a / b:.2f}" if b else "n/a"

    md = ["# Experiment 012: cited, never recommended (exploratory)", "",
          "Not pre-registered (spec deviation 4). Description only, no test. A cited vendor "
          "is a domain labeled vendor in the signed map (the company's own site markets a "
          "product for the category's job) that an answer cites. \"Never recommended\" means "
          "the company is never presented as an option (top choice, one of many, or cautioned "
          "against) in that category's answers: on the same platform, or on any of the four "
          "platforms. Domains are counted once per category and platform; appearances count "
          "answers.", ""]
    for panel in sorted({k[0] for k in summary}):
        md += [f"## Panel `{panel}`", "",
               f"Categories with a cited vendor: {len(cat_all[panel])}; with at least one "
               f"cited vendor never recommended on any platform (main labels): "
               f"{len(cat_hits[panel])}.", "",
               "| Platform | Label set | Cited vendor domains | Never recommended, same platform "
               "(share of domains) | Share of cited vendor appearances | Never recommended, "
               "any platform (share of domains) | Share of appearances | Of those, never "
               "named at all |",
               "|---|---|---|---|---|---|---|---|"]
        for plat in sorted({k[1] for k in summary if k[0] == panel}):
            for s in SETS:
                c = summary.get((panel, plat, s))
                if not c:
                    continue
                md.append(f"| {plat} | {s} | {c['vendor_domains']} | {c['nr_same_domains']} "
                          f"({pct(c['nr_same_domains'], c['vendor_domains'])}) | "
                          f"{pct(c['nr_same_apps'], c['vendor_apps'])} | {c['nr_any_domains']} "
                          f"({pct(c['nr_any_domains'], c['vendor_domains'])}) | "
                          f"{pct(c['nr_any_apps'], c['vendor_apps'])} | "
                          f"{c['nr_any_unnamed_domains']} |")
        md.append("")
    (C.RESULTS / "cited_not_recommended.md").write_text("\n".join(md))
    print(f"24_cited_not_recommended: {len(out_rows)} rows -> "
          f"{(C.RESULTS / 'cited_not_recommended.md').relative_to(C.REPO)}, private list "
          f"{priv.relative_to(C.REPO)}")


if __name__ == "__main__":
    main()
