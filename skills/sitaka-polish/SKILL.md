---
name: sitaka-polish
description: >-
  Mode F — Bilingual Prose Polish & Anti-AI-Slop Audit (/sitaka-polish). Edit
  and audit English or Indonesian academic and reflective prose (.md, .docx, or
  inline text) to eliminate AI-isms, EN→ID calques, and stiff phrasing while
  preserving facts, citations, XML layout, and author voice with quantitative
  diagnostics.
---

# /sitaka-polish — Mode F: Bilingual Prose Polish & Anti-AI-Slop Audit

Single Sitaka authority for editorial prose hygiene across **English** and **Indonesian** manuscripts (`.md`, `.docx`, or pasted text).

## 1. Non-Negotiable Rules

- **In Scope:** Academic papers, abstracts, theses, essays, books, cover/rebuttal letters, and LLM-Edit Audit Mode.
- **Do Not Edit:** Patents, legal contracts, statutory text, verbatim quotes, Arabic/classical epigraphs, validated instruments, and citation/bibliography entries.
- **5 Invariants:**
  1. Never fabricate facts, numbers, dates, citations, quotes, or anecdotes.
  2. Rewrite, never summarize: preserve paragraph count, numeric precision, units, cross-references, and inline citations.
  3. Clean human prose only (never detector gaming or fake typos).
  4. Voice & register first: author voice profile overrides generic targets.
  5. First-person guardrail: forbidden to inject `saya`/`aku` outside quotes in Indonesian `akademik`/`ajar`.
- **Non-Destructive Default:** Always write `*-polished.<ext>` beside the draft source (or workspace `AGENTS.md` override folder). Never overwrite originals or `final`/`(done)` archives without explicit user approval.

## 2. Input, Language & Register Router

| Input | Handling |
|---|---|
| `.md` | Edit copy → `*-polished.md` |
| `.docx` only | Inspect body XML → build `*-polished.docx` preserving layout, styles, and footnotes |
| `.md` + `.docx` | Polish `.md` → `*-polished.md`, then sync body via `<SKILL_DIR>/scripts/docx_sync.py` → `*-polished.docx` |
| Pasted text | Return polished text inline |

- **Language references (load only what applies):**
  - EN: [references/en_style_rules.md](./references/en_style_rules.md) (`U1`–`U24` + `EN-1`–`EN-6`)
  - ID / EN→ID: [references/en_style_rules.md](./references/en_style_rules.md) (`U1`–`U24`) + [references/id_style_rules.md](./references/id_style_rules.md) (*Calque Test*, syntax/cohesion, EYD V/KBBI, `A`–`G`) + optional [references/id_voice_template.md](./references/id_voice_template.md)
  - Calibration examples (on ambiguity): [references/calibration_examples.md](./references/calibration_examples.md)
- **Preset auto-detection (state chosen preset in Audit Notes):**
  - `akademik`: journals, papers, theses, conference drafts
  - `ajar`: textbooks, modules, dictats
  - `semiformal`: reflective essays, popular non-fiction, book chapters
  - `santai`: informal blogs/columns (only when explicit or clearly casual)

## 3. Standard Workflow

1. **Baseline Diagnostics (ID ≥ 150 words; `<SKILL_DIR>` is this skill's directory):**
   ```powershell
   python <SKILL_DIR>/scripts/sitaka_metrics.py <input.md> --preset <preset>
   ```
   *(If script cannot run, report `not measured`.)*
2. **Targeted Editorial Pass:**
   - Remove universal tells (`U1`–`U24`): significance inflation, participle tails, prestige buzzwords, bureaucratic fillers, stacked hedging, mechanical triplets, negative parallelism, false ranges, punchline kickers, and chatbot residue.
   - Apply EN delta (`EN-1`–`EN-6`) or ID delta (*Calque Test*, nominalization/light-verb cleanup, sentence fusion, density balance, EYD V/KBBI).
   - Hard zero targets (`akademik`/`ajar`): `0` prose em dashes (`—`) & en dashes (`–`), `0` chatbot residue, `0` `saya` outside quotes, `0` conditional `bila` (use `jika`/`apabila`). Preserve hyphens (`-`) in reduplication and en dashes in numeric/Roman-numeral page ranges (e.g., `hlm. xi–xvii` may be flagged as `1` false positive by `sitaka_metrics.py`).
3. **Post-Edit Verification:** Re-run `sitaka_metrics.py` (max 1–2 loops). Verify paragraph count, citations, bibliography, epigraphs, years, and numeric sets match baseline.
4. **DOCX Sync (when `.docx` input present):**
   ```powershell
   python <SKILL_DIR>/scripts/docx_sync.py <orig.docx> <polished.md> <out-polished.docx> --start "<Heading I text>" --end "<Notes/Refs heading>"
   ```
   Preserves B5/A4 layout, styles, fonts, inline bold/italic, superscript `[N]` markers, `<w:br/>` list items, and original `<w:document>` XML namespaces (`mc:Ignorable`).

## 4. LLM-Edit Audit Mode

When auditing a draft previously edited by another LLM against a baseline:
1. Archive the LLM-edited draft untouched first.
2. Run the 11 preservation checks in [references/en_style_rules.md](./references/en_style_rules.md).
3. Report a compact before/after table and flag substantive author-authority decisions explicitly.

## 5. Mandatory Output Contract (4 Blocks)

1. **File Links:** Clickable links to `*-polished` outputs (confirm originals/`final`/`(done)` untouched).
2. **Metrics Table (Before / After / Target / Status):** Word/sentence counts, avg length, SD, >=28-word %, connectors, light verbs, `merupakan`, prose dashes, anticipatory negation, filler density (note any Roman-numeral false positive).
3. **Audit Notes & Confirmation Points:** Chosen preset, preservation parity (citations/notes/bibliography/epigraph/years), key diction & heading-punctuation changes, conceptual triads kept, and unsourced claims flagged `[NEEDS_LITERATURE: ...]`.
4. **Optional Handoffs:** `/sitaka-research` or `/sitaka-cite` (missing refs / Layer 2 draft options) · `/sitaka-audit` (fact/DOI audit) · `/sitaka-gap` (structural revision) · `/sitaka-publish` (journal review) · `/sitaka-word` (final 1-col A4 `.docx`).
