---
description: Update Sitaka Academic Research Suite and bundled GSD assets from the repository
---

# /update Workflow

<objective>
Update **Sitaka Academic Research Suite** (including `skills/`, `gsd/`, `mcp/`, and `docs/`) from git and re-sync installed agent platforms cleanly.
</objective>

<process>

## 1. Pull Latest Changes

From your local `sitaka-academic-research-suite` repository clone:

```bash
git status -s
git pull --ff-only
```

If you have local uncommitted changes, stash or commit them before pulling.

---

## 2. Re-Sync Installed Platforms

Re-run the Sitaka installer in fast sync mode (preserves `.env` and cleans legacy `workflows/` or `agents/` directories):

**Windows (PowerShell):**
```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -SkipWizard -NoGlobal
```

**Linux / macOS (Bash):**
```bash
./install.sh --skip-wizard --no-global
```

---

## 3. Verify Installation

```bash
sitaka-research doctor
```

Restart your AI agent / IDE if `SKILL.md`, `skills/`, `gsd/`, or `mcp/` templates changed.

</process>
