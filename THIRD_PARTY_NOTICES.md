# Third-Party Notices

This repository (`sitaka-academic-research-suite`) is licensed under the MIT License (see `LICENSE`).

## Bundled Upstream Code & Frontend Dependencies

### 1. Bilingual Prose-Polishing Rules (`skills/sitaka-polish/`)

The bilingual prose-polishing rules and Indonesian prose diagnostic engine bundled under `skills/sitaka-polish/` incorporate and adapt material from the following MIT-licensed upstream projects:

1. **blader/humanizer** (ported via Hermes Agent)
   - Copyright (c) 2026 Siqi Chen (@blader)
   - Source: https://github.com/blader/humanizer
   - License: MIT

2. **adhiprib/humanizer-indonesia**
   - Copyright (c) 2026 Pribadi Mumpuni Adhi
   - Source: https://github.com/adhiprib/humanizer-indonesia
   - License: MIT

3. **onesoira/humanizer-bahasa-indonesia**
   - Copyright (c) 2026 Ario Seno
   - Source: https://github.com/onesoira/humanizer-bahasa-indonesia
   - License: MIT

### 2. Setup Wizard MCP App Bundle (`src/sitaka_research/ui/setup_wizard.html`)

The self-contained HTML bundle shipped at `src/sitaka_research/ui/setup_wizard.html` (built from `ui/setup-wizard/` via `build.mjs`) bundles the following frontend packages:

4. **@modelcontextprotocol/ext-apps**
   - Copyright (c) 2024-2025 Model Context Protocol a Series of LF Projects, LLC.
   - Source: https://github.com/modelcontextprotocol/ext-apps
   - License: MIT, with newer contributions under Apache License 2.0 (`http://www.apache.org/licenses/LICENSE-2.0`)

5. **@modelcontextprotocol/sdk**
   - Copyright (c) 2024 Anthropic, PBC
   - Source: https://github.com/modelcontextprotocol/typescript-sdk
   - License: MIT

6. **zod**
   - Copyright (c) 2025 Colin McDonnell
   - Source: https://github.com/colinhacks/zod
   - License: MIT

7. **zod-to-json-schema**
   - Copyright (c) 2020, Stefan Terdell
   - Source: https://github.com/StefanTerdell/zod-to-json-schema
   - License: ISC (full text below)

### 3. Bibliography Auditing, Full-Text Acquisition & Dataset Curation Scripts (`skills/sitaka-audit/`, `skills/sitaka-extract/`)

The Python scripts, JSON schemas, and reference workflows bundled under `skills/sitaka-audit/` and `skills/sitaka-extract/` incorporate and adapt material from the following Apache-2.0-licensed upstream project:

8. **Google Scientific Literature Skills (`scientific-literature` plugin: `citation_checker`, `paper_finder`, `paper_processing`, `dataset_curator`)**
   - Copyright (c) Google LLC
   - License: Apache License 2.0 (`http://www.apache.org/licenses/LICENSE-2.0`)
   - Bundled attribution notices: `skills/sitaka-audit/NOTICE.txt` and `skills/sitaka-extract/NOTICE.txt`

### 4. CSL Citation Engine & Compact Styles (`skills/sitaka-mendeley/`)

The citation engine, Mendeley user ID extractor, and 8 compact `.csl` styles bundled under `skills/sitaka-mendeley/` are adapted from the following MIT-licensed upstream project:

9. **mendeley-cite-skill**
   - Copyright (c) 2026 mendeley-cite-skill contributors
   - License: MIT

---

## MIT License Text (Applicable to the MIT-Licensed Works Above)

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## ISC License Text (Applicable to `zod-to-json-schema`)

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.

---

## Bundled Data: SINTA Accreditation Ranks

