# -*- coding: utf-8 -*-
"""start.py — مدخل واحد للريبو كله: بوت الطلبات (worker) أو الموقع (web).

Railway بياخد أمر تشغيل واحد من railway.json لكل خدمة، فالخدمتين بيقروا نفس
الأمر. الخدمة بتقول دورها في متغير QUREO_ROLE:

    QUREO_ROLE=bot   (الافتراضي)  → order_bot.py، بيفضل شغال
    QUREO_ROLE=web                → الموقع، بيسمع على PORT

من غير QUREO_ROLE السلوك زي ما هو بالحرف: البوت.
"""
import base64
import os
import sys
import threading
import time
from urllib.parse import unquote, urlsplit, urlunsplit


# --- الإبقاء صاحي ---------------------------------------------------------
# خدمة الويب على خطة Railway المجانية بتنام لو مفيش ترافيك داخل. البوت شغال
# على طول (بيسأل تيليجرام)، فبنسخدمه إنه يقرص على الموقع كل 9 دقايق.
# المسار اللي بيتقرص عليه هو /health: مسار صحة مسموح من غير باسورد، بينما
# الصفحة الرئيسية بترجع 401 لما QUREO_BASIC_AUTH متظبط (وهو متظبط في النشر).
#
# من غير QUREO_WEB_URL: مفيش ثريد، مفيش لوج، مفيش أي حاجة.
KEEPALIVE_URL_ENV = "QUREO_WEB_URL"
KEEPALIVE_FIRST_DELAY = 60        # أول قرصة بعد دقيقة
KEEPALIVE_INTERVAL = 9 * 60       # وبعد كده كل 9 دقايق
KEEPALIVE_TIMEOUT = 20
KEEPALIVE_PATH = "/health"


def _keepalive_target():
    """الرابط اللي هيتقرص عليه، من QUREO_WEB_URL. فاضي = مفيش keep-alive.

    لو المتغير عنوان خدمة بس (من غير مسار) بنكمل /health، ولو فيه مسار بنسيبه
    زي ما هو. اليوزر والباسورد لو موجودين في الرابط بيتحوّلوا لـAuthorization
    وبيتشالوا من العنوان، عشان مايظهروش في أي لوج أو استثناء.
    """
    raw = (os.getenv(KEEPALIVE_URL_ENV) or "").strip()
    if not raw:
        return ""
    if "://" not in raw:
        raw = "https://" + raw
    try:
        parts = urlsplit(raw)
    except Exception:
        return ""
    if not parts.netloc or not parts.hostname:
        return ""
    path = (parts.path or "").rstrip("/")
    if not path:
        path = KEEPALIVE_PATH
    netloc = parts.hostname
    try:
        if parts.port:
            netloc = "%s:%d" % (netloc, parts.port)
    except Exception:
        pass
    return urlunsplit((parts.scheme, netloc, path, parts.query, ""))


def _keepalive_auth(url):
    """هيدر المصادقة لو الرابط الأصلي فيه يوزر/باسورد. مش بنطبع الرابط أبدًا."""
    raw = (os.getenv(KEEPALIVE_URL_ENV) or "").strip()
    if "://" not in raw:
        raw = "https://" + raw
    try:
        parts = urlsplit(raw)
        if not parts.username:
            return {}
        cred = "%s:%s" % (unquote(parts.username), unquote(parts.password or ""))
        token = base64.b64encode(cred.encode("utf-8")).decode("ascii")
        return {"Authorization": "Basic " + token}
    except Exception:
        return {}


def _keepalive_ping(url):
    """طلب واحد على الموقع. بيرمي لو فشل — اللي بينادي هو اللي بيمسك."""
    import urllib.request
    headers = {"User-Agent": "QUREO-keepalive/1.0"}
    headers.update(_keepalive_auth(url))
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=KEEPALIVE_TIMEOUT) as resp:
        resp.read(512)
        return getattr(resp, "status", 0)


def _keepalive_loop(url):
    """ثريد الإبقاء صاحي: مفيش استثناء بيخرج منه، ومهما فشل القرص البوت مكمّل."""
    try:
        time.sleep(KEEPALIVE_FIRST_DELAY)
        while True:
            try:
                _keepalive_ping(url)
            except Exception as e:
                # سطر واحد لكل فشل، ومن غير الرابط (ممكن يكون فيه باسورد).
                reason = getattr(e, "code", None) or type(e).__name__
                print("BAHTHLAB keepalive: ping failed (%s)" % reason, flush=True)
            time.sleep(KEEPALIVE_INTERVAL)
    except Exception:
        pass


def start_keepalive():
    """بيبدأ الثريد ويرجّعه، أو None لو QUREO_WEB_URL مش متظبط."""
    url = _keepalive_target()
    if not url:
        return None
    thread = threading.Thread(target=_keepalive_loop, args=(url,),
                              name="qureo-keepalive", daemon=True)
    thread.start()
    return thread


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
    # البوت بدأ بيقرص على تيليجرام — دلوقتي ينفع يقرص على الموقع كمان.
    start_keepalive()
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
    _announce_gate()
    if role == "web":
        return run_web()
    return run_bot()


if __name__ == "__main__":
    sys.exit(main() or 0)
