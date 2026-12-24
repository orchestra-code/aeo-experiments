# ChatGPT and Gemini, API vs app: brands named and domains cited, 40 B2B software prompts, 5 setups, 3 days

- **Study:** 004-api-vs-ui
- **Rows:** 599 (answers evaluated in this study)
- **License:** CC BY 4.0
- **Released:** 2026-12-24

This dataset contains derived features only. It does not include any
customer prompts, AI responses, fan-out queries, or customer
identifiers, and it says nothing about the overall size of the
Spyglasses database.

## Columns

| Column | Description |
|---|---|
| `item_id` | Study prompt id, b2b_01 to b2b_40; joins 009's prompts file |
| `category` | Software category the prompt is about (20 categories, 2 prompts each) |
| `intent` | shortlist (a buyer with a concrete company profile asks for options) or evaluate (a buyer describes a use case and asks how the top options compare), from 009's prompts file |
| `arm` | Setup that produced the answer; see the notes for the five arms |
| `platform` | chatgpt or gemini. Each platform's app arm is the reference for its API arms |
| `wave` | Collection day, 1 to 3 |
| `run_date` | Collection date of the wave |
| `model_version` | Model string the answer reported: the API's model id, or the model DataForSEO reported for the app |
| `reasoning_effort` | Reasoning effort sent to the OpenAI API: none or medium (OpenAI's default). Empty for the other arms |
| `n_brands` | Count of distinct in-category brands the answer named (shared lexicon r3) |
| `brand_codes` | Pipe-joined pseudonymous brand codes in first-mention order, as scored. One code is one brand everywhere in this file; the mapping to names is not published |
| `brand_codes_interface_kept` | The same, with the apps' interface elements kept (robustness check R6). For cg_ui: the clarifying-question form and image captions; for gm_ui: follow-up chips, chip forms and media markup. Equal to brand_codes for the API arms |
| `searched` | 1 if the answer searched the web. For gm_ui, which reports no searches, 1 if it reported sources |
| `n_search_calls` | Count of web_search_call items (OpenAI arms only; empty elsewhere) |
| `n_search_terms` | Count of search queries the instrument reported: DataForSEO's search queries for cg_ui, search-action queries for the OpenAI arms, webSearchQueries for gm_api_plain. Empty for gm_ui. The query text is not released |
| `n_cited_urls` | Count of cited URLs: DataForSEO sources (apps), url_citation annotations (OpenAI), grounding chunks a support cites (Gemini API) |
| `n_cited_domains` | Count of distinct registered domains cited |
| `cited_domains` | Pipe-joined registered domains cited, first-seen order. Domains 009's frozen map classes as publisher, review marketplace, analyst or other appear as domains (public web facts); vendor, unmapped and brand-named domains appear as site_NNNN codes. For gm_api_plain the domain is the grounding chunk's title, since its URLs are redirect links |
| `cited_domain_classes` | Pipe-joined source class of each cited domain, aligned with cited_domains (009's frozen domain map v1; 'unclassified' when the map does not cover it) |
| `n_evaluated_urls` | Count of evaluated URLs: DataForSEO search_results (cg_ui), sources (gm_ui), web_search_call sources (OpenAI), every grounding chunk (Gemini API) |
| `n_evaluated_domains` | Count of distinct registered domains evaluated |
| `evaluated_domains` | Pipe-joined registered domains evaluated, same coding as cited_domains |
| `chars` | Length of the scored text in characters |
| `submissions` | DataForSEO submissions the cell needed (app arms; 1 unless an error message was resubmitted). Empty for the API arms |
| `attempts` | API attempts the cell needed (API arms; 1 unless a call failed and was retried). 1 for the app arms |
| `resubmitted` | 1 if an app answer was resubmitted after an error message (robustness check R10) |
| `app_form` | 1 if the ChatGPT app answer ended in a clarifying-question form, which is stripped before scoring (spec deviation 3) |
| `pilot_item` | 1 if the item was one of the 10 pilot prompts (robustness check R9) |

## Notes

- One row per answer evaluated in this study: 40 synthetic B2B software prompts x 5 setups (arms) x 3 waves (wave 1: 2026-11-06, wave 2: 2026-11-08, wave 3: 2026-11-10). 1 cell is missing: one Gemini app answer in wave 3 was the app's error message, which is not an answer (spec deviation 2).
- The prompts are the 40 synthetic prompts of experiment 009, already published as /datasets/009-claude-model-fidelity/claude-api-vs-claude-ai-prompts.csv. They are not repeated here; item_id joins the two files.
- The arms are: `cg_ui`: the logged-out ChatGPT app as DataForSEO's ChatGPT scraper collects it, web search forced on, United States, English (the ChatGPT reference); `cg_api_low`: OpenAI Responses API, gpt-6-luna, reasoning effort none (reasoning off), no system prompt, web search with the user location set to the United States; `cg_api_plain`: OpenAI Responses API, gpt-6-luna, OpenAI's default reasoning effort (medium), no system prompt, web search with the user location set to the United States; `gm_ui`: the free Gemini app as DataForSEO's Gemini scraper collects it, Auto model choice, United States, English (the Gemini reference); `gm_api_plain`: Gemini API, gemini-3.5-flash-lite, default thinking, no system prompt, Google Search grounding (which has no location setting).
- The app arms are DataForSEO's view of the logged-out ChatGPT page and the free Gemini app, not hand-collected sessions. Logged-in, paid and Workspace accounts may get other models.
- Brands are the in-category brands an answer names, matched with the shared lexicon release r3 (sha256 a79738cffadc; Audit D on 30 answers: precision 0.994, recall 1.000). For cg_ui, the app's clarifying-question form and image captions are stripped before matching, and for gm_ui the app's interface markup; brand_codes_interface_kept keeps them. Brands ship as bNNNN codes (344 codes). Vendor sites, domains 009's frozen source-class map does not cover, and domains whose name matches a lexicon name ship as site_NNNN codes (2112 codes). Codes are per release and no mapping is published.
- Cited and evaluated URLs come from different fields on each instrument (see the column notes), so part of any difference in domains between an app and an API comes from the measure.
- Cost estimates are aggregated per arm in the study's results report, not per answer.
- Answer text, answer hashes, search-query text, full URLs and task or response ids are not released.
