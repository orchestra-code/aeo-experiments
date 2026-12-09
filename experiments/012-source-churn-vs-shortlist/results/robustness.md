# Experiment 012 robustness

## 1-2. Controls (from model.json)

- H_pos ChatGPT R: 0.83 [0.81, 0.86] PASS
- H_pos ChatGPT third: 0.28 [0.24, 0.33] PASS
- H_pos Gemini R: 0.73 [0.69, 0.77] PASS
- H_pos Gemini third: 0.16 [0.10, 0.22] PASS
- H_pos Claude API R: 0.81 [0.79, 0.83] PASS
- H_pos Claude API third: 0.43 [0.39, 0.48] PASS
- H_pos_C: document share 1.00, overlap 0.06: PASS
- H_pla ChatGPT: 0.05 [-0.01, 0.12] Inconclusive: do not claim a null
- H_pla Claude API: -0.10 [-0.21, 0.01] Inconclusive: do not claim a null

## 3-10 and spec §6 checks

| Item | Check | Estimate [90% CI] | Verdict |
|---|---|---|---|
| 3 | H1 ChatGPT, size-matched shortlist (20 repeats) | 0.34 [0.30, 0.38] | Supported: larger by more than the margin |
| 3 | H1 Claude API, size-matched shortlist (20 repeats) | 0.17 [0.10, 0.24] | Larger, possibly by less than the margin |
| 4 | H1 ChatGPT, chance-corrected | 0.30 [0.19, 0.38] | Supported: larger by more than the margin |
| 4 | H1 Claude API, chance-corrected | 0.19 [0.07, 0.29] | Larger, possibly by less than the margin |
| 5 | H1 ChatGPT, automatic vendor labels | 0.40 [0.36, 0.43] | Supported: larger by more than the margin |
| 5 | H1 Claude API, automatic vendor labels | 0.28 [0.23, 0.33] | Supported: larger by more than the margin |
| 5 | H_pos ChatGPT, third party, automatic labels | 0.29 [0.25, 0.33] | PASS |
| 5 | H_pos Gemini, third party, automatic labels | 0.16 [0.10, 0.22] | PASS |
| 5 | H_pos Claude API, third party, automatic labels | 0.45 [0.40, 0.49] | PASS |
| 6 | H1 ChatGPT, all named brands | 0.34 [0.30, 0.38] | Supported: larger by more than the margin |
| 6 | H1 Claude API, all named brands | 0.21 [0.16, 0.26] | Supported: larger by more than the margin |
| 6 | H3, all named brands | 0.15 [0.13, 0.17] | Real effect: report it, revise the thesis |
| 6 | H3b, all named brands | 0.08 [0.06, 0.10] | Detectable but negligible |
| 6 | H5, all named brands | 0.28 [0.23, 0.33] | Real effect: report it, revise the thesis |
| 10 | H1 ChatGPT, mention set M | 0.37 [0.34, 0.41] | Supported: larger by more than the margin |
| 10 | H1 Claude API, mention set M | 0.30 [0.25, 0.35] | Supported: larger by more than the margin |
| 10 | H3, mention set M | 0.11 [0.09, 0.14] | Real effect: report it, revise the thesis |
| 10 | H3b, mention set M | 0.07 [0.05, 0.09] | Detectable but negligible |
| 10 | H5, mention set M | 0.24 [0.20, 0.28] | Real effect: report it, revise the thesis |
| 7 | H1 ChatGPT, pairs where both have a retrieved third-party site | 0.38 [0.35, 0.42] | Supported: larger by more than the margin |
| 7 | H1 Claude API, pairs where both have a retrieved third-party site | 0.29 [0.24, 0.34] | Supported: larger by more than the margin |
| 7 | H7 ChatGPT, answers citing a third-party site | 0.01 [-0.03, 0.04] | Practically equivalent: publishable null |
| 7 | H7 Gemini, answers citing a third-party site | -0.05 [-0.14, 0.04] | Inconclusive: do not claim a null |
| 7 | H7 Claude API, answers citing a third-party site | -0.00 [-0.04, 0.03] | Practically equivalent: publishable null |
| 8 | H1 ChatGPT, intent evaluate | 0.35 [0.31, 0.41] | Supported: larger by more than the margin |
| 8 | H1 Claude API, intent evaluate | 0.26 [0.20, 0.33] | Supported: larger by more than the margin |
| 8 | H3, intent evaluate | 0.12 [0.10, 0.15] | Real effect: report it, revise the thesis |
| 8 | H5, intent evaluate | 0.17 [0.13, 0.21] | Real effect: report it, revise the thesis |
| 8 | H1 ChatGPT, intent shortlist | 0.41 [0.37, 0.45] | Supported: larger by more than the margin |
| 8 | H1 Claude API, intent shortlist | 0.30 [0.20, 0.39] | Supported: larger by more than the margin |
| 8 | H3, intent shortlist | 0.08 [0.04, 0.12] | Real effect: report it, revise the thesis |
| 8 | H5, intent shortlist | 0.25 [0.19, 0.33] | Real effect: report it, revise the thesis |
| G | H6 without prompts flagged in the Audit G read (0 dropped) | 0.28 [0.18, 0.39] | Real effect: report it, revise the thesis |
| 6b | H6 on well-known targets only | 0.49 [0.31, 0.67] | Real effect: report it, revise the thesis |
| 6b | H6 on lesser-known targets only | 0.07 [0.00, 0.21] | Inconclusive: do not claim a null |
| C | H_pos_C overlap on cited URLs (below 0.30) | 0.00 [0.00, 0.00] | PASS |

