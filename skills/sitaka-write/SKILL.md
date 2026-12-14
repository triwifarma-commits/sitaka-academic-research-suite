---
name: sitaka-write
description: >-
  Mode E — Academic Drafting & Research Design (/sitaka-write). Transform
  verified Sitaka literature matrices into IMRaD manuscripts, justified research
  designs, comparative studies, or reflective essays with APA 7th citation
  discipline and zero-hallucination integrity.
---

# /sitaka-write — Mode E: Academic Drafting & Research Design

Draft original academic manuscripts, chapters, or essays directly from verified Sitaka literature sources. Support both English and Indonesian manuscripts while preserving strict source-grounded integrity.

## 1. Pre-Writing & Input Verification

1. **Inspect Verified Evidence First:** Read the user's verified Sitaka literature matrix (Markdown report, CSV, or extracted JSON source file produced via `/sitaka-research` or `/sitaka-doi`).
2. **Missing-Evidence Fallback (Zero Hallucination):** Never fabricate claims, statistics, or citations absent from verified sources. Whenever an argument needs unverified support:
   - Insert `[NEEDS_LITERATURE: short description of topic or claim]` inline.
   - Recommend running `/sitaka-research` (broad discovery) or `/sitaka-cite` (paragraph citation grounding).
   - Continue drafting sections whose evidence is already verified so work never stalls.
3. **Define Non-Redundant Section Boundaries:** Outline strict scope per chapter or section before drafting (e.g., historical context vs. core conceptual model vs. methodological critique) to eliminate cross-section repetition.

## 2. Mode, Structure & Register Mapping

Select the drafting register before writing:

- **Academic Mode (`--preset akademik` for ID / formal academic register for EN):**
  - For journal articles, research papers, theses, and literature reviews.
  - Objective, evidence-led prose; avoid first-person *"I"* / *"saya"* in Indonesian formal academic register; prefer precise conditional phrasing (*"jika"* / *"apabila"* over *"bila"*).
  - **Mandatory IMRaD Spine:** Read and follow [references/imrad_guide.md](./references/imrad_guide.md) (`Why? -> How? -> What? -> So What` + modern journal elements: Title, Abstract, Conclusion, Implications, Limitations, Future Research).
  - **Research Design Justification:** In Methodology, read [references/research_designs.md](./references/research_designs.md) to declare and justify the exact design family (Quantitative, Qualitative, Mixed Methods, Action, or Review Research) and keep it distinct from data analysis techniques.
- **Reflective Essay Mode (`--preset semiformal`):**
  - For opinion essays, book chapters, or public-scholarship articles.
  - Analytical yet human-centered narrative flow; authorial first person allowed where appropriate; structure stays flexible rather than forced into IMRaD.

## 3. Citation & Special-Text Discipline

1. **1:1 Source Parity:** Bind every inline citation strictly to verified source entries; include inline page numbers **only** when verified from readable full text (Sitaka Page Verification Tiering).
2. **Scriptures & Classical Texts (APA 7th):**
   - *Sacred texts:* Cite primary verses inline (e.g., `(QS. Al-Baqarah [2]: 30)` or `(Genesis 41:39-44)`); omit from `## References` unless citing a specific named translation or critical edition.
   - *Classical works:* Cite author, italicized treatise title, and volume/page of the referenced edition, and list the published edition in `## References` / `## Daftar Pustaka`.
3. **Bibliography Block:** End every completed manuscript or standalone chapter with `## References` (EN) or `## Daftar Pustaka` (ID) formatted in **APA 7th Edition**.

## 4. Conditional Comparative Standard

Activate **only** when comparing two or more thinkers, texts, theories, or frameworks:
1. Present each entity cleanly in separate subsections before synthesizing critiques.
2. Include a **Dual-Table Comparative Structure** — a *Similarity Table* paired with a *Critical Comparison Matrix* — prior to drawing final conclusions.

## 5. Quality Handoffs (Zero Overlap)

Do not duplicate downstream specialized workflows inside `/sitaka-write`:
- **Claim-level citation patching:** hand off to `/sitaka-cite`.
- **Internal 9-dimension substantive audit:** hand off to `/sitaka-gap` (Sub-Mode D2).
- **Prose hygiene, EN/ID anti-AI-slop & metrics:** hand off to `/sitaka-polish`.
- **Journal targeting, mock peer-review, submission & rebuttal:** hand off to `/sitaka-publish`.
- **Multi-chapter compilation & 1-column A4 `.docx` export:** hand off to `/sitaka-export`.

## 6. Definition of Done (Draft Gate)

- [ ] IMRaD logic (`Why? -> How? -> What? -> So What`) and justified research design satisfied (Academic Mode).
- [ ] Every inline citation matches `## References` / `## Daftar Pustaka` 1:1 (excluding standard sacred-text citations), and zero `[NEEDS_LITERATURE: ...]` markers remain before final sign-off.
- [ ] Zero cross-section argument repetition; Conclusion directly answers the Research Questions.
- [ ] Ready for `/sitaka-polish` editorial pass and `/sitaka-publish` journal preparation.
