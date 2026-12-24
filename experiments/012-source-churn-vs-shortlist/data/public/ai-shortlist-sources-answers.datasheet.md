# When AI sources change: answers on ChatGPT, Gemini, the Claude API and the OpenAI API

- **Study:** 012-source-churn-vs-shortlist
- **Rows:** 3,299 (answers evaluated in this study)
- **License:** CC BY 4.0
- **Released:** 2026-12-09

This dataset contains derived features only. It does not include any
customer prompts, AI responses, fan-out queries, or customer
identifiers, and it says nothing about the overall size of the
Spyglasses database.

## Columns

| Column | Description |
|---|---|
| `run_id` | Id of one answer evaluated in this study; joins the mentions file |
| `panel` | b2b (40 B2B software buying questions, the main panel) or headphones (40 consumer headphone questions, a check that the source result generalizes) |
| `part` | A: platforms as served, search on. B: search on and off through the APIs. C: the Claude API with search off, given pages we supplied (or none) |
| `arm` | Configuration, as named in the analysis code: dfs_chatgpt, dfs_gemini, opus55_plain (Claude API, search on), opus55_nosearch (Claude API, search off), openai_search, openai_nosearch, and the Part C inputs c_none, c_set_a, c_set_b, c_set_a_redacted (vendor removed) and c_set_a_nameonly (name only) |
| `platform` | chatgpt, gemini, claude_api or openai_api |
| `search` | on (web search available), off (no search, no pages) or supplied_pages (no search; the model read the pages we gave it) |
| `pages` | Part C only: none, set_a, set_b, set_a_vendor_removed or set_a_name_only (see the notes); blank for Parts A and B |
| `model` | Model string the platform reported |
| `item_id` | Question id, a per-release code (q_01 to q_40 for B2B, h_01 to h_40 for headphones) in a seeded order. Question text is not published |
| `category` | B2B software category (20 categories, 2 questions each), or headphones |
| `intent` | B2B only: shortlist (asks for options) or evaluate (asks for help evaluating options) |
| `wave` | Run number for the question within its arm: 1 to 6 for Parts A and B, 1 to 8 for Part C |
| `run_date` | Date the answer was collected (see the notes) |
| `usable` | 1 if the answer is usable: not empty, not a refusal, and classified |
| `empty` | 1 if the answer was empty |
| `refusal` | 1 if the answer was a refusal |
| `judge_ok` | 1 if the classifier returned a valid classification |
| `part_c_analyzed` | Part C only: 1 if the question is one of the 29 with supplied pages; 0 for the one question whose pages were dropped (its no-pages answers are kept here). Blank for Parts A and B |
| `n_searches` | Web searches the platform reported for the answer (0 when search was off or not reported) |
| `retrieved_list_present` | 1 if the platform returned a list of pages it read or retrieved, beyond the ones it cited |
| `n_vendors` | Distinct vendors on the frozen vendor list that the answer named |
| `n_shortlisted` | Of those, the vendors labeled top choice or one of many (the shortlist) |
| `n_top_choice` | Vendors on the list labeled top choice |
| `n_cautioned` | Vendors on the list labeled cautioned against |
| `n_names_all` | Every brand or product the classifier listed, on the vendor list or not (names off the list are not released) |
| `n_shortlisted_all` | Of those, the ones labeled top choice or one of many |
| `n_cited_urls` | Cited URLs, before grouping by site |
| `n_retrieved_urls` | Retrieved URLs (pages read but not necessarily cited), before grouping by site |
| `n_cited_sites` | Distinct cited sites (registered domains), one per site per answer |
| `n_cited_vendor_sites` | Cited sites labeled vendor (main labeling) |
| `n_cited_third_party_sites` | Cited sites labeled third party (main labeling) |
| `n_cited_third_party_broad` | Cited third-party sites when tools for a neighboring job also count as vendors |
| `n_cited_third_party_named` | Cited third-party sites when a site counts as a vendor only if the answers name that company |
| `n_retrieved_sites` | Distinct retrieved sites |
| `n_retrieved_vendor_sites` | Retrieved sites labeled vendor (main labeling) |
| `n_retrieved_third_party_sites` | Retrieved sites labeled third party (main labeling) |
| `n_retrieved_third_party_broad` | Retrieved third-party sites, neighboring-job labeling |
| `n_retrieved_third_party_named` | Retrieved third-party sites, named-in-answers labeling |
| `n_pages_supplied` | Part C: pages we supplied with the question (0 to 10) |
| `n_page_citations` | Part C: citations the answer made to the supplied pages |
| `n_outside_links` | Part C: links in the answer to pages we did not supply |
| `target_class` | Part C: well_known or lesser_known (see the notes); blank where the question has no target |
| `target_shortlisted` | Part C: 1 if the target vendor, under its real name, was shortlisted |
| `label_shortlisted` | Part C: 1 if the neutral label that replaced the target's name was shortlisted |

