# -*- coding: utf-8 -*-
"""tg_notify.py — يبعت الملفات على تيليجرام أول ما أي بحث يخلص.
الإعدادات في ~/.bahthlab.env:
    QUREO_TG_TOKEN=123456:ABC...
    QUREO_TG_CHAT=123456789
لو التوكن مش موجود، الدالة بترجع بهدوء ومش بتعمل حاجة.
"""
import io
import json
import os
import urllib.request
import uuid

ENV_PATH = os.path.expanduser("~/.bahthlab.env")


def _env():
    tok = os.getenv("QUREO_TG_TOKEN", "").strip()
    chat = os.getenv("QUREO_TG_CHAT", "").strip()
    if (not tok or not chat) and os.path.isfile(ENV_PATH):
        try:
            for line in io.open(ENV_PATH, encoding="utf-8"):
                line = line.strip()
                if line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k, v = k.strip(), v.strip().strip('"').strip("'")
                if k == "QUREO_TG_TOKEN" and not tok:
                    tok = v
                elif k == "QUREO_TG_CHAT" and not chat:
                    chat = v
        except Exception:
            pass
    return tok, chat


def _post_multipart(url, fields, files, timeout=60):
    boundary = "----bl" + uuid.uuid4().hex
    body = io.BytesIO()
    for k, v in fields.items():
        body.write(("--" + boundary + "\r\n").encode())
        body.write(('Content-Disposition: form-data; name="%s"\r\n\r\n' % k).encode())
        body.write(str(v).encode("utf-8"))
        body.write(b"\r\n")
    for k, (filename, data) in files.items():
        body.write(("--" + boundary + "\r\n").encode())
        body.write(('Content-Disposition: form-data; name="%s"; filename="%s"\r\n' % (k, filename)).encode())
        body.write(b"Content-Type: application/octet-stream\r\n\r\n")
        body.write(data)
        body.write(b"\r\n")
    body.write(("--" + boundary + "--\r\n").encode())
    req = urllib.request.Request(url, data=body.getvalue(),
                                 headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8") or "{}")


def _post_json(url, payload, timeout=30):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8") or "{}")


def send_message(text):
    tok, chat = _env()
    if not tok or not chat:
        return False
    try:
        _post_json("https://api.telegram.org/bot%s/sendMessage" % tok,
                   {"chat_id": chat, "text": text, "disable_web_page_preview": True})
        return True
    except Exception:
        return False


def send_document(filename, data, caption=""):
    tok, chat = _env()
    if not tok or not chat:
        return False
    try:
        _post_multipart("https://api.telegram.org/bot%s/sendDocument" % tok,
                        {"chat_id": chat, "caption": caption[:900]},
                        {"document": (filename, data)})
        return True
    except Exception:
        return False


def _safe_name(text, fallback="research"):
    out = "".join(ch if (ch.isalnum() or ch in " -_") else " " for ch in str(text or ""))
    out = " ".join(out.split())[:60].strip()
    return out or fallback


def notify_task_done(task_id, result, original=None):
    """بيبعت رسالة + PDF + Word. أي خطأ هنا مش بيأثر على المهمة."""
    tok, chat = _env()
    if not tok or not chat or not isinstance(result, dict):
        return False
    try:
        title = result.get("title") or (original or {}).get("title") or "بحث"
        stats = (result.get("ministry_compliance") or {}).get("stats") or {}
        words = stats.get("word_count") or result.get("word_count_estimate") or "?"
        pages = stats.get("estimated_pages") or "?"
        lang = result.get("language") or "العربية"
        ok = (result.get("ministry_compliance") or {}).get("ok")
        lines = [
            "خلص البحث ✅",
            "العنوان: " + str(title),
            "اللغة: " + str(lang),
            "الكلمات: " + str(words) + " | الصفحات: " + str(pages),
        ]
        if ok is False:
            issues = (result.get("ministry_compliance") or {}).get("issues") or []
            if issues:
                lines.append("⚠️ " + str(issues[0])[:200])
        lines.append("رقم المهمة: " + str(task_id))
        send_message("\n".join(lines))
    except Exception:
        pass

    name = _safe_name(result.get("title"))
    try:
        # نفس الورقة اللي على الموقع: ministry_pdf. قبل كده كان بيبعت
        # pdf_builder، فالطالب اللي بياخد بحثه على تيليجرام بياخد ورقة
        # تانية غير اللي في الموقع (من غير ترويسة الوزارة ولا شريط الطالب
        # ولا أرقام صفحات في الفهرس).
        try:
            from ministry_pdf import build_ministry_pdf_bytes
            pdf = build_ministry_pdf_bytes(result)
        except Exception:
            from pdf_builder import build_pdf_bytes
            pdf = build_pdf_bytes(result)
        send_document(name + ".pdf", pdf, "PDF")
    except Exception as e:
        send_message("تعذر بناء الـPDF: " + str(e)[:150])
    try:
        from docx_builder import build_docx_bytes
        doc = build_docx_bytes(result)
        send_document(name + ".docx", doc, "Word")
    except Exception as e:
        send_message("تعذر بناء الـWord: " + str(e)[:150])
    return True


if __name__ == "__main__":
    tok, chat = _env()
    print("token:", "موجود" if tok else "مش موجود")
    print("chat:", chat or "مش موجود")
