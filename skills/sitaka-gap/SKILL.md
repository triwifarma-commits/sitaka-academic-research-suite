---
name: sitaka-gap
description: >-
  Mode D — Research Gap Analysis & Deep Academic Revision (/sitaka-gap). Maps
  Epistemological, Ontological, and Axiological research gaps from a literature
  set (D1) or runs a 9-dimension substantive academic audit on a manuscript (D2)
  with two-layer Markdown output and explicit zero-overlap handoffs.
---

# /sitaka-gap — Mode D: Research Gap Analysis & Academic Revision

Auto-detect sub-mode from input: **research topic / paper set / matrix** → **D1**; **draft manuscript / chapter** (`.md` / `.docx`) → **D2**.
**Backend:** `sitaka-mcp` / `sitaka-research` CLI (25 providers + SUPP.AI). For any new SOTA search, follow the `D00`–`D15` + `M01`–`M04` Allowlist & Exclusion Guard matrix in `/sitaka-research`.

## Two-Layer Output Contract (Required for D1 & D2)

- **Layer 1 — Chat (concise):** verdict, core score/gap summary table, clickable link to the saved `.md` report, and recommended **Next-Step Handoffs**. Never dump the full report into chat.
- **Layer 2 — Saved Markdown Report** *(follow workspace `AGENTS.md` overrides if defined)*:
  - **D1:** `./sitaka_output/gap/YYYY-MM-DD_<slug>_gap.md`
  - **D2:** `./sitaka_output/gap/YYYY-MM-DD_<slug>_audit.md` *(non-destructive default: never overwrite original manuscripts unless explicitly asked)*

## Sub-Mode D1: 3-Axis Research Gap Analysis

> **Prerequisite & Reuse Gate:**
> - **No corpus/matrix yet** → auto-run `/sitaka-research` (Mode A) first.
> - **Verified matrix already exists** (e.g. `./sitaka_output/research/*.md` or user-supplied matrix) → **light-touch reuse only**. Read metadata/abstracts directly; do **not** deeply re-verify papers. Fetch only missing fields lightly (otherwise record `unavailable in metadata`).

Write these 5 sections (+ Handoff block) to `./sitaka_output/gap/YYYY-MM-DD_<slug>_gap.md`:
1. **State-of-the-Art Comparative Matrix:** `Authors/Year | Venue & Tier | Core Focus | Method/Basis | Relevance Quadrant`.
2. **Paper Profiles, Verbatim Abstracts & Dual Citations:** Full unedited abstracts (or `unavailable in metadata`) paired with APA 7th and Chicago 17th citations.
3. **Three Fundamental Research Gaps:**
   - **Epistemological Gap:** disconnect between theoretical/classical frameworks and applied/empirical methods.
   - **Ontological Gap:** conceptual reductionism or mismatched definitions of core entities/phenomena.
   - **Axiological Gap:** normative, ethical, or value-orientation blind spots in existing literature.
4. **State-of-the-Art vs. Manuscript Contribution Matrix:** boundary of prior work vs. exact entry point of the new study.
5. **Recommended Research Questions (2–4)** + **Next-Step Handoff Block**.

## Sub-Mode D2: Deep Academic Revision (9-Dimension Audit)

> **Quick Deterministic Check (Run First — Zero-Overlap Guard):** Before scoring prose, run a lightweight check against the manuscript and companion matrix (if present). Do **not** re-run bulk `verify_doi` sweeps here (delegate DOI/full-text PDF audits to `/sitaka-audit`, and venue length/blinding checks to `/sitaka-publish`):
> 1. Body word count (benchmark vs. typical 6,000–8,000 journal limit).
> 2. Orphan bibliography entries & in-text citations missing from the reference list.
> 3. Single-source dependency (top cited frequencies per author/year).
> 4. Metadata/quality anomalies already noted in the matrix (duplicate author, year/page mismatch, non-peer-reviewed source).

Audit across **9 dimensions** (score `/10`, line-cited concrete defect, exact fix):
1. Thesis & Research Question Clarity
2. Argumentation & Logical Rigor
3. Methodological Soundness
4. Literature Grounding & Recency
5. Citation Integrity & Zero-Hallucination Check
6. Structural Coherence & Transitions
7. Originality & Gap Positioning
8. Academic Tone & Precision *(flag structural issues; delegate full EN/ID anti-AI-slop & calque rewrites to `/sitaka-polish`)*
9. Formatting & Journal/Style Readiness *(audit internal structure; delegate venue targeting/review/rebuttal to `/sitaka-publish`, `.docx` export to `/sitaka-word`)*

Write these 4 sections (+ Handoff block) to `./sitaka_output/gap/YYYY-MM-DD_<slug>_audit.md`:
1. **Quick Statistics & 9-Dimension Audit Report** (summary table + overall score `/10`).
2. **Reference Verification Matrix & `[NEEDS_LITERATURE: ...]` Flags** (metadata anomalies, source-concentration warnings, unsupported claims).
3. **Targeted Drop-In Revisions** (preserve author voice; create `*_v2.md` or edit in-place only if explicitly requested).
4. **Changelog, Author Queries & Next-Step Handoff Block** (decisions requiring domain judgment).

## Scope Boundaries & Handoffs (Zero Overlap)

Always close both the chat summary and `.md` report with tailored next-step suggestions from this table:

| Need | Target Skill | When to Suggest |
| :--- | :--- | :--- |
| Harvest corpus / close `[NEEDS_LITERATURE: ...]` | `/sitaka-research` | D1 lacks matrix; D2 flags missing primary sources |
| Spot-check 1 DOI / metadata / retraction | `/sitaka-doi` | Suspicious DOI, year, edition, or page mismatch |
| Full PDF bibliography & claim entailment audit | `/sitaka-audit` | Deep programmatic verification against full-text PDFs |
| Draft IMRaD manuscript from gap map & RQs | `/sitaka-write` | After author approves D1 gap report *(enters Outline Lock directly, skips D1)* |
| EN/ID prose polish, anti-AI-slop & calques | `/sitaka-polish` | After D2 substantive revisions are applied |
| Venue targeting, mock double-blind review, rebuttal | `/sitaka-publish` | Manuscript ready for pre-submission stress test |
| Lossless 1-column A4 `.docx` export (0 orphans) | `/sitaka-word` | Final build after revision & polish |

## Integrity Rules

- Never invent gap claims unsupported by the audited corpus.
- Never fabricate replacement citations during revision; use `[NEEDS_LITERATURE: ...]`.
- Preserve every previously verified citation entry when updating multi-chapter matrices.
- Never destructively overwrite original manuscripts without explicit user instruction.
