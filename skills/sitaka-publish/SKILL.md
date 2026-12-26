---
name: sitaka-publish
description: >-
  Mode G — Journal Targeting, Mock Peer-Review & Submission (/sitaka-publish).
  3-gate post-draft workflow for national (SINTA/OJS) and international
  (Scopus/WoS) journals: (1) Target & Guideline Lock, (2) Compliance, Pre-Flight
  Hygiene & Mock Review, (3) Venue-Specific Submission Pack, plus optional
  Rebuttal for real reviewer comments.
---

# /sitaka-publish — Mode G: 3-Gate Journal Publishing

Manage the **post-draft to accepted** lifecycle in English or Indonesian without guessing target venues, guidelines, metrics, or data.

## Zero-Hallucination & Stop Guardrails

- Never fabricate SINTA tiers, Scopus quartiles, Impact Factors, CiteScores, APCs, acceptance rates, or author guidelines. Always fetch the **official** journal page/PDF and verify active ISSN status (do not trust search snippets alone).
- Distinguish **`Diamond OA`** (0 APC + immediately free to read) from **`Hybrid`** (0 APC subscription behind paywall; paid OA option), **`Gold OA`**, and **`Toll-Access`**; confirm whether **current** volumes (not just archives) are open access.
- Never fabricate empirical data or citations in revisions/rebuttals; tag gaps `[NEEDS_LITERATURE: ...]` and route to `/sitaka-research`.

## Gate 1: Target & Guideline Lock (HARD STOP)

**Never revise, adapt, or build submission files before the target venue and its official Author Guidelines / template are locked.**

- If the user invokes `/sitaka-publish <manuscript>` without a locked journal, **STOP and ask** using `ask_question` or concise options:
  1. Already have a target journal → supply journal name + **official Author Guidelines URL/PDF and template** (`.docx`/LaTeX), or
  2. Need candidates → specify **region/language**, **required index** (e.g., Scopus Q1–Q4 / SINTA 1–6 / WoS), **OA model** (`Diamond OA` / `Hybrid OK` / `Gold OA`), and **max APC**.
- When scouting 2–3+ candidates, run **anti-predatory screening** (board, review policy, archive, active indexation, clear fees) and flag **Scope Fit** (`fieldwork` vs `synthetic/theoretical/literature`).
- Get ABDC, CORE/ICORE, and FNEGE ranks plus Scopus SJR/CiteScore from `sitaka-mcp` (`journal_rank_lookup`, passing `issns` or `issn` when known) and cite the edition or year. `not_found` means unlisted, not low-ranked. Its quartiles are CiteScore quartiles; never report them as SJR quartiles. WoS is not covered. SINTA comes from `local_sinta`, compiled from accreditation decrees: cite its `decree` and `valid_until`, and confirm the final target, or any `not_found`, on the SINTA portal.
- **Compliance Control Table** (extracted from official pages, dual units):
  `Venue | Index/ISSN Check | OA Model & Current Access | APC | Scope Fit | Length (Words AND Chars w/ Spaces, excl./incl. Notes & Refs) | Abstract (Words + Chars) | Keywords | Tables/Figs & Max Width (cm) | Citation Style & Spelling | Initial Upload (Named vs Blinded) | Required Forms/Templates`

## Gate 2: Compliance, Pre-Flight Hygiene & Mock Review

Read [references/peer_review_rubric.md](./references/peer_review_rubric.md) before auditing.

1. **Automated Pre-Flight (lightweight built-in; `<SKILL_DIR>` is this skill's directory):**
   - Run `python <SKILL_DIR>/scripts/manuscript_stats.py <manuscript.md>` for venue compliance (dual word/character counts per section, `[^N]` parity, dashes, reference recency/heuristics, and blinding leaks).
   - **Flag only, never certify:** note bibliography entries that look wrong on reading (platform names listed as journals, e.g., *DergiPark*; community-service (*PkM*) venues behind core claims; missing publisher cities). Send one suspicious DOI to `/sitaka-doi` and several, or the whole list, to `/sitaka-audit`.
   - Prose and AI-slop scoring or rewrites → `/sitaka-polish`. This gate reports only the dash counts from `manuscript_stats.py`.
2. **Editor-in-Chief Desk-Reject Gate (6 indicators)** + **Two-Reviewer Double-Blind Audit** (`R1` substance/theory, `R2` methodology/structure).
3. **Output & Stop:** Simulated decision (`Accept` / `Minor Revision` / `Major Revision` / `Desk-Reject`) + prioritized **Critical (Major)** → **Technical (Minor)** findings citing exact sections/lines. Delegate deep fixes before Gate 3:
   - Missing sources → `/sitaka-research` | DOI/claim verification → `/sitaka-audit` | Prose & dash cleanup → `/sitaka-polish`

## Gate 3: Venue-Specific Adaptation & Submission Pack

Use [references/submission_and_rebuttal_templates.md](./references/submission_and_rebuttal_templates.md).

1. **Adapt strictly to the locked Compliance Table:** hit word **and** character limits, match spelling (US/UK), heading levels, and table width (e.g., `--margins 2.5,4.0,2.5,4.0` in `/sitaka-word` for `13 cm` tables). If the citation style differs, hand conversion to `/sitaka-mendeley` (`[@key]` markers + the venue's official `.csl`); add the abbreviations list here.
2. **Venue Upload Profile:** check whether initial upload is **`Named`** (with separate blinded copy for peer review) or **`Strict Blinded`** from day 1; strip author/affiliation/ORCID/grants/self-citations/DOCX metadata (`--blind`) on blinded copies.
3. **Assemble Pack:** `Title Page` (or Title Block), `Cover Letter` / submission email, compliance blocks (*CRediT*, *Funding*, *COI*, *Ethical Approval/Exemption*, *Data Availability*, *Generative AI Use*), and **direct official URLs** for required forms (Declarations, CC Licence, suggested reviewers, template).
4. **Export & Verify:** run `/sitaka-word` for 1-col A4 `.docx` (native `word/footnotes.xml`) and accept only a passing gate (expected word `diff=0`); a failed `words_preserved` means text was lost or duplicated, so fix the source and export again. Follow the publisher's official template for 2-col/LaTeX venues.

## Optional: Rebuttal (Post-Review Only)

Activate **only** when the user supplies real editorial/reviewer comments verbatim. Decompose into `E1`, `R1.1`, `R2.1`, ...; classify stance (*Agree & Fully Revise* / *Partial Agreement* / *Evidence-Backed Rebuttal*); sync clean + highlighted manuscripts; draft Cover Rebuttal Letter + Response Matrix.

## Output Layout (Non-Destructive)

- Never overwrite original manuscripts or existing reference matrices; obey workspace `AGENTS.md` overrides (e.g., custom output folders defined per workspace).
- Living report artifact: `sitaka_publish_report.md` (updated per gate; chat stays concise).
- Per-venue submission folder: `<manuscript_dir>/<journal_slug>/` (`*_blinded.md`, `*_blinded.docx`, optional named `.docx`/`.pdf` placeholder, `submission_pack.md`).
