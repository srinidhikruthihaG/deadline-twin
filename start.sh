#!/bin/sh
cd "$(dirname "$0")" || exit 1
if [ ! -f .venv/ready.txt ]; then
  python3 -m venv .venv && .venv/bin/python -m pip install --no-cache-dir -r requirements.txt || exit 1
  .venv/bin/python -m pip install --no-cache-dir -r requirements-vision.txt || echo "Photo detection could not be installed. Everything else will work."
  echo ready > .venv/ready.txt
fi
echo "Open http://127.0.0.1:8000 (Ctrl+C stops the app)"
exec .venv/bin/python -m uvicorn twin.api:app --app-dir backend --host 127.0.0.1 --port "${PORT:-8000}"
