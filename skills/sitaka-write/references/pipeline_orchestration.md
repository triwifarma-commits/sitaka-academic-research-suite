# `/sitaka-write` Modular Pipeline Orchestration Guide

Companion reference for [SKILL.md](../SKILL.md). Defines the two-tiered modular workflow, interactive mini-interview (`ask_question`) intake protocol, skip rules, and post-draft verification gates with **zero overlap** across Sitaka skills.

---

## 1. End-to-End Two-Track Architecture

```mermaid
flowchart TD
    IN["User Input (Topic / References / Outline)"] --> INT["Stage 0: Mini-Interview (ask_question)<br/>Lock Topic/Angle, Mode, Language & Scope"]
    INT --> TRACK{"Select Track"}
    TRACK -->|"Journal IMRaD (--preset akademik)"| R1["Pre-Write A: /sitaka-research<br/>(skip if verified matrix supplied)"]
    R1 --> V1["Pre-Write B: verify_doi / /sitaka-audit<br/>+ /sitaka-extract (OA PDFs if page quotes needed)"]
    V1 --> G1["Pre-Write C: /sitaka-gap D1<br/>(3-axis research gap mapping)"]
    G1 --> O1["Pre-Write D: Outline Lock<br/>(confirm section plan via ask_question)"]
    TRACK -->|"Reflective Essay (--preset semiformal)"| R2["Pre-Write A: /sitaka-research<br/>(skip if verified matrix supplied)"]
    R2 --> V2["Pre-Write B: verify_doi<br/>(Gap D1 & Extract optional)"]
    V2 --> O2["Pre-Write C: Outline Lock<br/>(confirm narrative arc via ask_question)"]
    O1 --> DR["Stage 2: Drafting<br/>(IMRaD or Essay + APA 7th + Zero Hallucination)"]
    O2 --> DR
    DR --> PA["Post-Write Auto 1: Lightweight /sitaka-audit<br/>(verify_doi spot-check + 1:1 parity + 0 orphans)"]
    PA --> PP["Post-Write Auto 2: /sitaka-polish<br/>(sitaka_metrics.py + 0 prose em/en-dash)"]
    PP --> HO["Optional Handoffs:<br/>/sitaka-cite, /sitaka-gap D2, /sitaka-publish, /sitaka-word"]
```

---

## 2. Stage 0 — Mini-Interview (`ask_question`) Protocol

Never start drafting blindly when any of the 3 mandatory intake elements is missing:
1. **Topic / Focus Angle** (or Research Questions).
2. **Mode & Language** (`--preset akademik` IMRaD vs. `--preset semiformal` Reflective Essay; `ID` or `EN`).
3. **Confirmed Outline** (proposed by the agent or supplied by the user).

Ask **one focused question at a time** via `ask_question`, always placing a `(Recommended)` option first:

| Entry Scenario | First Question to Ask | Follow-Up Lock |
| :--- | :--- | :--- |
| **A. References only** (CSV / matrix / DOIs, no topic or outline) | Inspect the corpus briefly, then propose 2–3 concrete focus angles/titles derived strictly from the corpus. | Confirm Mode (`akademik` vs. `semiformal`), language, and proposed outline. |
| **B. Topic only** (clear topic, no matrix or outline) | Confirm Mode (`akademik` vs. `semiformal`) and language (plus disciplinary lens if cross-disciplinary). | Run `/sitaka-research` (+ `Gap D1` for IMRaD), then present a concise section outline for **Outline Lock** before drafting. |
| **C. Ambiguous / multi-discipline topic** | Clarify the exact disciplinary scope (e.g., *International Law* vs. *Islamic Law/Fiqh* vs. *Comparative*). | Proceed with Scenario B once scope is locked. |

> **Bypass Rule:** Only skip Stage 0 questions if the user has already explicitly supplied all 3 locked elements (topic/angle, mode+language, and outline).

---

## 3. Stage-by-Stage Skill Orchestration Matrix

| Stage | Skill / Tool Invoked | IMRaD (`akademik`) | Essay (`semiformal`) | Skip Condition |
| :--- | :--- | :---: | :---: | :--- |
| **Intake Lock** | `ask_question` mini-interview | **Mandatory** | **Mandatory** | All 3 elements supplied |
| **Pre-Write A** | `/sitaka-research` (Mode A) + `shamela_search` (`M02`) | **Mandatory** | **Mandatory** | Verified matrix/CSV/DOIs already supplied |
| **Pre-Write B1** | `verify_doi` / `/sitaka-audit` (metadata pre-check) | **Mandatory** | **Mandatory** | Every DOI already registry-verified in current session |
| **Pre-Write B2** | `/sitaka-extract` (`get_papers.py` OA PDFs) | **Conditional** (when page-level quotes/stats needed) | Optional | Metadata/abstracts suffice or OA PDFs closed |
| **Pre-Write C** | `/sitaka-gap` (Sub-Mode D1, 3-axis gaps) | **Mandatory** | Optional | Verified gap report already supplied |
| **Pre-Write D** | **Outline Lock** (`ask_question` / confirmation) | **Mandatory** | **Mandatory** | User already supplied exact outline |
| **Drafting** | `/sitaka-write` core (+ `imrad_guide.md`, `research_designs.md`) | **Mandatory** | **Mandatory** | Never |
| **Post-Write 1** | Lightweight `/sitaka-audit` (`verify_doi` + 1:1 parity, `0` orphans) | **Auto** | **Auto** | Never |
| **Post-Write 2** | `/sitaka-polish` (`sitaka_metrics.py` + prose hygiene) | **Auto** | **Auto** | Never |
| **Handoff** | `/sitaka-cite`, `/sitaka-gap` D2, `/sitaka-publish`, `/sitaka-word` | Optional | Optional | Suggest only relevant next steps |

---

## 4. Discrepancy & Failure Fallbacks

1. **Metadata Mismatch or Retraction (`verify_doi`):** Registry data (Crossref / OpenAlex / DataCite / Unpaywall) overrides secondary matrix/CSV entries. Document the correction transparently (e.g., volume/issue/page update). Never cite a `RETRACTED` paper as supporting evidence.
2. **Closed-Access PDF (`/sitaka-extract`):** If an OA PDF is unavailable or fails to download, do not guess page numbers or internal quotes; ground claims strictly in verified metadata and abstracts, or mark `[NEEDS_LITERATURE: ...]`.
3. **Missing Literature Inside Outline:** Insert `[NEEDS_LITERATURE: short claim description]` inline, finish all verified sections, and recommend `/sitaka-cite` or `/sitaka-research` during handoff.
4. **Post-Write Metrics Over Threshold:** Fix hard zero-violation targets (`0` prose em-dash `—`, `0` prose en-dash `–`, `0` `saya`/`bila` in Indonesian `akademik`) automatically inside Post-Write 2. Limit prose polish to 1–2 loops so factual accuracy and natural voice always win over metric chasing.
