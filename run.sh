#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"
git pull

export GHOSTCORE_HTTPS=1
export GHOSTCORE_BOT_TOKEN="9226557522:AAGEakr0wNjzaPmhtlvb_gE_krAmC3ilKII"

for venv_dir in .venv venv env; do
  if [ -x "$venv_dir/bin/uvicorn" ]; then
    exec "$venv_dir/bin/uvicorn" main:app --host 127.0.0.1 --port 8000
  fi
  if [ -x "$venv_dir/bin/python" ]; then
    exec "$venv_dir/bin/python" -m uvicorn main:app --host 127.0.0.1 --port 8000
  fi
done

if command -v uvicorn >/dev/null 2>&1; then
  exec uvicorn main:app --host 127.0.0.1 --port 8000
fi

exec python3 -m uvicorn main:app --host 127.0.0.1 --port 8000
