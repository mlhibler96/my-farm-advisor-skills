#!/usr/bin/env bash
# Restart the Hibler Farms dashboard production processes.
# Assumes ~/.cloudflared/token contains the dedicated Cloudflare tunnel token.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
mkdir -p logs
TOKEN_FILE="${HOME}/.cloudflared/token"
if [[ ! -s "$TOKEN_FILE" ]]; then
  echo "Missing tunnel token at $TOKEN_FILE" >&2
  exit 1
fi
nohup .venv/bin/gunicorn --workers 2 --bind 127.0.0.1:8050 \
  --access-logfile logs/gunicorn-access.log \
  --error-logfile logs/gunicorn-error.log app:server \
  > logs/gunicorn.log 2>&1 < /dev/null &
echo $! > logs/gunicorn.pid
nohup ./cloudflared/cloudflared tunnel --no-autoupdate run \
  --token "$(cat "$TOKEN_FILE")" \
  > logs/cloudflared.log 2>&1 < /dev/null &
echo $! > logs/cloudflared.pid
sleep 3
echo "Started gunicorn pid $(cat logs/gunicorn.pid) and cloudflared pid $(cat logs/cloudflared.pid)"
