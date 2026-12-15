---
name: sitaka-polish
description: >-
  Mode F — Bilingual Prose Polish & Anti-AI-Slop Audit (/sitaka-polish). Edit
  and audit English or Indonesian academic and reflective prose to eliminate
  AI-isms, English-to-Indonesian calques, and stiff phrasing while preserving
  facts, citations, and author voice with quantitative diagnostics.
---

# /sitaka-polish — Mode F: Bilingual Prose Polish & Anti-AI-Slop Audit

Single Sitaka authority for editorial prose hygiene across **English** and **Indonesian** academic papers, abstracts, theses, essays, and peer-review letters.

## 1. Scope & Non-Negotiable Invariants

- **In Scope:** Academic papers, abstracts, literature reviews, essays, cover/rebuttal letters, and auditing drafts previously edited by another LLM (Audit Mode).
- **Do Not Edit:** Patents, legal contracts, statutory regulations, verbatim quotes, validated research instruments, or citation/bibliography entries.
- **Five Invariants:**
  1. **Never fabricate:** Add zero facts, numbers, dates, citations, quotes, or anecdotes absent from the source text.
  2. **Rewrite, never summarize:** Preserve paragraph count, ideas, numeric precision, units, cross-references (`Table`, `Figure`, `Equation`, `Tabel`, `Gambar`, `Persamaan`), and inline citations.
  3. **Clean human prose, not detector gaming:** Never promise AI-detector evasion or inject fake typos.
  4. **Register & voice first:** Author voice samples and register presets override generic rules. Keep academic/technical prose crisp and neutral; keep reflective essays natural.
  5. **First-person guardrail:** Permitted in English essays and Indonesian `semiformal`/`santai` when appropriate; **forbidden** to inject `saya`/`aku` outside quotes in Indonesian `akademik`/`ajar` or neutral scholarly manuscripts.

## 2. Language Router & Reference Loading

- **English prose:** Load [references/en_style_rules.md](./references/en_style_rules.md) (Universal Patterns `U1`–`U24` + English Delta `EN-1`–`EN-6` + Voice Calibration).
- **Indonesian prose (or EN→ID translated drafts):** Load [references/en_style_rules.md](./references/en_style_rules.md) (`U1`–`U24`) + [references/id_style_rules.md](./references/id_style_rules.md) (Calque Test, Syntax/Cohesion, Sentence Fusion, EYD V/KBBI, ID Catalog `A`–`G`) + optional [references/id_voice_template.md](./references/id_voice_template.md).
- **Mixed-language manuscripts:** Apply EN rules to English sections and ID rules to Indonesian sections; keep code, identifiers, and citations verbatim.
- **Calibration examples:** See [references/calibration_examples.md](./references/calibration_examples.md) for worked EN/ID before-and-after examples (including calques and patterns that pass `sitaka_metrics.py` yet still sound AI-generated).

## 3. Standard Workflow (EN & ID)

1. **Baseline Diagnostics (Indonesian >= 150 words):** Run the bundled stdlib script before editing:
   ```bash
   python skills/sitaka-polish/scripts/sitaka_metrics.py <file.md> --preset akademik
   ```
   *(Available presets: `akademik`, `ajar`, `semiformal`, `santai`. If the script cannot run, report `not measured`.)*
2. **Targeted Editorial Pass:**
   - Remove universal AI tells (`U1`–`U24`): significance inflation, participle tails, prestige buzzwords, bureaucratic fillers, stacked hedging, mechanical triplets, negative parallelism, false ranges, punchline kickers, and chatbot residue.
   - Apply language-specific delta: `EN-1`–`EN-6` for English; mandatory **Calque Test**, nominalization/light-verb cleanup, sentence fusion, filler-word density balance, and EYD V/KBBI checks for Indonesian.
3. **Hard Zero-Violation Targets (Indonesian Academic):**
   - `0` em dashes (`—`) and `0` prose en dashes (`–`) — preserve hyphens (`-`) in Indonesian reduplication (*rata-rata*, *terus-menerus*).
   - `0` chatbot residue, `0` `saya` outside direct quotes (`akademik`/`ajar`), `0` `bila` as conditional conjunction (`akademik`/`ajar`; use `jika`/`apabila`).
4. **Post-Edit Verification:** Re-run `sitaka_metrics.py` on Indonesian prose and compare against baseline (at most 1–2 revision loops; factual accuracy and author voice always win over metric targets).

## 4. LLM-Edit Audit Mode

When auditing a file previously edited by another LLM against an original baseline:
1. Archive the LLM-edited draft untouched before making targeted fixes.
2. Run the 11 preservation checks in [references/en_style_rules.md](./references/en_style_rules.md) (code blocks, numbers, cross-references, paragraph counts, cited claims, terminology consistency, headings, display equations, units/percentages, list syntax, and word-density shifts).
3. Report a compact before/after table and flag substantive author-authority decisions explicitly.

## 5. Required Deliverable & Handoffs

Return: (1) the clean revised text (full rewrite preserving structure), and (2) concise **Audit Notes & Confirmation Points** (key diction choices, `sitaka_metrics.py` before/after summary when applicable, and any unsourced claims flagged `[NEEDS_LITERATURE: ...]`).

- Missing literature → `/sitaka-research` or `/sitaka-cite`
- Substantive structural revision → `/sitaka-gap` (Sub-Mode D2)
- Journal targeting, mock review & submission → `/sitaka-publish`
- Final 1-column A4 `.docx` generation → `/sitaka-export`
