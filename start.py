# -*- coding: utf-8 -*-
"""start.py — مدخل واحد للريبو كله: بوت الطلبات (worker) أو الموقع (web).

Railway بياخد أمر تشغيل واحد من railway.json لكل خدمة، فالخدمتين بيقروا نفس
الأمر. الخدمة بتقول دورها في متغير QUREO_ROLE:

    QUREO_ROLE=bot   (الافتراضي)  → order_bot.py، بيفضل شغال
    QUREO_ROLE=web                → الموقع، بيسمع على PORT

من غير QUREO_ROLE السلوك زي ما هو بالحرف: البوت.
"""
import os
import sys
import time


def _role():
    return (os.getenv("QUREO_ROLE") or "bot").strip().lower()


def _announce_gate():
    """لو بوابة التسليم مش قادرة تشتغل (pypdf مش منصّب) بنقولها مرة واحدة.

    البوابة ساعتها بتعدّي الأوراق من غير فحص — ده أحسن من موقع ما بيسلّمش
    حاجة، بس لازم صاحب الموقع يعرف. الرسالة بتتبعت من البوت (هو اللي معاه
    تيليجرام)، والموقع بيسجّل السطر في اللوج بس.
    """
    try:
        import delivery_gate
        send = None
        if _role() != "web":
            try:
                import tg_notify
                send = tg_notify.send_message
            except Exception:
                send = None
        delivery_gate.announce_if_off(send=send)
    except Exception:
        pass


def run_bot():
    import order_bot
    code = order_bot.main()
    if code:
        return code
    while True:
        time.sleep(3600)


def run_web():
    import app as web
    host = (os.getenv("QUREO_HOST") or "0.0.0.0").strip()
    port = int(os.getenv("PORT") or os.getenv("QUREO_PORT") or 5000)
    web.init_db()
    try:
        web.tm.recover_interrupted_tasks()
        web.tm.schedule_pending_resumes()
    except Exception:
        pass
    print("BAHTHLAB web: listening on %s:%s" % (host, port), flush=True)
    try:
        from waitress import serve
        serve(web.app, host=host, port=port, threads=8)
        return 0
    except ImportError:
        web.app.run(host=host, port=port, debug=False, threaded=True)
        return 0


def main():
    role = _role()
    # سطر واحد في اللوج بيقول الخدمة أخدت أنهي دور: لو خدمة الويب اشتغلت من
    # غير QUREO_ROLE هتبقى بوت، والاتنين على نفس التوكن = Conflict في تيليجرام.
    print("BAHTHLAB role: %s" % role, flush=True)
    _announce_gate()
    if role == "web":
        return run_web()
    return run_bot()


if __name__ == "__main__":
    sys.exit(main() or 0)
