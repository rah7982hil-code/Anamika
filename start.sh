#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if [ ! -f ".env" ] && [ -f ".env.example" ]; then
  cp .env.example .env
  echo "Created .env from .env.example — add GEMINI_API_KEY or OPENAI_API_KEY when ready."
fi

mkdir -p data

PYTHON_BIN="python3"
if [ -x ".venv/bin/python" ]; then
  PYTHON_BIN=".venv/bin/python"
fi

PORT_VAL="${PORT:-8000}"
HOST_VAL="${HOST:-0.0.0.0}"

echo "Starting अनामिका (Anamika) on http://${HOST_VAL}:${PORT_VAL}"
exec "$PYTHON_BIN" -m uvicorn app.main:app --host "$HOST_VAL" --port "$PORT_VAL"
