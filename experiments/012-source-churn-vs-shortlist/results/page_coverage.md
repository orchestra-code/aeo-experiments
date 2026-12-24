# Experiment 012: page coverage and prior knowledge (exploratory)

Not pre-registered: added after the results (2026-12-09). Description only, no test. Claude API, Part C. A vendor is named on a page when its lexicon name or an alias appears as a whole word (case-insensitive) in the page's title or text. Prior = the vendor's shortlist rate in the `none` arm (known: at least 6 of 8; unknown: at most 2 of 8). Cells: mean `set_a` shortlist rate over vendor-prompt pairs (number of pairs).

Vendor-prompt pairs named on at least one `set_a` page: 495.

| Prior knowledge | 1 page | 2 or more, under half | half or more |
|---|---|---|---|
| known | 0.28 (19) | 0.53 (45) | 0.77 (96) |
| middle | 0.12 (12) | 0.22 (22) | 0.21 (10) |
| unknown | 0.05 (140) | 0.07 (114) | 0.10 (37) |

- Vendors shortlisted in at least half of `set_a` runs: 135; median share of pages naming them 0.60; share named on at least half the pages 0.61.
- Targets, mean share of `set_a` pages naming them: well-known 0.57 (14), lesser-known 0.30 (14).
