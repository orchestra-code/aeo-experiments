# Experiment 004: model results

Seed 20261106, 2000 bootstrap draws, 90% percentile CIs unless a row says otherwise, SESOI 0.1 (Jaccard gaps). 599 answers evaluated, 40 prompts, 20 categories, waves [1, 2, 3]. Lexicon `r3.csv` sha256 `a79738cffadc`. Aggregates only: no brand, answer or query text.

Gap = mean(within:UI) - mean(cross:arm|UI). Positive means the arm is further from the UI than the UI is from itself across days.

Missing answers (excluded and logged): gm_ui w3: 1.

No-search rates: {'cg_api_low': 0.0, 'cg_api_plain': 0.0, 'cg_ui': 0.0, 'gm_api_plain': 0.1, 'gm_ui': 0.042}.

## H_pos (positive control, per platform; the study stops if it fails)

- ChatGPT: same-prompt minus cross-category cross-arm brand Jaccard (cg_api_low, cg_api_plain vs cg_ui, pooled, same wave) = +0.632 [+0.589, +0.673]; need at least 0.10 with the 90% CI excluding 0: **PASS** Pairs 9360, NaN 0, prompts 40.
- Gemini: same-prompt minus cross-category cross-arm brand Jaccard (gm_api_plain vs gm_ui, pooled, same wave) = +0.469 [+0.417, +0.518]; need at least 0.10 with the 90% CI excluding 0: **PASS** Pairs 4641, NaN 0, prompts 40.

## H_pla (placebo): H1 gap on odd minus even prompts, TOST +/-0.10

Reported for each primary arm. It does not gate the analysis, because the split doubles the interval width. A REAL placebo gap is a caveat on that arm's H1.

| Test | Metric | Estimate [CI] | CI | Verdict | Conclusion | Pairs | NaN | Note |
|---|---|---|---|---|---|---|---|---|
| H_pla cg_api_low | brand-set Jaccard | +0.101 [+0.028, +0.175] | 90% | REAL | Real gap: report its size | 240 | 0 | CAVEAT on H1 cg_api_low: the placebo gap is real |
| H_pla cg_api_plain | brand-set Jaccard | +0.037 [-0.024, +0.097] | 90% | NULL | Practically equivalent: passes | 240 | 0 |  |
| H_pla gm_api_plain | brand-set Jaccard | +0.019 [-0.046, +0.089] | 90% | NULL | Practically equivalent: passes | 237 | 0 |  |

## H1 ChatGPT (brand-set Jaccard gap = within:cg_ui - cross:arm|cg_ui; TOST +/-0.10; Holm over 2)

| Test | Metric | Estimate [CI] | CI | Verdict | Conclusion | Pairs | NaN | Note |
|---|---|---|---|---|---|---|---|---|
| H1 cg_api_plain | brand-set Jaccard | +0.086 [+0.048, +0.124] | 95% | REAL | Real gap: report its size | 240 | 0 | Holm rank 1, bootstrap TOST p 0.2425, Holm p 0.4850 |
| H1 cg_api_low | brand-set Jaccard | +0.102 [+0.065, +0.143] | 90% | REAL | Real gap: report its size | 240 | 0 | Holm rank 2, bootstrap TOST p 0.5305, Holm p 0.5305 |

## H1 Gemini (brand-set Jaccard gap = within:gm_ui - cross:arm|gm_ui; TOST +/-0.10; one test, 90% CI)

| Test | Metric | Estimate [CI] | CI | Verdict | Conclusion | Pairs | NaN | Note |
|---|---|---|---|---|---|---|---|---|
| H1 gm_api_plain | brand-set Jaccard | +0.054 [+0.023, +0.086] | 90% | NEGLIGIBLE | Detectable but negligible: passes | 237 | 0 | bootstrap TOST p 0.0100 |

## H2 (secondary): cg_api_low vs cg_api_plain, mean of the two within-arm floors minus their same-wave cross-arm overlap, TOST +/-0.10

This tests whether turning reasoning off changes the brands. No multiplicity correction.

| Test | Metric | Estimate [CI] | CI | Verdict | Conclusion | Pairs | NaN | Note |
|---|---|---|---|---|---|---|---|---|
| H2 cg_api_low vs cg_api_plain | brand-set Jaccard | +0.011 [-0.016, +0.040] | 90% | NULL | Practically equivalent: passes | 360 | 0 |  |

