"""Stage 05: gate-checked public dataset -> data/public/.

One file, ``chatgpt-gemini-api-vs-app-answers.csv``: one row per answer evaluated in this
study (prompt x arm x wave, 599 rows; the one Gemini app error message is not an answer,
spec deviation 2), derived features only, with its datasheet. All five arms ship. The
prompts are not released again: they are 009's 40 synthetic prompts, already public as
``/datasets/009-claude-model-fidelity/claude-api-vs-claude-ai-prompts.csv``, and
``item_id`` joins the two files (``intent`` is read from that public file).

What ships and what does not (spec §3, docs/data-policy.md, and 009's release instruction
that no brand name from the answers appears in any public output). The rules are 011's:

- SHIPS: item, category, intent, arm, platform, wave, run date, the model string the
  answer reported, the reasoning setting sent (OpenAI arms), counts (brands, search calls,
  search queries, cited URLs and domains, evaluated URLs and domains, answer length),
  collection tallies (submissions, resubmitted), protocol flags (the ChatGPT app's question
  form was present, pilot prompt), the ORDERED brand list as per-release ``bNNNN`` codes
  (as scored, and with the apps' interface elements kept for R6), and the cited and
  evaluated registered-domain lists with their source class from 009's frozen domain map.
- PSEUDONYMIZED: brand names, always. Domains ship as ``site_NNNN`` codes when 009's map
  classes them as ``vendor``, when the map does not cover them, when they look like a cuid,
  or when the domain's name matches a name in the shared lexicon r3. Codes are assigned in
  a seeded random order, so a code says nothing about when or where a brand first
  appeared. No mapping is published.
- NEVER SHIPS: answer text, its hash, search-query text, full URLs, task or response ids,
  cost estimates per answer (aggregates are in the results report), and the leaked system
  prompts of the pilot.

After the gate, every cell and the datasheet are scanned with the lexicon's own matching
rule (each alias, case-sensitive or not as the lexicon says, on word boundaries). One hit
stops the release.

The technical gate (``aeo_research.release_dataset``) enforces the allow-list and the
content scans; the human checklist in ``results/release-checklist.md`` covers the
judgment calls. Do not commit data/public/ until that checklist is signed.

Usage (repo root):
  uv run python experiments/004-api-vs-ui/pipeline/05_release.py
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
from common import (
    ALL_ARMS,
    EXP,
    RESULTS,
    SEED,
    STUDY_LEXICON,
    STUDY_LEXICON_SHA256,
    Mode,
    exp004,
    load_frame,
    sha256_file,
)

from aeo_research import ColumnSpec, Datasheet, release_dataset
from aeo_research.anonymize import CUID_PATTERN

SLUG = "chatgpt-gemini-api-vs-app-answers"
STUDY = "004-api-vs-ui"
PUBLIC = EXP / "data" / "public"
DOMAIN_MAP_009 = (exp004.MAIN / "experiments" / "009-claude-model-fidelity" / "data" / "raw"
                  / "domain_map_v1.csv")
PROMPTS_FILE = (EXP.parents[1] / "site" / "public" / "datasets" / "009-claude-model-fidelity"
                / "claude-api-vs-claude-ai-prompts.csv")
PROMPTS_DATASET = "/datasets/009-claude-model-fidelity/claude-api-vs-claude-ai-prompts.csv"
AUDIT_D = RESULTS / "audit_d_score.json"

#: Domains of these classes name a vendor, so they ship as codes.
PSEUDONYMIZED_CLASSES = {"vendor"}
#: As in 011: a lexicon name at least SUBSTRING_MIN long hides any domain whose name
#: contains it, one at least PREFIX_MIN long hides a domain whose name starts with it, and
#: any name hides an exact match.
SUBSTRING_MIN = 5
PREFIX_MIN = 4
UNCLASSIFIED = "unclassified"
#: The study's own instruments, which the dataset and datasheet must name (the ``gemini``
#: platform, ``gemini-3.5-flash-lite``, Google Search grounding). The lexicon holds both as
#: DROP rows (a buyer's other system in a warehouse or SSO answer), so they are never
#: counted as brands. They are exempt from the text scan only; the domain-name rule still
#: codes any domain named after them.
INSTRUMENT_NAMES = {"gemini", "google"}

ARM_DESCRIPTION = {
    "cg_ui": "the logged-out ChatGPT app as DataForSEO's ChatGPT scraper collects it, web "
             "search forced on, United States, English (the ChatGPT reference)",
    "cg_api_low": "OpenAI Responses API, gpt-6-luna, reasoning effort none (reasoning off), "
                  "no system prompt, web search with the user location set to the United "
                  "States",
    "cg_api_plain": "OpenAI Responses API, gpt-6-luna, OpenAI's default reasoning effort "
                    "(medium), no system prompt, web search with the user location set to "
                    "the United States",
    "gm_ui": "the free Gemini app as DataForSEO's Gemini scraper collects it, Auto model "
             "choice, United States, English (the Gemini reference)",
    "gm_api_plain": "Gemini API, gemini-3.5-flash-lite, default thinking, no system prompt, "
                    "Google Search grounding (which has no location setting)",
}

COLUMNS = [
    ColumnSpec("item_id", "Study prompt id, b2b_01 to b2b_40; joins 009's prompts file"),
    ColumnSpec("category", "Software category the prompt is about (20 categories, 2 prompts "
                           "each)"),
    ColumnSpec("intent", "shortlist (a buyer with a concrete company profile asks for "
                         "options) or evaluate (a buyer describes a use case and asks how the "
                         "top options compare), from 009's prompts file"),
    ColumnSpec("arm", "Setup that produced the answer; see the notes for the five arms"),
    ColumnSpec("platform", "chatgpt or gemini. Each platform's app arm is the reference for "
                           "its API arms"),
    ColumnSpec("wave", "Collection day, 1 to 3"),
    ColumnSpec("run_date", "Collection date of the wave"),
    ColumnSpec("model_version", "Model string the answer reported: the API's model id, or the "
                                "model DataForSEO reported for the app", public_fact=True),
    ColumnSpec("reasoning_effort", "Reasoning effort sent to the OpenAI API: none or medium "
                                   "(OpenAI's default). Empty for the other arms"),
    ColumnSpec("n_brands", "Count of distinct in-category brands the answer named (shared "
                           "lexicon r3)"),
    ColumnSpec("brand_codes", "Pipe-joined pseudonymous brand codes in first-mention order, "
                              "as scored. One code is one brand everywhere in this file; the "
                              "mapping to names is not published"),
    ColumnSpec("brand_codes_interface_kept", "The same, with the apps' interface elements "
                                             "kept (robustness check R6). For cg_ui: the "
                                             "clarifying-question form and image captions; "
                                             "for gm_ui: follow-up chips, chip forms and "
                                             "media markup. Equal to brand_codes for the API "
                                             "arms"),
    ColumnSpec("searched", "1 if the answer searched the web. For gm_ui, which reports no "
                           "searches, 1 if it reported sources"),
    ColumnSpec("n_search_calls", "Count of web_search_call items (OpenAI arms only; empty "
                                 "elsewhere)"),
    ColumnSpec("n_search_terms", "Count of search queries the instrument reported: "
                                 "DataForSEO's search queries for cg_ui, search-action queries "
                                 "for the OpenAI arms, webSearchQueries for gm_api_plain. "
                                 "Empty for gm_ui. The query text is not released"),
    ColumnSpec("n_cited_urls", "Count of cited URLs: DataForSEO sources (apps), url_citation "
                               "annotations (OpenAI), grounding chunks a support cites "
                               "(Gemini API)"),
    ColumnSpec("n_cited_domains", "Count of distinct registered domains cited"),
    ColumnSpec("cited_domains", "Pipe-joined registered domains cited, first-seen order. "
                                "Domains 009's frozen map classes as publisher, review "
                                "marketplace, analyst or other appear as domains (public web "
                                "facts); vendor, unmapped and brand-named domains appear as "
                                "site_NNNN codes. For gm_api_plain the domain is the grounding "
                                "chunk's title, since its URLs are redirect links",
               public_fact=True),
    ColumnSpec("cited_domain_classes", "Pipe-joined source class of each cited domain, "
                                       "aligned with cited_domains (009's frozen domain map "
                                       "v1; 'unclassified' when the map does not cover it)",
               public_fact=True),
    ColumnSpec("n_evaluated_urls", "Count of evaluated URLs: DataForSEO search_results "
                                   "(cg_ui), sources (gm_ui), web_search_call sources "
                                   "(OpenAI), every grounding chunk (Gemini API)"),
    ColumnSpec("n_evaluated_domains", "Count of distinct registered domains evaluated"),
    ColumnSpec("evaluated_domains", "Pipe-joined registered domains evaluated, same coding as "
                                    "cited_domains", public_fact=True),
    ColumnSpec("chars", "Length of the scored text in characters"),
    ColumnSpec("submissions", "DataForSEO submissions the cell needed (app arms; 1 unless an "
                              "error message was resubmitted). Empty for the API arms"),
    ColumnSpec("attempts", "API attempts the cell needed (API arms; 1 unless a call failed "
                           "and was retried). 1 for the app arms"),
    ColumnSpec("resubmitted", "1 if an app answer was resubmitted after an error message "
                              "(robustness check R10)"),
    ColumnSpec("app_form", "1 if the ChatGPT app answer ended in a clarifying-question form, "
                           "which is stripped before scoring (spec deviation 3)"),
    ColumnSpec("pilot_item", "1 if the item was one of the 10 pilot prompts (robustness "
                               "check R9)"),
]


# ----------------------------------------------------------------- lexicon (as in 011)


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def lexicon_names(path: Path = STUDY_LEXICON) -> list[tuple[str, bool]]:
    """Every alias in the lexicon (keep and drop rows) with its case-sensitivity flag, plus
    the canonical name of every case-insensitive row (011's rule)."""
    names: set[tuple[str, bool]] = set()
    with path.open(newline="") as f:
        for r in csv.DictReader(f):
            cs = r.get("match") == "cs"
            for a in r["aliases"].split("|"):
                if a.strip():
                    names.add((a.strip(), cs))
            if not cs and r["canonical"].strip():
                names.add((r["canonical"].strip(), False))
    return sorted(names)


def name_patterns(names: list[tuple[str, bool]]) -> list[re.Pattern]:
    """The lexicon's matching rule, less the study's instrument names."""
    return [re.compile(rf"(?<![\w&]){re.escape(a)}(?![\w&])", 0 if cs else re.I)
            for a, cs in names if a.lower() not in INSTRUMENT_NAMES]


def lexicon_hits(text: str, patterns: list[re.Pattern]) -> list[str]:
    return [p.pattern for p in patterns if p.search(text)]


def normed_names(names: list[tuple[str, bool]]) -> set[str]:
    out = set()
    for a, _ in names:
        for variant in (a, a.replace("&", " and ")):
            if norm(variant):
                out.add(norm(variant))
    return out


def brand_named_domain(domain: str, normed: set[str]) -> bool:
    label = norm(domain.rsplit(".", 1)[0])
    return any(label == n or (len(n) >= PREFIX_MIN and label.startswith(n))
               or (len(n) >= SUBSTRING_MIN and n in label) for n in normed)


# ----------------------------------------------------------------- build


def code_map(values: set[str], prefix: str, rng: np.random.Generator) -> dict[str, str]:
    """Per-release codes in a seeded random order (no first-appearance signal)."""
    ordered = sorted(values)
    perm = rng.permutation(len(ordered))
    return {ordered[k]: f"{prefix}{i + 1:04d}" for i, k in enumerate(perm)}


def load_classes(path: Path = DOMAIN_MAP_009) -> dict[str, str]:
    out = {}
    with path.open(newline="") as f:
        for r in csv.DictReader(f):
            cls = (r.get("reviewer_class") or "").strip() or (r.get("suggested_class") or "").strip()
            out[r["registered_domain"]] = cls or "other"
    return out


def load_intent(path: Path = PROMPTS_FILE) -> dict[str, str]:
    with path.open(newline="") as f:
        return {r["item_id"]: r["intent"] for r in csv.DictReader(f)}


def flag(series: pd.Series) -> pd.Series:
    return series.map(lambda v: None if v is None or (isinstance(v, float) and np.isnan(v))
                      else int(bool(v))).astype("Int64")


def count(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce").round().astype("Int64")


def as_list(v) -> list:
    return v if isinstance(v, list) else []


def build_release(df: pd.DataFrame, classes: dict[str, str], names: list[tuple[str, bool]],
                  intent: dict[str, str], seed: int = SEED):
    """The public frame plus the two code maps (never published)."""
    rng = np.random.default_rng(seed)
    brand_codes = code_map({b for col in ("brands", "brands_markup") for bs in df[col]
                            for b in as_list(bs)}, "b", rng)

    normed = normed_names(names)
    all_domains = {d for col in ("cited_domains", "evaluated_domains") for ds in df[col]
                   for d in as_list(ds)}
    hidden = {d for d in all_domains
              if classes.get(d) in PSEUDONYMIZED_CLASSES or d not in classes
              or CUID_PATTERN.search(d) or brand_named_domain(d, normed)}
    site_codes = code_map(hidden, "site_", rng)

    def show(domains) -> str:
        return "|".join(site_codes.get(d, d) for d in as_list(domains))

    def codes(bs) -> str:
        return "|".join(brand_codes[b] for b in as_list(bs))

    is_ui = df["arm"].isin(["cg_ui", "gm_ui"])
    if set(df["item_id"]) - set(intent):
        raise SystemExit("an item_id is missing from 009's prompts file")
    out = pd.DataFrame({
        "item_id": df["item_id"],
        "category": df["category"],
        "intent": df["item_id"].map(intent),
        "arm": df["arm"],
        "platform": df["platform"],
        "wave": df["wave"].astype(int),
        "run_date": df["run_date"],
        "model_version": df["model"],
        "reasoning_effort": df["reasoning_effort"].where(df["reasoning_effort"].notna(), None),
        "n_brands": df["n_brands"].astype(int),
        "brand_codes": df["brands"].map(codes),
        "brand_codes_interface_kept": df["brands_markup"].map(codes),
        "searched": flag(df["searched"]),
        "n_search_calls": count(df["n_search_calls"]),
        "n_search_terms": count(df["n_queries"]),
        "n_cited_urls": count(df["n_cited"]),
        "n_cited_domains": count(df["n_cited_domains"]),
        "cited_domains": df["cited_domains"].map(show),
        "cited_domain_classes": df["cited_domains"].map(
            lambda ds: "|".join(classes.get(d, UNCLASSIFIED) for d in as_list(ds))),
        "n_evaluated_urls": count(df["n_evaluated"]),
        "n_evaluated_domains": df["evaluated_domains"].map(lambda ds: len(as_list(ds)))
                                                      .astype("Int64"),
        "evaluated_domains": df["evaluated_domains"].map(show),
        "chars": df["chars"].astype(int),
        "submissions": count(df["submissions"]).where(is_ui, pd.NA),
        "attempts": count(df["attempts"]),
        "resubmitted": flag(df["resubmitted"]),
        "app_form": flag(df["app_form"]),
        "pilot_item": flag(df["pilot_prompt"]),
    })
    if out["model_version"].isna().any():
        raise SystemExit("a row has no model string")
    if (out["n_brands"] != out["brand_codes"].map(lambda s: len(s.split("|")) if s else 0)).any():
        raise SystemExit("n_brands disagrees with brand_codes")
    api = ~is_ui
    if (out.loc[api, "brand_codes"] != out.loc[api, "brand_codes_interface_kept"]).any():
        raise SystemExit("an API arm's brand list changes with interface elements kept")
    re_low = out.loc[out["arm"] == "cg_api_low", "reasoning_effort"].unique().tolist()
    re_plain = out.loc[out["arm"] == "cg_api_plain", "reasoning_effort"].unique().tolist()
    if re_low != ["none"] or re_plain != ["medium"]:
        raise SystemExit(f"unexpected reasoning settings: {re_low}, {re_plain}")
    per_wave = out.groupby("wave")["run_date"].nunique()
    if (per_wave != 1).any():
        raise SystemExit(f"arms disagree on a wave's date: {per_wave.to_dict()}")
    for col in ("brand_codes", "brand_codes_interface_kept", "cited_domains",
                "evaluated_domains"):
        tokens = {t for v in out[col].dropna() for t in v.split("|") if t}
        if tokens & (hidden | set(brand_codes)):
            raise SystemExit(f"{col}: a withheld name appears in the clear")
    return out, brand_codes, site_codes


def scan_text(text: str, patterns: list[re.Pattern], where: str) -> None:
    hits = lexicon_hits(text, patterns)
    if hits:
        raise SystemExit(f"{where}: lexicon name found ({len(hits)} patterns, e.g. {hits[:3]})")


def scan_frame(out: pd.DataFrame, patterns: list[re.Pattern], normed: set[str]) -> None:
    for col in out.columns:
        values = {str(v) for v in out[col].dropna().unique()}
        for v in values:
            for token in v.split("|"):
                if re.fullmatch(r"(b|site_)\d{4}", token):
                    continue
                scan_text(token, patterns, f"column {col}")
                if col in ("cited_domains", "evaluated_domains") and brand_named_domain(token, normed):
                    raise SystemExit(f"column {col}: a brand-named domain is in the clear")


def main() -> None:
    df, meta = load_frame(Mode())
    if int(df["synthetic"].max()) == 1:
        raise SystemExit("refusing to release a SYNTHETIC frame")
    if set(df["arm"]) != set(ALL_ARMS):
        raise SystemExit(f"unexpected arms: {sorted(set(df['arm']))}")
    if sha256_file(STUDY_LEXICON) != STUDY_LEXICON_SHA256 or \
            meta.get("lexicon_sha256") != STUDY_LEXICON_SHA256:
        raise SystemExit("the frame or the lexicon file is not the pinned r3")
    audit = json.loads(AUDIT_D.read_text())
    if not (audit.get("passes") and audit.get("signed_by")
            and audit.get("lexicon_sha256") == STUDY_LEXICON_SHA256):
        raise SystemExit("no signed Audit D pass on r3")

    names = lexicon_names()
    patterns = name_patterns(names)
    normed = normed_names(names)
    out, brand_codes, site_codes = build_release(df, load_classes(), names, load_intent())
    scan_frame(out, patterns, normed)

    waves = out.groupby("wave")["run_date"].first()
    missing = meta.get("missing", [])
    paths = release_dataset(
        out,
        COLUMNS,
        PUBLIC,
        Datasheet(
            title="ChatGPT and Gemini, API vs app: brands named and domains cited, 40 B2B "
                  "software prompts, 5 setups, 3 days",
            dataset_slug=SLUG,
            study=STUDY,
            unit="answers",
            notes=[
                f"One row per answer evaluated in this study: {out['item_id'].nunique()} "
                f"synthetic B2B software prompts x {out['arm'].nunique()} setups (arms) x "
                f"{out['wave'].nunique()} waves ("
                + ", ".join(f"wave {w}: {d}" for w, d in waves.items()) + "). "
                + (f"{len(missing)} cell is missing: one Gemini app answer in wave 3 was the "
                   "app's error message, which is not an answer (spec deviation 2)."
                   if len(missing) == 1 else f"{len(missing)} cells are missing."),
                "The prompts are the 40 synthetic prompts of experiment 009, already "
                f"published as {PROMPTS_DATASET}. They are not repeated here; item_id joins "
                "the two files.",
                "The arms are: " + "; ".join(f"`{a}`: {ARM_DESCRIPTION[a]}" for a in ALL_ARMS)
                + ".",
                "The app arms are DataForSEO's view of the logged-out ChatGPT page and the "
                "free Gemini app, not hand-collected sessions. Logged-in, paid and Workspace "
                "accounts may get other models.",
                "Brands are the in-category brands an answer names, matched with the shared "
                f"lexicon release r3 (sha256 {STUDY_LEXICON_SHA256[:12]}; Audit D on "
                f"{audit['rows']} answers: precision {audit['precision']:.3f}, recall "
                f"{audit['recall']:.3f}). For cg_ui, the app's clarifying-question form and "
                "image captions are stripped before matching, and for gm_ui the app's "
                "interface markup; brand_codes_interface_kept keeps them. Brands ship as "
                f"bNNNN codes ({len(brand_codes)} codes). Vendor sites, domains 009's frozen "
                "source-class map does not cover, and domains whose name matches a lexicon "
                f"name ship as site_NNNN codes ({len(site_codes)} codes). Codes are per "
                "release and no mapping is published.",
                "Cited and evaluated URLs come from different fields on each instrument (see "
                "the column notes), so part of any difference in domains between an app and "
                "an API comes from the measure.",
                "Cost estimates are aggregated per arm in the study's results report, not "
                "per answer.",
                "Answer text, answer hashes, search-query text, full URLs and task or "
                "response ids are not released.",
            ],
        ),
    )
    scan_text(paths["datasheet"].read_text(), patterns, "datasheet")
    print(f"released: {paths['csv']}\n          {paths['datasheet']}")
    clear = {t for col in ("cited_domains", "evaluated_domains") for v in out[col].dropna()
             for t in v.split("|") if t and not t.startswith("site_")}
    print(f"rows {len(out)}, columns {len(out.columns)}, brand codes {len(brand_codes)}, "
          f"site codes {len(site_codes)}, clear domains {len(clear)}")
    print("lexicon scan: 0 hits in the CSV and the datasheet")
    print("Do not commit data/public/ until results/release-checklist.md is signed.")


if __name__ == "__main__":
    main()
