#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"
git pull

export GHOSTCORE_HTTPS=1
export GHOSTCORE_BOT_TOKEN="9226557522:AAGEakr0wNjzaPmhtlvb_gE_krAmC3ilKII"

PYTHON_BIN="python3"
UVICORN_BIN=""

for venv_dir in .venv venv env; do
  if [ -x "$venv_dir/bin/python" ]; then
    PYTHON_BIN="$venv_dir/bin/python"
  fi
  if [ -x "$venv_dir/bin/uvicorn" ]; then
    UVICORN_BIN="$venv_dir/bin/uvicorn"
    break
  fi
done

BOT_PID=""
cleanup() {
  if [ -n "$BOT_PID" ] && kill -0 "$BOT_PID" 2>/dev/null; then
    kill "$BOT_PID" 2>/dev/null || true
    wait "$BOT_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

pkill -f "tg_bridge_bot.py" || true
sleep 1

"$PYTHON_BIN" tg_bridge_bot.py > /tmp/ghostcore_bot.log 2>&1 &
BOT_PID=$!
sleep 2

if ! kill -0 "$BOT_PID" 2>/dev/null; then
  echo "BOT FAILED TO START:"
  cat /tmp/ghostcore_bot.log
  exit 1
fi

if [ -n "$UVICORN_BIN" ]; then
  exec "$UVICORN_BIN" main:app --host 127.0.0.1 --port 8000
fi

exec "$PYTHON_BIN" -m uvicorn main:app --host 127.0.0.1 --port 8000
```[span_0](start_span)[span_0](end_span)[span_1](start_span)[span_1](end_span)

Заливай оба файла через GitHub и перезапускай `./run.sh` на `antiX`. Если бот снова не поднимется, скрипт сразу выведет `/tmp/ghostcore_bot.log` и остановится с ошибкой вместо тихого старта одного `uvicorn`[span_2](start_span)[span_2](end_span)[span_3](start_span)[span_3](end_span).
