#!/bin/bash
set -e
cd "$(dirname "$0")"

PYTHON_BIN="/usr/bin/python3"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  PYTHON_BIN="python3"
fi

echo "Starting local web app with: $PYTHON_BIN"
"$PYTHON_BIN" app.py
