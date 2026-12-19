# -*- coding: utf-8 -*-
"""MARWAL Telegram bot: replies to /start with a welcome message."""
import json
import os
import threading
import time
import urllib.request

WELCOME = ("أهلاً بك في MARWAL 👑\n"
           "سوف تصلك رسالة هنا بعد انتهاء بحثك.")


def _cfg():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".tg_notify")
    with open(p, encoding="utf-8") as f:
        parts = f.read().split()
    return parts[0], parts[1]


def _send(token, chat, text):
    data = json.dumps({"chat_id": chat, "text": text}).encode()
    req = urllib.request.Request(
        "https://api.telegram.org/bot" + token + "/sendMessage",
        data=data, headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=20).read()


def _loop():
    try:
        token, _ = _cfg()
    except Exception:
        return
    offset = 0
    while True:
        try:
            url = ("https://api.telegram.org/bot" + token +
                   "/getUpdates?timeout=25&offset=" + str(offset))
            raw = urllib.request.urlopen(url, timeout=35).read().decode()
            res = json.loads(raw)
            for u in res.get("result", []):
                offset = int(u.get("update_id", 0)) + 1
                msg = u.get("message") or {}
                chat = (msg.get("chat") or {}).get("id")
                txt = (msg.get("text") or "").strip()
                if chat and (txt.startswith("/start") or txt == ""):
                    try:
                        _send(token, chat, WELCOME)
                    except Exception:
                        pass
        except Exception:
            time.sleep(4)


def start():
    try:
        _cfg()
    except Exception:
        return
    threading.Thread(target=_loop, daemon=True).start()
