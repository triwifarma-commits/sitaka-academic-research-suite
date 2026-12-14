---
name: sitaka-gap
description: >-
  Mode D — Research Gap Analysis & Deep Academic Revision (/sitaka-gap). Use to
  map Epistemological, Ontological, and Axiological research gaps from a
  literature set, or to run a structured 9-dimension academic revision audit on
  a manuscript or chapter backed by Sitaka's 25 providers and 9 MCP servers.
---

# /sitaka-gap — Mode D: Research Gap Analysis & Academic Revision

Operate in two auto-detected sub-modes based on whether the user provides a **research topic / paper set** (Sub-Mode D1) or a **draft manuscript / chapter** (Sub-Mode D2). **Execution backend:** harvest and verify supporting literature via `sitaka-mcp` / `sitaka-research` CLI (25 providers + SUPP.AI) and specialized MCPs as needed.

## Sub-Mode D1: 3-Axis Research Gap Analysis

When curating or synthesizing literature to formulate a novel research contribution, produce all 5 required deliverables:
1. **State-of-the-Art Comparative Matrix:** Table comparing `Authors/Year | Venue & Tier | Core Focus | Method/Basis | Relevance Quadrant`.
2. **Paper Profiles, Verbatim Abstracts & Dual Citations:** Full unedited abstracts (or `unavailable in metadata`) paired with verified APA 7th and Chicago 17th citations.
3. **Three Fundamental Research Gaps:**
   - **Epistemological Gap:** Disconnect between theoretical/classical frameworks and applied/empirical methods.
   - **Ontological Gap:** Conceptual reductionism or mismatched definitions of core entities/phenomena.
   - **Axiological Gap:** Normative, ethical, or value-orientation blind spots in existing literature.
4. **State-of-the-Art vs. Manuscript Contribution Matrix:** Explicit comparison showing the boundary of prior work and the exact entry point of the new study's original contribution.
5. **Recommended Research Questions:** 2–4 sharp, empirically or theoretically answerable problem statements grounded in the identified gaps.

## Sub-Mode D2: Deep Academic Revision (9-Dimension Audit)

When the user supplies a draft manuscript or chapter for academic revision, audit across **9 dimensions**:
1. Thesis & Research Question Clarity
2. Argumentation & Logical Rigor
3. Methodological Soundness
4. Literature Grounding & Recency
5. Citation Integrity & Zero-Hallucination Check
6. Structural Coherence & Transitions
7. Originality & Gap Positioning
8. Academic Tone & Precision *(flag structural issues; delegate full EN/ID anti-AI-slop & calque rewrites to `/sitaka-polish`)*
9. Formatting & Journal/Style Readiness *(audit internal structure; delegate venue targeting, mock double-blind peer-review, submission packaging, and rebuttal matrices to `/sitaka-publish`, and final 1-column A4 `.docx` generation to `/sitaka-export`)*

Produce:
- **Revised Manuscript / Section** (preserving author voice while tightening rigor)
- **9-Dimension Audit Report** (scores, concrete defects, exact fixes)
- **Reference Verification Matrix** (flagging any unverified claim with `[NEEDS_LITERATURE: ...]`)
- **Changelog & Author Queries** (decisions that require the author's domain judgment)

## Integrity Rules

- Never invent gap claims unsupported by the audited corpus, and never fabricate replacement citations during revision.
- Preserve every previously verified citation entry when updating multi-chapter matrices.
