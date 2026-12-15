#!/data/data/com.termux/files/usr/bin/bash
cd ~/qureo_solver_v6
termux-wake-lock 2>/dev/null || true
pkill -f "python app.py" 2>/dev/null
sleep 1
nohup python app.py > server.log 2>&1 &
sleep 2
echo ""
echo "✅ QUREO Server started in background"
echo "   PID: $(pgrep -f 'python app.py' | head -1)"
echo "   URL: http://127.0.0.1:5000"
echo ""
echo ">>> You can now close browser or go Home."
echo ">>> DO NOT swipe Termux from recent apps."
