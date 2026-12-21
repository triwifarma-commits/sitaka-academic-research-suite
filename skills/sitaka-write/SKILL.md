---
name: sitaka-write
description: >-
  Mode E — Academic Drafting, Research Design & Modular Pipeline Orchestrator
  (/sitaka-write). Locks topic, mode, and outline via interactive mini-interview;
  delegates pre-writing to other skills (/sitaka-research, /sitaka-audit, /sitaka-extract,
  /sitaka-gap D1), drafts source-grounded IMRaD manuscripts or reflective essays
  with APA 7th parity, then invokes /sitaka-audit and /sitaka-polish on the draft
  before offering optional handoffs.
---

# /sitaka-write — Mode E: Modular Academic Drafting & Essay Orchestrator

Draft original academic manuscripts, chapters, or reflective essays directly from verified Sitaka literature sources. Support both English and Indonesian while acting as a **lean modular orchestrator** across pre-writing and post-writing Sitaka skills (zero overlap): each delegated stage follows the target skill's own `SKILL.md`, and this skill never runs their scripts itself. See [references/pipeline_orchestration.md](./references/pipeline_orchestration.md) for the Mermaid workflow, mini-interview templates, skip rules, and failure fallbacks.

## 1. Stage 0 — Intake Contract & Mini-Interview (`ask_question`)

Before researching or drafting, lock **3 mandatory elements**: **(1)** Topic / Focus Angle (or RQs), **(2)** Mode (`--preset akademik` IMRaD vs. `--preset semiformal` Reflective Essay) + Language (`ID`/`EN`), and **(3)** Confirmed Outline.

- **If any element is missing** (e.g., *references only* without topic/outline, or *topic only* without scope/outline), run a concise `ask_question` mini-interview (**1 question at a time**, `(Recommended)` option first).
- Only bypass Stage 0 when the user has already supplied all 3 elements explicitly.

## 2. Stage 1 — Two-Tiered Pre-Writing Pipeline

Execute only missing steps (never repeat work already verified in the supplied corpus):

- **Journal IMRaD Track (`--preset akademik`):**
  1. `/sitaka-research` (Mode A; include `shamela_search` for `M02` classical Arabic/Islamic topics) — *skip if a verified matrix is supplied*.
  2. `/sitaka-audit` metadata pre-check on key DOIs (`/sitaka-doi` for just one; registry data overrides secondary notes; never cite `RETRACTED` works), then `/sitaka-extract` when page-level quotes or deep empirical stats are needed.
  3. `/sitaka-gap` (Sub-Mode D1, 3-axis research gap map) — *skip if a verified gap report is supplied*.
  4. **Outline Lock:** Present a non-redundant section-by-section outline for quick user confirmation via `ask_question` before drafting.
- **Reflective Essay Track (`--preset semiformal`):**
  1. `/sitaka-research` (Mode A) — *skip if verified sources are supplied*.
  2. `/sitaka-audit` metadata pre-check, or `/sitaka-doi` for one source (`Gap D1` and `/sitaka-extract` remain optional).
  3. **Outline Lock:** Confirm the narrative arc/subheadings before drafting.

## 3. Stage 2 — Core Drafting & Register Rules

- **Academic Mode (`--preset akademik` / formal EN):** Objective, evidence-led prose; zero first-person *"I"* / *"saya"* in formal Indonesian; prefer *"jika"* / *"apabila"* over *"bila"*. Follow [references/imrad_guide.md](./references/imrad_guide.md) (`Why? -> How? -> What? -> So What`) and declare/justify the exact design family using [references/research_designs.md](./references/research_designs.md) separately from data analysis techniques.
- **Reflective Essay Mode (`--preset semiformal`):** Analytical yet human-centered narrative flow; authorial first person allowed where appropriate; flexible structure (not forced into IMRaD).
- **Zero-Hallucination Fallback:** Never invent claims, stats, or citations. Insert `[NEEDS_LITERATURE: short description]` inline wherever verified support is missing and continue drafting verified sections.
- **Citation & Comparative Discipline:**
  - *1:1 Source Parity:* Bind every inline citation to verified entries; cite page numbers **only** from readable full text.
  - *Sacred & Classical Texts (APA 7th):* Cite sacred verses inline (omit from bibliography unless citing a named translation/critical edition). Cite classical treatises with italicized title, volume/page, and edition/URL (`shamela.ws` when retrieved via Shamela) in both prose and `## References` / `## Daftar Pustaka`.
  - *Comparative Standard (2+ thinkers/texts/frameworks):* Present each entity in separate subsections, then include a **Dual-Table Comparative Structure** (*Similarity Table* + *Critical Comparison Matrix*) before concluding.

## 4. Stage 3 — Automatic Post-Draft Quality Gate

Immediately after writing the draft (never stop raw without verifying):

1. **1:1 parity (own check):** Match every inline citation to `## References` / `## Daftar Pustaka` (`0` orphan entries). Then invoke **`/sitaka-audit`** for metadata only on newly added or doubtful DOIs.
2. **Invoke `/sitaka-polish`** with the locked preset (`akademik` or `semiformal`). It owns the metrics, zero-violation targets, and loop limit; carry its result into the draft. It must preserve all verified facts, numbers, tables, citations, and `[NEEDS_LITERATURE: ...]` markers.

## 5. Stage 4 — Optional Downstream Handoffs (Zero Overlap)

Close by recommending only the relevant optional next steps:
- **Close `[NEEDS_LITERATURE: ...]` markers / claim-level patching:** `/sitaka-cite` (Mode B).
- **Internal 9-dimension substantive audit:** `/sitaka-gap` (Sub-Mode D2).
- **Journal targeting, mock peer-review & rebuttal:** `/sitaka-publish` (Mode G).
- **`[@key]` markers, other citation styles, CSL footnotes (*Ibid./Op. cit.*), or live Mendeley Desktop fields (Cite-O-Matic):** `/sitaka-mendeley` before Word export.
- **Multi-chapter compilation & 1-column A4 `.docx` export:** `/sitaka-word` (Mode H).

## 6. Definition of Done

- [ ] Stage 0 locked (Topic/Angle, Mode+Language, Outline).
- [ ] Track-appropriate pre-writing gates completed (matrix, verified DOIs, Gap D1 for IMRaD, confirmed outline).
- [ ] IMRaD & justified research design satisfied (Academic Mode) or cohesive narrative arc (Essay Mode).
- [ ] 1:1 citation parity (`0` orphans) and `/sitaka-audit` metadata check passed (zero `RETRACTED` sources).
- [ ] `/sitaka-polish` reported its targets met.
- [ ] Any remaining `[NEEDS_LITERATURE: ...]` flags reported transparently with recommended handoffs.
