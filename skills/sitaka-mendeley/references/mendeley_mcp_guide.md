# `mendeley-mcp` Guide

Server: `https://github.com/pallaprolus/mendeley-mcp` (MIT), pinned to `mendeley-mcp==0.9.0`.

## 1. Install
Run `sitaka-research setup --stage 4 --mcp mendeley-mcp`, or select it in the Setup Wizard. It goes into its own environment at `~/.sitaka/mcp-servers/mendeley-mcp` because it needs `mcp>=2`, which conflicts with `pubmed-mcp`.

If an AI app already has an MCP entry named `mendeley`, that entry is enough and setup skips `mendeley-mcp` there. To switch to `mendeley-mcp`, remove the old entry first so the server does not load twice.

## 2. Log In (once, separate from install)
1. Open `https://dev.mendeley.com/myapps.html` and register an app with the **Authorization code** flow.
2. Set the redirect URL to `http://localhost:8585/callback`.
3. Note the **Client ID** (a number, not an email) and the **Client Secret** (not your Mendeley password).
4. In the Setup Wizard, open **Step 4 > Log in to Mendeley**, install `mendeley-mcp` if prompted, paste both values to generate the one-line terminal command (PowerShell default on Windows with CMD toggle, or POSIX on macOS/Linux), run it in your terminal, approve access in your regular browser, then click **Check Login Status**. The wizard does not save your secret.

To use a terminal instead, accept the login prompt in `sitaka-research setup --cli`, or run:
- Windows: `~\.sitaka\mcp-servers\mendeley-mcp\.venv\Scripts\mendeley-auth.exe login`
- macOS / Linux: `~/.sitaka/mcp-servers/mendeley-mcp/.venv/bin/mendeley-auth login`

The user completes this step. An agent must not ask for the Client Secret in chat.

**Keep the secret out of CLI flags.** The Setup Wizard command passes `MENDELEY_CLIENT_ID` and `MENDELEY_CLIENT_SECRET` via temporary environment variables; running `mendeley-auth login` without env vars prompts for both with hidden input. Note that terminal commands may be recorded in your shell history.

**Use a trusted network.** In version 0.9.0 the login helper listens on all network interfaces and does not check the OAuth `state` value.

## 3. Where Credentials Live
- With a system keyring (Windows Credential Manager, macOS Keychain, Linux Secret Service): the secret and tokens are in the keyring, and `~/.config/mendeley-mcp/credentials.json` holds only the Client ID.
- Without the `keyring` package: everything is stored in that file.
- Headless Linux with no keyring service: login can fail when saving. Set `MENDELEY_CLIENT_ID`, `MENDELEY_CLIENT_SECRET`, `MENDELEY_ACCESS_TOKEN`, and `MENDELEY_REFRESH_TOKEN` for the server instead.
- `mendeley-auth show-env` prints secrets. Do not run it in a shared or logged session.

## 4. Tool Map (20)

| Group | Tools |
|---|---|
| Library & catalog | `mendeley_search_library`, `mendeley_list_documents`, `mendeley_get_document`, `mendeley_get_by_doi`, `mendeley_search_catalog`, `mendeley_list_folders` |
| Full text & notes | `mendeley_get_document_text`, `mendeley_search_document_text`, `mendeley_get_file_content`, `mendeley_get_annotations` |
| Export | `mendeley_export_bibtex` |
| Document writes *(gated)* | `mendeley_add_document`, `mendeley_update_document`, `mendeley_add_document_note`, `mendeley_delete_document` |
| Folder writes *(gated)* | `mendeley_create_folder`, `mendeley_rename_folder`, `mendeley_delete_folder`, `mendeley_add_document_to_folder`, `mendeley_remove_document_from_folder` |

**Write policy:** check duplicates, show the exact change, wait for confirmation, then write. If a record looks incomplete, such as missing co-authors, verify the DOI with `verify_doi` first.

## 5. From Library to Citation
1. Find the documents, then export them with `mendeley_export_bibtex` and save the text as a `.bib` file.
2. Optionally add `mendeley_id = {<document id>}` to an entry. Live Word fields then point to the real library document.
3. Pass the file to `csl_cite.py --refs`.

## 6. Troubleshooting

| Symptom | Fix |
|---|---|
| `401` during login, or the wizard says Mendeley rejected the ID or secret | The Client Secret was probably pasted incompletely. Paste it again in the wizard form. |
| Status says the token expired | Usually harmless: the server refreshes tokens itself. Log in again only if tools fail. |
| Port 8585 is in use | Use `--port <n>` and register the matching redirect URL. |
| Tools do not appear | Restart the AI app after setup. |

## 7. Custom Styles & REST API
- Custom CSL in Mendeley: host the `.csl` file at a public URL and add it as a custom style in the Word plugin.
- REST reference: `GET https://api.mendeley.com/documents` (library) and `GET https://api.mendeley.com/search/catalog?query=<q>` (catalog), both with a Bearer token.
