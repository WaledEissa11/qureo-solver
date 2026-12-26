# -*- coding: utf-8 -*-
"""MARWAL Telegram bot — بيرد على /start و/help و/site.
الإعدادات من ~/.bahthlab.env (QUREO_TG_TOKEN / QUREO_TG_CHAT)،
ومعاه توافق مع الملف القديم .tg_notify.

الشاتات المسموح لها: QUREO_TG_CHAT (شات صاحب الموقع) + أي شات في
QUREO_TG_ALLOWED_CHATS. أي شات تاني البوت بيتجاهله — الردود فيها لينك
الموقع والإحصائيات.
"""
import json
import os
import threading
import time
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.expanduser("~/.bahthlab.env")
OLD_CFG = os.path.join(BASE, ".tg_notify")

# إشعار «البحث خلص» للشاتات المسموحة. صياغته متاخدة من tg_notify
# («خلص البحث ✅» و«العنوان: ») و«صاحب البحث» هو الاسم اللي task_manager
# بيسمي بيه اللي طلب البحث. مفيش روابط ولا أرقام هنا.
MSG_TASK_DONE = "خلص البحث ✅\nالعنوان: {title}"
MSG_TASK_DONE_BY = "صاحب البحث: {by}"


def _read_env():
    out = {}
    try:
        with open(ENV_PATH, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    except Exception:
        pass
    return out


def _cfg():
    env = _read_env()
    token = os.getenv("QUREO_TG_TOKEN", "").strip() or env.get("QUREO_TG_TOKEN", "")
    chat = os.getenv("QUREO_TG_CHAT", "").strip() or env.get("QUREO_TG_CHAT", "")
    if not token:
        try:
            with open(OLD_CFG, encoding="utf-8") as f:
                parts = f.read().split()
            token = token or parts[0]
            chat = chat or (parts[1] if len(parts) > 1 else "")
        except Exception:
            pass
    return token, chat


def _allowed_chats():
    """الشاتات المسموح لها تكلم البوت.

    QUREO_TG_ALLOWED_CHATS (قايمة مفصولة بفواصل) + QUREO_TG_CHAT، وده نفس
    الشات اللي tg_notify بيبعت عليه إشعارات المهام — يعني شات صاحب الموقع
    بيفضل شغال من غير أي إعداد جديد. لو مفيش ولا واحد، البوت مبيردش على
    حد: الردود فيها لينك الموقع والإحصائيات.
    """
    env = _read_env()
    raw = (os.getenv("QUREO_TG_ALLOWED_CHATS", "").strip()
           or env.get("QUREO_TG_ALLOWED_CHATS", "").strip())
    allowed = set()
    for part in raw.replace(";", ",").replace(" ", ",").split(","):
        p = part.strip()
        if p:
            allowed.add(p)
    _token, chat = _cfg()
    if chat:
        allowed.add(str(chat).strip())
    return allowed


def _allowed(chat, allowed=None):
    """هل الشات ده مسموح؟ (من غير allowed = يقرا الإعدادات)."""
    if allowed is None:
        allowed = _allowed_chats()
    return str(chat) in allowed


def _site_url():
    try:
        with open(os.path.expanduser("~/.ngrok_url.txt"), encoding="utf-8") as f:
            url = f.read().strip()
        return url if url.startswith("http") else ""
    except Exception:
        return ""


def _send(token, chat, text):
    data = json.dumps({"chat_id": chat, "text": text,
                       "disable_web_page_preview": False}).encode()
    req = urllib.request.Request(
        "https://api.telegram.org/bot" + token + "/sendMessage",
        data=data, headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=20).read()


def notify(title, by="", chat=""):
    """إشعار «البحث خلص» للشات اللي طلب البحث، ولشات صاحب الموقع كمان.

    مفيش قايمة مستلمين هنا: QUREO_TG_ALLOWED_CHATS ده تحكّم في مين يقدر يكلم
    البوت، مش مين يتبعتله. اللي بياخد الرسالة هو الشات اللي اتعمل منه الطلب
    (origin_chat) + شات صاحب الموقع. لو المهمة مش مسجّل عليها شات، مفيش حد
    يتبعتله من هنا — صاحب الموقع بياخد خبره من tg_notify.notify_task_done
    ومعاه الملفات، ومش صح إن أي حد تاني يشوف اسم صاحب البحث.

    بترجع عدد الشاتات اللي اتبعتلها فعلًا، ومش بترمي استثناء.
    """
    title = str(title or "").strip()
    chat = str(chat or "").strip()
    if not title or not chat:
        return 0
    token, owner_chat = _cfg()
    if not token:
        return 0
    targets = [chat]
    owner_chat = str(owner_chat or "").strip()
    if owner_chat and owner_chat != chat:
        targets.append(owner_chat)
    text = MSG_TASK_DONE.format(title=title)
    by = str(by or "").strip()
    if by:
        text += "\n" + MSG_TASK_DONE_BY.format(by=by)
    sent = 0
    for target in targets:
        try:
            _send(token, target, text)
            sent += 1
        except Exception:
            pass
    return sent


def _owner():
    """اسم صاحب الموقع: QUREO_OWNER، وإلا يوزر الـbasic auth."""
    env = _read_env()
    n = (os.getenv("QUREO_OWNER", "").strip() or env.get("QUREO_OWNER", "").strip())
    if not n:
        a = (os.getenv("QUREO_BASIC_AUTH", "").strip() or env.get("QUREO_BASIC_AUTH", "").strip())
        if ":" in a:
            n = a.split(":", 1)[0].strip()
    return n[:80]


def _stats():
    try:
        from database import get_db
        with get_db() as db:
            total = db.execute(
                "SELECT COUNT(*) AS c FROM tasks WHERE status='completed'").fetchone()["c"]
            allc = db.execute("SELECT COUNT(*) AS c FROM tasks").fetchone()["c"]
            mine = None
            name = _owner()
            if name:
                try:
                    mine = db.execute(
                        "SELECT COUNT(*) AS c FROM tasks WHERE status='completed' AND owner=?",
                        (name,)).fetchone()["c"]
                except Exception:
                    mine = None
            last = db.execute(
                "SELECT title, created_at FROM tasks WHERE status='completed' "
                "ORDER BY created_at DESC LIMIT 1").fetchone()
    except Exception:
        return None
    if not total:
        return "لسه مفيش أبحاث خلصت. أول بحث يخلص هيوصلك هنا."
    if mine is not None and mine == 0 and total:
        msg = ("الموقع فيه " + str(total) + " بحث، ومفيش حاجة مسجلة باسمك ("
               + str(_owner()) + ").")
    elif mine is not None and mine != total:
        msg = "أنت عملت " + str(mine) + " بحث من أصل " + str(total) + " على الموقع."
    elif mine is not None:
        msg = "أنت عملت " + str(total) + " بحث كامل — وده كل اللي على الموقع."
    else:
        msg = "عملت " + str(total) + " بحث كامل"
        if allc and allc != total:
            msg += " من أصل " + str(allc) + " مهمة"
        msg += "."
    if last is not None:
        try:
            t = str(last["title"] or "").strip()
        except Exception:
            t = ""
        if t:
            msg += "\nآخرهم: " + t
    return msg


def _welcome():
    url = _site_url()
    msg = ("أهلاً بك في MARWAL 👑\n"
           "بوت مشروعات البكالوريا المصرية.\n\n"
           "هيوصلك هنا رسالة أول ما أي بحث يخلص، ومعاها ملف الـPDF والـWord.\n")
    st = _stats()
    if st:
        msg += "\n" + st + "\n"
    if url:
        msg += "\nالموقع: " + url
    msg += "\n\n/help للأوامر"
    return msg


def _help():
    return ("الأوامر:\n"
            "/start — ترحيب ولينك الموقع\n"
            "/site — لينك الموقع الحالي\n"
            "/stats — عدد الأبحاث اللي خلصت\n"
            "/help — القايمة دي\n\n"
            "مش بتبعت أوامر تانية — البوت بيبعتلك الملفات لوحده أول ما البحث يخلص.")


def _reply_for(txt):
    t = (txt or "").strip().lower()
    if t.startswith("/start") or t == "":
        return _welcome()
    if t.startswith("/site"):
        url = _site_url()
        return ("الموقع: " + url) if url else "مفيش لينك مسجّل دلوقتي."
    if t.startswith("/stats") or t.startswith("/count"):
        return _stats() or "مش قادر أقرأ السجل دلوقتي."
    if t.startswith("/help"):
        return _help()
    return "مش فاهم الأمر ده. ابعت /help."


def _loop():
    token, _ = _cfg()
    if not token:
        return
    allowed = _allowed_chats()
    offset = 0
    while True:
        try:
            url = ("https://api.telegram.org/bot" + token +
                   "/getUpdates?timeout=25&offset=" + str(offset))
            raw = urllib.request.urlopen(url, timeout=40).read().decode()
            res = json.loads(raw)
            for u in res.get("result", []):
                offset = int(u.get("update_id", 0)) + 1
                msg = u.get("message") or u.get("edited_message") or {}
                chat = (msg.get("chat") or {}).get("id")
                txt = (msg.get("text") or "").strip()
                if not chat:
                    continue
                # البوت بيرد بلينك الموقع والإحصائيات، فمش أي حد ياخدهم.
                if not _allowed(chat, allowed):
                    continue
                try:
                    _send(token, chat, _reply_for(txt))
                except Exception:
                    pass
        except Exception:
            time.sleep(5)


_STARTED = False
_START_LOCK = threading.Lock()


def start():
    """بيبدأ البولنج، ومرة واحدة بس في العملية.

    تيليجرام بيرجّع 409 Conflict لو اتنين بيعملوا getUpdates بنفس
    التوكن، والاتنين بيقفوا، فالحرس ده بيمنع التكرار جوّا نفس العملية.
    بترجّع True لو بدأت دلوقت، وFalse لو كانت شغالة أصلاً أو مفيش توكن.
    """
    global _STARTED
    with _START_LOCK:
        if _STARTED:
            return False
        token, _ = _cfg()
        if not token:
            return False
        threading.Thread(target=_loop, daemon=True,
                         name="marwal-poll").start()
        _STARTED = True
        return True
