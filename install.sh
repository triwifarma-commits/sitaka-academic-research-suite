#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

DEV_INSTALL=0
SKIP_WIZARD=0
RECONFIGURE=0
GLOBAL_FLAG=0
NO_GLOBAL_FLAG=0
CHECK_ONLY=0
PLATFORM_SET=0
PLATFORM_ARG=""

while [ $# -gt 0 ]; do
  case "$1" in
    --dev)
      DEV_INSTALL=1
      shift
      ;;
    --skip-wizard)
      SKIP_WIZARD=1
      shift
      ;;
    --reconfigure)
      RECONFIGURE=1
      shift
      ;;
    --global)
      GLOBAL_FLAG=1
      shift
      ;;
    --no-global)
      NO_GLOBAL_FLAG=1
      shift
      ;;
    --check)
      CHECK_ONLY=1
      shift
      ;;
    --platform)
      if [ $# -lt 2 ]; then
        echo "ERROR: --platform requires a value (e.g., 1,6 or auto or all or 0)" >&2
        exit 1
      fi
      PLATFORM_SET=1
      PLATFORM_ARG="$2"
      shift 2
      ;;
    --platform=*)
      PLATFORM_SET=1
      PLATFORM_ARG="${1#*=}"
      shift
      ;;
    -h|--help)
      cat <<'EOF'
Usage: ./install.sh [OPTIONS]
  --dev                 Install optional dev dependencies (pytest, pytest-asyncio, build, ruff)
  --skip-wizard         Skip interactive 4-stage setup wizard
  --reconfigure         Launch setup wizard in --reconfigure mode
  --global              Register global 'sitaka-research' CLI via uv without prompting
  --no-global           Skip global 'sitaka-research' CLI registration without prompting
  --platform <choices>  Platform choices (0-11, 'auto', 'all', or names, comma-separated)
  --check               Run non-destructive preflight checks and sitaka-research doctor
  -h, --help            Show this help message
EOF
      exit 0
      ;;
    *)
      echo "ERROR: Unknown flag: $1" >&2
      exit 1
      ;;
  esac
done

if [ "$GLOBAL_FLAG" -eq 1 ] && [ "$NO_GLOBAL_FLAG" -eq 1 ]; then
  echo "ERROR: Cannot specify both --global and --no-global." >&2
  exit 1
fi

check_python_310() {
  local py_bin="$1"
  "$py_bin" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1
}

echo "=================================================================="
echo "  SITAKA ACADEMIC RESEARCH SUITE - 6-STEP INSTALLER (Linux/macOS)"
echo "=================================================================="

# Step 0: Preflight Check
echo ""
echo "[Step 0/5] Preflight Check..."
if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: python3 (3.10+) not found. Please install Python 3.10+ first." >&2
  exit 1
fi
if ! check_python_310 python3; then
  PY_VER="$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
  echo "ERROR: Python $PY_VER is too old. Python >= 3.10 is required." >&2
  exit 1
fi

for req_file in "$REPO_ROOT/pyproject.toml" "$REPO_ROOT/SKILL.md" "$REPO_ROOT/scripts/setup_wizard.py"; do
  if [ ! -f "$req_file" ]; then
    echo "ERROR: Required repository file missing: $req_file" >&2
    exit 1
  fi
done

HAS_VENV_MOD=0
if python3 -m venv --help >/dev/null 2>&1; then
  HAS_VENV_MOD=1
fi

PY_VER="$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}")')"
echo "  Python : $PY_VER ($(command -v python3))"
if [ "$HAS_VENV_MOD" -eq 1 ]; then
  echo "  venv   : OK"
else
  echo "  venv   : MISSING (Ubuntu/Debian: sudo apt install python3-venv)"
fi
if command -v git >/dev/null 2>&1; then
  echo "  git    : $(command -v git)"
else
  echo "  git    : NOT FOUND (required for pubmed-mcp)"
fi
if command -v uv >/dev/null 2>&1 && command -v uvx >/dev/null 2>&1; then
  echo "  uv/uvx : $(command -v uv)"
elif command -v uv >/dev/null 2>&1; then
  echo "  uv/uvx : $(command -v uv) (uvx missing)"
else
  echo "  uv/uvx : NOT FOUND (optional for global CLI & MCP)"
fi

VENV_DIR="$REPO_ROOT/.venv"
VENV_PY="$VENV_DIR/bin/python"

