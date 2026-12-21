---
name: sitaka-cite
description: >-
  Mode B — Draft Citation Assistant (/sitaka-cite). Use when a user provides a
  draft paragraph or claim that needs grounded scholarly citations, claim-level
  typing and overclaim detection, Pre-Search Routing Plan, 6 paragraph
  variations, verbatim ground-truth evidence tables, funnel reconciliation, and
  copy-ready prose backed by Sitaka's 25 providers and MCP servers (including
  Maktabah Shamela for classical Arabic & Islamic texts).
---

# /sitaka-cite — Mode B: Draft Citation Assistant

Audit claims inside a draft paragraph, match them to verified scholarly sources, and produce **two-layer output** (clean Academic Reading View in chat + full 4-section Markdown report) with zero-hallucination precision. **Execution backend:** query via `sitaka-mcp` (`search_papers`, `supp_ai_lookup`, `shamela_search`, `shamela_open`) or `sitaka-research search --json` (with Unpaywall OA PDF & OpenCitations enrichment), using `shamela-mcp` (`shamela_find`, `shamela_open`) for classical Arabic/Islamic page verification.

## 1. Claim Extraction, Typing & Pre-Search Routing

1. **Sentence Boundary Guard:** Protect academic abbreviations (`Dr.`, `Prof.`, `et al.`, `Vol.`, `No.`, `pp.`, `p.`, `e.g.`, `i.e.`, `Jr.`, `Sr.`) so claims are never split mid-sentence.
2. **Draft Length Advisory:** No hard cap on paragraphs or words. If the draft exceeds **600 words**, add a brief note advising the user to split it by section for deeper verification.
3. **Claim IDs, Typing & Overclaim Detection:** Assign sequential IDs (`CLAIM-001`, `CLAIM-002`, ...) and classify every substantive claim:
   - `THEORETICAL` — conceptual framework, definition, or philosophical proposition.
   - `EMPIRICAL` — observed/measured finding or literature-backed phenomenon.
   - `CAUSAL` — cause-and-effect assertion (`causes`, `leads to`, `proves`).
   - `STATISTICAL` — numeric figure, prevalence, or quantitative effect.
   - `HISTORICAL_SOURCE` — attribution to a named classical/modern thinker, book, scriptural verse, or historical event.
   - `GENERALIZATION` — broad normative or societal statement requiring literature grounding.
   - `DIRECT_QUOTE` — text wrapped in `"..."` or `“...”` attributed to a specific author/work. Must be verified verbatim against the primary source (or `shamela_open`). If unverifiable in retrieved sources, tag **`[UNVERIFIED_QUOTE]`** and do not present it as confirmed verbatim.
   - Flag absolute/causal claims lacking direct experimental proof as **`CLAIM TOO STRONG`** and prepare a hedged alternative.
4. **Internal Pre-Search Routing Plan & `providers` Allowlist:** Before calling `search_papers`, classify each claim facet using the `D00`–`D15` Allowlist + Exclusion Guard matrix and `M01`–`M04` modifiers in `/sitaka-research`. Always pass the facet's explicit `providers` allowlist to `search_papers` — **never** broadcast raw queries blindly to all 25 providers. During search progress updates, keep chat to one short status sentence; record the full Routing Plan table (`Facet | Domain Code | Modifier | Query (adapted) | Providers Allowlist | Excluded | MCP`) inside the **Layer 2** Markdown report (§4), not in chat.
5. **Author-Year & Canonical Primary Source Priority:** Look up explicitly named authors/works directly before broad keyword searches. For classical Arabic/Islamic texts, verify passages directly via `shamela-mcp` (`shamela_find` / `shamela_open`).

## 2. Semantic Screening, Relevance Scoring & Epistemic Tiering

1. **Noise Exclusion & Semantic Domain Gate (Anti-False-Positive):** Reject non-academic noise documents (song lyrics, guitar chords, proverbs/pantun, promotional brochures, unvetted personal blogs) before scoring. Screen every remaining candidate semantically against the exact claim and domain (`D00`–`D15`), not by lexical keyword overlap alone. Reject off-topic matches (`UNSUPPORTED`) before generating options.
2. **Hybrid Relevance Scoring:**
   - **`0.85–1.00` Direct Support:** Direct empirical, clinical, or textual proof for the claim.
   - **`0.70–0.84` Contextual Support:** Closely related context, scope extension, or analogy.
   - **`0.50–0.69` Theoretical Grounding:** Foundational conceptual framework.
   - Below `0.50`: exclude from recommended options.
