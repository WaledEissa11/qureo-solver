# -*- coding: utf-8 -*-
"""الطالب مايعرفش إن فيه موقع: مفيش رابط ولا اسم ولا أي حاجة بتشاور عليه.

التست بيمشي المسارات نفسها — الترحيب، كل خطوات الطلب بإجابات صح وغلط،
الأسئلة الحرة والردود التلقائية، الإثباتات، أزرار صاحب المشروع، ورسالة
الشكر لكل عدد — وبيفحص كل نص بيوصل للطالب. فأي رسالة جديدة بتتضاف للتدفق
بتتفحص لوحدها، مش محتاجة حد يفتكر يضيفها في قايمة.
"""
import os
import re
import tempfile
import time
import unittest
from unittest import mock

import database
import order_bot
import task_manager as tm

STUDENT = "555"
OWNER = "777"
STUDENT_PHONE = "01012345678"   # رقم الطالب نفسه، ممكن البوت يرجّعه له في رسالة خطأ

# أي حاجة بتشاور على موقع أو منصة أو تطبيق أو صفحة أو لوحة إدارة — عربي وإنجليزي
MARKERS = (
    "http", "www.", "t.me", "telegram.me", ".com", ".org", ".net", ".io", ".dev",
    ".app", ".site", ".xyz", "bit.ly", "ngrok", "railway", "vercel", "github",
    "الموقع", "موقع", "سايت", "صفحة", "الصفحه", "تطبيق", "أبليك", "ابليك", "ويب",
    "لينك", "رابط", "بانل", "لوحة", "المنصة", "منصة", "اونلاين", "أونلاين",
    "site", "website", "web", "app", "page", "link", "url", "panel",
    "dashboard", "admin", "platform", "online", "bahthlab", "بحثلاب", "باثلاب",
)

# رسايل بتتبعت لصاحب المشروع أو على الشاشة، مش للطالب
NOT_STUDENT = {
    "MSG_ORDERS_EMPTY", "MSG_NO_PAPER", "MSG_OWNER_PAID", "MSG_OWNER_REJECTED",
    "MSG_OWNER_DELIVERED", "MSG_NO_OWNER_CHAT", "MSG_BAD_ADMIN_ID",
    "MSG_BOT_RUNNING", "MSG_BOT_WRONG_TOKEN", "MSG_BOT_NO_CONNECTION",
    "MSG_BOT_NETWORK", "MSG_BOT_CONFLICT", "MSG_DATA_PATH", "MSG_TOKEN_ASK",
    "MSG_TOKEN_BAD", "MSG_TOKEN_SAVE_FAILED", "MSG_TOKEN_GAVE_UP", "MSG_TOKEN_NO_TTY",
    "MSG_PAPER_STARTED", "MSG_PAPER_EXISTS", "MSG_PAPER_FAILED", "MSG_REOPENED",
    "MSG_ALREADY_PAID",
}


