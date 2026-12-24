# Experiment 004: data-quality audits

599 answers in the frame; lexicon `r3.csv` sha256 `a79738cffadc`. Aggregates only.

## Audit A: degenerate responses, per arm x wave

UI: `submissions` counts DataForSEO tasks, `failed` tasks DataForSEO failed and `error_answers` the app's error messages (both resubmitted the same day, at most 3 submissions). API: `submissions` counts attempts, `failed` failed calls and `error_answers` empty answers (both retried, at most 3 attempts). `off_model`: API answers not on the pin (none can count), UI answers whose label is not {'cg_ui': 'gpt-6', 'gm_ui': '3.5 Flash-Lite'} (kept; R8 drops them).

| arm | wave | answers | missing | submissions | resubmissions | failed | error_answers | off_model | empty | no_search | no_citations | no_brands | question_only | markup | markup_left | app_form |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cg_ui | 1 | 40 | 0 | 40 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 37 |
| cg_ui | 2 | 40 | 0 | 40 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 38 |
| cg_ui | 3 | 40 | 0 | 40 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 36 |
| cg_api_low | 1 | 40 | 0 | 40 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| cg_api_low | 2 | 40 | 0 | 40 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| cg_api_low | 3 | 40 | 0 | 40 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| cg_api_plain | 1 | 40 | 0 | 40 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| cg_api_plain | 2 | 40 | 0 | 40 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| cg_api_plain | 3 | 40 | 0 | 40 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| gm_ui | 1 | 40 | 0 | 40 | 0 | 0 | 0 | 1 | 0 | 1 | 1 | 1 | 0 | 32 | 0 | 0 |
| gm_ui | 2 | 40 | 0 | 40 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 1 | 0 | 34 | 2 | 0 |
| gm_ui | 3 | 39 | 1 | 41 | 1 | 0 | 2 | 3 | 0 | 3 | 3 | 1 | 0 | 0 | 0 | 0 |
| gm_api_plain | 1 | 40 | 0 | 40 | 0 | 0 | 0 | 0 | 0 | 4 | 4 | 0 | 0 | 0 | 0 | 0 |
| gm_api_plain | 2 | 40 | 0 | 40 | 0 | 0 | 0 | 0 | 0 | 2 | 2 | 0 | 0 | 0 | 0 | 0 |
| gm_api_plain | 3 | 40 | 0 | 40 | 0 | 0 | 0 | 0 | 0 | 6 | 6 | 0 | 0 | 0 | 0 | 0 |

Pooled no-search rate per arm: `cg_api_low` 0.000, `cg_api_plain` 0.000, `cg_ui` 0.000, `gm_api_plain` 0.100, `gm_ui` 0.042. Over the 30% limit (domain results INCONCLUSIVE): none.

Answers flagged for a person to read: 5 (listed on stdout only).

### Lexicon coverage (spec §5: no arm over 2% unplaced Haiku names)

| arm | wave | answers_with_names | answers | haiku_names | unplaced | unplaced_share | over_limit |
|---|---|---|---|---|---|---|---|
| cg_ui | 1 | 40 | 40 | 299 | 0 | 0.000 | False |
| cg_ui | 2 | 40 | 40 | 314 | 0 | 0.000 | False |
| cg_ui | 3 | 40 | 40 | 297 | 0 | 0.000 | False |
| cg_api_low | 1 | 40 | 40 | 257 | 0 | 0.000 | False |
| cg_api_low | 2 | 40 | 40 | 255 | 0 | 0.000 | False |
| cg_api_low | 3 | 40 | 40 | 256 | 0 | 0.000 | False |
| cg_api_plain | 1 | 40 | 40 | 218 | 0 | 0.000 | False |
| cg_api_plain | 2 | 40 | 40 | 232 | 0 | 0.000 | False |
| cg_api_plain | 3 | 40 | 40 | 231 | 0 | 0.000 | False |
| gm_ui | 1 | 40 | 40 | 288 | 0 | 0.000 | False |
| gm_ui | 2 | 40 | 40 | 288 | 0 | 0.000 | False |
| gm_ui | 3 | 39 | 39 | 281 | 0 | 0.000 | False |
| gm_api_plain | 1 | 40 | 40 | 287 | 0 | 0.000 | False |
| gm_api_plain | 2 | 40 | 40 | 291 | 0 | 0.000 | False |
| gm_api_plain | 3 | 40 | 40 | 288 | 0 | 0.000 | False |

