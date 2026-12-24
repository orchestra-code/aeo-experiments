# Experiment 012 audits

## A. Refusals, empty results, search flags

| Arm | Answers | Usable | Empty | Refusal | Judge failed | max_tokens | Search-on, no search | Search-off, claims search | Search-off, links | Runs below 0.95 non-empty |
|---|---|---|---|---|---|---|---|---|---|---|
| `dfs_chatgpt` | 474 | 474 | 0 | 0 | 0 | 0 | 0 | n/a | n/a | 0 |
| `dfs_gemini` | 473 | 473 | 0 | 0 | 0 | 0 | 249 | n/a | n/a | 0 |
| `opus55_plain` | 480 | 480 | 0 | 0 | 0 | 0 | 0 | n/a | n/a | 0 |
| `opus55_nosearch` | 240 | 240 | 0 | 0 | 0 | 0 | n/a | 0 | 0 | 0 |
| `openai_search` | 240 | 240 | 0 | 0 | 0 | 0 | 0 | n/a | n/a | 0 |
| `openai_nosearch` | 240 | 240 | 0 | 0 | 0 | 0 | n/a | 0 | 0 | 0 |
| `c_none` | 240 | 240 | 0 | 0 | 0 | 0 | n/a | 1 | 0 | 0 |
| `c_set_a` | 232 | 232 | 0 | 0 | 0 | 0 | n/a | 0 | n/a | 0 |
| `c_set_b` | 232 | 232 | 0 | 0 | 0 | 0 | n/a | 0 | n/a | 0 |
| `c_set_a_redacted` | 224 | 224 | 0 | 0 | 0 | 0 | n/a | 0 | n/a | 0 |
| `c_set_a_nameonly` | 224 | 224 | 0 | 0 | 0 | 0 | n/a | 0 | n/a | 0 |

## B. Citation fields

Route table (quoted from `harness/answers12.py`):

| arm             | part | response file                               | cited                    | retrieved                     |
|-----------------|------|---------------------------------------------|--------------------------|-------------------------------|
| dfs_chatgpt     | A    | responses_chatgpt/w<run>/<task>.json        | ``sources[].url``        | ``search_results[].url``      |
| dfs_gemini      | A    | responses_gemini/w<run>/<task>.json         | ``sources[].url``        | none                          |
| opus55_plain    | A, B | responses_claude/w<run>/<arm>/<item>.json   | ``normalized.cited_urls``| ``normalized.evaluated_urls`` |
| opus55_nosearch | B    | same                                        | (none expected)          | (none expected)               |
| openai_search   | B    | responses_openai/w<run>/<arm>/<item>.json   | url_citation annotations | web_search_call action.sources|
| openai_nosearch | B    | same                                        | (none expected)          | (none expected)               |
| c_*             | C    | responses_claude/w<run>/<arm>/<item>.json   | document citations, mapped to the supplied page's URL | the supplied pages |

| Arm | Answers | With links and cited | In-text link vs cited domains (mean Jaccard) | google.com links removed |
|---|---|---|---|---|
| `dfs_chatgpt` | 474 | 473 | 0.90 | 98 |
| `dfs_gemini` | 473 | 224 | 0.96 | 3 |
| `opus55_plain` | 480 | 9 | 0.49 | 0 |
| `openai_search` | 240 | 240 | 1.00 | 50 |

## C. Independence (third-party domains across prompts; counts only)

| Arm | Domains | Appearances | Share of appearances on a domain in 2+ prompts | Domains in 5+ prompts | Max prompts per domain |
|---|---|---|---|---|---|
| `dfs_chatgpt` | 805 | 4822 | 0.80 | 100 | 58 |
| `dfs_gemini` | 154 | 436 | 0.64 | 12 | 24 |
| `opus55_plain` | 933 | 5997 | 0.78 | 96 | 40 |
| `openai_search` | 269 | 737 | 0.51 | 6 | 23 |

## D. Domain map

Signed by Jim Wrubel on 2026-12-08: precision 0.94, recall 0.86 on 100 domains (need 0.90 each): **NOT PASSED: Audit D did not reach 0.90 precision and recall. Under spec deviation 5 the run proceeds, and every conclusion that uses vendor or third-party sets is bracketed across three label sets (`vendor` main, `vendor_broad`, `vendor_named`); a conclusion holds only if it holds under all three (model.md, label-set bracket)**.
Appearances not in the map (counted third party): 0.000. Reviewed vs automatic label disagreements over appearances: 4117.
Vendor share of cited and retrieved appearances by label set (spec deviation 5): main 0.382, broad 0.457, named 0.317.

## E. Judge repeatability

329 answers re-judged (0.10 of usable), 2049 brand mentions: category agreement 0.95 (need 0.90): **PASS**.

## F. Models

Gemini (Hydrogen only): 473 of 474 prompt-runs kept, 1 dropped (never Hydrogen; drop rate 0.002); 27 of 500 answers received reported another model.

| Arm | Models among usable answers |
|---|---|
| `dfs_chatgpt` | gpt-6 (474) |
| `dfs_gemini` | 4 Hydrogen (473) |
| `opus55_plain` | claude-opus-5-5 (480) |
| `opus55_nosearch` | claude-opus-5-5 (240) |
| `openai_search` | gpt-5.6-terra (240) |
| `openai_nosearch` | gpt-5.6-terra (240) |
| `c_none` | claude-opus-5-5 (240) |
| `c_set_a` | claude-opus-5-5 (232) |
| `c_set_b` | claude-opus-5-5 (232) |
| `c_set_a_redacted` | claude-opus-5-5 (224) |
| `c_set_a_nameonly` | claude-opus-5-5 (224) |

## G. Redaction

Rule check: 29 of 29 prompts pass; failing prompts leave H6: none. Documents on the target's own domain (kept, redacted): 7.
Human read: 30 documents by Jim Wrubel (2026-12-09); 0 with a leftover clue (prompts: none).

## H. Fetch coverage

29 of 30 Part C prompts pass (coverage >= 70% in both sets, within 2 documents); dropped: b2bn_28. Pages shared by set A and set B: 0. Supplied-domain overlap (Dice, mean over prompts): 0.07.
