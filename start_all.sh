#!/data/data/com.termux/files/usr/bin/bash
# Compatibility entry point for the public Cloudflare tunnel launcher.
cd "$(dirname "$0")" || exit 1
exec bash ./start_public.sh