if [ "$CHECK_ONLY" -eq 1 ]; then
  if [ -e "$VENV_DIR" ] && [ ! -x "$VENV_PY" ]; then
    echo "ERROR: Existing .venv at $VENV_DIR is broken (missing python). Remove .venv and re-run ./install.sh." >&2
    exit 1
  fi
  if [ -x "$VENV_PY" ]; then
    if ! check_python_310 "$VENV_PY"; then
      echo "ERROR: Existing .venv at $VENV_DIR uses Python < 3.10 or is broken. Remove .venv and re-run ./install.sh." >&2
      exit 1
    fi
    echo ""
    echo "Running sitaka-research doctor..."
    "$VENV_PY" -m sitaka_research.cli doctor
  else
    echo ""
    echo "[INFO] .venv has not been created yet. Run ./install.sh to install."
  fi
  exit 0
fi

# Step 1: Virtualenv & Package Install
echo ""
echo "[Step 1/5] Virtualenv & Package Install..."
if [ -e "$VENV_DIR" ] && [ ! -x "$VENV_PY" ]; then
  echo "ERROR: Existing .venv at $VENV_DIR is broken (missing python). Remove .venv and re-run ./install.sh." >&2
  exit 1
fi
if [ -x "$VENV_PY" ]; then
  if ! check_python_310 "$VENV_PY"; then
    echo "ERROR: Existing .venv at $VENV_DIR uses Python < 3.10 or is broken. Remove .venv and re-run ./install.sh." >&2
    exit 1
  fi
else
  if [ "$HAS_VENV_MOD" -ne 1 ]; then
    echo "ERROR: python3-venv module is unavailable. On Ubuntu/Debian run: sudo apt install python3-venv" >&2
    exit 1
  fi
  echo "  Creating virtual environment (.venv)..."
  python3 -m venv "$VENV_DIR"
fi

if ! "$VENV_PY" -m pip install --upgrade pip; then
  echo "  [WARNING] Could not upgrade pip; continuing with existing pip." >&2
fi
if [ "$DEV_INSTALL" -eq 1 ]; then
  echo "  Installing package ($REPO_ROOT[dev])..."
  "$VENV_PY" -m pip install -e "$REPO_ROOT[dev]"
else
  echo "  Installing package ($REPO_ROOT)..."
  "$VENV_PY" -m pip install -e "$REPO_ROOT"
fi

# Step 2: Global CLI registration via uv tool install --editable
echo ""
echo "[Step 2/5] Global CLI Registration..."
VENV_CLI="$VENV_DIR/bin/sitaka-research"
GLOBAL_CLI_REGISTERED=0

if [ "$NO_GLOBAL_FLAG" -eq 1 ]; then
  echo "  Skipped (--no-global). Local CLI is available at: $VENV_CLI"
elif [ "$GLOBAL_FLAG" -eq 1 ]; then
  if ! command -v uv >/dev/null 2>&1; then
    echo "ERROR: --global requires 'uv', but uv was not found on PATH. Install uv from https://docs.astral.sh/uv/." >&2
    exit 1
  fi
  uv tool install --editable "$REPO_ROOT"
  GLOBAL_CLI_REGISTERED=1
  echo "  [OK] Global CLI 'sitaka-research' registered."
elif command -v uv >/dev/null 2>&1; then
  if [ "$SKIP_WIZARD" -eq 1 ]; then
    echo "  uv detected. Skipped under --skip-wizard (pass --global to auto-register, or run):"
    echo "    uv tool install --editable \"$REPO_ROOT\""
  else
    reg_choice=""
    if read -rp "  uv detected! Register 'sitaka-research' globally via 'uv tool install --editable'? [y/N]: " reg_choice; then
      :
    else
      reg_choice=""
    fi
    if [[ "${reg_choice:-}" =~ ^[Yy]([Ee][Ss])?$ ]]; then
      if uv tool install --editable "$REPO_ROOT"; then
        GLOBAL_CLI_REGISTERED=1
        echo "  [OK] Global CLI 'sitaka-research' registered."
      else
        echo "  [WARNING] Global registration via uv failed. Local CLI is available at: $VENV_CLI"
      fi
    else
      echo "  Skipped. Local CLI is available at: $VENV_CLI"
    fi
  fi
else
  echo "  uv is not installed. Local CLI is available at: $VENV_CLI"
  echo "  (Optional) Install uv from https://docs.astral.sh/uv/ for global CLI & MCP."
fi

GLOBAL_CMD_ON_PATH=0
if command -v sitaka-research >/dev/null 2>&1; then
  GLOBAL_CMD_ON_PATH=1