`src/sitaka_research/data/sinta.csv` (compiled 2026-12-26) lists journal titles, online ISSNs, ranks, and expiry years extracted from the public accreditation decrees of the Indonesian ministry of higher education. It is not an official SINTA product, may contain extraction errors, and the SINTA portal (https://sinta.kemdiktisaintek.go.id) remains authoritative. Source decrees: [158/E/KPT/2021](https://drive.google.com/file/d/1D7qI1zyIwYQ69kKAwCSWgHZB4a0d2kGW/view), [164/E/KPT/2021](https://ejournal.undip.ac.id/public/fileAccrDecree/2021-II-164-E-KTP.pdf), [105/E/KPT/2022](https://drive.google.com/file/d/1wGxCi3kq9i_pOXIPS783uc8_xEdtRC7d/view), [204/E/KPT/2022](https://drive.google.com/file/d/1yLX_gBJW-obIXMpSLUVZBgbZ_Jtv6DQA/view), [225/E/KPT/2022](https://ejournal.undip.ac.id/public/fileAccrDecree/2022-III-Elektronik.pdf), [230/E/KPT/2022](https://ejournal.undip.ac.id/public/fileAccrDecree/2022-IV-Elektronik.pdf), [79/E/KPT/2023](https://drive.google.com/file/d/1vvn1tdDdzhavgSeHhyPmm0qz7k6vsAaB/view), [72/E/KPT/2024](https://ejournal.undip.ac.id/public/fileAccrDecree/2024-I-Elektronik.pdf), [177/E/KPT/2024](https://drive.google.com/file/d/1EJv_TJQW2LK-sQB2xHIuh1mrlz_f0IB7/view), [10/C/C3/DT.05.00/2025](https://drive.google.com/file/d/1AvmJpptnZz-91TrLKg97jZWKeOIPKLu-/view), [295/C/C3/KPT/2026](https://drive.google.com/file/d/1QFV1yX4jnOw6zRzUdaSqk8mqZhsP6eUd/view), [2/C/C3/KPT/2026](https://drive.google.com/file/d/1M4rs6htVmCdThuAQO7U82gf9f6BYEnow/view), [156/C/C3/KPT/2026](https://drive.google.com/file/d/1fO3UjyZcGg5yhE3xyuU7wzf5UA8wG1um/view), [355/DST/D.D1/HM.01.01/2026](https://ejournal.undip.ac.id/public/fileAccrDecree/pemberitahuan%20Hasil%20Akreditasi%20Sinta%20Periode%203%202025.pdf).

---

## External Data & Service Attributions (Non-Vendored)

Apart from the SINTA list above, this repository does **not** redistribute third-party scholarly datasets or external MCP server codebases; users query upstream services directly at runtime under their respective terms:

- **SUPP.AI (Allen Institute for AI):** Supplement–drug interaction API (`https://supp.ai/api`) and optional user-supplied offline dataset snapshots (`SUPP_AI_DATA_DIR`) are provided by the Allen Institute for AI under the **CC BY-NC 4.0** license (`https://supp.ai/`).
- **ABDC, CORE/ICORE, FNEGE & Scopus journal metrics:** `journal_rank_lookup` downloads the lists from the Australian Business Deans Council (`https://abdc.edu.au`), the CORE portal (`https://portal.core.edu.au`), and FNEGE (`https://fnege.org`) to a local cache on the user's machine. SJR, SNIP, and CiteScore come live from the Elsevier Serial Title API under the user's own key.
- **Maktabah al-Shamela:** Classical Arabic & Islamic text search and page lookup (`sitaka-research shamela`, `mcp/shamela-mcp.json`) connect to the official read-only remote MCP endpoint (`https://mcp.shamela.ws`) with canonical links to `https://shamela.ws`.
- **mendeley-mcp (`pallaprolus/mendeley-mcp`, MIT):** The Setup Wizard can install the pinned PyPI release into an isolated environment on the user's machine (`mcp/mendeley-mcp.json`, https://github.com/pallaprolus/mendeley-mcp). It connects to the Mendeley API (Elsevier) under the user's own account and developer app.
