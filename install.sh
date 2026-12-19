#!/usr/bin/env bash
set -euo pipefail

PYTHON_BIN="${1:-python3}"
"$PYTHON_BIN" -m pip install --upgrade pip
"$PYTHON_BIN" -m pip install .
"$PYTHON_BIN" -c "import agent; agent.ensure_api_key(True)"