fi
if [ "$GLOBAL_CLI_REGISTERED" -eq 1 ] && [ "$GLOBAL_CMD_ON_PATH" -eq 0 ]; then
  echo "  [INFO] If 'sitaka-research' is not on PATH in this shell, add ~/.local/bin (or run 'uv tool update-shell') and restart your terminal."
fi

# Step 3: Multi-select platform & stage-and-swap idempotent copy
echo ""
echo "[Step 3/5] Select target platform(s) for skill installation (multiple allowed, e.g., 1,6 or auto or all):"
echo "   1. Antigravity     (~/.gemini/config/skills/sitaka-academic-research-suite)"
echo "   2. Hermes          (~/.hermes/skills/sitaka-academic-research-suite)"
echo "   3. Claude Code     (~/.claude/skills/sitaka-academic-research-suite)"
echo "   4. Codex           (~/.codex/skills/sitaka-academic-research-suite)"
echo "   5. Shared Agents   (~/.agents/skills/sitaka-academic-research-suite)"
echo "   6. Cursor          (~/.cursor/skills/sitaka-academic-research-suite)"
echo "   7. Windsurf        (~/.codeium/windsurf/skills/sitaka-academic-research-suite)"
echo "   8. Gemini CLI      (~/.gemini/skills/sitaka-academic-research-suite)"
echo "   9. OpenCode        (~/.config/opencode/skills/sitaka-academic-research-suite)"
echo "  10. GitHub Copilot  (~/.copilot/skills/sitaka-academic-research-suite)"
echo "  11. All platforms above (all)"
echo "   0. Standalone CLI only (cli)"
echo "  auto: Auto-detect installed agents + Shared Agents (default)"

declare -a DETECTED_KEYS=()
detect_installed_platforms() {
  DETECTED_KEYS=()
  if [ -d "$HOME/.gemini/config" ] || [ -d "$HOME/.gemini/antigravity" ]; then
    DETECTED_KEYS+=("antigravity")
  fi
  if [ -d "$HOME/.hermes" ] || command -v hermes >/dev/null 2>&1; then
    DETECTED_KEYS+=("hermes")
  fi
  if [ -d "$HOME/.claude" ] || [ -f "$HOME/.claude.json" ] || command -v claude >/dev/null 2>&1; then
    DETECTED_KEYS+=("claude")
  fi
  if [ -d "$HOME/.codex" ] || command -v codex >/dev/null 2>&1; then
    DETECTED_KEYS+=("codex")
  fi
  if [ -d "$HOME/.cursor" ] || command -v cursor >/dev/null 2>&1; then
    DETECTED_KEYS+=("cursor")
  fi
  if [ -d "$HOME/.codeium/windsurf" ] || command -v windsurf >/dev/null 2>&1; then
    DETECTED_KEYS+=("windsurf")
  fi
  if [ -f "$HOME/.gemini/settings.json" ] || [ -d "$HOME/.gemini/skills" ] || command -v gemini >/dev/null 2>&1; then
    DETECTED_KEYS+=("gemini")
  fi
  if [ -d "$HOME/.config/opencode" ] || command -v opencode >/dev/null 2>&1; then
    DETECTED_KEYS+=("opencode")
  fi
  if [ -d "$HOME/.copilot" ] || command -v copilot >/dev/null 2>&1; then
    DETECTED_KEYS+=("copilot")
  fi
  DETECTED_KEYS+=("shared")
}
detect_installed_platforms
echo "  Detected agents: ${DETECTED_KEYS[*]}"

declare -a SELECTED_KEYS=()
STANDALONE_ONLY=0
PLATFORM_ERR=""

add_key() {
  local key="$1"
  local existing
  for existing in "${SELECTED_KEYS[@]+"${SELECTED_KEYS[@]}"}"; do
    if [ "$existing" = "$key" ]; then
      return 0
    fi
  done
  SELECTED_KEYS+=("$key")
}

