# Mendeley Desktop (`Cite-O-Matic`) Guide

`--word-field csl` writes the field codes that the Mendeley Desktop Word plugin uses, so citations can be restyled inside Word.

## 1. The Three XML Layers

| Layer | Content |
|---|---|
| `docProps/custom.xml` | `Mendeley Document_1`, `Mendeley Unique User Id_1`, `Mendeley Citation Style_1` |
| `ADDIN CSL_CITATION {json}` | One field per citation. In-text styles: `word/document.xml`. Note styles: inside each note in `word/footnotes.xml`, not around the reference mark |
| `ADDIN Mendeley Bibliography CSL_BIBLIOGRAPHY ` | One field around the whole bibliography |

## 2. Recommended Workflow
1. Save the user ID once: `uv run <SKILL_DIR>/scripts/extract_mendeley_uid.py sample.docx --save`. It is stored in `~/.config/sitaka-research/mendeley_profile.json`. Without it, a random ID is used and the report shows `mendeley_user_id_source: generated`.
2. Compile with an **in-text** style such as `apa-7th.csl`. This is the safest starting point: the plugin can turn in-text citations into footnotes, while the reverse is less reliable.
3. Open the file in Word, choose a style in the Mendeley plugin, and refresh.

**Style IDs:** the bundled styles have their own IDs, which Mendeley Desktop may not recognize. To start from an installed style, pass its ID, for example `--mendeley-style-id http://www.zotero.org/styles/apa`.

**Document links:** entries with a `mendeley_id` link to the real library document. Others get a stable generated ID per source, so Mendeley treats repeats as one document but will not find it in the library.

## 3. File Roles

| File | Role |
|---|---|
| `_CiteKey.md` | Working source with `[@key]` markers. Edit this one |
| `_Footnoted.md` | Rendered output for `/sitaka-word`. Do not compile it again |
| `.docx` with fields | For further work in Word. Changes do not flow back to Markdown |

## 4. Limits
- The modern **Mendeley Cite** add-in stores its state in a private Elsevier extension format, so these fields are not meant for it.
- `/sitaka-word` builds its `.docx` from plain `[^N]` notes. Choose either live fields or the final `/sitaka-word` layout for a given file.
- Always test a style switch in Word on a copy before relying on it.