## RBO gap on brand order, every API arm (secondary; also R2)

| Test | Metric | Estimate [CI] | CI | Verdict | Conclusion | Pairs | NaN | Note |
|---|---|---|---|---|---|---|---|---|
| RBO cg_api_low | brand-order RBO | +0.112 [+0.065, +0.160] | 90% | REAL | Real gap: report its size | 240 | 0 |  |
| RBO cg_api_plain | brand-order RBO | +0.077 [+0.052, +0.103] | 90% | REAL | Real gap: report its size | 240 | 0 |  |
| RBO gm_api_plain | brand-order RBO | +0.083 [+0.034, +0.132] | 90% | REAL | Real gap: report its size | 228 | 9 |  |

## Levels (same-prompt brand Jaccard; no test)

| Test | Metric | Estimate [CI] | CI | Pairs | NaN | Note |
|---|---|---|---|---|---|---|
| level within:cg_ui | brand-set Jaccard | +0.735 [+0.688, +0.782] | 90% | 120 | 0 |  |
| level within:cg_api_low | brand-set Jaccard | +0.677 [+0.637, +0.717] | 90% | 120 | 0 |  |
| level within:cg_api_plain | brand-set Jaccard | +0.679 [+0.635, +0.722] | 90% | 120 | 0 |  |
| level cross:cg_api_low|cg_ui | brand-set Jaccard | +0.632 [+0.588, +0.676] | 90% | 120 | 0 |  |
| level cross:cg_api_plain|cg_ui | brand-set Jaccard | +0.649 [+0.605, +0.691] | 90% | 120 | 0 |  |
| level cross:cg_api_low|cg_api_plain | brand-set Jaccard | +0.667 [+0.619, +0.713] | 90% | 120 | 0 |  |
| level within:gm_ui | brand-set Jaccard | +0.531 [+0.472, +0.586] | 90% | 118 | 0 |  |
| level within:gm_api_plain | brand-set Jaccard | +0.552 [+0.507, +0.599] | 90% | 120 | 0 |  |
| level cross:gm_api_plain|gm_ui | brand-set Jaccard | +0.477 [+0.427, +0.525] | 90% | 119 | 0 |  |

For reading alongside (no pooled estimate, no test across studies): 009's published gap for Opus 5.5 through the API against claude.ai was +0.067.

## Domain gaps (descriptive; no verdicts)

Cited: DataForSEO `sources` (UI), `url_citation` annotations (OpenAI), grounding chunks a support cites (Gemini API, domain from the chunk title). Evaluated: DataForSEO `search_results` (ChatGPT UI; `sources` for the Gemini app), `web_search_call` sources (OpenAI), every grounding chunk (Gemini API). The instruments expose different fields, so these gaps are partly the measure. An arm over the Audit A limit (30% no-search answers) has its domain results INCONCLUSIVE whatever the interval.

| Test | Metric | Estimate [CI] | CI | Pairs | NaN | Note |
|---|---|---|---|---|---|---|
| gap cg_api_low | cited-domain Jaccard | +0.150 [+0.122, +0.179] | 90% | 240 | 0 |  |
| gap cg_api_plain | cited-domain Jaccard | +0.122 [+0.095, +0.151] | 90% | 240 | 0 |  |
| gap gm_api_plain | cited-domain Jaccard | +0.050 [+0.028, +0.073] | 90% | 236 | 1 |  |
| gap cg_api_low | evaluated-domain Jaccard | +0.211 [+0.183, +0.238] | 90% | 240 | 0 |  |
| gap cg_api_plain | evaluated-domain Jaccard | +0.162 [+0.127, +0.195] | 90% | 240 | 0 |  |
| gap gm_api_plain | evaluated-domain Jaccard | +0.050 [+0.028, +0.073] | 90% | 236 | 1 |  |

## Behavior per answer (descriptive; no test)

`n/a` means the instrument does not report it: search calls are OpenAI `web_search_call` items; queries are DataForSEO fan-out queries (ChatGPT UI), OpenAI search-action queries and Gemini `webSearchQueries`; the Gemini app reports no queries, so "searched" there means sources were reported. Costs are estimates at list prices checked 2026-11-05 (UI: DataForSEO task cost, resubmissions included).

