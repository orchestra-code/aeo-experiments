# Experiment 012 model

## H_pos (positive control; the study stops if it fails)

Within-prompt retention minus cross-category retention (same arm, same run); needs at least 0.10 with the 90% interval above 0.

| Platform | Set | Within | Cross | Difference [90% CI] | Cross pairs | Result |
|---|---|---|---|---|---|---|
| ChatGPT | shortlist R | 0.84 | 0.01 | 0.83 [0.81, 0.86] | 4560 | PASS |
| ChatGPT | cited third party | 0.30 | 0.01 | 0.28 [0.24, 0.33] | 4560 | PASS |
| Gemini | shortlist R | 0.74 | 0.01 | 0.73 [0.69, 0.77] | 4522 | PASS |
| Gemini | cited third party | 0.17 | 0.01 | 0.16 [0.10, 0.22] | 4522 | PASS |
| Claude API | shortlist R | 0.82 | 0.01 | 0.81 [0.79, 0.83] | 4560 | PASS |
| Claude API | cited third party | 0.45 | 0.02 | 0.43 [0.39, 0.48] | 4560 | PASS |

## H_pos_C (manipulation check; Part C stops if it fails)

- Document citations over all pointed-to sources in `set_a`: 1.00 [1.00, 1.00] (6567 document citations, 0 URLs written from memory); need at least 0.80: PASS.
- Cited-domain overlap `set_a` x `set_b` (pooled Dice): 0.06 [0.03, 0.08]; cited-URL overlap 0.00; need below 0.30: PASS.
- Part C prompts (Audit H pass): 29.

## H_pla (placebo)

The H1 gap on one seeded random half of the prompts (drawn within intent) minus the other half, +/-0.10; must not be real (null or negligible expected; inconclusive is reported, not a failure).

- ChatGPT: 0.05 [-0.01, 0.12] -> Inconclusive: do not claim a null (gap 0.42 and 0.37)  (note: inconclusive at this size, not a failure; half-width 0.07)
- Claude API: -0.10 [-0.21, 0.01] -> Inconclusive: do not claim a null (gap 0.24 and 0.34)  (note: inconclusive at this size, not a failure; half-width 0.11)

## Primary family (Holm)

Family alpha 0.05 (one-sided); tests ranked by p; rank k uses the two-sided interval at level 1 - 2 x 0.05 / (m - k + 1). H1 p = share of draws at or below 0.10; H3 and H5 p = TOST p at +/-0.10; H6 p = share of draws at or below 0.

| Test | Within or set A | Across or redacted | Estimate [90% CI] | Holm rank | CI level | Holm CI | p | Holm p | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| H1 ChatGPT | 0.84 | 0.45 | 0.39 [0.36, 0.43] | 1 | 0.980 | [0.35, 0.44] | 0.0000 | 0.0000 | Supported: larger by more than the margin |
| H1 Claude API | 0.82 | 0.53 | 0.29 [0.24, 0.35] | 2 | 0.975 | [0.22, 0.37] | 0.0000 | 0.0000 | Supported: larger by more than the margin |
| H3 Claude API search on vs off | 0.82 | 0.71 | 0.11 [0.08, 0.13] | 4 | 0.950 | [0.08, 0.14] | 0.6865 | 1.0000 | Real effect: report it, revise the thesis |
| H5 swapped sources (set A vs set B) | 0.87 | 0.67 | 0.20 [0.17, 0.25] | 5 | 0.900 | [0.17, 0.25] | 1.0000 | 1.0000 | Real effect: report it, revise the thesis |
| H6 being named (set A vs redacted, real name) | 0.30 | 0.02 | 0.28 [0.18, 0.39] | 3 | 0.967 | [0.15, 0.42] | 0.0000 | 0.0000 | Real effect: report it, revise the thesis (one-sided > 0: supported) |

| Result | Conclusion |
|---|---|
| Interval inside the band | Practically equivalent: publishable null |
| Interval excludes 0, extends beyond the band | Real effect: report it, revise the thesis |
| Interval excludes 0, inside the band | Detectable but negligible |
| Interval wider than the band and includes 0 | Inconclusive: do not claim a null |

H1 is a margin test (one-sided, H0: gap <= 0.10): supported when the lower bound is above
0.10. H6 and H6b are one-sided (greater than 0): supported when the lower bound is above 0;
they also get the four-way reading above with the 0.10 SESOI, and an interval wholly below 0
reads "opposite direction" (not a real effect in the hypothesized direction).

- H1 ChatGPT retrieved-list rule: 239 of 240 answers have a list; 40 of 40 prompts kept (need 4 runs each and 20 prompts).
- H1 Claude API retrieved-list rule: 240 of 240 answers have a list; 40 of 40 prompts kept (need 4 runs each and 20 prompts).

## Secondary (unadjusted 90% intervals)