Arms over the limit: none

## Audit B: what the labels mean

- **Brand named**: a lexicon alias match for the prompt's category in the answer text, with
  labelled source blocks, link targets and links whose text is a domain removed, in
  first-mention order (`common.extract`: 010's `extract_new` over 009's `lexicon_extract`).
  For `gm_ui` the Gemini app's follow-up, chip and media components are stripped first
  (`harness/answers.py`, `strip_app_markup`); for `cg_ui` the ChatGPT app's question form
  and image captions (`strip_chatgpt_app_elements`, deviation 3). R6 keeps both
  (`brands_markup`).
- **Cited**: DataForSEO `sources` plus inline links (UI), `url_citation` annotations
  (OpenAI), grounding chunks referenced by a support (Gemini API; the domain comes from the
  chunk's `web.domain` or `web.title`, since its URIs are redirect links).
- **Evaluated**: DataForSEO `search_results` (ChatGPT UI; `sources` where it has none),
  `web_search_call` sources and opened pages (OpenAI), every grounding chunk (Gemini API).
- **Searched**: API, at least one search call or query; UI, fan-out queries or sources
  reported (the Gemini app reports no queries).
- **An answer**: per (arm, prompt, wave), the UI task collected last whose text is not the
  app's error message (`answers.is_error_answer`), or the API attempt collected with the
  pinned model and a non-empty text (`exp004.api_attempt`, strict).
- **Question only**: no lexicon brand, at most 1,200 characters, and a question mark
  (`pilot_report.question_only`).

The instruments expose different fields, so domain results are descriptive.

## Audit C: independence

40 prompts in 20 categories ({2: 20} prompts per category), waves [1, 2, 3]. Inference resamples prompts (the cluster); R5 resamples categories.

| platform | condition | pairs | prompts | pairs_per_prompt_min | pairs_per_prompt_max |
|---|---|---|---|---|---|
| ChatGPT | within:cg_ui | 120 | 40 | 3 | 3 |
| ChatGPT | cross:cg_api_low|cg_ui | 120 | 40 | 3 | 3 |
| ChatGPT | cross:cg_api_plain|cg_ui | 120 | 40 | 3 | 3 |
| Gemini | within:gm_ui | 118 | 40 | 1 | 3 |
| Gemini | cross:gm_api_plain|gm_ui | 119 | 40 | 2 | 3 |

## Audit D: extraction validity

Arm-blind spot check: 30 answers, stratified across the 5 arms, drawn with seed 20261106 and shuffled into A01-A30. The reviewer edits `audit_d_sheet.csv` and reads `audit_d_answers.md`; neither names the arm, prompt or wave, and both list the lexicon's drop names found with their reasons. `audit_d_key.csv` maps each row to its arm, item and wave for the scorer. All three are gitignored. Gate: precision >= 0.95, recall >= 0.9, signed by Jim Wrubel; otherwise refine the lexicon, log it and re-check.

Score (2026-12-24, 30 rows, lexicon `a79738cffadc`): precision 0.994, recall 1.000; TP 178, FP 1, FN 0; wrong names that match no extracted brand: 0. **PASS**, signed by Jim Wrubel.

Per arm:

| arm | answers | true_positive | false_positive | false_negative | precision | recall |
|---|---|---|---|---|---|---|
| cg_ui | 6 | 35 | 0 | 0 | 1.000 | 1.000 |
| cg_api_low | 6 | 33 | 0 | 0 | 1.000 | 1.000 |
| cg_api_plain | 6 | 29 | 0 | 0 | 1.000 | 1.000 |
| gm_ui | 6 | 42 | 0 | 0 | 1.000 | 1.000 |
| gm_api_plain | 6 | 39 | 1 | 0 | 0.975 | 1.000 |