| arm | answers | searched | no_search_rate | search_calls | queries | cited_urls | evaluated_urls | cited_domains | brands | chars | usd_per_answer | usd_per_1000 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cg_ui | 120 | 1.000 | 0.000 | n/a | 3.800 | 20.967 | 27.158 | 9.267 | 6.000 | 12542.083 | 0.002 | 2.400 |
| cg_api_low | 120 | 1.000 | 0.000 | 17.683 | 46.350 | 7.250 | 236.942 | 5.392 | 5.533 | 4915.917 | 0.189 | 188.898 |
| cg_api_plain | 120 | 1.000 | 0.000 | 3.258 | 11.658 | 5.742 | 65.242 | 4.700 | 4.858 | 4159.858 | 0.036 | 36.302 |
| gm_ui | 119 | 0.958 | 0.042 | n/a | n/a | 11.126 | 10.866 | 7.101 | 5.252 | 5607.555 | 0.002 | 2.420 |
| gm_api_plain | 120 | 0.900 | 0.100 | n/a | 1.783 | 6.342 | 6.342 | 6.150 | 5.708 | 5149.467 | 0.028 | 28.076 |

Per wave:

| arm | wave | answers | no_search_rate | search_calls | queries | cited_urls | brands | chars | usd_per_answer |
|---|---|---|---|---|---|---|---|---|---|
| cg_ui | 1 | 40 | 0.000 | n/a | 3.550 | 20.125 | 5.950 | 12565.725 | 0.002 |
| cg_ui | 2 | 40 | 0.000 | n/a | 4.125 | 21.650 | 6.200 | 12373.925 | 0.002 |
| cg_ui | 3 | 40 | 0.000 | n/a | 3.725 | 21.125 | 5.850 | 12686.600 | 0.002 |
| cg_api_low | 1 | 40 | 0.000 | 17.325 | 45.575 | 7.275 | 5.800 | 4951.550 | 0.185 |
| cg_api_low | 2 | 40 | 0.000 | 15.550 | 41.550 | 7.175 | 5.375 | 4741.525 | 0.166 |
| cg_api_low | 3 | 40 | 0.000 | 20.175 | 51.925 | 7.300 | 5.425 | 5054.675 | 0.215 |
| cg_api_plain | 1 | 40 | 0.000 | 3.200 | 11.550 | 5.725 | 4.775 | 4124.125 | 0.036 |
| cg_api_plain | 2 | 40 | 0.000 | 3.275 | 11.550 | 5.575 | 4.825 | 4103.250 | 0.036 |
| cg_api_plain | 3 | 40 | 0.000 | 3.300 | 11.875 | 5.925 | 4.975 | 4252.200 | 0.037 |
| gm_ui | 1 | 40 | 0.025 | n/a | n/a | 10.975 | 5.475 | 5573.550 | 0.002 |
| gm_ui | 2 | 40 | 0.025 | n/a | n/a | 11.925 | 5.150 | 5761.125 | 0.002 |
| gm_ui | 3 | 39 | 0.077 | n/a | n/a | 10.462 | 5.128 | 5484.923 | 0.002 |
| gm_api_plain | 1 | 40 | 0.100 | n/a | 1.775 | 6.125 | 5.500 | 5186.950 | 0.028 |
| gm_api_plain | 2 | 40 | 0.050 | n/a | 1.900 | 6.975 | 5.975 | 5116.300 | 0.030 |
| gm_api_plain | 3 | 40 | 0.150 | n/a | 1.675 | 5.925 | 5.650 | 5145.150 | 0.027 |

Models reported, per arm: `cg_ui` `gpt-6` 120; `cg_api_low` `gpt-6-luna` 120; `cg_api_plain` `gpt-6-luna` 120; `gm_ui` `3.5 Flash-Lite` 115, `3.6 Flash` 4; `gm_api_plain` `gemini-3.5-flash-lite` 120.

## Robustness (spec §7; H1 gap, every API arm, unadjusted 90% CIs)

### R1: top-10 brands instead of all brands