class _Sweep(unittest.TestCase):
    """بيجمع كل نص بيوصل للطالب من كل مسار."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._old_db = database.DB_PATH
        database.DB_PATH = os.path.join(self.tmp.name, "qureo_v6.db")
        database.init_db()
        database.set_setting("check_sources", "0")
        self.addCleanup(setattr, database, "DB_PATH", self._old_db)

        self._old_state = order_bot.ORDER_STATE_PATH
        order_bot.ORDER_STATE_PATH = os.path.join(self.tmp.name, "state.json")
        self.addCleanup(setattr, order_bot, "ORDER_STATE_PATH", self._old_state)
        order_bot._ORDERS.clear()
        order_bot._ORDER_STATES.clear()
        order_bot._ORDER_COUNTER[0] = 0
        self.addCleanup(order_bot._ORDERS.clear)
        self.addCleanup(order_bot._ORDER_STATES.clear)

        env = mock.patch.dict(os.environ, {"ORDER_BOT_TOKEN": "tok",
                                           "QUREO_TG_CHAT": OWNER}, clear=False)
        env.start()
        self.addCleanup(env.stop)

        self.seen = []   # (المسار، النص)

    # ---------- أدوات ----------

    def _capture(self, path, chat, text):
        if str(chat) == STUDENT and str(text or "").strip():
            self.seen.append((path, str(text)))

    def _drive(self, path, fn):
        """بينادي fn وبيلقط كل اللي اتبعت، ويرجّع نص الطالب بس."""
        sent = []
        with mock.patch.object(order_bot, "_send",
                               side_effect=lambda t, c, m, b=None: sent.append((str(c), m))), \
                mock.patch.object(order_bot, "_send_media",
                                  side_effect=lambda t, c, f, cap="", kind="photo":
                                  sent.append((str(c), cap))), \
                mock.patch.object(order_bot, "_notify_owner", return_value=True):
            fn()
        for chat, text in sent:
            self._capture(path, chat, text)
        return [text for chat, text in sent if chat == STUDENT]

    def _walk(self):
        # 1) الترحيب والأوامر والزراير
        with mock.patch.object(order_bot, "_notify_owner", return_value=True):
            for cmd in ("/start", "/طلب", "/order", "/help", "/pricing", "/about",
                        "/الغاء", "/cancel", "/site", "/stats", ""):
                self._capture("command:" + cmd, STUDENT,
                              order_bot.reply_for(cmd, chat=STUDENT, full_name="منى"))
        self._capture("welcome", STUDENT, order_bot.welcome_text("منى"))
        for row in order_bot.welcome_buttons():
            for button in row:
                self._capture("button", STUDENT, button["text"])

        # 2) كل خطوات الطلب بإجابات صح وغلط، للخدمتين
        for service in ("single", "group"):
            order_bot._ORDERS.clear()

            def walk(service=service):
                order_bot._order_start(STUDENT, service)
                for answer in ("منى حسن", "abc", STUDENT_PHONE, "1", "6", "3",
                               "الحاسب الآلي", "؟", "أثر التحول الرقمي في مهارات البرمجة",
                               "،،", "سارة علي، نور حسن"):
                    self._capture("qa:%s:%r" % (service, answer), STUDENT,
                                  order_bot.reply_for(answer, chat=STUDENT, full_name="منى"))

            self._drive("qa:" + service, walk)

        # 3) الأسئلة الحرة والردود التلقائية
        for question in ("فيه خصم؟", "ينفع تعدلوا البحث؟", "بكام؟", "التسليم امتى؟",
                         "بدفع إزاي؟", "ازاي أطلب؟", "بتعملوا ايه؟", "كل المواد؟",
                         "كام طالب؟", "المراجع؟", "PDF ولا وورد؟", "لابيه صف؟",
                         "السلام عليكم", "شكرا", "؟؟؟", "سؤال غريب خالص"):
            with mock.patch.object(order_bot, "_notify_owner", return_value=True):
                self._capture("question:" + question, STUDENT,
                              order_bot.reply_for(question, chat=STUDENT, full_name="منى"))

        # 4) الإثباتات: في نص الطلب، وبعد الطلب بكل حالة، ومن غير طلب
        for state in ("new", "paid", "rejected", "delivered", None):
            order_bot._ORDER_STATES.clear()
            order_bot._ORDERS.clear()
            if state:
                order_bot._ORDER_STATES["ORD-0001"] = {
                    "state": state, "chat": STUDENT, "ts": time.time(),
                    "name": "منى حسن", "phone": STUDENT_PHONE}
            self._capture("proof:%s" % state, STUDENT,
                          order_bot.handle_attachment("tok", STUDENT, "photo", "F",
                                                      forward=lambda *a, **k: None))
        order_bot._ORDER_STATES.clear()
        order_bot._order_start(STUDENT, "group")
        self._capture("proof:mid-qa", STUDENT,
                      order_bot.handle_attachment("tok", STUDENT, "document", "F",
                                                  forward=lambda *a, **k: None))
        order_bot._ORDERS.clear()

        # 5) أزرار صاحب المشروع: اللي بيوصل للطالب منها
        for action in ("paid", "rejected", "delivered"):
            order_bot._ORDER_STATES.clear()
            order_bot._ORDER_STATES["ORD-0001"] = {
                "state": "new", "chat": STUDENT, "ts": time.time(),
                "name": "منى حسن", "phone": STUDENT_PHONE, "subject": "الحاسب الآلي",
                "students": "3", "price": "180", "service": "group"}

            def press(action=action):
                cb = {"id": "c", "data": "adm:%s:ORD-0001" % action,
                      "from": {"id": int(OWNER)}, "message": {"chat": {"id": int(OWNER)}}}
                order_bot.handle_admin("tok", cb,
                                       send=lambda t, c, m, b=None:
                                       order_bot._send(t, c, m))

            with mock.patch.object(tm, "_launch_task", return_value=True), \
                    mock.patch.object(order_bot, "_create_paper_for_order",
                                      return_value=("started", ""), create=True):
                self._drive("admin:" + action, press)
            if action == "rejected":
                self._capture("admin:rejected-then-proof", STUDENT,
                              order_bot.handle_attachment("tok", STUDENT, "photo", "F",
                                                          forward=lambda *a, **k: None))

        # 6) رسالة الشكر لكل عدد طلاب
        for n in (1, 2, 3, 4, 5):
            service = "single" if n == 1 else "group"
            self._capture("thank_you:%d" % n, STUDENT, order_bot.thank_you({
                "service": service, "name": "منى حسن", "subject": "الحاسب الآلي",
                "students": n, "price": order_bot.service_price(service, n)}))

        # 7) أي ثابت MSG_ بيتقال للطالب — حتى لو مسار جديد لسه مابيوصلهوش
        for name in dir(order_bot):
            value = getattr(order_bot, name)
            if name.startswith("MSG_") and isinstance(value, str) and name not in NOT_STUDENT:
                self._capture("const:" + name, STUDENT, value)


class TestNothingPointsAtTheSite(_Sweep):

    def test_no_student_message_mentions_or_links_the_site(self):
        self._walk()
        self.assertGreater(len(self.seen), 60, "المسح لازم يشوف نصوص كتير")
        hits = []
        for path, text in self.seen:
            low = text.lower()
            for marker in MARKERS:
                if marker in low:
                    hits.append((path, marker, text[:160]))
            for handle in re.findall(r"@[A-Za-z0-9_]{2,}", text):
                hits.append((path, "handle:" + handle, text[:160]))
            for ip in re.findall(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", text):
                hits.append((path, "ip:" + ip, text[:160]))
        self.assertEqual(hits, [], "رسالة للطالب فيها إشارة للموقع: %r" % (hits,))

    def test_the_only_number_a_student_sees_is_the_payment_number(self):
        """رقم فودافون في سطر الدفع ورسالة الشكر بس."""
        self._walk()
        allowed = ("thank_you", "qa:", "const:MSG_AUTO_PAYMENT", "const:MSG_PAYMENT_LINE")
        for path, text in self.seen:
            for number in re.findall(r"01\d{9}", text):
                if number == STUDENT_PHONE:
                    continue          # رقمه هو، راجع له في رسالة خطأ
                if number != order_bot.VODAFONE_CASH_NUMBER:
                    self.fail("رقم غريب في رسالة للطالب: %s | %s" % (path, number))
                self.assertTrue(any(path.startswith(a) for a in allowed),
                                "رقم الدفع في مسار مش متوقع: " + path)

    def test_owner_only_lines_never_reach_a_student(self):
        """رسايل صاحب المشروع (حالة الورقة، الطلبات، رقم الشات) مش للطالب."""
        self._walk()
        student_texts = [text for _p, text in self.seen]
        for name in ("MSG_PAPER_STARTED", "MSG_PAPER_EXISTS", "MSG_ORDERS_EMPTY",
                     "MSG_NO_PAPER", "MSG_REOPENED", "MSG_ALREADY_PAID"):
            line = getattr(order_bot, name)
            probe = line.split("{")[0].strip()
            self.assertFalse(any(probe and probe in t for t in student_texts),
                             "سطر خاص بصاحب المشروع وصل للطالب: " + name)


if __name__ == "__main__":
    unittest.main()
