#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

DEV_INSTALL=0
SKIP_WIZARD=0
CHECK_ONLY=0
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
    --check)
      CHECK_ONLY=1
      shift
      ;;
    --platform)
      if [ $# -lt 2 ]; then
        echo "ERROR: --platform membutuhkan nilai (mis. 1,2 atau all atau 7)" >&2
        exit 1
      fi
      PLATFORM_ARG="$2"
      shift 2
      ;;
    --platform=*)
      PLATFORM_ARG="${1#*=}"
      shift
      ;;
    -h|--help)
      cat <<'EOF'
Usage: ./install.sh [OPTIONS]
  --dev                 Install optional dev dependencies (pytest, pytest-asyncio)
  --skip-wizard         Skip interactive 4-stage setup wizard
  --platform <choices>  Platform choices (1-7, comma-separated, or 'all')
  --check               Run preflight checks and sitaka-research doctor without modifying files
EOF
      exit 0
      ;;
    *)
      echo "ERROR: Flag tidak dikenal: $1" >&2
      exit 1
      ;;
  esac
done

echo "=================================================================="
echo "  SITAKA ACADEMIC RESEARCH SUITE - 6-STEP INSTALLER (Linux/macOS)"
echo "=================================================================="

# Step 0: Preflight Check
echo ""
echo "[Step 0/5] Preflight Check..."
if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: python3 (3.10+) tidak ditemukan. Install Python 3.10+ terlebih dahulu." >&2
  exit 1
fi
if ! python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)'; then
  PY_VER="$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
  echo "ERROR: Python $PY_VER terlalu lama. Dibutuhkan Python >= 3.10." >&2
  exit 1
fi
if ! python3 -m venv --help >/dev/null 2>&1; then
  echo "ERROR: Modul python3-venv tidak tersedia. Di Ubuntu/Debian jalankan: sudo apt install python3-venv" >&2
  exit 1
fi

PY_VER="$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}")')"
echo "  Python : $PY_VER ($(command -v python3))"
if command -v git >/dev/null 2>&1; then
  echo "  git    : $(command -v git)"
else
  echo "  git    : TIDAK DITEMUKAN (diperlukan untuk pubmed-mcp)"
fi
if command -v uv >/dev/null 2>&1 && command -v uvx >/dev/null 2>&1; then
  echo "  uv/uvx : $(command -v uv)"
else
  echo "  uv/uvx : TIDAK DITEMUKAN (opsional untuk global CLI & MCP)"
fi

VENV_DIR="$REPO_ROOT/.venv"
VENV_PY="$VENV_DIR/bin/python"

if [ "$CHECK_ONLY" -eq 1 ]; then
  if [ -x "$VENV_PY" ]; then
    echo ""
    echo "Menjalankan sitaka-research doctor..."
    "$VENV_PY" -m sitaka_research.cli doctor
  else
    echo ""
    echo "[INFO] .venv belum dibuat. Jalankan ./install.sh untuk instalasi."
  fi
  exit 0
fi

# Step 1: Virtualenv & Package Install
echo ""
echo "[Step 1/5] Virtualenv & Package Install..."
if [ ! -x "$VENV_PY" ]; then
  echo "  Membuat virtual environment (.venv)..."
  python3 -m venv "$VENV_DIR"
fi
"$VENV_PY" -m pip install --upgrade pip
if [ "$DEV_INSTALL" -eq 1 ]; then
  echo "  Menginstal paket ($REPO_ROOT[dev])..."
  "$VENV_PY" -m pip install -e "$REPO_ROOT[dev]"
else
  echo "  Menginstal paket ($REPO_ROOT)..."
  "$VENV_PY" -m pip install -e "$REPO_ROOT"
fi

# Step 2: Global CLI registration via uv tool install --editable
echo ""
echo "[Step 2/5] Registrasi Global CLI..."
VENV_CLI="$VENV_DIR/bin/sitaka-research"
if command -v uv >/dev/null 2>&1; then
  if [ "$SKIP_WIZARD" -eq 1 ]; then
    echo "  uv terdeteksi. Dilewati saat --skip-wizard; untuk global CLI jalankan:"
    echo "    uv tool install --editable \"$REPO_ROOT\""
  else
    read -rp "  uv terdeteksi! Daftarkan 'sitaka-research' secara global via 'uv tool install --editable'? [y/N]: " reg_choice
    if [[ "${reg_choice:-}" =~ ^[Yy]([Ee][Ss])?$ ]]; then
      if uv tool install --editable "$REPO_ROOT"; then
        echo "  [OK] CLI 'sitaka-research' terdaftar secara global."
      else
        echo "  [PERINGATAN] Registrasi global via uv gagal. CLI lokal tersedia di: $VENV_CLI"
      fi
    else
      echo "  Dilewati. CLI lokal tersedia di: $VENV_CLI"
    fi
  fi
else
  echo "  uv belum terpasang. CLI lokal tersedia di: $VENV_CLI"
  echo "  (Opsional) Install uv dari https://docs.astral.sh/uv/ untuk global CLI & MCP."
fi

