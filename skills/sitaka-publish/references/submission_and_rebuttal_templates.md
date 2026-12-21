# Submission Package & Rebuttal Templates (EN & ID)

Bilingual templates for `/sitaka-publish` Phases 3 and 4. Match the language to the target venue (English for international Scopus/WoS or English-language SINTA journals; Indonesian for Indonesian-language SINTA/OJS journals).

---

## 1. Cover Letter Templates

### English Version (Scopus / WoS / International)

```markdown
Dear Editor-in-Chief,
[Journal Name]

We are pleased to submit our manuscript entitled "[Manuscript Title]" for consideration as a [Research Article / Review Article] in [Journal Name].

[Paragraph 1 — Context & Core Contribution (2–3 sentences): state the research problem, design, and key findings.]

[Paragraph 2 — Scope Alignment (2 sentences): explain why this manuscript fits the Focus and Scope and readership of [Journal Name].]

We confirm that this manuscript is original, has not been published elsewhere, and is not currently under consideration by any other journal. All authors have approved the manuscript and agree with its submission to [Journal Name]. [Add concise Conflict of Interest / Ethical Approval note if required.]

Thank you for your time and consideration.

Sincerely,
[Corresponding Author Name]
[Affiliation]
[Email / ORCID]
```

### Indonesian Version (SINTA / OJS)

```markdown
Yth. Ketua Penyunting (Editor-in-Chief)
[Nama Jurnal]

Bersama ini kami mengajukan naskah berjudul "[Judul Naskah]" untuk dipertimbangkan terbit sebagai [Artikel Riset / Artikel Tinjauan Literatur] di [Nama Jurnal].

[Paragraf 1 — Konteks & Kontribusi Inti (2–3 kalimat): jelaskan masalah penelitian, desain riset, dan temuan utama.]

[Paragraf 2 — Kesesuaian Fokus & Ruang Lingkup (2 kalimat): jelaskan relevansi naskah dengan Focus and Scope serta pembaca [Nama Jurnal].]

Kami menyatakan bahwa naskah ini merupakan karya asli, belum pernah dipublikasikan sebelumnya, dan tidak sedang dalam proses penilaian pada jurnal lain. Seluruh penulis telah menyetujui isi naskah dan pengajuannya ke [Nama Jurnal].

Atas perhatian dan pertimbangan Bapak/Ibu, kami ucapkan terima kasih.

Hormat kami,
[Nama Penulis Korespondensi]
[Afiliasi]
[Surel / ORCID]
```

---

## 2. Blinding Checklist & Compliance Statements

### A. Double-Blind Manuscript Checklist
- [ ] Move author names, affiliations, emails, and ORCIDs exclusively to a separate `Title_Page` file.
- [ ] Mask *Acknowledgments*, grant numbers, and identifying research-site names (e.g., `[Institution A]`).
- [ ] Convert first-person self-citations to third person (change *"As we previously showed (Author, 2023)"* to *"Author (2023) previously showed..."*).
- [ ] Strip author metadata properties from `.docx` / `.pdf` files (in `/sitaka-word`, omit `--author`, `--affiliation`, and `--email`, and pass `--blind`).

### A2. Venue Upload Profile & Required Official Forms
- **Upload Profile (confirm from official guidelines before packaging):**
  - *Strict Blinded Day-1:* anonymized `.docx`/`.pdf` only; `Title_Page` and *Acknowledgments* uploaded separately (e.g., *PAM*, OJS double-blind venues).
  - *Initial Named + Stage-3 Blinded:* named `.docx`/`.pdf` sent to editorial office **plus** optional clean blinded copy ready for peer review (e.g., *Études et Travaux*).
- **Required Official Forms (attach direct official download URLs in `submission_pack.md`):**
  - [ ] Signed **Author Declaration** (single-author vs multi-author PDF).
  - [ ] **Creative Commons Licence Selection** form (at submission) & **Non-exclusive Licence Agreement** (post-acceptance).
  - [ ] **Suggested Peer Reviewers** list (when mandated, e.g., 3 reviewers with institutional emails and zero COI).
  - [ ] **Abbreviations List** (e.g., IFAO/field-standard codes) & **Separate Table/Figure Files** (if mandated; confirm max width in `cm`).

### B. Standard Compliance Statement Blocks (Select Per Venue Guidelines)
- **Author Contributions (CRediT):** *Conceptualization, Methodology, Investigation, Data Curation, Writing – Original Draft, Writing – Review & Editing, Supervision.*
- **Funding:** List funding agencies and grant IDs, or state *"This research received no specific grant from any funding agency."*
- **Conflict of Interest (COI):** *"The authors declare no competing interests."* (or disclose transparently).
- **Ethical Approval:** Provide ethics committee approval ID and institution, or state exemption rationale (e.g., literature-based/public dataset study).
- **Data Availability:** Specify public repository DOI/URL or state *"Data are available from the corresponding author upon reasonable request."*
- **Declaration of Generative AI Use (when required by publisher):** State transparently if AI tools were used strictly for language editing/readability while authors retain full scientific responsibility.

---

## 3. Rebuttal Letter & Response-to-Reviewers Matrix

### A. Cover Rebuttal Letter

```markdown
Dear Editor and Reviewers,

Thank you for the constructive evaluation of our manuscript "[Manuscript Title]" (Manuscript ID: [ID]). We appreciate the time and insightful suggestions provided by the editorial team and reviewers.

We have carefully addressed every comment and revised the manuscript accordingly. Below is a point-by-point response detailing each change, with all modifications highlighted in the revised manuscript.

[Optional: 2–3 bullet points summarizing the most substantive revisions.]

We hope that the revised manuscript now meets the publication standards of [Journal Name].

Sincerely,
[Corresponding Author Name]
```

### B. Response-to-Reviewers Matrix

| ID | Editor / Reviewer Comment | Author Response | Revision & Exact Location |
| :--- | :--- | :--- | :--- |
| **E1** | *[Quote Editor comment verbatim]* | We agree and have revised accordingly... | *Section X, p. Y, para. Z:* "[Short excerpt of updated text]" |
| **R1.1** | *[Quote Reviewer 1 comment verbatim]* | Thank you for this suggestion. We clarified the research design justification... | *Methodology (Section 2.1), p. Y:* added design justification paragraph. |
| **R2.1** | *[Quote Reviewer 2 comment verbatim]* | We appreciate this perspective. Because study scope was bounded to..., we added an explicit limitation note... | *Discussion – Limitations (Section 4.3), p. Y:* added scope/generalizability note. |
