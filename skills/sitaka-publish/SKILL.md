---
name: sitaka-publish
description: >-
  Mode G — Journal Targeting, Peer-Review & Rebuttal (/sitaka-publish). Manage
  the post-draft-to-accepted journal lifecycle across national (SINTA/OJS) and
  international (Scopus/WoS) venues: targeting, author guidelines, mock
  desk-reject & double-blind review, submission blinding, and rebuttal matrices.
---

# /sitaka-publish — Mode G: Journal Targeting, Peer-Review & Rebuttal

Handle the complete **post-draft to accepted** publication lifecycle for accredited national journals (**SINTA 1–6 / OJS**) and international indexed journals (**Scopus / WoS**) across disciplines in English or Indonesian.

## Zero-Hallucination Publication Guardrail

- Never fabricate SINTA tiers, Scopus quartiles, Impact Factors, CiteScores, APCs, acceptance rates, or author guidelines. Verify directly from official journal/index pages or ask the user to supply the venue's Author Guidelines.
- Never fabricate empirical data, results, or citations when responding to reviewers. If a reviewer requests additional literature absent from verified sources, insert `[NEEDS_LITERATURE: ...]` and route discovery to `/sitaka-research`.

## Phase 1: Journal Targeting & Author Guideline Extraction

1. **Scope Match:** Evaluate topic, research design, and contribution against the *Focus and Scope* and recent articles (last 2–3 years) of 2–3 candidate journals.
2. **Anti-Predatory Screening:** Verify transparent Editorial Board, explicit peer-review policy (*double-blind*/*single-blind*), publication archive, official indexation (SINTA/Scopus/DOAJ/WoS), and clear APC disclosure.
3. **Compliance Control Table:** Extract target technical constraints before submission:
   - Word limits (total manuscript, abstract, title) and language rules (EN, ID, or bilingual).
   - Citation/bibliography format (APA 7th, Chicago, IEEE, etc.) and source recency/primary-source thresholds (e.g., >=80% within 5–10 years).
   - File format (`.docx`/LaTeX, 1-column vs. 2-column, table/figure placement, official OJS/publisher template).

## Phase 2: Mock Desk-Reject & Double-Blind Peer-Review

Read [references/peer_review_rubric.md](./references/peer_review_rubric.md) before auditing.

1. **Editor-in-Chief Desk-Reject Gate:** Score 6 desk-reject indicators (Scope Fit, Novelty/Gap, IMRaD Coherence, Methodological Sufficiency, Guideline Compliance, Language & Citation Integrity).
2. **Simulated Two-Reviewer Double-Blind Audit:**
   - **Reviewer 1 (Substance & Theory):** Sharpness of title/abstract, critical literature synthesis, theoretical contribution, discussion depth, honest limitations.
   - **Reviewer 2 (Methodology & Structure):** Research design validity, reproducibility/auditability, validity/trustworthiness/ethics, objective results & table clarity.
3. **Required Output:** Simulated editorial decision (`Accept` / `Minor Revision` / `Major Revision` / `Desk-Reject`) plus prioritized findings ordered **Critical (Major)** -> **Technical (Minor)** citing specific sections/paragraphs.

## Phase 3: Submission Package Assembly

Use bilingual templates in [references/submission_and_rebuttal_templates.md](./references/submission_and_rebuttal_templates.md).

1. **Title Page vs. Blinded Manuscript:** Strip author names, affiliations, emails, ORCIDs, acknowledgments, grant IDs, identifying self-citations, and file metadata from the blinded manuscript.
2. **Cover Letter:** Draft a concise letter to the Editor-in-Chief highlighting core contribution, scope alignment, originality, and non-simultaneous submission confirmation.
3. **Compliance Statements:** Assemble required declarations (*CRediT Author Contributions*, *Conflict of Interest*, *Funding*, *Ethical Approval / Informed Consent*, *Data Availability*, and *Generative AI Use Disclosure* where required).
4. **Layout Handoff:** Hand off 1-column A4 Word generation to `/sitaka-export` (pass no `--author` flags for blinded copies); for custom publisher templates (2-column OJS, Elsevier, Springer, IEEE), follow the journal's official template.

## Phase 4: Response-to-Reviewers Matrix & Rebuttal Letter

Activate when the user receives an editorial decision (`Minor`/`Major Revision`) with reviewer comments:

1. **Full Decomposition:** Split every Editor and Reviewer comment into numbered items (`E1`, `R1.1`, `R1.2`, `R2.1`, ...) without skipping any note.
2. **Response Stance Classification:**
   - *Agree & Fully Revise:* Apply the edit, cite exact location (*Section / Page / Paragraph*), and quote the updated wording.
   - *Partial Agreement / Clarify:* Explain scope/data boundaries collegially, revise relevant passages, and update *Limitations* if warranted.
   - *Evidence-Backed Scientific Rebuttal:* Disagree politely with methodological reasoning and verified references (never defensive).
3. **Manuscript Synchronization:** Verify every claimed revision in the matrix matches both clean and highlighted/tracked revised manuscripts.
4. **Rebuttal Package:** Draft the formal cover rebuttal letter followed by the complete *Response-to-Reviewers Matrix*.

## Quality Handoffs & Definition of Done

- [ ] Target journal metadata & Author Guidelines verified (zero fabricated metrics).
- [ ] All Major findings from mock review or real reviewers resolved and synced to the manuscript.
- [ ] Zero `[NEEDS_LITERATURE: ...]` markers remaining; missing references routed to `/sitaka-research`.
- [ ] Blinding and compliance blocks complete; prose and letters audited via `/sitaka-polish`; final `.docx` built via `/sitaka-export`.