parse_platform_selection() {
  local raw_choice="$1"
  SELECTED_KEYS=()
  STANDALONE_ONLY=0
  PLATFORM_ERR=""

  local lower_choice
  lower_choice="$(printf '%s' "$raw_choice" | tr '[:upper:]' '[:lower:]')"
  local -a tokens=()
  local -a unknown_tokens=()
  IFS=', ' read -r -a tokens <<< "$lower_choice"

  local non_empty=0
  local tok det
  for tok in "${tokens[@]+"${tokens[@]}"}"; do
    [ -z "$tok" ] && continue
    non_empty=$((non_empty + 1))
    case "$tok" in
      1|antigravity) add_key "antigravity" ;;
      2|hermes) add_key "hermes" ;;
      3|claude|claude-code) add_key "claude" ;;
      4|codex) add_key "codex" ;;
      5|shared|agents|shared-agents) add_key "shared" ;;
      6|cursor) add_key "cursor" ;;
      7|windsurf) add_key "windsurf" ;;
      8|gemini|gemini-cli) add_key "gemini" ;;
      9|opencode) add_key "opencode" ;;
      10|copilot|github-copilot) add_key "copilot" ;;
      11|all)
        add_key "antigravity"
        add_key "hermes"
        add_key "claude"
        add_key "codex"
        add_key "shared"
        add_key "cursor"
        add_key "windsurf"
        add_key "gemini"
        add_key "opencode"
        add_key "copilot"
        ;;
      auto)
        for det in "${DETECTED_KEYS[@]+"${DETECTED_KEYS[@]}"}"; do
          add_key "$det"
        done
        ;;
      0|cli|standalone) STANDALONE_ONLY=1 ;;
      *) unknown_tokens+=("$tok") ;;
    esac
  done

  if [ "$non_empty" -eq 0 ]; then
    PLATFORM_ERR="Platform choice cannot be empty."
    return 1
  fi
  if [ "${#unknown_tokens[@]}" -gt 0 ]; then
    PLATFORM_ERR="Unknown platform choice(s): ${unknown_tokens[*]}. Valid values: 0-11, auto, all, cli, antigravity, hermes, claude, claude-code, codex, shared, cursor, windsurf, gemini, gemini-cli, opencode, copilot."
    return 1
  fi
  if [ "$STANDALONE_ONLY" -eq 1 ] && [ "${#SELECTED_KEYS[@]}" -gt 0 ]; then
    PLATFORM_ERR="Standalone CLI ('0'/'cli') cannot be combined with agent platform targets."
    return 1
  fi
  return 0
}

if [ "$PLATFORM_SET" -eq 1 ]; then
  if ! parse_platform_selection "$PLATFORM_ARG"; then
    echo "ERROR: $PLATFORM_ERR" >&2
    exit 1
  fi
else
  while true; do
    choice_input=""
    if read -rp "Your choice [0-11, auto, all, comma-separated] (default: auto): " choice_input; then
      choice_input="${choice_input:-auto}"
    else
      choice_input="auto"
    fi
    if parse_platform_selection "$choice_input"; then
      break
    fi
    echo "  [WARNING] $PLATFORM_ERR" >&2
  done
fi

if [ "$STANDALONE_ONLY" -eq 1 ]; then
  echo "  Standalone CLI mode selected (skill directories will not be copied)."
fi

target_dir_for() {
  case "$1" in
    antigravity) printf '%s' "$HOME/.gemini/config/skills/sitaka-academic-research-suite" ;;
    hermes) printf '%s' "$HOME/.hermes/skills/sitaka-academic-research-suite" ;;
    claude) printf '%s' "$HOME/.claude/skills/sitaka-academic-research-suite" ;;
    codex) printf '%s' "$HOME/.codex/skills/sitaka-academic-research-suite" ;;
    shared) printf '%s' "$HOME/.agents/skills/sitaka-academic-research-suite" ;;
    cursor) printf '%s' "$HOME/.cursor/skills/sitaka-academic-research-suite" ;;
    windsurf) printf '%s' "$HOME/.codeium/windsurf/skills/sitaka-academic-research-suite" ;;
    gemini) printf '%s' "$HOME/.gemini/skills/sitaka-academic-research-suite" ;;
    opencode) printf '%s' "$HOME/.config/opencode/skills/sitaka-academic-research-suite" ;;
    copilot) printf '%s' "$HOME/.copilot/skills/sitaka-academic-research-suite" ;;
  esac
}

