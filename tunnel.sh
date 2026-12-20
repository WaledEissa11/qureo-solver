#!/data/data/com.termux/files/usr/bin/bash
# ngrok tunnel under proot -- fixes the missing /etc/resolv.conf in Termux
cd "$(dirname "$0")" || exit 1
PORT=${1:-${QUREO_PORT:-5000}}
if [ -f .env ]; then
  set -a
  . ./.env
  set +a
fi
if [ -z "${QUREO_BASIC_AUTH:-}" ] && [ -f "$HOME/.qureo_env" ]; then
  set -a
  . "$HOME/.qureo_env"
  set +a
fi
if [ -z "${QUREO_BASIC_AUTH:-}" ]; then
  echo "ERROR: Configure QUREO_BASIC_AUTH in .env before opening ngrok."
  exit 1
fi

pkill -f "ngrok http" >/dev/null 2>&1
sleep 1

LOG="$HOME/.ngrok.log"
: > "$LOG"

proot -b "$PREFIX/etc/resolv.conf:/etc/resolv.conf" \
  ngrok http "$PORT" --log=stdout --log-format=logfmt >> "$LOG" 2>&1 &
NGROK_PID=$!

echo "بستنى اللينك..."
URL=""
for i in $(seq 1 25); do
  sleep 1
  URL=$(grep -o 'url=https://[^ ]*' "$LOG" | head -1 | cut -d= -f2-)
  [ -n "$URL" ] && break
done

if [ -n "$URL" ]; then
  echo "$URL" > "$HOME/.ngrok_url.txt"
  echo ""
  echo "LINK: $URL"
  echo ""
  echo "سيب الترمنال ده مفتوح. عشان تقفله: Ctrl+C"
else
  echo "ngrok مقلعش. آخر اللوج:"
  tail -20 "$LOG"
  exit 1
fi

wait "$NGROK_PID"
