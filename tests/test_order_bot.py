# -*- coding: utf-8 -*-
"""تستات بوت الطلبات (order_bot.py).

البوت ده مستقل ومفتوح لأي حد (طلبات)، فالتستات بتتأكد من المسار الكامل،
ومن إنه مبيعرضش أي حاجة عن الموقع أو الإحصائيات.
"""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

import order_bot

OWNER_CHAT = "777"


def _env(**extra):
    base = {"ORDER_BOT_TOKEN": "order-tok", "QUREO_TG_CHAT": OWNER_CHAT}
    base.update(extra)
    return mock.patch.dict(os.environ, base, clear=False)


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def read(self):
        return self._payload


def _run_loop(msgs):
    """بيلف اللوب دورة لكل رسالة ويرجّع كل اللي اتبعت: [(chat, text), ...]."""
    sent = []
    queue = list(msgs)

    def fake_urlopen(url, timeout=None):
        if not queue:
            raise KeyboardInterrupt  # خلصت الرسايل، نخرج من اللوب
        chat, text, username, name = queue.pop(0)
        update = {"update_id": len(sent) + 1,
                  "message": {"chat": {"id": chat}, "text": text,
                              "from": {"username": username, "first_name": name}}}
        return _FakeResponse(json.dumps({"result": [update]}).encode())

    def fake_send(token, chat, text):
        sent.append((str(chat), text))

    with _env(), \
            mock.patch.object(order_bot.urllib.request, "urlopen", side_effect=fake_urlopen), \
            mock.patch.object(order_bot, "_send", side_effect=fake_send):
        try:
            order_bot._loop()
        except KeyboardInterrupt:
            pass
    return sent


class TestOrderHappyPath(unittest.TestCase):
    def setUp(self):
        order_bot._ORDERS.clear()
        self.addCleanup(order_bot._ORDERS.clear)

    def test_full_order_sends_one_message_to_the_owner(self):
        sent = _run_loop([
            (555, "/طلب", "student1", "أحمد"),
            (555, "أحمد علي", "student1", "أحمد"),
            (555, "+20 101 234 5678", "student1", "أحمد"),
            (555, "3", "student1", "أحمد"),
            (555, "أثر التحول الرقمي على اللغة", "student1", "أحمد"),
        ])
        to_owner = [text for chat, text in sent if chat == OWNER_CHAT]
        self.assertEqual(len(to_owner), 1, sent)
        order = to_owner[0]
        for piece in ("أحمد علي", "01012345678", "3", "أثر التحول الرقمي على اللغة",
                      "555", "@student1"):
            self.assertIn(piece, order)
        self.assertRegex(order, r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}")

    def test_student_gets_the_thank_you_once(self):
        sent = _run_loop([
            (556, "/order", "s2", "منى"),
            (556, "منى حسن", "s2", "منى"),
            (556, "01067267160", "s2", "منى"),
            (556, "5", "s2", "منى"),
            (556, "اللغة العربية", "s2", "منى"),
        ])
        thanks = [text for chat, text in sent if chat == "556" and "تم استلام طلبك" in text]
        self.assertEqual(len(thanks), 1)
        self.assertIn("وليد", thanks[0])

    def test_any_stranger_can_order(self):
        # مفيش allow-list: أي شات بيقدر يطلب
        with _env():
            out = order_bot.reply_for("/طلب", chat=987654)
        self.assertEqual(out, order_bot.MSG_START)
        self.assertEqual(order_bot._order_get(987654)["step"], "name")


