#!/usr/bin/env bash
set -Eeuo pipefail

# Yumina Ubuntu bootstrap — safe, repeatable setup for the current repository.
# Run from the cloned repository root: bash scripts/bootstrap_ubuntu.sh

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ ! -f "README.md" || ! -d "core" || ! -f "app.py" ]]; then
  echo "[ERROR] This does not look like the Yumina repository root." >&2
  exit 1
fi

if [[ "$(uname -s)" != "Linux" ]]; then
  echo "[ERROR] This setup script is intended for Linux/Ubuntu." >&2
  exit 1
fi

if ! command -v apt-get >/dev/null 2>&1; then
  echo "[ERROR] apt-get was not found. This script expects Ubuntu/Debian." >&2
  exit 1
fi

PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "[ERROR] python3 is required." >&2
  exit 1
fi

"$PYTHON_BIN" - <<'PY'
import sys
if sys.version_info < (3, 10):
    raise SystemExit("Python 3.10+ is required; found " + sys.version.split()[0])
print("Python", sys.version.split()[0])
PY

echo "[1/4] Installing OS build/runtime prerequisites..."
sudo apt-get update
sudo apt-get install -y git curl ca-certificates python3-venv python3-dev build-essential pkg-config libcairo2-dev

VENV_DIR="$ROOT/.venv"
if [[ -e "$VENV_DIR" && ! -x "$VENV_DIR/bin/python" ]]; then
  echo "[ERROR] $VENV_DIR exists but is not a valid Linux virtual environment." >&2
  echo "Move it aside manually; this script will not delete it." >&2
  exit 1
fi

if [[ ! -x "$VENV_DIR/bin/python" ]]; then
  echo "[2/4] Creating project virtual environment..."
  "$PYTHON_BIN" -m venv "$VENV_DIR"
else
  echo "[2/4] Reusing existing Linux virtual environment..."
fi

echo "[3/4] Installing verified application runtime packages..."
"$VENV_DIR/bin/python" -m pip install --upgrade pip
"$VENV_DIR/bin/python" -m pip install PySide6 pycairo

echo "[4/4] Checking imports used by the current GUI/CLI runtime..."
"$VENV_DIR/bin/python" - <<'PY'
import importlib.util
required = {"PySide6": "PySide6", "cairo": "cairo"}
missing = [label for label, module in required.items()
           if importlib.util.find_spec(module) is None]
if missing:
    raise SystemExit("Missing imports: " + ", ".join(missing))
print("OK: PySide6 and pycairo are importable.")
PY

cat <<'EOF'

Bootstrap complete.

Next:
  1. Install Ollama using the official Linux installer (see docs/archive/UBUNTU_MIGRATION_EXECUTION_PLAN.md).
  2. Verify the AMD GPU/runtime path before assuming hardware acceleration.
  3. Restore/verify the qwen3.5:4b model.
  4. Run the repository integrity and smoke checks in the migration plan.

No source files, database, datasets, or existing virtual environments were deleted.
EOF