| Test | Estimate [90% CI] | Detail | Verdict |
|---|---|---|---|
| H2 ChatGPT | -0.09 [-0.16, -0.03] | 28 prompts, 141 no-shared pairs | Real effect: report it, revise the thesis |
| H2 Gemini | -0.02 [-0.13, 0.08] | 7 prompts, 39 no-shared pairs | Inconclusive: do not claim a null |
| H2 Claude API | -0.01 [-0.08, 0.06] | 23 prompts, 82 no-shared pairs | Practically equivalent: publishable null |
| H3b OpenAI API search on vs off | 0.07 [0.05, 0.09] | within 0.82, across 0.75, 40 prompts | Detectable but negligible |
| H7 ChatGPT | 0.00 [-0.03, 0.04] | same-day 0.30 (120 pairs), next-day 0.30 (320 pairs) | Practically equivalent: publishable null (band +/-0.05) |
| H7 Gemini | 0.02 [-0.03, 0.08] | same-day 0.22 (119 pairs), next-day 0.20 (316 pairs) | Inconclusive: do not claim a null (band +/-0.05) |
| H7 Claude API | -0.00 [-0.04, 0.03] | same-day 0.46 (80 pairs), next-day 0.46 (320 pairs) | Practically equivalent: publishable null (band +/-0.05) |
| H6b lesser-known minus well-known | -0.42 [-0.63, -0.20] | lesser-known 0.07 (14 targets), well-known 0.49 (14 targets) | Opposite direction (interval below 0): not supported |
| H6 described: set A minus redacted (name or label) | 0.22 [0.13, 0.33] | set A 0.30, other arm 0.08 | Real effect: report it, revise the thesis |
| H6 name-only arm: set A minus name-only (real name) | 0.30 [0.19, 0.42] | set A 0.30, other arm 0.00 | Real effect: report it, revise the thesis |
| H6 described: set A minus name-only (name or label) | 0.11 [0.04, 0.19] | set A 0.30, other arm 0.19 | Real effect: report it, revise the thesis |
| H8 prior share (set A shortlist also in none) | 0.88 [0.84, 0.92] | 1043 appearances | DESCRIPTIVE |
| H9 outside the documents (set A shortlist named in no document) | 0.00 [0.00, 0.01] | 1043 appearances | DESCRIPTIVE |

## Generalization: consumer panel (H1, unadjusted; no cross-category control)

- ChatGPT: R 0.85, retrieved third party 0.56, gap 0.29 [0.26, 0.33] -> Supported: larger by more than the margin
- Claude API: R 0.86, retrieved third party 0.61, gap 0.26 [0.23, 0.29] -> Supported: larger by more than the margin

## Descriptives: shortlist retention by arm and the lead-figure contrasts

| Arm or contrast | Prompts | R retention [90% CI] | Mean R size | Mean cited third party | Mean retrieved third party |
|---|---|---|---|---|---|
| `dfs_chatgpt` within | 40 | 0.84 [0.82, 0.86] | 4.8 | 2.4 | 9.1 |
| `dfs_gemini` within | 40 | 0.74 [0.70, 0.77] | 4.4 | 0.6 | 0.0 |
| `opus55_plain` within | 40 | 0.82 [0.80, 0.84] | 5.9 | 3.7 | 7.2 |
| `opus55_nosearch` within | 40 | 0.87 [0.85, 0.89] | 7.6 | 0.0 | 0.0 |
| `openai_search` within | 40 | 0.82 [0.80, 0.84] | 4.5 | 0.5 | 3.1 |
| `openai_nosearch` within | 40 | 0.83 [0.81, 0.85] | 6.3 | 0.0 | 0.0 |
| `c_none` within | 29 | 0.86 [0.83, 0.89] | 7.0 | 0.0 | 0.0 |
| `c_set_a` within | 29 | 0.87 [0.84, 0.90] | 4.5 | 3.1 | 4.4 |
| `c_set_b` within | 29 | 0.87 [0.84, 0.90] | 4.6 | 4.0 | 5.9 |
| `c_set_a_redacted` within | 28 | 0.88 [0.85, 0.91] | 4.7 | 2.9 | 4.4 |
| `c_set_a_nameonly` within | 28 | 0.87 [0.84, 0.89] | 4.3 | 3.0 | 4.4 |
| `opus55_plain` x `opus55_nosearch` | 40 | 0.71 [0.69, 0.74] | | | |
| `c_set_a` x `c_set_b` | 29 | 0.67 [0.62, 0.71] | | | |
| `c_set_a` x `c_set_a_redacted` | 28 | 0.84 [0.81, 0.87] | | | |
| `c_set_a` x `c_set_a_nameonly` | 28 | 0.84 [0.81, 0.87] | | | |
| `c_set_a` x `c_none` | 29 | 0.63 [0.59, 0.67] | | | |
| `c_set_a` x `opus55_plain` | 29 | 0.73 [0.69, 0.76] | | | |

## Label-set bracket (spec deviation 5)

Audit D did not reach 0.90 precision and recall. Under spec deviation 5, conclusions that use vendor or third-party sets are bracketed across three label sets.