class TestOrderValidation(unittest.TestCase):
    def setUp(self):
        order_bot._ORDERS.clear()
        self.addCleanup(order_bot._ORDERS.clear)

    def test_bad_phone_is_rejected_and_the_flow_continues(self):
        with _env():
            order_bot.reply_for("/طلب", chat=1)
            order_bot.reply_for("منى", chat=1)
            self.assertEqual(order_bot.reply_for("12345", chat=1), order_bot.MSG_BAD_PHONE)
            self.assertEqual(order_bot._order_get(1)["step"], "phone")
            self.assertEqual(order_bot.reply_for("01067267160", chat=1),
                             order_bot.MSG_ASK_COUNT)
            self.assertEqual(order_bot._order_get(1)["step"], "students")

    def test_bad_student_count_is_rejected_and_the_flow_continues(self):
        with _env():
            order_bot.reply_for("/طلب", chat=2)
            order_bot.reply_for("سارة", chat=2)
            order_bot.reply_for("01011309881", chat=2)
            for bad in ("0", "6", "عشرة", "99"):
                self.assertEqual(order_bot.reply_for(bad, chat=2), order_bot.MSG_BAD_COUNT, bad)
                self.assertEqual(order_bot._order_get(2)["step"], "students")
            self.assertEqual(order_bot.reply_for("٢", chat=2), order_bot.MSG_ASK_SUBJECT)
            self.assertEqual(order_bot._order_get(2)["data"]["students"], 2)

    def test_empty_name_is_rejected(self):
        with _env():
            order_bot.reply_for("/طلب", chat=4)
            self.assertEqual(order_bot.reply_for("   ", chat=4), order_bot.MSG_ASK_NAME)
            self.assertEqual(order_bot._order_get(4)["step"], "name")

    def test_cancel_clears_state(self):
        with _env():
            order_bot.reply_for("/طلب", chat=9)
            order_bot.reply_for("سارة", chat=9)
            self.assertEqual(order_bot.reply_for("/الغاء", chat=9), order_bot.MSG_CANCELLED)
            self.assertIsNone(order_bot._order_get(9))
            # اللي بعدها مش بيتحسب إجابة على سؤال قديم
            self.assertEqual(order_bot.reply_for("01011309881", chat=9), order_bot.MSG_HINT)

    def test_cancel_without_an_order(self):
        with _env():
            self.assertEqual(order_bot.reply_for("/cancel", chat=11),
                             order_bot.MSG_NOTHING_TO_CANCEL)

    def test_state_expires_after_twenty_minutes(self):
        with _env():
            order_bot.reply_for("/طلب", chat=3)
            order_bot._ORDERS["3"]["ts"] -= order_bot.ORDER_TTL_SECONDS + 1
            self.assertIsNone(order_bot._order_get(3))
            self.assertNotIn("3", order_bot._ORDERS)
            self.assertEqual(order_bot.reply_for("أحمد", chat=3), order_bot.MSG_HINT)


class TestEnvFileLoading(unittest.TestCase):
    """البوت لازم يقرا ~/.bahthlab.env لوحده من غير source."""

    def _env_file(self, body):
        fd, path = tempfile.mkstemp(suffix=".env")
        os.close(fd)
        with open(path, "w", encoding="utf-8") as f:
            f.write(body)
        self.addCleanup(os.unlink, path)
        return path

    def test_token_is_picked_up_from_the_env_file(self):
        path = self._env_file("ORDER_BOT_TOKEN=from-file\nQUREO_TG_CHAT=999\n")
        with mock.patch.dict(os.environ, {}, clear=True):
            order_bot.load_env_file(path)
            token, chat = order_bot._cfg()
        self.assertEqual(token, "from-file")
        self.assertEqual(chat, "999")

    def test_shell_environment_wins(self):
        path = self._env_file("ORDER_BOT_TOKEN=from-file\n")
        with mock.patch.dict(os.environ, {"ORDER_BOT_TOKEN": "from-shell"}, clear=True):
            order_bot.load_env_file(path)
            self.assertEqual(os.environ["ORDER_BOT_TOKEN"], "from-shell")
            self.assertEqual(order_bot._cfg()[0], "from-shell")

    def test_values_are_never_printed(self):
        path = self._env_file("ORDER_BOT_TOKEN=very-secret-token\n")
        buf = io.StringIO()
        with mock.patch.dict(os.environ, {}, clear=True), redirect_stdout(buf):
            order_bot.load_env_file(path)
        self.assertNotIn("very-secret-token", buf.getvalue())

    def test_missing_file_is_harmless(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(order_bot.load_env_file("/tmp/does-not-exist.env"), 0)


class TestOrderBotLeaksNothing(unittest.TestCase):
    def setUp(self):
        order_bot._ORDERS.clear()
        self.addCleanup(order_bot._ORDERS.clear)

    def test_has_no_admin_surface(self):
        for name in ("_site_url", "_stats", "_welcome", "_help", "_allowed_chats"):
            self.assertFalse(hasattr(order_bot, name), name)

    def test_admin_commands_get_only_the_order_hint(self):
        with _env():
            for cmd in ("/site", "/stats", "/start", "/help", "/count", "/الموقع"):
                out = order_bot.reply_for(cmd, chat=42)
                self.assertEqual(out, order_bot.MSG_HINT, cmd)
                self.assertNotIn("http", out)
                self.assertNotIn("ngrok", out)

    def test_plain_text_from_a_stranger_gets_no_site_details(self):
        with _env():
            out = order_bot.reply_for("السلام عليكم", chat=43)
        self.assertEqual(out, order_bot.MSG_HINT)
        self.assertNotIn("http", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
