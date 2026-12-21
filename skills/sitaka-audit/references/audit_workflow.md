---
name: citation-checker
description: >-
  Audits scientific bibliographies and fact-checks attributed claims against
  cited papers. Extracts references and attributed claims from manuscripts or
  standalone reference lists, verifies reference metadata via CrossRef/OpenAlex
  and web search, and—when checkable attributed claims are present—downloads
  full-text PDFs of claim-grounding papers to check whether they support the claims made (skipping entailment checks for
  reference-only inputs). Use when auditing citation accuracy, verifying
  bibliography or reference-list integrity, detecting fabricated references, or
  fact-checking academic documents. Don't use for general literature search (use
  literature-search-openalex or literature-search-arxiv), generic PDF reading
  (use pdf-reader), or non-academic web URLs.
metadata:
  publisher: google
---

# Scientific Citation Auditing & Verification

## Prerequisites

1.  **`uv`**: Read the `uv` skill and follow its Setup instructions. After
    setup, verify with `uv --version`. If `uv` is still not found, STOP
    immediately. Show the user the error and do NOT continue with any further
    steps until the user resolves the `uv` installation issue.
2.  **License Notification**: If `.licenses/citation_checker_LICENSE.txt` does
    not exist in the workspace root, notify the user about the terms for both
    APIs:

    -   CrossRef:
        https://www.crossref.org/documentation/retrieve-metadata/rest-api/tips-for-using-the-crossref-rest-api/
    -   OpenAlex: https://help.openalex.org/

    Then create the file recording the notification text and timestamp.
3.  **API Keys**: Use the `credentials` skill to check and prompt for
    `OPENALEX_API_KEY` on first use (free keys are available at
    https://openalex.org/settings/api; optional — do not block keyless runs if
    the user declines). If `OPENALEX_API_KEY` is not set and there are >5
    references, warn the user about potential rate limits and suggest adding it.
    `CROSSREF_API_KEY` is optional; never prompt for it. Scripts load keys
    automatically from `~/.env` or the environment — never pass API keys as CLI
    flags.
4.  **Antigravity Environment**: The scripts make LLM calls via the Antigravity
    Language Server and require `ANTIGRAVITY_LS_ADDRESS` and
    `ANTIGRAVITY_CSRF_TOKEN`. These are automatically set within Antigravity; if
    running the skill outside Antigravity, ensure both variables are set in the
    environment, otherwise every LLM step will fail.
5.  **Model Selection (Optional)**: By default, LLM steps resolve Antigravity
    model tiers (`flash` for parsing, reference comparison, and claim
    verification; `flash_lite` for optional LLM dataclass parsing) against the
    Language Server catalog, automatically following server deprecations or
    escalating to a higher-capability model if a requested tier or Gemini model
    is unavailable. Override without editing commands via environment variables
    or `~/.env` (`CITATION_CHECKER_MODEL` globally, or step-specific
    `CITATION_CHECKER_PARSE_MODEL`, `CITATION_CHECKER_COMPARE_MODEL`,
    `CITATION_CHECKER_DATACLASS_MODEL`, `CITATION_CHECKER_CLAIM_MODEL`), or per
    command via `--parse_model`, `--compare_model`, `--dataclass_model`, and
    `--claim_model`. Accepted values include Antigravity model tiers
    (`flash_lite`, `flash`, `pro`), `inherit` (active conversation model), and
    concrete model IDs or display names from the Language Server catalog (such
    as `gemini-4-hydrogen`).
6.  **Required Skills**: `uv`, `/sitaka-extract` (Step 2 only), `credentials`,
    `citation-check-viewer`.

## Core rules

-   Use `check_existence.py` for reference metadata verification,
    [Web Search](references/web_search.md) (`search_web` and `read_url_content`)
    for the references it lists on its `Needs web search` line, and the
    `/sitaka-extract` skill for full-text PDF retrieval. Never use `curl` or
    `wget`.
-   Write all output to files (`--output` or `> file.json`) to keep the context
    window small.