# Step 3: Multi-select platform & idempotent copy
echo ""
echo "[Step 3/5] Pilih platform tujuan instalasi skill (bisa lebih dari satu, mis. 1,2 atau all):"
echo "  1. Antigravity   (~/.gemini/config/skills/sitaka-academic-research-suite)"
echo "  2. Hermes        (~/.hermes/skills/sitaka-academic-research-suite)"
echo "  3. Claude Code   (~/.claude/skills/sitaka-academic-research-suite)"
echo "  4. Codex         (~/.codex/skills/sitaka-academic-research-suite)"
echo "  5. Shared Agents (~/.agents/skills/sitaka-academic-research-suite)"
echo "  6. Semua platform di atas (all)"
echo "  7. CLI standalone saja"

if [ -z "$PLATFORM_ARG" ]; then
  read -rp "Pilihan Anda [1-7, pisahkan koma] (default: 6): " choice_input
  choice_input="${choice_input:-6}"
else
  choice_input="$PLATFORM_ARG"
fi

declare -a SELECTED_KEYS=()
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

IFS=', ' read -r -a tokens <<< "$(printf '%s' "$choice_input" | tr '[:upper:]' '[:lower:]')"
STANDALONE_ONLY=0
for tok in "${tokens[@]}"; do
  [ -z "$tok" ] && continue
  case "$tok" in
    1|antigravity) add_key "antigravity" ;;
    2|hermes) add_key "hermes" ;;
    3|claude) add_key "claude" ;;
    4|codex) add_key "codex" ;;
    5|shared) add_key "shared" ;;
    6|all)
      add_key "antigravity"
      add_key "hermes"
      add_key "claude"
      add_key "codex"
      add_key "shared"
      ;;
    7|cli) STANDALONE_ONLY=1 ;;
    *) echo "  [PERINGATAN] Pilihan platform tidak dikenal: '$tok' (diabaikan)" ;;
  esac
done

if [ "$STANDALONE_ONLY" -eq 1 ] && [ "${#SELECTED_KEYS[@]}" -eq 0 ]; then
  echo "  Mode CLI standalone dipilih (tidak menyalin folder skill)."
elif [ "${#SELECTED_KEYS[@]}" -eq 0 ]; then
  echo "  Tidak ada platform skill valid dipilih; melanjutkan dengan mode CLI standalone."
fi

target_dir_for() {
  case "$1" in
    antigravity) printf '%s' "$HOME/.gemini/config/skills/sitaka-academic-research-suite" ;;
    hermes) printf '%s' "$HOME/.hermes/skills/sitaka-academic-research-suite" ;;
    claude) printf '%s' "$HOME/.claude/skills/sitaka-academic-research-suite" ;;
    codex) printf '%s' "$HOME/.codex/skills/sitaka-academic-research-suite" ;;
    shared) printf '%s' "$HOME/.agents/skills/sitaka-academic-research-suite" ;;
  esac
}

install_to() {
  local key="$1"
  local dest
  dest="$(target_dir_for "$key")"
  mkdir -p "$dest"
  cp -f "$REPO_ROOT/SKILL.md" "$dest/SKILL.md"
  for sub in workflows skills agents mcp docs; do
    rm -rf "$dest/$sub"
    if [ -d "$REPO_ROOT/$sub" ]; then
      cp -r "$REPO_ROOT/$sub" "$dest/$sub"
    fi
  done
  echo "  [OK] Terpasang ke ($key): $dest"
}

declare -a MCP_HOSTS=()
for key in "${SELECTED_KEYS[@]+"${SELECTED_KEYS[@]}"}"; do
  install_to "$key"
  case "$key" in
    antigravity|hermes|claude|codex) MCP_HOSTS+=("$key") ;;
  esac
done

# Step 4: Sync .env & launch 4-stage Setup Wizard
echo ""
echo "[Step 4/5] Sinkronisasi .env & Setup Wizard..."
if [ ! -f "$REPO_ROOT/.env" ]; then
  cp "$REPO_ROOT/.env.example" "$REPO_ROOT/.env"
  echo "  File .env dibuat dari .env.example."
fi

if [ "$SKIP_WIZARD" -eq 0 ]; then
  echo "  Menjalankan 4-Stage Setup Wizard..."
  if [ "${#MCP_HOSTS[@]}" -gt 0 ]; then
    "$VENV_PY" "$REPO_ROOT/scripts/setup_wizard.py" --platforms "${MCP_HOSTS[@]}"
  else
    "$VENV_PY" "$REPO_ROOT/scripts/setup_wizard.py"
  fi
else
  echo "  Setup wizard dilewati (--skip-wizard). Jalankan nanti via: sitaka-research setup"
fi

# Step 5: Auto-Doctor & Final Summary
echo ""
echo "[Step 5/5] Verifikasi Akhir (sitaka-research doctor)..."
"$VENV_PY" -m sitaka_research.cli doctor

echo ""
echo "=================================================================="
echo "  Instalasi selesai!"
echo "  CLI lokal : $VENV_CLI"
if [ "${#SELECTED_KEYS[@]}" -gt 0 ] || [ "$SKIP_WIZARD" -eq 0 ]; then
  echo "  Catatan   : Jika Anda baru memasang skill/MCP, restart AI agent/IDE Anda."
fi
echo "=================================================================="
