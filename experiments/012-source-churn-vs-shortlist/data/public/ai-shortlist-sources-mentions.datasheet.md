# When AI sources change: each listed vendor in each answer

- **Study:** 012-source-churn-vs-shortlist
- **Rows:** 20,475 (vendor mentions evaluated in this study)
- **License:** CC BY 4.0
- **Released:** 2026-12-09

This dataset contains derived features only. It does not include any
customer prompts, AI responses, fan-out queries, or customer
identifiers, and it says nothing about the overall size of the
Spyglasses database.

## Columns

| Column | Description |
|---|---|
| `run_id` | Answer id; joins the answers file |
| `vendor_code` | Pseudonymous vendor code: v001 onward for the B2B vendor list, h01 onward for the headphone list. One code is one vendor everywhere in this file. No mapping to names is published |
| `status` | The classifier's label for the vendor in this answer: top_choice, one_of_many, generic_mention, cautioned_against, or unclassified (named but not labeled). The shortlist is top_choice plus one_of_many |

## Notes

- One row per vendor on the frozen vendor lists named in an answer evaluated in this study (20,475 rows from 3,272 answers; answers that name no listed vendor have no rows). Join to ai-shortlist-sources-answers.csv on run_id.
- Vendor codes. One code is one vendor everywhere in this file. Codes were assigned in a seeded order over the whole frozen vendor lists, not in order of appearance. They are not the codes of experiment 010's release. No mapping to names is published.
- Shortlist repeat rate. For each pair of answers to the same question, the places held by vendors on both shortlists are 2 x (vendors shortlisted in both), out of (size of one shortlist + size of the other). The study adds up both numbers over all pairs, then divides. Which pairs each comparison uses is described in the spec.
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
