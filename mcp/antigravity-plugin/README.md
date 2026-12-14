# Sitaka Antigravity Plugin Template

This directory provides a ready-to-deploy **Antigravity Plugin** bundle (`plugin.json` + `mcp_config.json` + `assets/logo.svg`) that packages `sitaka-mcp`, the interactive **Sitaka Setup Wizard MCP App** (`ui://sitaka/setup-wizard.html`, `aux_pane` + `global` entrypoints), and Sitaka's skills as a single enable/disable unit.

## Install into Antigravity (`~/.gemini/config/plugins/sitaka/`)

> **Avoid duplicate servers:** If `sitaka-mcp` is already configured in `~/.gemini/config/mcp_config.json`, remove it from `~/.gemini/config/mcp_config.json` before enabling this plugin (Antigravity namespaces plugin servers as `<plugin>_<server>`, e.g., `sitaka_sitaka-mcp`). Moving `sitaka-mcp` into the plugin ties its lifecycle to enabling/disabling the plugin.

### Windows (PowerShell)
```powershell
$dest = Join-Path $HOME ".gemini\config\plugins\sitaka"
New-Item -ItemType Directory -Force -Path $dest | Out-Null
Copy-Item -Recurse -Force ".\mcp\antigravity-plugin\*" $dest
Copy-Item -Recurse -Force ".\skills" (Join-Path $dest "skills")
```

### macOS / Linux (Bash)
```bash
DEST="$HOME/.gemini/config/plugins/sitaka"
mkdir -p "$DEST"
cp -R ./mcp/antigravity-plugin/* "$DEST/"
cp -R ./skills "$DEST/skills"
```

## Notes
- **Without global `PATH`:** If `sitaka-research` is installed only inside a repository `.venv`, replace `"command": "sitaka-research"` in `mcp_config.json` with the absolute `.venv` Python path and `"args": ["-m", "sitaka_research.cli", "mcp"]` (or use `${PLUGIN_ROOT}` / `${PLUGIN_DATA}` when bundling a self-contained launcher).
- **Live UI iteration:** Set `SITAKA_SETUP_APP_HTML` in `mcp_config.json` `env` to point directly at a local `setup_wizard.html` while developing UI updates; reopening the Setup Wizard pane loads edits immediately.
- **Discovery:** Antigravity automatically discovers any directory under `~/.gemini/config/plugins/` containing a valid `plugin.json`. Refresh MCP servers from Antigravity **MCP Servers** settings after updating.
