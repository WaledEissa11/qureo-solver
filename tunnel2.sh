#!/data/data/com.termux/files/usr/bin/bash
cd "$(dirname "$0")" || exit 1
if [ -f .env ]; then
  set -a
  . ./.env
  set +a
fi
if [ -z "${QUREO_BASIC_AUTH:-}" ]; then
  echo "ERROR: Configure QUREO_BASIC_AUTH in .env before opening the public tunnel."
  exit 1
fi
termux-wake-lock 2>/dev/null || true
pkill -f "ssh -R 80:localhost:5000" 2>/dev/null
sleep 1
nohup ssh -o StrictHostKeyChecking=accept-new -o ServerAliveInterval=30 -R 80:localhost:5000 nokey@localhost.run > tunnel2.log 2>&1 &
url=""
i=0
while [ $i -lt 25 ]; do
  url=$(grep -o 'https://[a-zA-Z0-9.-]*lhr\.life' tunnel2.log 2>/dev/null | head -1)
  [ -n "$url" ] && break
  sleep 1
  i=$((i+1))
done
echo "=== الرابط ==="
if [ -n "$url" ]; then
  echo "$url"
else
  echo "لسه مش قايم. آخر اللوج:"
  tail -5 tunnel2.log 2>/dev/null
fi
