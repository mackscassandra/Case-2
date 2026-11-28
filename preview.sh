#!/usr/bin/env bash
# Live preview of the `ui` branch on your own computer.
#   ./preview.sh            then open http://localhost:8501
# Every 15 seconds it pulls new commits from the `ui` branch; Streamlit reloads the page
# by itself when the code changes. Ctrl+C stops both.
set -euo pipefail
cd "$(dirname "$0")"
PORT="${1:-8501}"

git fetch -q origin ui
git checkout -q ui 2>/dev/null || git checkout -q -b ui origin/ui
git pull -q --ff-only origin ui

PY=$(command -v python3.12 || command -v python3.11 || command -v python3.10 || command -v python3)
if [ ! -d .venv ]; then
  echo "Setting up .venv with $PY (first run only, a few minutes)..."
  "$PY" -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate

hash_files() { if command -v sha256sum >/dev/null; then sha256sum; else shasum -a 256; fi; }
STAMP=.venv/.app-requirements.sha
SUM=$(cat requirements.txt requirements-app.txt | hash_files | cut -d' ' -f1)
if [ ! -f "$STAMP" ] || [ "$(cat "$STAMP")" != "$SUM" ]; then
  echo "Installing packages..."
  pip install -q -r requirements.txt -r requirements-app.txt
  echo "$SUM" > "$STAMP"
fi

# Background: keep pulling the ui branch so the page follows Claude's pushes.
( while true; do sleep 15; git pull -q --ff-only origin ui >/dev/null 2>&1 || true; done ) &
PULLER=$!
trap 'kill $PULLER 2>/dev/null || true' EXIT

echo "Live preview at http://localhost:$PORT  (updates itself; Ctrl+C to stop)"
streamlit run app/streamlit_app.py --server.port "$PORT" --server.runOnSave true --server.headless true