## 8. Per-category H1 point estimates (two prompts per category; no verdicts)

| Platform | Category | Prompts | H1 gap |
|---|---|---|---|
| ChatGPT | CPQ | 2 | 0.23 |
| ChatGPT | CRM | 2 | 0.55 |
| ChatGPT | HRIS | 2 | 0.51 |
| ChatGPT | SOC 2 compliance automation | 2 | 0.46 |
| ChatGPT | accounts payable automation | 2 | 0.42 |
| ChatGPT | applicant tracking system | 2 | 0.19 |
| ChatGPT | cloud data warehouse | 2 | 0.28 |
| ChatGPT | contract lifecycle management | 2 | 0.39 |
| ChatGPT | customer support helpdesk | 2 | 0.21 |
| ChatGPT | e-signature | 2 | 0.47 |
| ChatGPT | endpoint security (EDR) | 2 | 0.33 |
| ChatGPT | expense management | 2 | 0.48 |
| ChatGPT | identity and SSO | 2 | 0.47 |
| ChatGPT | marketing automation | 2 | 0.60 |
| ChatGPT | mid-market ERP | 2 | 0.35 |
| ChatGPT | observability/APM | 2 | 0.34 |
| ChatGPT | payroll | 2 | 0.26 |
| ChatGPT | product analytics | 2 | 0.38 |
| ChatGPT | project management | 2 | 0.52 |
| ChatGPT | sales engagement | 2 | 0.36 |
| Claude API | CPQ | 2 | 0.20 |
| Claude API | CRM | 2 | 0.42 |
| Claude API | HRIS | 2 | 0.32 |
| Claude API | SOC 2 compliance automation | 2 | 0.15 |
| Claude API | accounts payable automation | 2 | 0.18 |
| Claude API | applicant tracking system | 2 | 0.43 |
| Claude API | cloud data warehouse | 2 | 0.18 |
| Claude API | contract lifecycle management | 2 | 0.21 |
| Claude API | customer support helpdesk | 2 | 0.17 |
| Claude API | e-signature | 2 | 0.27 |
| Claude API | endpoint security (EDR) | 2 | 0.03 |
| Claude API | expense management | 2 | 0.51 |
| Claude API | identity and SSO | 2 | 0.44 |
| Claude API | marketing automation | 2 | 0.32 |
| Claude API | mid-market ERP | 2 | 0.43 |
| Claude API | observability/APM | 2 | 0.27 |
| Claude API | payroll | 2 | 0.02 |
| Claude API | product analytics | 2 | 0.59 |
| Claude API | project management | 2 | 0.26 |
| Claude API | sales engagement | 2 | 0.44 |