-   Never fabricate references or results. Be honest in your responses.
-   Mention data sources and cite URLs/IDs in output.
-   Save all downloaded papers and output files to the **artifacts directory**,
    not `/tmp`.
-   Read `references/schemas.md` for the JSON output schemas before producing
    any output file.
-   **Strict Execution**: Python scripts in this skill (`scripts/*.py`) contain
    inline PEP 723 metadata for dependencies. You MUST run them using `uv run
    scripts/<script>.py`. Never run them with standard `python3` or try to
    rewrite them to pure python, as this will lead to dependency import errors.
-   Run one `uv run` command at a time. Wait for it to finish before you start
    the next one, even if the shell tool moves it to the background. Never start
    two at once. The scripts already run their own work in parallel.
-   Run only the scripts this document names. Do not call other skills' scripts,
    such as `openalex_cli.py`.
-   If a script prints nothing for 15 minutes, stop it and run it once more on
    its own. If it stalls again, stop and show the user its last lines of
    output.
-   Strictly adhere to the order of steps and subskills as set out below. Do not
    skip steps or subskills except where a conditional skip is explicitly
    specified below (such as skipping Steps 2 and 3 when no checkable attributed
    claims are extracted). Only proceed to the next step once the current step
    has been fully completed (or skipped per its explicit condition).
-   Stick to the workflow set out in this document, do not explore or try to
    discover alternatives. Do not run unnecessary helper scripts. Do not
    explore, just execute. Do not look into files unless it is required.

## Step 0: Prepare Input

-   Set `OUTPUT_DIR="<artifact_dir>"` so all intermediate and final outputs are
    written under the artifact directory.
-   **DOCX input** (Word manuscript): Run the bundled stdlib converter to preserve body headings, tables, `word/footnotes.xml`, and `word/endnotes.xml`:

    ```bash
    python ./scripts/docx_to_markdown.py --input "<path/to/file.docx>" --output "${OUTPUT_DIR}/manuscript.md"
    ```

    Set `INPUT_PATH="${OUTPUT_DIR}/manuscript.md"`. Record the printed `footnotes=` / `endnotes=` count (flag if `0` when inline `[N]` notes appear as plain text).
-   **PDF input** (full manuscript or reference-only PDF): Save `manuscript.pdf`
    in the artifact directory and set
    `INPUT_PATH="<artifact_dir>/manuscript.pdf"`.
-   **Pasted text or standalone list of references** (no PDF provided): Save the
    text directly as `manuscript.md` inside the artifact directory and set
    `INPUT_PATH="<artifact_dir>/manuscript.md"` (do **not** render a synthetic
    PDF, which can introduce font ligatures that degrade API lookups).

## Step 1: Citation Existence Check.

-   Run `check_existence.py` on the single input PDF or Markdown file:

    ```bash
    uv run ./scripts/check_existence.py \
        --input_file "${INPUT_PATH}" \
        --output_dir "${OUTPUT_DIR}"
    ```

    This runs Markdown extraction (for PDFs), Gemini parsing, Crossref/OpenAlex
    verification, and validates output reports against
    `references/verification.schema.json`. It ends by printing a summary such
    as:

    ```text
    Needs web search: 3 (ref-4, ref-10, ref-53)
    ```

-   **Parallel DOI Sweep (Mandatory for ALL DOIs):** After `check_existence.py` completes, call `sitaka-mcp` `verify_doi` in parallel for **every** DOI present in the bibliography/notes — **including books, monographs, and reports marked `SKIPPED` by `check_existence.py`**. Check `is_retracted`, `status`, and `mismatch_report` (`expected_title`, `expected_author`, `expected_year`) to catch HTTP 404/fabricated DOIs, wrong-book DOIs, and edition-year mismatches.
-   **Classical Heritage Verification (`M02`):** Whenever classical Arabic/Islamic books are cited, query `shamela-mcp` (`shamela_find` / `shamela_open`) to verify book existence, exact chapter/page, and whether attributed proverbs/quotes appear affirmatively in the cited volume.
-   **Agentic Web Search**: Follow [Web Search](references/web_search.md) for
    each remaining reference on the `Needs web search` line not already resolved by `verify_doi` or `shamela-mcp`, and for no other reference.
    These are the references whose status is still `MAJOR_INCONSISTENCY` after
    CrossRef and OpenAlex, and the `SKIPPED` ones (blog posts, tweets, datasets,
    software, and other non-paper sources). Then re-run `uv run
    scripts/validate_output.py "${OUTPUT_DIR}/verification.json"
    references/verification.schema.json`. Skip this step when the count is 0.
