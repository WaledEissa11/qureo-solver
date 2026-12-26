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


def run_bot():
    import order_bot
    code = order_bot.main()
    if code:
        return code
    while True:
        time.sleep(3600)


def _start_marwal_poller():
    """بوت MARWAL بيرد على الأوامر: البولنج بيشتغل من دور الويب بس.

    خدمة واحدة بس تعمل getUpdates بنفس التوكن؛ لو اتنين اشتغلوا تيليجرام
    بيرجّع 409 والاتنين بيقفوا. الدور بيتحدد بـQUREO_ROLE: الدالة دي
    بتتنادى من run_web بس، ودور البوت مالوش دعوة بيها.
    الويب هو اللي معاه قاعدة البيانات ولينك الموقع اللي الردود
    بتقراهم. لو التوكن مش موجود مابيحصلش حاجة.
    """
    try:
        import tg_bot
        tg_bot.start()
    except Exception:
        pass


def run_web():
    _start_marwal_poller()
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
    if role == "web":
        return run_web()
    return run_bot()


if __name__ == "__main__":
    sys.exit(main() or 0)
