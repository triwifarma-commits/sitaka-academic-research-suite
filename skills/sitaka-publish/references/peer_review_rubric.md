# Mock Desk-Reject & Double-Blind Peer-Review Rubric

Reference rubric for `/sitaka-publish` Phase 2 to stress-test manuscript readiness prior to submitting to SINTA/OJS or Scopus/WoS journals (English or Indonesian).

---

## 0. Pre-Flight Hygiene Checklist (Run Before Scoring)

| # | Check | Tool / Method | Pass Indicator |
| :-: | :--- | :--- | :--- |
| 1 | **Dual Length Metrics** | `python scripts/manuscript_stats.py <file.md>` | Both **words** and **characters with spaces** (`abstract`, `body`, `footnotes`, `refs`, `total excl. abstract`) fit official limits |
| 2 | **Citation & Note Parity** | `manuscript_stats.py` + manual APA check | `missing_defs == []`, `unused_defs == []`, 1:1 inline-to-bibliography match |
| 3 | **Bibliography Sanity** | `sitaka-mcp` `verify_doi` spot-check | Zero platform names as journals (e.g., *DergiPark*), *PkM* venues flagged, PDF-vs-Crossref year mismatches noted, publisher cities verified |
| 4 | **Prose & Dash Hygiene** | `manuscript_stats.py` + `sitaka_metrics.py --preset akademik` | `0` prose em dashes (`—`), zero chatbot residue, consistent US/UK spelling |
| 5 | **Scope Fit Reality** | Compare manuscript method vs venue *Aims & Scope* | No fieldwork/excavation-only mismatch for literature/synthetic manuscripts |
| 6 | **Blinding Check** | `manuscript_stats.py` `blinding_leaks` | Zero author emails, ORCIDs, grant IDs, or acknowledgments in blinded copy |

---

## 1. Editor-in-Chief Desk-Reject Gate

Rate each of the 6 gates as **Pass / Moderate Risk / Desk-Reject Risk**:

| # | Evaluation Gate | Pass Indicator | Common Desk-Reject Triggers |
| :-: | :--- | :--- | :--- |
| 1 | **Scope & Readership Fit** | Topic and contribution align directly with the venue's *Focus & Scope* | Out of scope, overly localized without broader theoretical relevance (Scopus/WoS), or ignores target journal discourse |
| 2 | **Novelty & Knowledge Gap** | Gap explicitly articulated in *Introduction* and answered in *Discussion* | Summarizes prior literature without analytical, empirical, or methodological novelty |
| 3 | **IMRaD Coherence** | `Why? -> How? -> What? -> So What` flow holds from title to conclusion | Research questions unanswered in *Results*; conclusions overclaim beyond evidence |
| 4 | **Methodological Sufficiency** | Research design clearly justified; instruments, corpus, and analysis transparent | Design mismatches questions; sample/corpus undefined; validity/trustworthiness or ethics missing |
| 5 | **Author Guideline Compliance** | Word counts, abstract structure, citation style, and reference recency met | Exceeds word cap, mixed citation styles, outdated bibliography (>10 yrs dominant without classical rationale) |
| 6 | **Language & Integrity** | Clear scholarly prose, free of AI-slop, 1:1 inline-to-bibliography match | Stiff translation calques, orphan citations, or suspected citation fabrication |

---

## 2. Mock Double-Blind Peer-Review Rubric

### Reviewer 1: Substance, Literature & Theoretical Contribution
Deliver numbered comments (`R1.1`, `R1.2`, ...) covering:
1. **Title & Abstract Precision:** Is the title accurate and does the abstract standalone (purpose, method, core findings, contribution)?
2. **State of the Art:** Is the literature review current, analytical (not an annotated list), and tightly linked to the knowledge gap?
3. **Discussion Depth:** Does *Discussion* actively engage prior studies (confirming, extending, or correcting) and answer *So What*?
4. **Honest Limitations:** Are *Limitations* and *Future Research* specific, realistic, and grounded in the study design?

### Reviewer 2: Methodology, Data & Technical Readability
Deliver numbered comments (`R2.1`, `R2.2`, ...) covering:
1. **Research Design Precision:** Is the design properly named and justified (per `sitaka-write/references/research_designs.md`) and distinguished from data analysis techniques?
2. **Reproducibility / Auditability:** Are data collection, inclusion/exclusion criteria (for reviews/SLRs), and analytical steps transparent enough to audit?
3. **Validity, Reliability & Ethics:** Are quality assurance mechanisms (*validity/reliability* or *trustworthiness*) and ethical approvals/informed consent explicitly documented?
4. **Results & Tables:** Are *Results* objective, non-repetitive with tables, and free of premature interpretation?

---

## 3. Simulated Editorial Decision Summary Template

```markdown
### Simulated Editorial Decision: [Accept / Minor Revision / Major Revision / Desk-Reject]
- **Primary Rationale (2–3 sentences):** ...
- **Critical Findings (Major — must resolve before submission):**
  1. [Code R1.1 / Section] ...
- **Technical Findings (Minor — recommended improvements):**
  1. [Code R2.1 / Section] ...
```