| Test | Metric | Estimate [CI] | CI | Verdict | Conclusion | Pairs | NaN | Note |
|---|---|---|---|---|---|---|---|---|
| R1 cg_api_low | top-10 brand Jaccard | +0.105 [+0.068, +0.144] | 90% | REAL | Real gap: report its size | 240 | 0 |  |
| R1 cg_api_plain | top-10 brand Jaccard | +0.090 [+0.058, +0.123] | 90% | REAL | Real gap: report its size | 240 | 0 |  |
| R1 gm_api_plain | top-10 brand Jaccard | +0.053 [+0.022, +0.086] | 90% | NEGLIGIBLE | Detectable but negligible: passes | 237 | 0 |  |

### R2: RBO on brand order

| Test | Metric | Estimate [CI] | CI | Verdict | Conclusion | Pairs | NaN | Note |
|---|---|---|---|---|---|---|---|---|
| R2 cg_api_low | brand-order RBO | +0.112 [+0.065, +0.160] | 90% | REAL | Real gap: report its size | 240 | 0 |  |
| R2 cg_api_plain | brand-order RBO | +0.077 [+0.052, +0.103] | 90% | REAL | Real gap: report its size | 240 | 0 |  |
| R2 gm_api_plain | brand-order RBO | +0.083 [+0.034, +0.132] | 90% | REAL | Real gap: report its size | 228 | 9 |  |

### R3: drop one wave at a time

| Test | Metric | Estimate [CI] | CI | Verdict | Conclusion | Pairs | NaN | Note |
|---|---|---|---|---|---|---|---|---|
| R3 -w1 cg_api_low | brand-set Jaccard | +0.095 [+0.050, +0.143] | 90% | REAL | Real gap: report its size | 120 | 0 |  |
| R3 -w1 cg_api_plain | brand-set Jaccard | +0.081 [+0.039, +0.122] | 90% | REAL | Real gap: report its size | 120 | 0 |  |
| R3 -w1 gm_api_plain | brand-set Jaccard | +0.051 [+0.004, +0.096] | 90% | NEGLIGIBLE | Detectable but negligible: passes | 118 | 0 |  |
| R3 -w2 cg_api_low | brand-set Jaccard | +0.092 [+0.052, +0.135] | 90% | REAL | Real gap: report its size | 120 | 0 |  |
| R3 -w2 cg_api_plain | brand-set Jaccard | +0.070 [+0.036, +0.105] | 90% | REAL | Real gap: report its size | 120 | 0 |  |
| R3 -w2 gm_api_plain | brand-set Jaccard | +0.053 [+0.005, +0.105] | 90% | REAL | Real gap: report its size | 118 | 0 |  |
| R3 -w3 cg_api_low | brand-set Jaccard | +0.120 [+0.068, +0.179] | 90% | REAL | Real gap: report its size | 120 | 0 |  |
| R3 -w3 cg_api_plain | brand-set Jaccard | +0.108 [+0.062, +0.153] | 90% | REAL | Real gap: report its size | 120 | 0 |  |
| R3 -w3 gm_api_plain | brand-set Jaccard | +0.059 [+0.015, +0.105] | 90% | REAL | Real gap: report its size | 120 | 0 |  |

### R4: nothing censored (unplaced Haiku names added on both sides)

Haiku candidate coverage by wave: {1: 1.0, 2: 1.0, 3: 1.0}.

| Test | Metric | Estimate [CI] | CI | Verdict | Conclusion | Pairs | NaN | Note |
|---|---|---|---|---|---|---|---|---|
| R4 cg_api_low | brand-set Jaccard | +0.102 [+0.065, +0.143] | 90% | REAL | Real gap: report its size | 240 | 0 |  |
| R4 cg_api_plain | brand-set Jaccard | +0.086 [+0.054, +0.119] | 90% | REAL | Real gap: report its size | 240 | 0 |  |
| R4 gm_api_plain | brand-set Jaccard | +0.054 [+0.023, +0.086] | 90% | NEGLIGIBLE | Detectable but negligible: passes | 237 | 0 |  |

### R5: category-level cluster bootstrap

| Test | Metric | Estimate [CI] | CI | Verdict | Conclusion | Pairs | NaN | Note |
|---|---|---|---|---|---|---|---|---|
| R5 cg_api_low | brand-set Jaccard | +0.102 [+0.066, +0.142] | 90% | REAL | Real gap: report its size | 240 | 0 |  |
| R5 cg_api_plain | brand-set Jaccard | +0.086 [+0.057, +0.118] | 90% | REAL | Real gap: report its size | 240 | 0 |  |
| R5 gm_api_plain | brand-set Jaccard | +0.054 [+0.015, +0.094] | 90% | NEGLIGIBLE | Detectable but negligible: passes | 237 | 0 |  |

