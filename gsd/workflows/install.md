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

## 2. Run Sitaka's 6-Step Installer

From the `sitaka-academic-research-suite` repository root:

**Windows (PowerShell):**
```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

**Linux / macOS (Bash):**
```bash
chmod +x install.sh && ./install.sh
```

Useful non-interactive flags:
- `-SkipWizard` / `--skip-wizard` — sync `.env` and skill bundles without interactive prompts
- `-Platform auto` / `--platform auto` — auto-detect installed agents (Antigravity, Hermes, Claude Code, Codex, Shared Agents, Cursor, Windsurf, Gemini CLI, OpenCode, GitHub Copilot)
- `-Check` / `--check` — verify prerequisites and run `sitaka-research doctor` without modifying files

The installer copies `SKILL.md`, `skills/` (9 Sitaka command skills), `gsd/` (`workflows/`, `skills/`, `agents/`), `mcp/`, and `docs/`, and syncs the 9 Sitaka command skills top-level.

---

## 3. Initialize `.gsd/` in Your Project (Optional)

If you want GSD project-state tracking (`.gsd/SPEC.md`, `.gsd/ROADMAP.md`, `.gsd/STATE.md`) in a target workspace, run `gsd/workflows/new-project.md` (`/new-project`).

</process>
