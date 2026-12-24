# Dataset release checklist — 004-api-vs-ui

Complete for every dataset release. The technical gate
(`aeo_research.release_dataset`) enforces most of this mechanically; this
checklist is the human sign-off on the judgment calls it can't make. A copy
of the completed checklist lives in `experiments/<slug>/results/`.

## Content

- [x] Every column is a **derived feature or a public fact** (allow-listed
      with a description in the pipeline's release step).
      (004: 28 answer columns in `chatgpt-gemini-api-vs-app-answers.csv`, each
      allow-listed with a description in `pipeline/05_release.py`. No prompt
      file is released: the 40 prompts are 009's, already public as
      `/datasets/009-claude-model-fidelity/claude-api-vs-claude-ai-prompts.csv`,
      and `intent` is read from that public file.)
- [x] No customer prompt text, AI response text, or fan-out query text —
      including inside JSON blobs, "notes" columns, or example rows.
      (004: no answer text, answer hash, search-query text (counts only),
      full URLs, DataForSEO task ids, API response ids, per-answer cost
      estimates, or the pilot's leaked system prompts.)
- [x] No customer, property, organization, or execution identifiers.
      Grouping keys are pseudonymized (`exec_0001`) per release.
      (004: no customer data was used. Brands ship as 344 `bNNNN` codes, one
      code set covering both `brand_codes` and `brand_codes_interface_kept`;
      vendor, unmapped and brand-named domains ship as 2,112 `site_NNNN`
      codes, assigned in a seeded random order (seed 20261106); no mapping is
      published.)
- [ ] Free-text columns marked `public_fact=True` were reviewed value-by-value
      (or verified to come from a public source like YouTube category names).
      (004: `model_version` holds `gpt-6`, `gpt-6-luna`,
      `gemini-3.5-flash-lite`, `3.5 Flash-Lite` and `3.6 Flash`;
      `cited_domain_classes` holds 009's five source-class labels plus
      `unclassified`. `cited_domains` and `evaluated_domains` hold `site_NNNN`
      codes and 334 registered domains in the clear, every one classed
      non-vendor by 009's frozen domain map and none matching a shared
      lexicon r3 name by the release step's rules. Those 334 domains have not
      been read by a person. Tick only after a person reads the list and
      confirms none is a vendor's own site, as was done for 011 on
      2026-11-09.)
- [x] Every cell of the CSV and the datasheet passes the lexicon scan in
      `05_release.py` (each shared lexicon r3 alias, keep and drop rows,
      matched as the brand matcher matches it), and no clear domain's name
      equals, starts with or contains a lexicon name by the release step's
      rules. One exemption, recorded in `05_release.py` (`INSTRUMENT_NAMES`):
      the study's own instrument names `Gemini` and `Google`, which the
      dataset must name (the `gemini` platform, `gemini-3.5-flash-lite`,
      Google Search grounding). The lexicon holds both only as drop rows, so
      neither is ever counted as a brand, and the domain-name rule still codes
      any domain named after them.

## Phrasing

- [x] The datasheet and every mention of the dataset report row counts as
      "answers evaluated in this study".
      (004: 599 answers evaluated in this study.)
- [x] Nothing in the dataset, datasheet, or article states or implies totals
      for the Spyglasses database as a whole.
      (Checked against the draft article on 2026-12-24. The article refers to
      "our other collections" only to date the Gemini app's model change, with
      no count. The blog post is not written yet and must be checked too.)
- [x] Spec §9: the article says in plain words that the references are
      DataForSEO's view of the logged-out ChatGPT page and the free Gemini
      app, and that logged-in, paid and Workspace users may get other models,
      in the body ("What we can and cannot claim"), not a footnote. It links
      OpenAI's GPT-6 forum post ("Free and Go use GPT-6 Luna"). The datasheet
      carries a note. Owed before publishing: recheck OpenAI's models help
      page in case it has been updated (spec §9).

## Re-identification review

- [x] Could any set of rows be tied back to a specific customer? Consider:
      per-pseudonym row groups, distinctive video/domain sets, timestamps,
      rare categories. If plausibly yes: coarsen (e.g. month-level dates),
      drop the column, or drop the rows.
      (004: no customer is involved. The app arms are DataForSEO scrapes of
      the logged-out ChatGPT page and a free Gemini app; the API arms use
      Spyglasses' own keys, and no account identifier ships. Brand names are
      withheld per 009's release instruction. Left for Jim: whether any
      combination of clear domains and codes lets a reader reconstruct a
      brand, for example a category where few vendors exist.)

## Licensing

- [x] License line present in the datasheet (default CC BY 4.0).
- [x] Third-party data terms respected (e.g. YouTube metadata appears as
      derived scalars/aggregates, not bulk raw API payloads).
      (004: DataForSEO, OpenAI and Gemini responses appear only as derived
      counts, codes and registered domains, never as raw payloads.)

## Prerequisite

- [x] Audit D spot check signed (`results/audit_d_score.json`, Jim Wrubel,
      scored 2026-12-24, against shared lexicon r3: precision 0.994, recall
      1.000 on 30 answers, against gates 0.95 / 0.90).
- [x] STOP 3 results review approved (spec §8 step 8: the article, release
      and blog post happen only if approved). Approved by Jim Wrubel,
      2026-12-24.

## Sign-off

- Name: ______Jim Wrubel______________  Date: _____24 DEC 2026_______________
- Release gate run: `pipeline/05_release.py` exit 0 on 2026-12-24
