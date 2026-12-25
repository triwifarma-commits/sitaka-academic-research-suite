---
description: Install Sitaka Academic Research Suite (including bundled GSD) across agent platforms
---

# /install Workflow

<objective>
Install **Sitaka Academic Research Suite** (including `skills/`, `gsd/`, `mcp/`, and `docs/`) to your AI agent platforms and optionally initialize `.gsd/` in the current project.
</objective>

<process>

## 1. Check Existing Installation

Run `sitaka-research doctor` (if already on `PATH`) or inspect the repo root:

```powershell
# Windows (PowerShell)
Get-Command sitaka-research -ErrorAction SilentlyContinue
```

```bash
# Linux / macOS
command -v sitaka-research || true
```

---

## 2. Install Sitaka & Launch Setup Wizard

From the `sitaka-academic-research-suite` repository root (requires Astral `uv`):

```bash
uv tool install --force --python ">=3.10" --editable .
sitaka-research setup
```

Useful non-interactive flags:
- `sitaka-research setup --cli` — run the interactive terminal Setup Wizard instead of the desktop GUI window
- `sitaka-research setup --stage 4 --mcp all --platforms antigravity --dry-run` — preview Stage 4 MCP & skill synchronization without writing files
- `sitaka-research doctor` — verify prerequisites and provider status without modifying files

The Setup Wizard syncs `SKILL.md`, `skills/` (12 Sitaka command skills), `gsd/` (`workflows/`, `skills/`, `agents/`), `mcp/`, and `docs/`, and configures MCP servers with automatic `*.bak.<timestamp>` backups.

---

## 3. Initialize `.gsd/` in Your Project (Optional)

If you want GSD project-state tracking (`.gsd/SPEC.md`, `.gsd/ROADMAP.md`, `.gsd/STATE.md`) in a target workspace, run `gsd/workflows/new-project.md` (`/new-project`).

</process>
