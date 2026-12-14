---
name: sitaka-cite
description: >-
  Mode B — Draft Citation Assistant (/sitaka-cite). Use when a user provides a
  draft paragraph or claim that needs grounded scholarly citations, claim-level
  relevance scoring, page verification tiering, and copy-ready academic prose
  backed by Sitaka's 25 providers and 9 MCP servers (including Maktabah Shamela
  for classical Arabic & Islamic texts).
---

# /sitaka-cite — Mode B: Draft Citation Assistant

Audit claims inside a draft paragraph, match them to verified scholarly sources, and produce copy-ready cited prose with zero-hallucination precision. **Execution backend:** query via `sitaka-mcp` (`search_papers`, `supp_ai_lookup`, `shamela_search`, `shamela_open`) or `sitaka-research search --json` (with Unpaywall OA PDF & OpenCitations enrichment), using specialized MCPs (`shamela-mcp`, `pubmed-mcp`, `arxiv-mcp-server`, etc.) when full-text or classical book page verification is needed.

## 1. Claim Extraction & Anti-Noise Guards

1. **Sentence Boundary Guard:** Protect academic abbreviations (`Dr.`, `Prof.`, `et al.`, `Vol.`, `No.`, `pp.`, `p.`, `e.g.`, `i.e.`, `Jr.`, `Sr.`) so claims are never split mid-sentence.
2. **Anchor Domain Guard:** Attach explicit domain keywords to every search query so polysemous words (*channels*, *control*, *tissue*, *bandwidth*) do not pull irrelevant disciplines.
3. **Author-Year Anchor Priority:** If the draft already names an author and year (e.g., `Meyer & Zamani (2026)`), look up that exact work directly before running broad keyword searches.
4. **Canonical Primary Source Priority:** For attributed theories or direct quotes, prioritize canonical primary works alongside contemporary secondary studies.

## 2. Hybrid Relevance Scoring & Page Verification Tiering

Score each candidate against the specific claim:
- **`0.85–1.00` Direct Support:** Direct empirical, clinical, or textual proof for the claim.
- **`0.70–0.84` Contextual Support:** Closely related context, scope extension, or analogy.
- **`0.50–0.69` Theoretical Grounding:** Foundational conceptual framework.

Apply strict **Page Verification Tiering**:
- *Specific Pages Verified:* Cite exact in-text pages (`pp. X–Y` / `hlm. X–Y`) **only** when confirmed from a readable open-access full text.
- *Article/Chapter Range Only:* When only registry metadata is accessible, record the article/chapter page span without inventing in-text page numbers.
- *Unavailable:* Mark `unavailable in metadata` rather than guessing.

## 3. Required 4-Section Citation Analysis + Zero-Friction Output

Lead with **1 zero-friction copy-ready revised paragraph** plus its compact source/footnote list, followed by the 4-section audit:
1. **Claim Mapping & Critical Audit:** Break down each factual claim and flag unsupported assertions with `[NEEDS_LITERATURE: topic/claim]`.
2. **Relevance & Validity Matrix:** Table showing claim, matched source, relevance tier, DOI/ID, and page verification tier.
3. **Copy-Ready Draft Previews:** Provide ready-to-paste text in APA 7th in-text format and Chicago 17th footnote format.
4. **Citation Style & Follow-Up Options:** Offer clean switches to Chicago, IEEE, or MLA, and note any claims still lacking primary evidence.

## 4. Integrity Rules

- Never fabricate citations, DOIs, or in-text page numbers.
- For classical Arabic & Islamic sources, never cite a book title or page number without verifying the passage via `shamela-mcp` / `shamela_open` and attaching its canonical `https://shamela.ws/book/{book_id}/{page_id}` link.
- Never cite a retracted paper as supporting evidence.
- When appending citations to an existing multi-chapter matrix, preserve all prior verified IDs untouched.