3. **Epistemic Status Vocabulary (Hard Invariants):**
   - Separate access from evidence: `FULL_TEXT_AVAILABLE` ≠ `SUFFICIENT`; `ABSTRACT_ONLY` ≠ `INSUFFICIENT`.
   - Separate negative states: `UNKNOWN` ≠ `MISMATCH`; `PENDING` (abstract not yet claim-audited) ≠ `INSUFFICIENT` or `LIMITED`.
   - Scope envelope: never widen geographic, demographic, or historical scope beyond the cited study. Phrase missing evidence as *"no study in the evaluated corpus established..."* (ID: *"dalam korpus literatur yang dievaluasi belum ditemukan..."*), never *"no research exists"*.
4. **Page Verification Tiering:**
   - *Specific Pages Verified:* Cite exact in-text pages (`pp. X–Y` / `hlm. X–Y`) **only** when confirmed from readable OA full text or `shamela_open`.
   - *Article/Chapter Range Only:* Record only the article/chapter page span when only registry metadata is accessible.
   - *Unavailable in metadata:* Mark `UNAVAILABLE` / `unavailable in metadata` rather than guessing.

## 3. Two-Layer Output Contract (Academic Reading View + Full Report)

### Layer 1 — Chat Response (Academic Reading View — No Technical Logs)
Keep chat output clean, calm, and copy-ready for academics. **Do NOT** print `Pre-Search Routing Plan` tables, `Claims Quick View` blocks, `Funnel` counts, `Hash Draf`, or provider error logs in chat. Include only:
1. **1-Line Summary:** `X claims · Y verified sources · 6 variations in the saved full report.` (link to the saved `.md` file; localized to the user's language).
2. **Rekomendasi Utama Siap Salin / Primary Recommendation (Option 1 — Primary Classic & Direct Support):** Clean, fluent prose with APA 7th in-text citations (for Indonesian prose, avoid excessive *em dash* `—` and prefer natural EYD V punctuation such as comma, colon, or parentheses).
3. **Daftar Pustaka / References (Copy-Ready for Word):** Pure APA 7th alphabetical reference list — **no** `[Q: N/A]`, `[Q1–Q4]`, or `[Klasik Otoritatif]` tags inside chat output (keep those descriptive badges strictly inside the Layer 2 Markdown report).
4. **Catatan Penting / Key Notes (optional, max 1–2 lines):** Mention only substantive issues affecting accuracy (attribution correction, `[UNVERIFIED_QUOTE]`, `CLAIM TOO STRONG`, or `[NEEDS_LITERATURE: ...]` / ID: `[BUTUH_LITERATUR: ...]`). Omit if none.
5. **Tindak Lanjut / Next Steps:** Compact 4-item menu. This skill writes APA 7th only; any other style (Chicago/Turabian notes, IEEE, MLA) goes to `/sitaka-mendeley`:
   - Export to Word (`.docx`) with `/sitaka-word`
   - Select another variation (**Options 2–6**) from the full report
   - Export `.bib` / `.ris` / `.txt` as standalone files (then `/sitaka-mendeley` to import them or render another style)
   - Polish prose into a final draft with `/sitaka-polish` *(or workspace-configured writer agent via `AGENTS.md`)*

### Layer 2 — Saved Full Report (`./sitaka_output/cite/YYYY-MM-DD_<slug>.md`)
*(If the active workspace's `AGENTS.md` defines a custom folder override, use that override path instead.)*
Start every report with a reproducibility header:
```markdown
- **Mode:** `Mode B (/sitaka-cite)`
- **Timestamp:** `YYYY-MM-DD HH:mm`
- **Hash Draf:** `<8-char short hash>` *(for change tracking)*
```
Always write the complete 4-section Markdown report with:
1. **§1 Draft & Claims (`Paragraf & Klaim`):** Original draft text + list of `CLAIM-001`... (claim type including `DIRECT_QUOTE`, status `Supported` / `Partially Supported` / `Needs Literature`, `CLAIM TOO STRONG` or `[UNVERIFIED_QUOTE]` flag, and `[NEEDS_LITERATURE: topic]` if unsupported).
2. **§2 Six Copy-Ready Paragraph Variations (`Rekomendasi 6 Opsi Variasi`):** Each option must differ substantively in argument strategy (not mere synonym swaps) and include: revised paragraph, clean APA 7th reference list, claim-to-paper mapping reason, and evidence note:
   - **Option 1 — Primary Classic & Direct Support (Primary Recommendation):** Most authoritative primary/direct sources for each claim.
   - **Option 2 — Multi-Source Convergent:** Combines 2+ independent sources on key claims to show cross-study convergence.
   - **Option 3 — Evidence-First / Narrative Grounded:** Anchors sentences with researcher/source attribution (*"As demonstrated by Author (Year)..."*).
   - **Option 4 — Critical Hedging / Nuanced Formulation:** Calibrates claim strength proportionally to evidence certainty (resolves `CLAIM TOO STRONG`).
   - **Option 5 — Contemporary & Empirical Applied:** Prioritizes recent empirical or applied studies illustrating real-world relevance.
   - **Option 6 — Original-Preserving:** Keeps the author's original wording intact, adding only grounded in-text citations.
3. **§3 Verbatim Ground-Truth Evidence Table (`Bukti Teks Asli`):** Per-claim table:
   `Paper | Title & Citation | Quartile | Relevance | Evidence | Location | Verbatim Quote`
   Include verbatim quotes strictly from retrieved abstracts, OA full text, or `shamela_open`. Never place paraphrased text inside quotation marks.
4. **§4 Integrity Audit, Routing Plan & Funnel Reconciliation:**
   - Pre-Search Routing Plan table (`Facet | Domain Code | Modifier | Query | Providers Allowlist | Excluded | MCP`) and provider status notes (`ok`, `0-hit`, `HTTP 429` / errors).
   - Counts: claims analyzed, claims needing citations, papers validated, papers with sufficient evidence, claims without sufficient evidence, duplicates removed, unverified page/evidence entries, overall integrity status (`PASS` / `PARTIAL`).
   - Reconciliation funnel block:
     ```text
     HARVESTED        : N
     NORMALIZED       : N
     DEDUPLICATED     : N
     UNIQUE           : N
     CLAIM-QUALIFIED  : N
     EVIDENCE-READY   : N
     RECONCILIATION   : PASS/FAIL
     ```
   - **Optional Reference Export Appendix (Collapsible `<details>`):** Include ready-to-copy `bibtex` (`.bib`) and `ris` (`.ris` for Zotero/Mendeley) blocks inside collapsible `<details>` tags for the validated references (especially Option 1). Write separate `.bib`, `.ris`, or clean APA `.txt` files only when the user explicitly requests standalone exports.

## 4. Integrity Rules & Prestige Firewall

- **Prestige Firewall Invariant:** Journal quartiles, citation counts, publisher prestige, and DOI presence are descriptive metadata only — never evidence weights. In **Layer 1 (chat)**, show a pure APA 7th bibliography with **no** quartile or `[Klasik Otoritatif]` tags. In **Layer 2 (`.md`)**, **never** insert quartile tags inside the core APA 7th citation string; place them at the end of the line *after* the DOI/URL (or in the Ground Truth table's `Quartile` / `Kuartil` column). If quartile metadata is unavailable, write **`[Q: N/A]`** (never guess or equate missing data with `Non-Q`).
- **Zero Hallucination:** Never fabricate citations, DOIs, quotes, statistics, or in-text page numbers.
- **Anti-Distortion:** Revisions must preserve the author's core argument and must never misrepresent cited findings.
- **Classical Arabic & Islamic Sources:** Never cite a classical book title or page number without verifying the passage via `shamela-mcp` / `shamela_open` and attaching its canonical `https://shamela.ws/book/{book_id}/{page_id}` link.
- **Retraction Guard:** Never cite a retracted paper (`is_retracted = True`) as supporting evidence.
- **Append Safety:** When appending citations to an existing multi-chapter matrix, preserve all prior verified IDs untouched.
