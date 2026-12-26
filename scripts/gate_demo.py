#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gate_demo.py — البوابة على ورقتين حقيقيتين، على كل مسار تسليم.

بيطبع بالظبط اللي بيحصل: ورقة عدّاية وورقة واقعة، على تيليجرام وعلى مسارات
التنزيل. مفيش أي إرسال حقيقي: كل دوال تيليجرام متستبدلة بتسجيل.

    python scripts/gate_demo.py
"""
import json
import sys
from pathlib import Path
from unittest import mock

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import delivery_gate as dg          # noqa: E402
import tg_notify                    # noqa: E402
import tests.gate_fixtures as fx    # noqa: E402


def line(title):
    print("\n" + "=" * 72)
    print(title)
    print("=" * 72)


def show_gate(name, result, pdf):
    ok, fails = dg.gate(pdf, result, name)
    print("%-10s pages=%-3d bytes=%-6d -> %s" % (
        name, len(dg.page_texts(pdf)), len(pdf), "PASS" if ok else "BLOCKED"))
    for f in fails:
        print("           %-16s page %-2s %s" % (f["check"], f["page"],
                                                str(f["detail"])[:60]))
    return ok


def show_telegram(name, result, pdf):
    messages, documents = [], []

    def fake_message(text):
        messages.append(text)
        return True

    def fake_document(filename, data, caption=""):
        documents.append((filename, len(data)))
        return True

    with mock.patch.object(tg_notify, "_env", return_value=("tok", "chat")), \
            mock.patch.object(tg_notify, "send_message", side_effect=fake_message), \
            mock.patch.object(tg_notify, "send_document", side_effect=fake_document):
        tg_notify.notify_task_done(name, result, pdf=pdf)

    print("  رسائل: %d | ملفات: %d" % (len(messages), len(documents)))
    for text in messages:
        for row in text.splitlines():
            print("    | " + row)
    for filename, size in documents:
        print("    [ملف] %s (%d bytes)" % (filename, size))


def show_routes(name, result, pdf):
    import app as app_module
    from config import PORT
    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()
    headers = {"Host": "localhost:%s" % PORT}
    task = {"id": name, "status": "completed",
            "checkpoint_data": json.dumps({"result": result})}
    with mock.patch.object(app_module.tm, "get_task", return_value=task), \
            mock.patch.object(app_module, "_pdf_cache_file", return_value=None), \
            mock.patch.object(app_module, "_pdf_bytes_for", return_value=pdf), \
            mock.patch("order_bot._notify_owner", return_value=True):
        for path in ("/api/tasks/%s/pdf" % name, "/api/tasks/%s/docx" % name):
            resp = client.get(path, headers=headers)
            note = ""
            if resp.status_code == 503:
                note = json.loads(resp.data.decode("utf-8")).get("error", "")
            print("  %-34s %s %s" % (path, resp.status_code, note))


def main():
    good = fx.passing_result()
    bad = fx.failing_result()
    good_pdf = fx.pdf_of(good)
    bad_pdf = fx.pdf_of(bad)

    line("1) البوابة على الورقتين")
    show_gate("good", good, good_pdf)
    show_gate("bad", bad, bad_pdf)

    for name, result, pdf in (("good", good, good_pdf), ("bad", bad, bad_pdf)):
        line("2) مسار تيليجرام — %s" % name)
        show_telegram(name, result, pdf)
        line("3) مسارات التنزيل — %s" % name)
        show_routes(name, result, pdf)

    line("4) البوابة معطلة (pypdf مش منصّب)")
    with mock.patch.dict(sys.modules, {"pypdf": None}):
        ok, fails = dg.gate(bad_pdf, bad, "bad")
        print("  gate -> %s %s" % (ok, fails))
        sent = []
        dg.announce_if_off(send=sent.append)
        print("  رسالة صاحب الموقع: %s" % (sent[0].replace("\n", " / ")
                                            if sent else "(مفيش)"))


if __name__ == "__main__":
    main()
