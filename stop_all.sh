#!/data/data/com.termux/files/usr/bin/bash
pkill -f cloudflared 2>/dev/null
pkill -f "python app.py" 2>/dev/null
termux-wake-unlock 2>/dev/null || true
echo "🛑 تم إيقاف السيرفر والنفق — البطارية ترتاح"