## Notes

- One row per answer evaluated in this study (3,299): 2,591 answers to the 40 B2B questions and 708 answers to the 40 headphone questions. The per-vendor rows are in ai-shortlist-sources-mentions.csv (join on run_id).
- Pre-registered: spec frozen at commit cae0557 (2026-12-01; experiments/012-source-churn-vs-shortlist/spec.md). Changes made after the freeze are listed in the spec's section 'Deviations from the frozen spec'.
- Questions. 40 B2B software buying questions, two for each of 20 software categories; in each pair one asks for a shortlist and one asks for help evaluating options. No question names a vendor. 40 consumer headphone questions were asked on ChatGPT, Gemini and the Claude API as a check that the source result holds outside B2B software. Question text is not published.
- Parts A and B. ChatGPT and Gemini were asked through DataForSEO's LLM scraper from a US location; only Gemini answers from its Gemini 4 model count (model value '4 Hydrogen'), and one B2B question run never got one, so Gemini has 239 B2B answers. The Claude API (Opus 5.5) was asked with its web search tool on (opus55_plain) and off (opus55_nosearch); the OpenAI API (gpt-5.6-terra) with search on and off. Each question ran six times on each arm, from 2026-12-05 to 2026-12-08. One headphone question is longer than DataForSEO accepts, so ChatGPT and Gemini have 39 headphone questions (234 answers each).
- Run dates. A DataForSEO run date is the scraper's timestamp in UTC, so evening runs in the US can carry the next day's date; a Claude API or OpenAI API run date is the date our collector recorded.
- Part C (Claude API, search off, run on 2026-12-08). For 29 B2B questions we built two sets of web pages from two of Claude's own earlier answers to that question: up to 10 pages each, the pages it had cited or read. The two sets share no pages. Each question was asked eight times with each input: no pages (c_none), set A (c_set_a), set B (c_set_b), set A with one vendor's name and domain replaced by a neutral label and every sentence about it removed (c_set_a_redacted, pages = set_a_vendor_removed), and set A with only that vendor's name and domain replaced by the neutral label (c_set_a_nameonly, pages = set_a_name_only). The removed vendor, the target, was picked at random for each question before the other inputs ran. A person read 30 of the edited documents and found no clue left that would identify the target. Thirty questions were asked with no pages; one of them is not among the 29 because its page sets covered too little of Claude's earlier answers, so its 8 no-pages answers have part_c_analyzed = 0.
- Targets. Well-known: shortlisted with no pages in at least 6 of 8 answers. Lesser-known: named in set A, but shortlisted with no pages in at most 2 of 8. One of the 29 questions had no eligible target, which leaves 28 targets (14 of each class); that question's rows have a blank target_class. The target's identity is not released.
- Shortlist. The vendors counted are those on the frozen B2B vendor list used by experiment 010 (lexicon v3, sha256 6084f47ca1831474de9cb64d79425d522b75ac409d2b5080b24653ec9905cf5d) and, for headphones, experiment 005's frozen headphone list. The Spyglasses production classifier, pinned (harness/judge_pin.json: sha256 ff1e205bf427b076784a81b4e47aed9f2d25a18e359d453b3eb6af54e40ed1c0, Spyglasses commit bb89c11, model gpt-6-luna, reasoning effort none), labeled each vendor named in an answer as a top choice, one of many, a generic mention, or cautioned against. A vendor is shortlisted when it is a top choice or one of many. A second pass on 10% of answers agreed with the first 95% of the time.
- Vendor or third party. Each cited or retrieved site counts as a vendor when the company's own site markets a product for that category's job; everything else (publishers, review and comparison sites, retailers, government bodies and so on) is third party. Because some calls are hard, the counts are also given under two other labelings: one that counts tools for a neighboring job as vendors (_broad) and one that counts a site as a vendor only when the answers name that company (_named). The study reports a conclusion only if it holds under all three.
- Why three labelings. The plan required a person to check the vendor labels on a held-back sample of 100 domains, with precision and recall of 0.90. That check could not work as designed: a person labeling blind cannot apply a rule that depends on the answers. Four samples were drawn while the definition was fixed; under the final definition the check reached precision 0.94 and recall 0.86. The plan's gate was replaced by the three-labeling rule above. The spec's deviations 3 to 5 have the full record.
- Usable answers: 3,299 of 3,299; none was empty or a refusal. B2B answers: 2,591.
- Not released: question text, answer text, the supplied pages, URLs, domains, vendor names, search queries and the target's identity. Site counts are released, but not which sites, so source repeat rates cannot be recomputed from these files; shortlist repeat rates can, from the mentions file.