install_to() {
  local key="$1"
  local dest stage_dir sub
  dest="$(target_dir_for "$key")"
  mkdir -p "$dest"
  stage_dir="$dest/.sitaka-stage-$$"
  rm -rf "$stage_dir"
  mkdir -p "$stage_dir"

  if ! cp -f "$REPO_ROOT/SKILL.md" "$stage_dir/SKILL.md"; then
    rm -rf "$stage_dir"
    return 1
  fi
  for sub in skills gsd mcp docs; do
    if [ -d "$REPO_ROOT/$sub" ]; then
      if ! cp -r "$REPO_ROOT/$sub" "$stage_dir/$sub"; then
        rm -rf "$stage_dir"
        return 1
      fi
    fi
  done

  mv -f "$stage_dir/SKILL.md" "$dest/SKILL.md"
  for sub in skills gsd mcp docs; do
    rm -rf "$dest/$sub"
    if [ -d "$stage_dir/$sub" ]; then
      mv "$stage_dir/$sub" "$dest/$sub"
    fi
  done
  for legacy_sub in workflows agents; do
    rm -rf "$dest/$legacy_sub"
  done
  rm -rf "$stage_dir"
  echo "  [OK] Installed to ($key): $dest"

  local skills_root cmd_skill src_cmd dst_cmd cmd_stage
  skills_root="$(dirname "$dest")"
  for cmd_skill in sitaka sitaka-research sitaka-cite sitaka-doi sitaka-gap sitaka-write sitaka-polish sitaka-publish sitaka-export sitaka-audit sitaka-extract; do
    src_cmd="$REPO_ROOT/skills/$cmd_skill"
    if [ ! -f "$src_cmd/SKILL.md" ]; then
      continue
    fi
    dst_cmd="$skills_root/$cmd_skill"
    cmd_stage="$skills_root/.sitaka-cmd-stage-${cmd_skill}-$$"
    rm -rf "$cmd_stage"
    if ! cp -r "$src_cmd" "$cmd_stage"; then
      rm -rf "$cmd_stage"
      return 1
    fi
    rm -rf "$dst_cmd"
    mv "$cmd_stage" "$dst_cmd"
  done
  echo "  [OK] Synced 9 top-level Sitaka command skills to ($key): $skills_root"
}

declare -a MCP_HOSTS=()
for key in "${SELECTED_KEYS[@]+"${SELECTED_KEYS[@]}"}"; do
  install_to "$key"
  case "$key" in
    antigravity|hermes|claude|codex|cursor|windsurf|gemini|opencode|copilot) MCP_HOSTS+=("$key") ;;
  esac
done

# Step 4: Sync .env & launch 4-stage Setup Wizard
echo ""
echo "[Step 4/5] Sync .env & Setup Wizard..."
ENV_FILE="$REPO_ROOT/.env"
WIZARD_SCRIPT="$REPO_ROOT/scripts/setup_wizard.py"

if [ -f "$REPO_ROOT/.env.example" ]; then
  "$VENV_PY" "$WIZARD_SCRIPT" --sync-env --env "$ENV_FILE"
elif [ ! -f "$ENV_FILE" ]; then
  : > "$ENV_FILE"
  echo "  [WARNING] .env.example not found; created empty .env." >&2
fi

RUNNABLE_CLI="$VENV_CLI"
if [ "$GLOBAL_CMD_ON_PATH" -eq 1 ]; then
  RUNNABLE_CLI="sitaka-research"
fi

if [ "$SKIP_WIZARD" -eq 0 ]; then
  echo "  Launching 4-Stage Setup Wizard..."
  WIZARD_ARGS=("$WIZARD_SCRIPT" "--env" "$ENV_FILE")
  if [ "$RECONFIGURE" -eq 1 ]; then
    WIZARD_ARGS+=("--reconfigure")
  fi
  if [ "${#MCP_HOSTS[@]}" -gt 0 ]; then
    WIZARD_ARGS+=("--platforms" "${MCP_HOSTS[@]}")
  fi
  "$VENV_PY" "${WIZARD_ARGS[@]}"
else
  echo "  Setup wizard skipped (--skip-wizard). Run later via: $RUNNABLE_CLI setup"
fi

# Step 5: Auto-Doctor & Final Summary
echo ""
echo "[Step 5/5] Final Verification (sitaka-research doctor)..."
"$VENV_PY" -m sitaka_research.cli doctor

echo ""
echo "=================================================================="
echo "  Installation complete!"
echo "  Local CLI : $VENV_CLI"
if [ "$GLOBAL_CLI_REGISTERED" -eq 1 ] || [ "$GLOBAL_CMD_ON_PATH" -eq 1 ]; then
  echo "  Global CLI: sitaka-research"
fi
if [ "${#SELECTED_KEYS[@]}" -gt 0 ] || [ "$SKIP_WIZARD" -eq 0 ]; then
  echo "  Note      : If you installed skills/MCP servers, restart your AI agent/IDE."
fi
echo "=================================================================="
