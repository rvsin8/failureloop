#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH="$PWD/apps/api${PYTHONPATH:+:$PYTHONPATH}"
python -m failureloop.worker &
worker_pid=$!
trap 'kill "$worker_pid" 2>/dev/null || true' EXIT INT TERM
python -m uvicorn failureloop.main:app --host 127.0.0.1 --port 8000
