#!/usr/bin/env bash
# Runs every check CI runs. Usage: scripts/check.sh
# Needs: pip install -r requirements-dev.txt && npm ci
set -euo pipefail
cd "$(dirname "$0")/.."
ruff check scripts
ruff format --check scripts
[ -f .n8n-nodes/versions.txt ] || scripts/fetch-n8n-nodes.sh
python3 scripts/build.py
git diff --exit-code -- workflows || { echo "workflows/ is out of date: commit the output of scripts/build.py" >&2; exit 1; }
python3 scripts/validate.py
npm test