-   **Entailment-Check Gate (Skip Steps 2 & 3 When No Checkable Claims Exist)**:
    After `check_existence.py` completes, inspect
    `${OUTPUT_DIR}/extraction.json` once. A cited paper (`ref-N`) has a
    **checkable claim** only if `ref-N` appears in `citations[].reference_ids`
    on an entry with at least one `attributed_points` item having non-empty
    `text`, `directly_verifiable: true`, and `unambiguously_attributed: true`.
    If `extraction.json` contains **zero checkable claims** across all
    references, **skip Step 2 and Step 3** (do not download full-text PDFs and
    do not run `check_claims_against_fulltext_pdf.py`) and proceed directly to
    **Step 4**.

## Step 2: Download Full Text where possible

Skip this entire step and proceed directly to Step 4 if no checkable claims were
extracted in `${OUTPUT_DIR}/extraction.json`.

**Claim-Grounding Filter (Default)**: By default (unless the user explicitly
asks to download all cited papers), **only attempt to download full-text PDFs
and convert them to dataclass for cited papers that have at least one checkable
claim as defined in the Step 1 Entailment-Check Gate**. If a cited paper
(`ref-N`) has no checkable claims in `${OUTPUT_DIR}/extraction.json`, do **not**
attempt to download or convert that paper.

Skip references that already have `ref-N.pdf` or `ref-N.md` from Step 1, that are
not scientific papers (books, datasets, software), or that Step 1 could not
match. Read the claims and verification report once in full; do not re-read them
with separate helper snippets.

1.  **Hand off to `/sitaka-extract` (Phase 1).** This skill does not download
    papers and does not run another skill's scripts. Give `/sitaka-extract`:

    -   an ordered target list in `"${OUTPUT_DIR}/fulltext_targets.json"`, built
        **only** from identifiers in `verification.json` and `extraction.json`
        (never from memory), in its documented target format and without extra
        keys such as `ref_id`. Keep a parallel list of `ref-N` IDs in the same
        order;
    -   the download folder `"${OUTPUT_DIR}/downloads"`, and
        `POLITE_HTTP_LOCK_DIR="${OUTPUT_DIR}/.polite_http"` so stale rate-limit
        files elsewhere cannot stall it;
    -   the request: full-text PDFs only, plus one completeness label per PDF
        (`full_text`, `preview_suspected`, or `scanned_or_ocr_needed`).

2.  **Take back its results.** Use the `logs.json` it returns (same order as the
    target list):

    -   For each `full_text` PDF, copy it to `"${OUTPUT_DIR}/ref-N.pdf"`.
    -   Map the reported source to `fulltext_source` and `fulltext_url`:
        `"pmc_s3"` → `"pmc"` (URL
        `https://pmc.ncbi.nlm.nih.gov/articles/<pmcid>/` when `pmcid` is given);
        `"openalex_content"` → `"openalex"`; `"arxiv_gcp"` or
        `"arxiv_export_domain"` → `"arxiv"` (URL
        `https://arxiv.org/pdf/<arxiv>.pdf` when `arxiv` is given); any HTTP(S)
        URL → `"publisher"` with that URL. Use `null` when no URL is known.
    -   Do not fact-check against a `preview_suspected` or
        `scanned_or_ocr_needed` file. Report its claims as `UNCHECKABLE`.
    -   When no PDF was obtained, or `/sitaka-extract` is unavailable, set both
        fields to `null` and move on.

