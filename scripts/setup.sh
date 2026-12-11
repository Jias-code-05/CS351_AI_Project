#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHON_BIN="${PYTHON_BIN:-python3}"
INDEX_URL="${INDEX_URL:-https://pypi.org/simple}"
mkdir -p .setup-tmp
export TMPDIR="$(pwd)/.setup-tmp"
"$PYTHON_BIN" -m venv .venv-api
.venv-api/bin/python -m ensurepip --upgrade
.venv-api/bin/python -m pip install --index-url "$INDEX_URL" -r requirements-api.lock.txt
"$PYTHON_BIN" -m venv .venv-worker
.venv-worker/bin/python -m ensurepip --upgrade
.venv-worker/bin/python -m pip install --index-url "$INDEX_URL" -r requirements-worker.lock.txt
.venv-api/bin/python -m unittest discover -s tests -q