### R6: UI answers with the apps' interface elements kept

0 of 119 `gm_ui` brand sets change when the Gemini app's follow-up, chip and media markup is kept, and 20 of 120 `cg_ui` brand sets when the ChatGPT app's question form and image captions are kept (deviation 3).

| Test | Metric | Estimate [CI] | CI | Verdict | Conclusion | Pairs | NaN | Note |
|---|---|---|---|---|---|---|---|---|
| R6 cg_api_low | brand-set Jaccard | +0.110 [+0.075, +0.149] | 90% | REAL | Real gap: report its size | 240 | 0 |  |
| R6 cg_api_plain | brand-set Jaccard | +0.102 [+0.072, +0.132] | 90% | REAL | Real gap: report its size | 240 | 0 |  |
| R6 gm_api_plain | brand-set Jaccard | +0.054 [+0.023, +0.086] | 90% | NEGLIGIBLE | Detectable but negligible: passes | 237 | 0 |  |

### R7: answers with no search excluded (UI answers included)

Answers excluded per arm: {'gm_api_plain': 12, 'gm_ui': 5}.

| Test | Metric | Estimate [CI] | CI | Verdict | Conclusion | Pairs | NaN | Note |
|---|---|---|---|---|---|---|---|---|
| R7 cg_api_low | brand-set Jaccard | +0.102 [+0.065, +0.143] | 90% | REAL | Real gap: report its size | 240 | 0 |  |
| R7 cg_api_plain | brand-set Jaccard | +0.086 [+0.054, +0.119] | 90% | REAL | Real gap: report its size | 240 | 0 |  |
| R7 gm_api_plain | brand-set Jaccard | +0.040 [+0.003, +0.080] | 90% | NEGLIGIBLE | Detectable but negligible: passes | 211 | 0 |  |

### R8: UI answers whose reported model is not `gpt-6` or `3.5 Flash-Lite` excluded

4 UI answers excluded.

| Test | Metric | Estimate [CI] | CI | Verdict | Conclusion | Pairs | NaN | Note |
|---|---|---|---|---|---|---|---|---|
| R8 cg_api_low | brand-set Jaccard | +0.102 [+0.065, +0.143] | 90% | REAL | Real gap: report its size | 240 | 0 |  |
| R8 cg_api_plain | brand-set Jaccard | +0.086 [+0.054, +0.119] | 90% | REAL | Real gap: report its size | 240 | 0 |  |
| R8 gm_api_plain | brand-set Jaccard | +0.060 [+0.027, +0.092] | 90% | NEGLIGIBLE | Detectable but negligible: passes | 225 | 0 |  |

### R9: the 10 pilot prompts excluded

| Test | Metric | Estimate [CI] | CI | Verdict | Conclusion | Pairs | NaN | Note |
|---|---|---|---|---|---|---|---|---|
| R9 cg_api_low | brand-set Jaccard | +0.106 [+0.066, +0.148] | 90% | REAL | Real gap: report its size | 180 | 0 |  |
| R9 cg_api_plain | brand-set Jaccard | +0.086 [+0.054, +0.121] | 90% | REAL | Real gap: report its size | 180 | 0 |  |
| R9 gm_api_plain | brand-set Jaccard | +0.044 [+0.007, +0.081] | 90% | NEGLIGIBLE | Detectable but negligible: passes | 177 | 0 |  |

### R10: UI answers that needed a resubmission excluded

1 UI answers excluded.

| Test | Metric | Estimate [CI] | CI | Verdict | Conclusion | Pairs | NaN | Note |
|---|---|---|---|---|---|---|---|---|
| R10 cg_api_low | brand-set Jaccard | +0.102 [+0.065, +0.143] | 90% | REAL | Real gap: report its size | 240 | 0 |  |
| R10 cg_api_plain | brand-set Jaccard | +0.086 [+0.054, +0.119] | 90% | REAL | Real gap: report its size | 240 | 0 |  |
| R10 gm_api_plain | brand-set Jaccard | +0.055 [+0.023, +0.088] | 90% | NEGLIGIBLE | Detectable but negligible: passes | 234 | 0 |  |
