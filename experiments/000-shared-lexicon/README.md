# Shared brand lexicon

One brand lexicon, versioned and shared by every study that uses 009's 40 B2B prompts,
starting with 013. Until 013, each study copied the previous study's lexicon and
extended it (009 v2.1, 010 v3, 011 v1, 004 v1), so the same correction was curated and
reviewed again in each. From 013 on, an extension made during a study becomes a new
shared release that later studies inherit.

## Where the files are

The lexicon names brands, so the releases are not tracked. They live in the main
checkout under `experiments/000-shared-lexicon/data/raw/releases/` (gitignored):

- `r<N>.csv`: the release, same columns as 004's v1 (`canonical, aliases, category,
  decision, reason, match, n_answers, change`).
- `r<N>_changes.csv`: the rows added or changed against the previous release, with
  the reviewer's call for each.

## Rules

- Curation follows `009-claude-model-fidelity/harness/lexicon_rules.md` and the
  reviewer rules in 011's and 004's freeze records: the unit is the brand the answer
  names; renames and descriptive product lines merge; a brand named only as the source
  of a claim is dropped; retired products are dropped; options written as links count.
- Curation never reads arm labels.
- A person (Jim Wrubel) reviews flagged rows and rows matching five or more answers
  before a release is cut.
- A study pins one release by sha256 in its spec before any confirmatory metric. A
  study that needs an extension mid-study cuts the next release and pins that,
  recorded in its spec.
- Releases are never edited after they are cut.

## Releases

| Release | Date | sha256 | Rows | Built from | Reviewed by |
|---|---|---|---|---|---|
| r1 | 2026-11-17 | `89aa6ac0b401e7826a6506c2fc847927cc7e18b1bf178482e3d504e9869e0089` | 1,513 | 004's frozen v1, unchanged (011 v1 plus 60 rows from 004's wave 1) | Jim Wrubel (004 STOP 2, 2026-11-06) |
| r2 | 2026-12-22 | `c62402879bd2f788b7454ad269b9023403d51751f949ba5dfec5022e018c8f47` | 1,604 | r1 plus 91 rows from 004's waves 2 and 3 (004 deviation 1) | Jim Wrubel (004 STOP 2b, 2026-12-22) |
| r3 | 2026-12-23 | `a79738cffadc76b53bd6a0b484bd0fa5044edd628a67e7c11fa42f470fda7d13` | 1,605 | r2 plus one keep row and one alias from 004's Audit D (004 deviation 3) | Jim Wrubel (004 Audit D, 2026-12-23) |
