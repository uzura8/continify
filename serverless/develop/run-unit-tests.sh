#!/bin/bash
set -euo pipefail

cd "$(dirname "$0")/.."

if [ -x .venv/bin/python ]; then
  PYTHON=.venv/bin/python
else
  PYTHON=python3
fi

echo "Python: $($PYTHON --version 2>&1)"
echo "Baseline: 3.10"

export PYTHONPATH=.
# Ignore a developer shell prefix such as micropress-dev.
export PRJ_PREFIX=test
exec "$PYTHON" -m unittest discover -s tests -v
