#!/usr/bin/env sh
set -eu

CLI_MODE=0
NO_WIZARD=0

while [ $# -gt 0 ]; do
  case "$1" in
    --cli) CLI_MODE=1; shift ;;
    --no-wizard) NO_WIZARD=1; shift ;;
    -h|--help)
      cat <<'EOF'
Usage: ./install.sh [OPTIONS]
  --cli        Use terminal setup wizard instead of the desktop GUI window
  --no-wizard  Install sitaka-research only without launching the Setup Wizard
  -h, --help   Show this help message
EOF
      exit 0
      ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
  esac
done

export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  echo "[1/3] Installing Astral uv..."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
fi

echo "[2/3] Installing Sitaka Academic Research Suite..."
if [ -f "./pyproject.toml" ] && [ -f "./SKILL.md" ]; then
  uv tool install --force --python ">=3.10" --editable "."
else
  uv tool install --force --python ">=3.10" "https://github.com/triwifarma-commits/sitaka-academic-research-suite/archive/refs/heads/main.zip"
fi

if [ "$NO_WIZARD" -eq 0 ]; then
  echo "[3/3] Opening Sitaka Setup Wizard..."
  if [ "$CLI_MODE" -eq 1 ]; then
    exec sitaka-research setup --cli
  fi
  exec sitaka-research setup
fi

echo "Installed! Run 'sitaka-research setup' anytime to configure Sitaka."
