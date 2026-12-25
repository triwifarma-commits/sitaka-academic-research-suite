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

## 2. Reinstall & Re-Sync Installed Platforms

Reinstall the updated package and re-sync your configured AI agent platforms (preserves `.env`, cleans legacy `workflows/` or `agents/` directories, and backs up modified MCP configs):

```bash
uv tool install --force --python ">=3.10" --editable .
sitaka-research setup --stage 4
```

---

## 3. Verify Installation

```bash
sitaka-research doctor
```

Restart your AI agent / IDE if `SKILL.md`, `skills/`, `gsd/`, or `mcp/` templates changed.

</process>
