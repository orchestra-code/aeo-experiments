# Dataset release checklist: 012-source-churn-vs-shortlist

Files: `ai-shortlist-sources-answers.csv` (3,299 rows) and
`ai-shortlist-sources-mentions.csv` (20,475 rows), each with a datasheet, built by
`pipeline/27_release.py`.

## Content

- [x] Every column is a **derived feature or a public fact**: counts, flags, rates,
      category names, platform names, dates, seeded codes.
- [x] No customer prompt text, AI response text, or fan-out query text. No supplied page
      text, URLs or domains.
- [x] No customer, property, organization, or execution identifiers. Questions are seeded
      codes (`q_01`..`q_40`, `h_01`..`h_40`); vendors are seeded codes (`vNNN`, `hNN`) that
      do not match 010's codes.
- [x] Free-text columns: none beyond category, platform and classifier status values.

## Phrasing

- [x] The datasheets report rows as answers evaluated in this study.
- [x] Nothing states or implies totals for the Spyglasses database.

## Re-identification review

- [x] Vendor names: the release script scans every written file for all 1,120 lexicon
      names and aliases of 4+ characters and the 98 headphone names (whole word). Only
      ordinary words matched ("wave", "ones", "nothing"). No domain patterns.
- [x] The target vendor's identity is not released, only its class (well-known or
      lesser-known). Category plus seeded vendor code could narrow a vendor only to
      "one of the vendors in this category"; codes are reseeded per release.

## Licensing

- [x] CC BY 4.0 in both datasheets.
- [x] Third-party data: no page text or vendor content is released.

## Sign-off

- Name: ____Jim Wrubel__________  Date: _____9 DEC 2026_________
- Release gate run: `pipeline/27_release.py` exit 0 on 2026-12-09