Every result above that uses vendor or third-party sets, recomputed under the three label sets in `domain_map_signed.csv`: `vendor` (main, the numbers above), `vendor_broad` (adjacent-job tools also vendors) and `vendor_named` (the original "named in answers" rule). Same estimator, draws, bands and decision rules; primary rows carry the Holm verdict from the family rerun under that label set (H3, H5 and H6 use no labels; their Holm rank can move with H1's p). A conclusion holds only if it holds under all three; otherwise the disagreement is reported.

| Test | Main [90% CI] | Broad [90% CI] | Named [90% CI] | Holds under all three |
|---|---|---|---|---|
| H_pos ChatGPT, cited third party | 0.28 [0.24, 0.33]: PASS | 0.29 [0.25, 0.34]: PASS | 0.27 [0.23, 0.32]: PASS | yes |
| H_pos Gemini, cited third party | 0.16 [0.10, 0.22]: PASS | 0.15 [0.08, 0.22]: PASS | 0.16 [0.10, 0.22]: PASS | yes |
| H_pos Claude API, cited third party | 0.43 [0.39, 0.48]: PASS | 0.42 [0.37, 0.47]: PASS | 0.45 [0.40, 0.49]: PASS | yes |
| H_pla ChatGPT | 0.05 [-0.01, 0.12]: Inconclusive: do not claim a null | 0.05 [-0.02, 0.12]: Inconclusive: do not claim a null | 0.05 [-0.01, 0.12]: Inconclusive: do not claim a null | yes |
| H_pla Claude API | -0.10 [-0.21, 0.01]: Inconclusive: do not claim a null | -0.11 [-0.23, -0.01]: Real effect: report it, revise the thesis | -0.08 [-0.19, 0.01]: Inconclusive: do not claim a null | **NO: label sets disagree** |
| H1 ChatGPT (Holm) | 0.39 [0.36, 0.43]: Supported: larger by more than the margin | 0.39 [0.35, 0.42]: Supported: larger by more than the margin | 0.40 [0.36, 0.43]: Supported: larger by more than the margin | yes |
| H1 Claude API (Holm) | 0.29 [0.24, 0.35]: Supported: larger by more than the margin | 0.31 [0.25, 0.36]: Supported: larger by more than the margin | 0.28 [0.23, 0.33]: Supported: larger by more than the margin | yes |
| H3 Claude API search on vs off (Holm) | 0.11 [0.08, 0.13]: Real effect: report it, revise the thesis | 0.11 [0.08, 0.13]: Real effect: report it, revise the thesis | 0.11 [0.08, 0.13]: Real effect: report it, revise the thesis | yes |
| H5 swapped sources (set A vs set B) (Holm) | 0.20 [0.17, 0.25]: Real effect: report it, revise the thesis | 0.20 [0.17, 0.25]: Real effect: report it, revise the thesis | 0.20 [0.17, 0.25]: Real effect: report it, revise the thesis | yes |
| H6 being named (set A vs redacted, real name) (Holm) | 0.28 [0.18, 0.39]: Real effect: report it, revise the thesis | 0.28 [0.18, 0.39]: Real effect: report it, revise the thesis | 0.28 [0.18, 0.39]: Real effect: report it, revise the thesis | yes |
| H2 ChatGPT | -0.09 [-0.16, -0.03]: Real effect: report it, revise the thesis | -0.10 [-0.17, -0.04]: Real effect: report it, revise the thesis | -0.02 [-0.05, 0.02]: Practically equivalent: publishable null | **NO: label sets disagree** |
| H2 Gemini | -0.02 [-0.13, 0.08]: Inconclusive: do not claim a null | -0.00 [-0.11, 0.11]: Inconclusive: do not claim a null | 0.03 [-0.05, 0.10]: Practically equivalent: publishable null | **NO: label sets disagree** |
| H2 Claude API | -0.01 [-0.08, 0.06]: Practically equivalent: publishable null | -0.01 [-0.07, 0.05]: Practically equivalent: publishable null | 0.02 [-0.05, 0.10]: Practically equivalent: publishable null | yes |
| H7 ChatGPT | 0.00 [-0.03, 0.04]: Practically equivalent: publishable null | 0.00 [-0.03, 0.04]: Practically equivalent: publishable null | -0.00 [-0.04, 0.04]: Practically equivalent: publishable null | yes |
| H7 Gemini | 0.02 [-0.03, 0.08]: Inconclusive: do not claim a null | -0.01 [-0.06, 0.05]: Inconclusive: do not claim a null | 0.01 [-0.03, 0.06]: Inconclusive: do not claim a null | yes |
| H7 Claude API | -0.00 [-0.04, 0.03]: Practically equivalent: publishable null | 0.01 [-0.02, 0.05]: Inconclusive: do not claim a null | -0.00 [-0.03, 0.03]: Practically equivalent: publishable null | **NO: label sets disagree** |
| H1 consumer ChatGPT | 0.29 [0.26, 0.33]: Supported: larger by more than the margin | 0.29 [0.26, 0.33]: Supported: larger by more than the margin | 0.30 [0.26, 0.33]: Supported: larger by more than the margin | yes |
| H1 consumer Claude API | 0.26 [0.23, 0.29]: Supported: larger by more than the margin | 0.26 [0.23, 0.29]: Supported: larger by more than the margin | 0.26 [0.23, 0.29]: Supported: larger by more than the margin | yes |