For every reference, update `fulltext_source` (`openalex`, `arxiv`, `pmc`,
`publisher`, `web_search`, or `null`) and `fulltext_url` on its
`${OUTPUT_DIR}/verification.json` entry, then re-run the validation step: `uv
run scripts/validate_output.py "${OUTPUT_DIR}/verification.json"
references/verification.schema.json`.

Save in the artifacts directory. Once you have downloaded all available PDFs,
proceed to Step 3.

## Step 3: Fact-Check Claims against Full-Text PDFs (LLM Prompt)

Skip this step and proceed directly to Step 4 if no checkable claims were
extracted in Step 1 (for example, when auditing a standalone list of references
or a PDF containing only references).

Otherwise, use this script to convert downloaded cited PDFs into structured
dataclasses and check the claims in the document against their full text.
Example command:

```bash
uv run scripts/check_claims_against_fulltext_pdf.py \
  --claims_and_refs_json "${OUTPUT_DIR}/extraction.json" \
  --output_dir "${OUTPUT_DIR}"
```

(The script automatically detects `ref-N.pdf` and `ref-N.md` files in
`${OUTPUT_DIR}` and writes `${OUTPUT_DIR}/fact_check.json`.)

The script writes its outputs before exiting, but exits with code 1 if any PDF
failed during extraction. If there is an error for a small number of references
(<20%) you can just proceed to the next step; otherwise try again once, and if
it fails again ask the user for help.

## Step 4: Present Results (2-Layer Output + Optional Viewer)

Always deliver the **2-Layer Output** standard from `SKILL.md`:

-   **Layer 1 — Chat Summary (Concise):** Total counts (`VERIFIED`, `MISMATCH`, `NOT_FOUND`, `RETRACTED`, `UNCHECKABLE`), critical findings only, draft-comparison note when >1 file was audited, clickable link to `audit_report.md`, and recommended next action.
-   **Layer 2 — Full Report Artifact:** Write `${OUTPUT_DIR}/audit_report.md` containing the executive summary table, complete DOI audit table, non-DOI/Shamela/local-source table, claim fact-check table with verbatim evidence quotes, citation diff across draft versions (if >1 file), and prioritized actionable fixes — alongside validated `extraction.json`, `verification.json`, and `fact_check.json` (when Step 3 ran).
-   **Optional Citations Viewer:** If `citations_viewer_mcp` is available, read and follow the `citation-check-viewer` skill to load the audit via `load_audit`, passing bare file names (`extraction.json`, `verification.json`, `manuscript.pdf` or `manuscript.md` as `manuscriptPath`, and `fact_check.json` only when Step 3 ran; omit `factCheckPath` when Steps 2 and 3 were skipped). Never fail or block if the viewer sidecar is unavailable.

## Reference

-   **Output Schemas**: See `references/schemas.md`.
-   **Web Search**: See `references/web_search.md`.
-   **Validation**: `uv run scripts/validate_output.py <file> <schema>`
-   **Script CLI Flags**: All scripts use single canonical `--snake_case` flags
    (run `<script>.py --help` for full descriptions):
    -   `scripts/check_existence.py`: `--input_file`, optional `--output_dir`,
        `--parsed_refs_dir`, `--reports_dir`, `--parse_model`,
        `--compare_model`, `--no_llm`, `--workers`, `--no_overwrite`,
        `--uri_resolve_method` (`pdfium2`|`none`, default `pdfium2`).
    -   `scripts/check_claims_against_fulltext_pdf.py`:
        `--claims_and_refs_json`, `--output_dir`, optional `--output_json`,
        `--work_dir`, `--pdf_dir`, `--glob`, `--exclude_ranges`, `--overwrite`,
        `--dataclass_model`, `--dataclass_parser` (`regex`|`llm`, default
        `regex`), `--claim_model`, `--workers`, `--uri_resolve_method`
        (`pdfium2`|`none`, default `pdfium2`).
    -   `scripts/pdf_to_markdown.py`: `--input`, `--output`, optional
        `--exclude_ranges`, `--uri_resolve_method` (`pdfium2`|`none`, default
        `pdfium2`).
