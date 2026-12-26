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


def _press(chat, service, name="أحمد", username="student1"):
    """ضغطة على زر خدمة."""
    return {"update_id": 1,
            "callback_query": {"id": "cb-" + service, "data": "svc:" + service,
                               "from": {"username": username, "first_name": name},
                               "message": {"chat": {"id": chat}}}}


def _run_loop(msgs):
    """بيلف اللوب دورة لكل رسالة أو ضغطة زرار ويرجّع [(chat, text), ...]."""
    sent = []
    queue = list(msgs)

    def fake_urlopen(url, timeout=None):
        if not queue:
            raise KeyboardInterrupt  # خلصت الرسايل، نخرج من اللوب
        item = queue.pop(0)
        if isinstance(item, dict):
            update = item
        else:
            chat, text, username, name = item
            update = {"update_id": len(sent) + 1,
                      "message": {"chat": {"id": chat}, "text": text,
                                  "from": {"username": username, "first_name": name}}}
        return _FakeResponse(json.dumps({"result": [update]}).encode())

    def fake_send(token, chat, text, buttons=None):
        sent.append((str(chat), text))

    with _env(), \
            mock.patch.object(order_bot.urllib.request, "urlopen", side_effect=fake_urlopen), \
            mock.patch.object(order_bot, "_api", side_effect=lambda *a, **k: {"ok": True}), \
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
            _press(555, "group"),
            (555, "أحمد علي", "student1", "أحمد"),
            (555, "+20 101 234 5678", "student1", "أحمد"),
            (555, "3", "student1", "أحمد"),
            (555, "أثر التحول الرقمي على اللغة", "student1", "أحمد"),
            (555, "أثر التحول الرقمي في مهارات البرمجة", "student1", "أحمد"),
            (555, "منى حسن، سارة علي", "student1", "أحمد"),
        ])
        to_owner = [text for chat, text in sent if chat == OWNER_CHAT]
        self.assertEqual(len(to_owner), 1, sent)
        order = to_owner[0]
        for piece in ("طلب بحث جديد — بحث جماعي (180 جنيه)",
                      "الاسم: أحمد علي", "الرقم: 01012345678",
                      "عدد الطلاب: 3", "اليوزر: @student1", "الشات: 555",
                      "عنوان البحث: أثر التحول الرقمي في مهارات البرمجة",
                      "باقي الطلاب: منى حسن، سارة علي"):
            self.assertIn(piece, order)
        self.assertIn("المادة / الخدمة: أثر التحول الرقمي على اللغة", order)
        self.assertRegex(order, r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}")

    def test_student_gets_the_thank_you_once(self):
        sent = _run_loop([
            (556, "/order", "s2", "منى"),
            _press(556, "group", name="منى", username="s2"),
            (556, "منى حسن", "s2", "منى"),
            (556, "01098765432", "s2", "منى"),
            (556, "5", "s2", "منى"),
            (556, "اللغة العربية", "s2", "منى"),
            (556, "أثر القراءة على التحصيل", "s2", "منى"),
            (556, "سارة علي، نور حسن، عمر حسن، هدى محمد", "s2", "منى"),
        ])
        thanks = [text for chat, text in sent if chat == "556" and "وصلنا طلبك" in text]
        self.assertEqual(len(thanks), 1)
        self.assertIn("أهلاً منى حسن، وصلنا طلبك الخاص بـ (اللغة العربية - 5 طلاب).", thanks[0])
        self.assertIn("التكلفة: 300 جنيه", thanks[0])
        self.assertIn(order_bot.MSG_DONE_TAIL, thanks[0])

    def test_any_stranger_can_order(self):
        # مفيش allow-list: أي شات بيقدر يطلب، والترحيب بيطلع بالاسم الأول
        with _env():
            out = order_bot.reply_for("/طلب", chat=987654, full_name="سارة أحمد")
        self.assertEqual(out, order_bot.welcome_text("سارة أحمد"))
        self.assertIn("مرحباً سارة،", out)
        # الخدمة بتتحدد من الزرار مش من الأمر
        self.assertIsNone(order_bot._order_get(987654))


class TestOrderValidation(unittest.TestCase):
    def setUp(self):
        order_bot._ORDERS.clear()
        self.addCleanup(order_bot._ORDERS.clear)

    def test_bad_phone_is_rejected_and_the_flow_continues(self):
        with _env():
            order_bot._order_start(1, "group")
            order_bot.reply_for("منى", chat=1)
            self.assertEqual(order_bot.reply_for("12345", chat=1), order_bot.MSG_BAD_PHONE)
            self.assertEqual(order_bot._order_get(1)["step"], "phone")
            self.assertEqual(order_bot.reply_for("01098765432", chat=1),
                             order_bot.MSG_ASK_COUNT)
            self.assertEqual(order_bot._order_get(1)["step"], "students")

    def test_bad_student_count_is_rejected_and_the_flow_continues(self):
        with _env():
            order_bot._order_start(2, "group")
            order_bot.reply_for("سارة", chat=2)
            order_bot.reply_for("01012345678", chat=2)
            for bad in ("0", "6", "عشرة", "99"):
                self.assertEqual(order_bot.reply_for(bad, chat=2), order_bot.MSG_BAD_COUNT, bad)
                self.assertEqual(order_bot._order_get(2)["step"], "students")
            self.assertEqual(order_bot.reply_for("٢", chat=2), order_bot.MSG_ASK_SUBJECT)
            self.assertEqual(order_bot._order_get(2)["data"]["students"], 2)

    def test_empty_name_is_rejected(self):
        with _env():
            order_bot._order_start(4, "group")
            self.assertEqual(order_bot.reply_for("   ", chat=4), order_bot.MSG_ASK_NAME)
            self.assertEqual(order_bot._order_get(4)["step"], "name")

    def test_cancel_clears_state(self):
        with _env():
            order_bot._order_start(9, "group")
            order_bot.reply_for("سارة", chat=9)
            self.assertEqual(order_bot.reply_for("/الغاء", chat=9), order_bot.MSG_CANCELLED)
            self.assertIsNone(order_bot._order_get(9))
            # اللي بعدها مش بيتحسب إجابة على سؤال قديم
            with mock.patch.object(order_bot, "_notify_owner", return_value=True):
                self.assertEqual(order_bot.reply_for("01012345678", chat=9),
                                 order_bot.MSG_QUESTION_ACK)

    def test_cancel_without_an_order(self):
        with _env():
            self.assertEqual(order_bot.reply_for("/cancel", chat=11),
                             order_bot.MSG_NOTHING_TO_CANCEL)

    def test_state_expires_after_twenty_minutes(self):
        with _env():
            order_bot._order_start(3, "group")
            order_bot._ORDERS["3"]["ts"] -= order_bot.ORDER_TTL_SECONDS + 1
            self.assertIsNone(order_bot._order_get(3))
            self.assertNotIn("3", order_bot._ORDERS)
            with mock.patch.object(order_bot, "_notify_owner", return_value=True):
                self.assertEqual(order_bot.reply_for("أحمد", chat=3),
                                 order_bot.MSG_QUESTION_ACK)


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


class TestTokenPrompt(unittest.TestCase):
    """لو التوكن مش موجود أو مش شكله صح، البوت نفسه بيطلبه ويحفظه."""

    GOOD = "123456789:" + "A" * 35

    def _env_file(self, body=None):
        fd, path = tempfile.mkstemp(suffix=".env")
        os.close(fd)
        if body is not None:
            with open(path, "w", encoding="utf-8") as f:
                f.write(body)
        self.addCleanup(lambda: os.path.exists(path) and os.unlink(path))
        return path

    def _token_lines(self, path):
        with open(path, encoding="utf-8") as f:
            return [ln for ln in f.read().splitlines()
                    if ln.strip().startswith("ORDER_BOT_TOKEN")]

    # ------------------------------------------------ الكتابة في ملف الإعدادات

    def test_existing_token_line_is_replaced_not_appended(self):
        path = self._env_file("# إعدادات\nORDER_BOT_TOKEN=old-token\nQUREO_TG_CHAT=777\n")
        order_bot._write_env_token(self.GOOD, path)
        with open(path, encoding="utf-8") as f:
            body = f.read()
        self.assertNotIn("old-token", body)
        self.assertEqual(body.count("ORDER_BOT_TOKEN="), 1)
        self.assertIn("ORDER_BOT_TOKEN=" + self.GOOD, body)
        # كل سطر تاني زي ما هو
        self.assertIn("# إعدادات", body)
        self.assertIn("QUREO_TG_CHAT=777", body)

    def test_duplicate_token_lines_collapse_to_one(self):
        path = self._env_file("ORDER_BOT_TOKEN=a\nQUREO_TG_CHAT=1\nORDER_BOT_TOKEN=b\n")
        order_bot._write_env_token(self.GOOD, path)
        self.assertEqual(len(self._token_lines(path)), 1)
        self.assertIn("ORDER_BOT_TOKEN=" + self.GOOD, self._token_lines(path)[0])

    def test_token_line_is_appended_when_the_file_has_none(self):
        path = self._env_file("QUREO_TG_CHAT=777\n")
        order_bot._write_env_token(self.GOOD, path)
        self.assertEqual(len(self._token_lines(path)), 1)
        with open(path, encoding="utf-8") as f:
            self.assertIn("QUREO_TG_CHAT=777", f.read())

    def test_file_is_created_when_absent_and_left_private(self):
        path = self._env_file(None)
        os.unlink(path)
        order_bot._write_env_token(self.GOOD, path)
        self.assertTrue(os.path.exists(path))
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        self.assertEqual(len(self._token_lines(path)), 1)

    # ------------------------------------------------ السؤال عند التشغيل

    def test_prompt_saves_the_pasted_token_and_sets_it(self):
        path = self._env_file("QUREO_TG_CHAT=777\n")
        buf = io.StringIO()
        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(order_bot, "_stdin_is_tty", return_value=True), \
                mock.patch.object(order_bot.getpass, "getpass", return_value=self.GOOD) as ask, \
                mock.patch.object(order_bot, "ENV_PATH", path), \
                redirect_stdout(buf):
            token = order_bot.ensure_token(path)
            in_env = os.environ.get("ORDER_BOT_TOKEN")
        self.assertEqual(token, self.GOOD)
        self.assertEqual(in_env, self.GOOD)
        self.assertEqual(len(self._token_lines(path)), 1)
        ask.assert_called()  # مش input(): اللي بيتكتب ميظهرش على الشاشة
        self.assertNotIn(self.GOOD, buf.getvalue())

    def test_wrong_shape_is_asked_again(self):
        path = self._env_file("")
        answers = ["not-a-token", "", self.GOOD]
        buf = io.StringIO()
        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(order_bot, "_stdin_is_tty", return_value=True), \
                mock.patch.object(order_bot.getpass, "getpass", side_effect=answers), \
                redirect_stdout(buf):
            token = order_bot.ensure_token(path)
        self.assertEqual(token, self.GOOD)
        self.assertEqual(len(self._token_lines(path)), 1)
        self.assertNotIn(self.GOOD, buf.getvalue())
        self.assertIn(order_bot.MSG_TOKEN_BAD, buf.getvalue())

    def test_giving_up_leaves_no_token(self):
        path = self._env_file("")
        buf = io.StringIO()
        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(order_bot, "_stdin_is_tty", return_value=True), \
                mock.patch.object(order_bot.getpass, "getpass", return_value="nope"), \
                redirect_stdout(buf):
            self.assertEqual(order_bot.ensure_token(path, tries=2), "")
        self.assertNotIn("ORDER_BOT_TOKEN", os.environ)
        self.assertIn(order_bot.MSG_TOKEN_GAVE_UP, buf.getvalue())

    def test_unwritable_file_is_reported_plainly(self):
        path = self._env_file("")
        buf = io.StringIO()
        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(order_bot, "_stdin_is_tty", return_value=True), \
                mock.patch.object(order_bot.getpass, "getpass", return_value=self.GOOD), \
                mock.patch.object(order_bot, "_write_env_token", side_effect=OSError("read-only")), \
                redirect_stdout(buf):
            self.assertEqual(order_bot.ensure_token(path), "")
        self.assertIn(order_bot.MSG_TOKEN_SAVE_FAILED, buf.getvalue())
        self.assertNotIn(self.GOOD, buf.getvalue())

    def test_platform_variables_win_over_the_env_file(self):
        """BOT_TOKEN و ADMIN_ID الأول، وبعدهم أسماء تيرمكس القديمة."""
        path = self._env_file("ORDER_BOT_TOKEN=old-file-token\nQUREO_TG_CHAT=111\n")
        with mock.patch.dict(os.environ, {"BOT_TOKEN": self.GOOD,
                                          "ADMIN_ID": "222",
                                          "ORDER_BOT_TOKEN": "old-env-token"},
                             clear=True), \
                mock.patch.object(order_bot, "ENV_PATH", path):
            self.assertEqual(order_bot._cfg(), (self.GOOD, "222"))
            # التوكن الجديد بيمنع السؤال خالص
            self.assertEqual(order_bot.ensure_token(path), self.GOOD)

    def test_admin_id_is_read_from_the_environment(self):
        with mock.patch.dict(os.environ, {"ADMIN_ID": "333"}, clear=True), \
                mock.patch.object(order_bot, "ENV_PATH", "/tmp/never.env"):
            self.assertEqual(order_bot._owner_id(), "333")

    def test_no_token_and_no_terminal_fails_loudly_without_prompting(self):
        """سيرفر من غير طرفية: مفيش سؤال، ومفيش تعليق — رسالة واضحة وخروج."""
        path = self._env_file("")
        buf = io.StringIO()
        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(order_bot, "ENV_PATH", path), \
                mock.patch.object(order_bot, "_stdin_is_tty", return_value=False), \
                mock.patch.object(order_bot.getpass, "getpass",
                                  side_effect=AssertionError("مفيش سؤال من غير طرفية")), \
                redirect_stdout(buf):
            self.assertEqual(order_bot.ensure_token(path), "")
            self.assertEqual(order_bot.main(), 1)
        self.assertIn(order_bot.MSG_TOKEN_NO_TTY, buf.getvalue())
        self.assertNotIn("ORDER_BOT_TOKEN", os.environ)

    def test_a_worker_with_platform_variables_starts_without_any_env_file(self):
        """Railway: BOT_TOKEN و ADMIN_ID من المتغيرات بس، ومفيش ملف إعدادات."""
        token = "123456789:" + "A" * 35
        buf = io.StringIO()
        with mock.patch.dict(os.environ, {"BOT_TOKEN": token, "ADMIN_ID": "777"},
                             clear=True), \
                mock.patch.object(order_bot, "ENV_PATH", "/tmp/never.env"), \
                mock.patch.object(order_bot, "_api", return_value={
                    "ok": True, "result": {"username": "BahthLabEgBot"}}), \
                mock.patch.object(order_bot, "register_commands", return_value=True), \
                mock.patch.object(order_bot.threading, "Thread"), \
                redirect_stdout(buf):
            self.assertEqual(order_bot.main(), 0, buf.getvalue())
        self.assertIn("order_bot شغال كـ @BahthLabEgBot", buf.getvalue())

    def test_valid_token_skips_the_prompt(self):
        with mock.patch.dict(os.environ, {"ORDER_BOT_TOKEN": self.GOOD}, clear=True), \
                mock.patch.object(order_bot.getpass, "getpass",
                                   side_effect=AssertionError("مش المفروض يسأل")):
            self.assertEqual(order_bot.ensure_token("/tmp/never.env"), self.GOOD)

    def test_token_shape_check(self):
        for good in (self.GOOD, "987654321:AAH-abc_123XYZabc_123XYZabc_123XYZab"):
            self.assertTrue(order_bot._valid_token(good), good)
        for bad in ("", "   ", "order-tok", "from-file", "123456789:",
                    ":AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", "123456789 AAAA"):
            self.assertFalse(order_bot._valid_token(bad), bad)


class TestStartupIdentity(unittest.TestCase):
    """البوت لازم يقول هو شغال كإيه، وميتسكتش لو التوكن غلط أو مفيش اتصال."""

    TOKEN = "123456789:" + "A" * 35

    def _getme(self, username="BahthLabEgBot"):
        return _FakeResponse(json.dumps(
            {"ok": True, "result": {"id": 1, "username": username,
                                     "first_name": "BahthLab"}}).encode())

    def _http_error(self, code):
        return order_bot.urllib.error.HTTPError(
            "https://api.telegram.org/bot" + self.TOKEN + "/getMe", code,
            "Unauthorized", None, io.BytesIO(b'{"ok":false}'))

    def _run_main(self, urlopen_side_effect):
        buf = io.StringIO()
        with mock.patch.dict(os.environ, {"ORDER_BOT_TOKEN": self.TOKEN,
                                          "QUREO_TG_CHAT": "777"}, clear=True), \
                mock.patch.object(order_bot.urllib.request, "urlopen",
                                  side_effect=urlopen_side_effect), \
                mock.patch.object(order_bot.threading, "Thread") as thread, \
                redirect_stdout(buf):
            code = order_bot.main()
        return code, buf.getvalue(), thread

    # ------------------------------------------------------ سطر الهوية

    def test_identity_line_shows_the_bot_username(self):
        urls = []

        def fake(url, timeout=None):
            urls.append(url)
            return self._getme()

        code, out, thread = self._run_main(fake)
        self.assertEqual(code, 0)
        self.assertIn("order_bot شغال كـ @BahthLabEgBot", out)
        self.assertTrue(any("/getMe" in u for u in urls), urls)
        self.assertNotIn(self.TOKEN, out)
        thread.assert_called_once()

    def test_identity_line_uses_the_real_username(self):
        code, out, _ = self._run_main(lambda url, timeout=None: self._getme("BahthLabEgBot"))
        self.assertEqual(code, 0)
        lines = out.strip().splitlines()
        self.assertEqual(lines[0], order_bot.MSG_BOT_RUNNING.format(
            username="@BahthLabEgBot"))
        # وبعده سطر مسار البيانات، عشان يبان أين بتتكتب الحالة
        self.assertEqual(lines[1], order_bot.MSG_DATA_PATH.format(
            path=order_bot.ORDER_STATE_PATH))

    # ------------------------------------------------------ توكن غلط عند البدء

    def test_rejected_token_on_startup_exits_nonzero(self):
        code, out, thread = self._run_main(lambda url, timeout=None: (_ for _ in ()).throw(self._http_error(401)))
        self.assertEqual(code, 1)
        self.assertIn(order_bot.MSG_BOT_WRONG_TOKEN, out)
        self.assertNotIn(self.TOKEN, out)
        self.assertNotIn("order_bot شغال", out)
        thread.assert_not_called()

    def test_telegram_ok_false_on_getme_exits_nonzero(self):
        payload = _FakeResponse(json.dumps(
            {"ok": False, "error_code": 404, "description": "Not Found"}).encode())
        code, out, thread = self._run_main(lambda url, timeout=None: payload)
        self.assertEqual(code, 1)
        self.assertIn(order_bot.MSG_BOT_WRONG_TOKEN, out)
        thread.assert_not_called()

    def test_no_connection_on_startup_exits_nonzero(self):
        code, out, thread = self._run_main(
            lambda url, timeout=None: (_ for _ in ()).throw(
                order_bot.urllib.error.URLError("name resolution failed")))
        self.assertEqual(code, 1)
        self.assertIn("مفيش اتصال", out)
        self.assertNotIn(self.TOKEN, out)
        self.assertNotIn("order_bot شغال", out)
        thread.assert_not_called()

    # ------------------------------------------------------ اللوب بعد البدء

    def test_loop_stops_on_a_revoked_token(self):
        buf = io.StringIO()
        calls = []

        def fake(url, timeout=None):
            calls.append(url)
            raise self._http_error(401)

        with mock.patch.dict(os.environ, {"ORDER_BOT_TOKEN": self.TOKEN}, clear=True), \
                mock.patch.object(order_bot.urllib.request, "urlopen", side_effect=fake), \
                mock.patch.object(order_bot.time, "sleep",
                                  side_effect=AssertionError("مش المفروض يفضل يحاول")), \
                redirect_stdout(buf):
            order_bot._loop()
        self.assertEqual(len(calls), 1, calls)
        self.assertIn(order_bot.MSG_BOT_WRONG_TOKEN, buf.getvalue())
        self.assertNotIn(self.TOKEN, buf.getvalue())

    def test_loop_stops_when_telegram_says_ok_false(self):
        payload = _FakeResponse(json.dumps(
            {"ok": False, "error_code": 401, "description": "Unauthorized"}).encode())
        buf = io.StringIO()
        with mock.patch.dict(os.environ, {"ORDER_BOT_TOKEN": self.TOKEN}, clear=True), \
                mock.patch.object(order_bot.urllib.request, "urlopen", return_value=payload), \
                mock.patch.object(order_bot.time, "sleep",
                                  side_effect=AssertionError("مش المفروض يفضل يحاول")), \
                redirect_stdout(buf):
            order_bot._loop()
        self.assertIn(order_bot.MSG_BOT_WRONG_TOKEN, buf.getvalue())

    def test_loop_keeps_retrying_on_a_network_error_and_says_it_once(self):
        buf = io.StringIO()
        calls = []

        def fake(url, timeout=None):
            calls.append(url)
            if len(calls) == 1:
                raise order_bot.urllib.error.URLError("network is down")
            raise KeyboardInterrupt

        with mock.patch.dict(os.environ, {"ORDER_BOT_TOKEN": self.TOKEN}, clear=True), \
                mock.patch.object(order_bot.urllib.request, "urlopen", side_effect=fake), \
                mock.patch.object(order_bot.time, "sleep") as sleep, \
                redirect_stdout(buf):
            with self.assertRaises(KeyboardInterrupt):
                order_bot._loop()
        self.assertEqual(len(calls), 2, calls)
        sleep.assert_called_with(5)
        out = buf.getvalue()
        self.assertEqual(out.count(order_bot.MSG_BOT_NETWORK.split("(")[0]), 1, out)
        self.assertIn("مفيش اتصال", out)

    def test_loop_says_when_another_copy_is_polling_the_same_token(self):
        """409 Conflict = نسختين على نفس التوكن: رسالة واضحة مرة واحدة."""
        buf = io.StringIO()
        calls = []

        def fake(url, timeout=None):
            calls.append(url)
            if len(calls) == 1:
                raise order_bot.urllib.error.HTTPError(url, 409, "Conflict", {}, None)
            raise KeyboardInterrupt

        with mock.patch.dict(os.environ, {"ORDER_BOT_TOKEN": self.TOKEN}, clear=True), \
                mock.patch.object(order_bot.urllib.request, "urlopen", side_effect=fake), \
                mock.patch.object(order_bot.time, "sleep") as sleep, \
                redirect_stdout(buf):
            with self.assertRaises(KeyboardInterrupt):
                order_bot._loop()
        out = buf.getvalue()
        self.assertEqual(out.count(order_bot.MSG_BOT_CONFLICT), 1, out)
        self.assertNotIn(order_bot.MSG_BOT_NETWORK.split("(")[0], out)
        self.assertEqual(sleep.call_args[0][0], 10)


class TestServicesAndButtons(unittest.TestCase):
    """خدمتين بزراير: الترحيب بالحرف، وكل زر بيسجّل خدمته وسعرها."""

    def setUp(self):
        order_bot._ORDERS.clear()
        self.addCleanup(order_bot._ORDERS.clear)

    def test_group_price_is_sixty_per_student(self):
        """الجماعي 60 للطالب: 2 = 120، 3 = 180، 4 = 240، 5 = 300."""
        self.assertEqual(order_bot.service_price("single"), "60")
        for n, total in ((2, "120"), (3, "180"), (4, "240"), (5, "300")):
            self.assertEqual(order_bot.service_price("group", n), total, n)
        self.assertEqual(order_bot.service_price("group", None), "120")

    def test_welcome_copy_is_verbatim(self):
        text = order_bot.welcome_text("منى")
        self.assertEqual(text, (
            "أهلاً بك\n"
            "مرحباً منى، يسعدنا وجودك معنا. اختر ما تحتاجه من الأزرار.\n\n"
            "اختر الخدمة المناسبة لطلب بحثك:\n\n"
            "1. بحث فردي — 60 جنيه\n"
            "2. بحث جماعي — 60 جنيه للطالب، من 2 لـ5 طلاب\n\n"
            "ملحوظة: البحث يتم عمله على جميع المواد الـ4.\n\n"
            "اضغط على زر \"طلب بحث جديد\" بالأسفل لإرسال بياناتك."))
        self.assertEqual(order_bot.BTN_SINGLE, "بحث فردي — 60 جنيه")
        self.assertEqual(order_bot.BTN_GROUP, "بحث جماعي — 60 جنيه للطالب")
        self.assertEqual(order_bot.welcome_buttons(), [
            [{"text": "بحث فردي — 60 جنيه", "callback_data": "svc:single"}],
            [{"text": "بحث جماعي — 60 جنيه للطالب", "callback_data": "svc:group"}],
        ])

    def test_welcome_uses_the_first_name_from_telegram(self):
        self.assertIn("مرحباً سارة،", order_bot.welcome_text("سارة أحمد علي"))
        # مفيش اسم: كلمة محايدة بدل ما الجملة تبقى مكسورة
        self.assertIn("مرحباً بك،", order_bot.welcome_text(""))

    def test_start_command_sends_the_buttons_through_the_loop(self):
        sent = []
        queue = [("/طلب", "sara", "سارة")]

        def fake_urlopen(url, timeout=None):
            if not queue:
                raise KeyboardInterrupt
            text, user, name = queue.pop(0)
            return _FakeResponse(json.dumps({"result": [{
                "update_id": 1,
                "message": {"chat": {"id": 77}, "text": text,
                            "from": {"username": user, "first_name": name}}}]}).encode())

        def fake_send(token, chat, text, buttons=None):
            sent.append((str(chat), text, buttons))

        with _env(), \
                mock.patch.object(order_bot.urllib.request, "urlopen", side_effect=fake_urlopen), \
                mock.patch.object(order_bot, "_send", side_effect=fake_send):
            try:
                order_bot._loop()
            except KeyboardInterrupt:
                pass
        self.assertEqual(len(sent), 1, sent)
        chat, text, buttons = sent[0]
        self.assertEqual(text, order_bot.welcome_text("سارة"))
        self.assertEqual(buttons, order_bot.welcome_buttons())

    def test_start_shows_the_welcome_and_both_buttons(self):
        with _env():
            for cmd in ("/start", "/طلب", "/order"):
                with self.subTest(cmd=cmd):
                    order_bot._ORDERS.clear()
                    out = order_bot.reply_for(cmd, chat=61, full_name="سارة أحمد")
                    self.assertEqual(out, order_bot.welcome_text("سارة أحمد"), cmd)
                    self.assertEqual(order_bot.buttons_for(cmd), order_bot.welcome_buttons(), cmd)

    def test_start_never_wipes_an_order_in_progress(self):
        with _env():
            order_bot._order_start(62, "group")
            order_bot.reply_for("منى", chat=62)
            before = dict(order_bot._order_get(62)["data"])
            self.assertEqual(order_bot.reply_for("/start", chat=62), order_bot.MSG_HINT)
            st = order_bot._order_get(62)
            self.assertIsNotNone(st, "الحالة لازم تفضل زي ما هي")
            self.assertEqual(st["step"], "phone")
            self.assertEqual(st["data"], before)

    def test_a_lost_student_gets_the_buttons_through_the_loop(self):
        """الطالب اللي تايه: التوجيه وزرارين الخدمة في نفس النداء."""
        sent = []
        queue = [("مش فاهم", 88), ("فين", 88)]

        def fake_urlopen(url, timeout=None):
            if not queue:
                raise KeyboardInterrupt
            text, chat = queue.pop(0)
            return _FakeResponse(json.dumps({"result": [{
                "update_id": 1,
                "message": {"chat": {"id": chat}, "text": text,
                            "from": {"username": "sara", "first_name": "سارة"}}}]}).encode())

        def fake_send(token, chat, text, buttons=None):
            sent.append((str(chat), text, buttons))

        with _env(), \
                mock.patch.object(order_bot.urllib.request, "urlopen", side_effect=fake_urlopen), \
                mock.patch.object(order_bot, "_send", side_effect=fake_send):
            try:
                order_bot._loop()
            except KeyboardInterrupt:
                pass
        self.assertEqual(len(sent), 2, sent)
        for chat, text, buttons in sent:
            self.assertEqual(text, order_bot.MSG_HINT)
            self.assertEqual(buttons, order_bot.welcome_buttons())
        # مفيش رابط ولا رقم تليفون في التوجيه ولا في الأزرار
        for _chat, text, buttons in sent:
            self.assertNotIn("http", text)
            for row in buttons:
                for btn in row:
                    self.assertNotIn("http", btn["text"])
                    self.assertNotIn(order_bot.VODAFONE_CASH_NUMBER, btn["text"])

    def test_unrelated_text_goes_to_the_owner_with_an_ack(self):
        with _env(), mock.patch.object(order_bot, "_notify_owner", return_value=True) as notify:
            self.assertEqual(order_bot.reply_for("فيه حاجة تانية؟", chat=63),
                             order_bot.MSG_QUESTION_ACK)
        self.assertEqual(notify.call_count, 1)

    def test_welcome_and_buttons_go_out_in_one_message(self):
        """مفيش رسالة فاضية: النص والزراير في نفس النداء."""
        payloads = []

        def fake_urlopen(req, timeout=None):
            payloads.append(json.loads(req.data.decode()))
            return _FakeResponse(b'{"ok":true}')

        with _env(), mock.patch.object(order_bot.urllib.request, "urlopen",
                                       side_effect=fake_urlopen):
            order_bot._send("tok", 70, order_bot.welcome_text("سارة"),
                            order_bot.welcome_buttons())
        self.assertEqual(len(payloads), 1, payloads)
        self.assertEqual(payloads[0]["text"], order_bot.welcome_text("سارة"))
        self.assertEqual(payloads[0]["reply_markup"]["inline_keyboard"],
                         order_bot.welcome_buttons())

    def test_empty_message_is_never_sent(self):
        calls = []
        with _env(), mock.patch.object(order_bot.urllib.request, "urlopen",
                                       side_effect=lambda *a, **k: calls.append(a)):
            order_bot._send("tok", 71, "")
            order_bot._send("tok", 71, "   ", order_bot.welcome_buttons())
        self.assertEqual(calls, [], "رسالة فاضية لازم تتحجب خالص")

    def test_start_sends_exactly_one_non_empty_message(self):
        sent = []
        queue = [("/start", "sara", "سارة")]

        def fake_urlopen(url, timeout=None):
            if not queue:
                raise KeyboardInterrupt
            text, user, name = queue.pop(0)
            return _FakeResponse(json.dumps({"result": [{
                "update_id": 1,
                "message": {"chat": {"id": 72}, "text": text,
                            "from": {"username": user, "first_name": name}}}]}).encode())

        def fake_send(token, chat, text, buttons=None):
            sent.append((text, buttons))

        with _env(), \
                mock.patch.object(order_bot.urllib.request, "urlopen", side_effect=fake_urlopen), \
                mock.patch.object(order_bot, "_send", side_effect=fake_send):
            try:
                order_bot._loop()
            except KeyboardInterrupt:
                pass
        self.assertEqual(len(sent), 1, sent)
        text, buttons = sent[0]
        self.assertTrue(text.strip(), "مفيش نص فاضي")
        self.assertEqual(text, order_bot.welcome_text("سارة"))
        self.assertEqual(buttons, order_bot.welcome_buttons())

    def test_help_pricing_and_about_answer_with_his_exact_text(self):
        with _env():
            self.assertEqual(order_bot.reply_for("/help", chat=81), (
                "البوت ده لاستقبال طلبات تنظيم البحث.\n"
                "ابعت /طلب، اختار الخدمة، وهنسألك اسمك ورقمك والمادة.\n"
                "لو عندك سؤال، ابعت رسالة وهنرد عليك."))
            self.assertEqual(order_bot.reply_for("/pricing", chat=81), (
                "الأسعار:\n"
                "• بحث فردي — 60 جنيه\n"
                "• بحث جماعي — 60 جنيه للطالب، من 2 لـ5 طلاب\n"
                "• الأسعار دي لكل المواد\n"
                "التسليم: من 2 لـ3 أيام."))
            self.assertEqual(order_bot.reply_for("/about", chat=81), (
                "BahthLab — منصة لتنظيم الأبحاث العلمية.\n"
                "بنسلّم بحث منظم بالمراجع، من 2 لـ3 أيام.\n"
                "الدفع فودافون كاش قبل بدء الشغل."))

    def test_help_pricing_about_have_no_phone_number(self):
        for text in (order_bot.MSG_HELP, order_bot.MSG_PRICING, order_bot.MSG_ABOUT):
            self.assertNotIn(order_bot.VODAFONE_CASH_NUMBER, text)
            self.assertNotIn("01", text, text)

    def test_unknown_commands_get_the_hint_and_questions_get_the_ack(self):
        with _env(), mock.patch.object(order_bot, "_notify_owner", return_value=True):
            for cmd in ("/site", "/stats", "/count", "/الموقع", "/start2"):
                self.assertEqual(order_bot.reply_for(cmd, chat=82), order_bot.MSG_HINT, cmd)
            self.assertEqual(order_bot.reply_for("فيه حاجة تانية؟", chat=82),
                             order_bot.MSG_QUESTION_ACK)

    def test_command_menu_is_registered_with_setmycommands(self):
        calls = []

        def fake_api(token, method, params=None, timeout=40):
            calls.append((method, params))
            return {"ok": True}

        with mock.patch.object(order_bot, "_api", side_effect=fake_api):
            self.assertTrue(order_bot.register_commands("tok"))
        self.assertEqual(len(calls), 1, calls)
        method, params = calls[0]
        self.assertEqual(method, "setMyCommands")
        sent = json.loads(params["commands"])
        self.assertEqual(sent, order_bot.BOT_COMMANDS)
        self.assertEqual([c["command"] for c in sent],
                         ["start", "طلب", "help", "pricing", "about"])
        self.assertEqual([c["description"] for c in sent],
                         ["بدء وحجز بحث جديد", "طلب بحث", "شرح طريقة الطلب والأسعار",
                          "الباقات ومدة التسليم", "معلومات عن المنصة والدفع"])

    def test_menu_falls_back_to_names_telegram_accepts(self):
        """تيليجرام بيرفض أسماء عربية: لازم المنيو مايفضلش فاضي."""
        calls = []

        def fake_api(token, method, params=None, timeout=40):
            calls.append(json.loads(params["commands"]))
            if len(calls) == 1:
                raise RuntimeError("Bad Request: command is invalid")
            return {"ok": True}

        with mock.patch.object(order_bot, "_api", side_effect=fake_api):
            self.assertTrue(order_bot.register_commands("tok"))
        self.assertEqual(len(calls), 2)
        self.assertIn("طلب", [c["command"] for c in calls[0]])
        self.assertEqual([c["command"] for c in calls[1]],
                         ["start", "help", "pricing", "about"])
        self.assertEqual([c["description"] for c in calls[1]],
                         ["بدء وحجز بحث جديد", "شرح طريقة الطلب والأسعار",
                          "الباقات ومدة التسليم", "معلومات عن المنصة والدفع"])

    def test_command_menu_failure_does_not_stop_the_bot(self):
        with mock.patch.object(order_bot, "_api", side_effect=RuntimeError("boom")):
            self.assertFalse(order_bot.register_commands("tok"))

    def test_each_button_starts_its_own_flow(self):
        cases = (("single", "60", "بحث فردي (طالب واحد)"),
                 ("group", "60", "بحث جماعي (من 2 إلى 5 طلاب)"))
        for service, price, label in cases:
            with self.subTest(service=service):
                order_bot._ORDERS.clear()
                sent = []
                with _env(), mock.patch.object(order_bot, "_api",
                                               side_effect=lambda *a, **k: {"ok": True}):
                    first = order_bot.handle_callback(
                        "tok", _press(99, service)["callback_query"],
                        send=lambda *a, **k: sent.append(a))
                self.assertEqual(first, order_bot.MSG_ASK_NAME)
                self.assertEqual(len(sent), 1, "لازم يتبعت سؤال الاسم مرة واحدة")
                st = order_bot._order_get(99)
                self.assertEqual(st["step"], "name")
                self.assertEqual(st["data"]["service"], service)
                self.assertEqual(st["data"]["price"], price)
                self.assertEqual(st["data"]["service_label"], label)

    def test_unknown_button_does_nothing(self):
        with _env(), mock.patch.object(order_bot, "_api", side_effect=lambda *a, **k: {"ok": True}):
            self.assertEqual(order_bot.handle_callback(
                "tok", {"id": "x", "data": "svc:other",
                        "message": {"chat": {"id": 5}}}), "")
        self.assertIsNone(order_bot._order_get(5))

    def test_individual_flow_asks_name_phone_subject_and_title_only(self):
        with _env(), mock.patch.object(order_bot, "_notify_owner", return_value=True) as notify:
            order_bot._order_start(31, "single")
            self.assertEqual(order_bot.reply_for("منى", chat=31), order_bot.MSG_ASK_PHONE)
            self.assertEqual(order_bot.reply_for("01012345678", chat=31),
                             order_bot.MSG_ASK_SUBJECT, "الفردي مش بيسأل عن عدد الطلاب")
            self.assertEqual(order_bot.reply_for("اللغة العربية", chat=31),
                             order_bot.MSG_ASK_TITLE)
            done = order_bot.reply_for("أثر القراءة على التحصيل", chat=31)
        self.assertIn("(اللغة العربية - 1 طلاب)", done, "الفردي بيتكتب فيه 1")
        self.assertIsNone(order_bot._order_get(31), "الطلب خلص: مفيش سؤال زيادة")
        msg = notify.call_args[0][0]
        self.assertIn("طلب بحث جديد — بحث فردي (60 جنيه)", msg)
        self.assertIn("عدد الطلاب: 1", msg)
        self.assertIn("المادة / الخدمة: اللغة العربية", msg)
        self.assertIn("اليوزر: مفيش يوزر", msg)
        self.assertIn("عنوان البحث: أثر القراءة على التحصيل", msg)
        self.assertIn("باقي الطلاب: مفيش", msg, "الفردي مابيسألش عن أسماء فريق")

    def test_a_short_title_is_asked_once_then_accepted(self):
        """عنوان قصير: سؤال تاني مرة واحدة، وبعدها بنمشي باللي اتكتب."""
        with _env(), mock.patch.object(order_bot, "_notify_owner", return_value=True):
            order_bot._order_start(51, "single")
            order_bot.reply_for("منى", chat=51)
            order_bot.reply_for("01012345678", chat=51)
            order_bot.reply_for("اللغة العربية", chat=51)
            self.assertEqual(order_bot.reply_for("؟", chat=51), order_bot.MSG_BAD_TITLE)
            self.assertEqual(order_bot._order_get(51)["step"], "title")
            self.assertIn("(اللغة العربية", order_bot.reply_for("؟", chat=51))

    def test_nonsense_team_names_never_trap_the_student(self):
        with _env(), mock.patch.object(order_bot, "_notify_owner", return_value=True) as notify:
            order_bot._order_start(52, "group")
            order_bot.reply_for("منى", chat=52)
            order_bot.reply_for("01012345678", chat=52)
            order_bot.reply_for("3", chat=52)
            order_bot.reply_for("اللغة العربية", chat=52)
            order_bot.reply_for("أثر القراءة على التحصيل", chat=52)
            self.assertEqual(order_bot.reply_for("،،", chat=52), order_bot.MSG_BAD_MATES)
            done = order_bot.reply_for("،،", chat=52)
        self.assertIn("وصلنا طلبك", done)
        self.assertIsNone(order_bot._order_get(52), "الطلب خلص رغم الكلام الغريب")
        msg = notify.call_args[0][0]
        self.assertIn("باقي الطلاب: ،،", msg)

    def test_the_group_flow_asks_for_the_other_names(self):
        with _env(), mock.patch.object(order_bot, "_notify_owner", return_value=True) as notify:
            order_bot._order_start(53, "group")
            order_bot.reply_for("منى", chat=53)
            order_bot.reply_for("01012345678", chat=53)
            order_bot.reply_for("3", chat=53)
            order_bot.reply_for("اللغة العربية", chat=53)
            self.assertEqual(order_bot.reply_for("أثر القراءة على التحصيل", chat=53),
                             order_bot.MSG_ASK_MATES.format(n=2))
            order_bot.reply_for("سارة علي، نور حسن", chat=53)
        msg = notify.call_args[0][0]
        self.assertIn("باقي الطلاب: سارة علي، نور حسن", msg)

    def test_group_flow_rejects_one_and_six(self):
        with _env():
            order_bot._order_start(41, "group")
            order_bot.reply_for("منى", chat=41)
            order_bot.reply_for("01012345678", chat=41)
            for bad in ("1", "6"):
                self.assertEqual(order_bot.reply_for(bad, chat=41), order_bot.MSG_BAD_COUNT, bad)
                self.assertEqual(order_bot._order_get(41)["step"], "students")
            self.assertEqual(order_bot.reply_for("2", chat=41), order_bot.MSG_ASK_SUBJECT)
            self.assertEqual(order_bot.reply_for("اللغة العربية", chat=41),
                             order_bot.MSG_ASK_TITLE)
            self.assertEqual(order_bot.reply_for("أثر القراءة على التحصيل", chat=41),
                             order_bot.MSG_ASK_MATES.format(n=1))
            with mock.patch.object(order_bot, "_notify_owner", return_value=True):
                self.assertIn("(اللغة العربية - 2 طلاب)",
                              order_bot.reply_for("سارة علي", chat=41))

    def test_thank_you_copy_is_verbatim(self):
        text = order_bot.thank_you({"service": "group", "price": "300",
                                    "name": "منى حسن", "phone": "01098765432",
                                    "students": 3, "subject": "اللغة العربية"})
        self.assertEqual(text, (
            "أهلاً منى حسن، وصلنا طلبك الخاص بـ (اللغة العربية - 3 طلاب).\n"
            "التكلفة: 300 جنيه\n"
            "مدة التسليم: من 2 لـ3 أيام\n"
            "طريقة الدفع: فودافون كاش على " + order_bot.VODAFONE_CASH_NUMBER + "\n\n"
            "لو مناسب، حوّل المبلغ كامل مقدم على فودافون كاش وابعت الموضوع — ونبدأ فوراً."))

    def test_thank_you_uses_the_price_of_the_chosen_service(self):
        single = order_bot.thank_you({"service": "single", "price": "60",
                                      "name": "أحمد", "phone": "01012345678",
                                      "students": 1, "subject": "اللغة العربية"})
        self.assertIn("التكلفة: 60 جنيه", single)
        self.assertIn("(اللغة العربية - 1 طلاب)", single)
        self.assertEqual(order_bot.MSG_DELIVERY_LINE, "مدة التسليم: من 2 لـ3 أيام")
        self.assertEqual(order_bot.MSG_PAYMENT_LINE,
                         "طريقة الدفع: فودافون كاش على " + order_bot.VODAFONE_CASH_NUMBER)
        self.assertTrue(order_bot.VODAFONE_CASH_NUMBER.isdigit())
        self.assertEqual(len(order_bot.VODAFONE_CASH_NUMBER), 11)
        # الرقم في order_bot.py وبس: التست مش بيكتب الرقم بنفسه
        import pathlib
        here = pathlib.Path(__file__).read_text(encoding="utf-8")
        self.assertNotIn(order_bot.VODAFONE_CASH_NUMBER, here)

    def test_payment_is_upfront_and_the_old_wording_is_gone(self):
        self.assertEqual(
            order_bot.MSG_DONE_TAIL,
            "لو مناسب، حوّل المبلغ كامل مقدم على فودافون كاش وابعت الموضوع — ونبدأ فوراً.")
        text = order_bot.thank_you({"service": "group", "price": "300", "name": "منى",
                                    "phone": "01012345678", "students": 3,
                                    "subject": "اللغة العربية"})
        self.assertIn(order_bot.MSG_DONE_TAIL, text)
        self.assertIn("كامل مقدم", text)
        self.assertNotIn("أو الدفعة", text)
        self.assertNotIn("لتأكيد الحجز", text)

    def test_thank_you_has_no_leftovers_from_the_old_text(self):
        text = order_bot.thank_you({"service": "group", "price": "300", "name": "منى",
                                    "phone": "01098765432", "students": 3,
                                    "subject": "اللغة العربية"})
        self.assertNotIn("البيانات المسجلة", text)
        self.assertNotIn("•", text)
        self.assertEqual(text.count("التكلفة:"), 1)

    def test_prompts_are_the_exact_wording(self):
        self.assertEqual(order_bot.MSG_ASK_NAME, "اكتب اسمك بالكامل:")
        self.assertEqual(order_bot.MSG_ASK_PHONE, "اكتب رقمك (واتساب) للتواصل:")
        self.assertEqual(order_bot.MSG_ASK_COUNT, "كم عدد الطلاب في البحث؟ (من 2 لـ5)")
        self.assertEqual(order_bot.MSG_ASK_SUBJECT, "ما هي المادة أو اسم المشروع؟")

    def test_order_message_carries_the_service_and_the_price(self):
        cases = (("single", "بحث فردي (طالب واحد)", "60", None),
                 ("group", "بحث جماعي (من 2 إلى 5 طلاب)", "180", "3"))
        for service, label, price, count in cases:
            with self.subTest(service=service):
                order_bot._ORDERS.clear()
                with _env(), mock.patch.object(order_bot, "_notify_owner",
                                               return_value=True) as notify:
                    order_bot._order_start(21, service)
                    order_bot.reply_for("منى", chat=21)
                    order_bot.reply_for("01012345678", chat=21)
                    if count:
                        order_bot.reply_for(count, chat=21)
                    order_bot.reply_for("اللغة العربية", chat=21)
                    order_bot.reply_for("أثر القراءة على التحصيل", chat=21)
                    if count:
                        order_bot.reply_for("سارة علي، نور حسن", chat=21)
                msg = notify.call_args[0][0]
                short = "بحث فردي" if service == "single" else "بحث جماعي"
                self.assertEqual(msg.splitlines()[0],
                                 "طلب بحث جديد — %s (%s جنيه)" % (short, price))
                self.assertIn("الاسم: منى", msg)
                self.assertIn("الرقم: 01012345678", msg)
                self.assertIn("عدد الطلاب: " + (count or "1"), msg)
                self.assertIn("المادة / الخدمة: اللغة العربية", msg)
                self.assertIn("اليوزر: مفيش يوزر", msg)
                self.assertIn("الشات: 21", msg)
                self.assertRegex(msg, r"الوقت: \d{4}-\d{2}-\d{2} \d{2}:\d{2}")
                self.assertNotIn("📥", msg, "الشكل القديم اتشال")


class TestAutoReplies(unittest.TestCase):
    """أسئلة الطلاب المتكررة بتاخد رد قصير، والطلب الشغال بياخد الرسالة كإجابة."""

    def setUp(self):
        order_bot._ORDERS.clear()
        self.addCleanup(order_bot._ORDERS.clear)

    def _ask(self, text, chat=100):
        with _env():
            return order_bot.reply_for(text, chat=chat)

    def test_price_questions(self):
        for q in ("بكام؟", "السعر كام", "سعر البحث", "كام", "بكام البحث"):
            self.assertEqual(self._ask(q), order_bot.MSG_AUTO_PRICE, q)
        self.assertIn("60", order_bot.MSG_AUTO_PRICE)
        self.assertIn("60 جنيه للطالب", order_bot.MSG_AUTO_PRICE)
        self.assertIn("كل المواد", order_bot.MSG_AUTO_PRICE)

    def test_duration_questions(self):
        for q in ("كام يوم", "المدة قد ايه", "امتى هيتسلم", "التسليم امتى", "هيتسلم امتى"):
            self.assertEqual(self._ask(q), order_bot.MSG_AUTO_DURATION, q)
        self.assertIn("2 لـ3 أيام", order_bot.MSG_AUTO_DURATION)

    def test_payment_questions(self):
        for q in ("الدفع ازاي", "ادفع ازاي", "فودافون ولا كاش", "كاش؟"):
            self.assertEqual(self._ask(q), order_bot.MSG_AUTO_PAYMENT, q)
        self.assertEqual(order_bot.MSG_AUTO_PAYMENT.count(order_bot.VODAFONE_CASH_NUMBER), 1)
        self.assertIn("فودافون كاش على", order_bot.MSG_AUTO_PAYMENT)

    def test_how_to_order_questions(self):
        for q in ("ازاي اطلب", "اطلب ازاي", "عايز بحث", "محتاج بحث"):
            self.assertEqual(self._ask(q), order_bot.MSG_AUTO_HOWTO, q)
        self.assertIn("/طلب", order_bot.MSG_AUTO_HOWTO)

    def test_order_intent_phrasings_answer_the_ordering_line(self):
        """«عايز اعمل بحث» زي «عايز بحث»: النية مش العبارة الحرفية."""
        for q in ("عايز اعمل بحث", "محتاج اعمل بحث", "عايزه اعمل بحث",
                  "ابدا بحث", "عايز اعمل بحث جديد", "محتاج نعمل بحث"):
            self.assertEqual(self._ask(q), order_bot.MSG_AUTO_HOWTO, q)

    def test_order_intent_keeps_the_longest_match_rule(self):
        """«جماعي» أضعف من نية الطلب، لكن «كام طالب» أقوى منها."""
        self.assertEqual(self._ask("عايز اعمل بحث جماعي"), order_bot.MSG_AUTO_HOWTO)
        self.assertEqual(self._ask("عايز اعمل بحث كام طالب"),
                         order_bot.MSG_AUTO_TEAM)

    def test_the_owner_gets_no_notice_about_his_own_message(self):
        """رسالة صاحب المشروع نفسه: توجيه، ومن غير إشعار لنفسه."""
        with _env(), mock.patch.object(order_bot, "_notify_owner", return_value=True) as notify:
            for q in ("عايز اعمل حاجة غريبة", "فيه خصم؟", "كلام مش مفهوم خالص"):
                self.assertEqual(order_bot.reply_for(q, chat=int(OWNER_CHAT)), order_bot.MSG_HINT, q)
        self.assertEqual(notify.call_count, 0, "مفيش إشعار لصاحب المشروع عن رسالته")

    def test_a_student_message_still_notifies_the_owner(self):
        with _env(), mock.patch.object(order_bot, "_notify_owner", return_value=True) as notify:
            self.assertEqual(order_bot.reply_for("كلام مش مفهوم خالص", chat=100),
                             order_bot.MSG_QUESTION_ACK)
        self.assertEqual(notify.call_count, 1)

    def test_a_confused_student_gets_buttons_not_just_text(self):
        """الطالب الضايع بيدوس بدل ما يكتب: التوجيه ومعاه زرارين الخدمة."""
        for q in ("فين", "ادوس فين", "اعمل ايه", "اعمل اي", "مش فاهم",
                  "مش فاهمه", "ازاي", "ازاى", "مساعده", "مساعدة", "help", "؟"):
            self.assertEqual(self._ask(q), order_bot.MSG_HINT, q)
            self.assertEqual(order_bot.buttons_for(q, order_bot.MSG_HINT),
                             order_bot.welcome_buttons(), q)

    def test_the_hint_and_the_ordering_answer_carry_the_buttons(self):
        self.assertEqual(self._ask("عايز اعمل بحث"), order_bot.MSG_AUTO_HOWTO)
        for q in ("عايز اعمل بحث", "ازاي اطلب", "", "/site"):
            out = self._ask(q)
            self.assertIn(out, (order_bot.MSG_AUTO_HOWTO, order_bot.MSG_HINT), q)
            self.assertEqual(order_bot.buttons_for(q, out), order_bot.welcome_buttons(), q)

    def test_a_real_answer_does_not_get_the_order_buttons(self):
        """سؤال ليه إجابة بياخد إجابته بس: مفيش أزرار مبعوترة معاه."""
        for q, expected in (("بكام", order_bot.MSG_AUTO_PRICE),
                            ("كام يوم التسليم", order_bot.MSG_AUTO_DURATION),
                            ("المواد", order_bot.MSG_AUTO_SUBJECTS)):
            self.assertEqual(self._ask(q), expected, q)
            self.assertIsNone(order_bot.buttons_for(q, expected), q)

    def test_a_lost_student_mid_order_does_not_get_buttons(self):
        """وجوه الطلب مفيش أزرار: الطلب الشغال مبيتقطعش."""
        with _env():
            order_bot._order_start(410, "group")
            out = order_bot.reply_for("مش فاهم", chat=410)
            self.assertEqual(out, order_bot.MSG_ASK_PHONE)
            self.assertIsNone(order_bot.buttons_for("مش فاهم", out, 410))
            self.assertEqual(order_bot._order_get(410)["step"], "phone")

    def test_service_questions(self):
        for q in ("بتعملوا ايه", "الخدمة ايه", "بتنظموا ايه"):
            self.assertEqual(self._ask(q), order_bot.MSG_AUTO_SERVICE, q)

    def test_his_two_misses_now_answer(self):
        self.assertEqual(self._ask("انت بتعمل ايه"), order_bot.MSG_AUTO_SERVICE)
        self.assertEqual(self._ask("الرقم"), order_bot.MSG_AUTO_PAYMENT)

    def test_subjects_questions(self):
        for q in ("المواد", "كام مادة", "كل المواد", "المواد الاربعة", "مادة"):
            self.assertEqual(self._ask(q), order_bot.MSG_AUTO_SUBJECTS, q)
        self.assertIn("كل المواد", order_bot.MSG_AUTO_SUBJECTS)

    def test_team_size_questions(self):
        for q in ("كام طالب", "جماعي ولا فردي", "المجموعة", "عدد الطلاب", "فريق"):
            self.assertEqual(self._ask(q), order_bot.MSG_AUTO_TEAM, q)
        self.assertIn("60", order_bot.MSG_AUTO_TEAM)
        self.assertIn("60 جنيه للطالب", order_bot.MSG_AUTO_TEAM)

    def test_references_questions(self):
        for q in ("المراجع", "عندكم مراجع؟", "المصادر", "مصادر", "مرجع"):
            self.assertEqual(self._ask(q), order_bot.MSG_AUTO_REFS, q)

    def test_delivery_format_questions(self):
        for q in ("شكل البحث ايه", "الملف", "PDF ولا وورد", "التسليم فين",
                  "بيوصل ازاي"):
            self.assertEqual(self._ask(q), order_bot.MSG_AUTO_FORMAT, q)
        self.assertIn("PDF", order_bot.MSG_AUTO_FORMAT)

    def test_level_questions(self):
        for q in ("بكالوريا", "ثانوي", "جامعة", "الصف", "اعدادي", "بتشتغلوا لاي صف"):
            self.assertEqual(self._ask(q), order_bot.MSG_AUTO_LEVEL, q)

    def test_no_business_policy_is_invented(self):
        """مفيش وعود بمراجعة أو استرداد أو خصم أو ضمان أو مدة غير 2-3 أيام."""
        forbidden = ("استرداد", "استرجاع", "ضمان", "خصم", "مجانا", "مجانًا",
                     "تعديلات", "مراجعة مجانية", "فلوسك")
        replies = [reply for _n, _w, reply in order_bot.AUTO_REPLIES if reply]
        for reply in replies:
            for word in forbidden:
                self.assertNotIn(word, reply, reply)
            for line in reply.split("\n"):
                if "أيام" in line or "يوم" in line:
                    self.assertEqual(reply, order_bot.MSG_AUTO_DURATION, reply)

    def test_only_the_payment_answer_carries_the_number(self):
        for name, _w, reply in order_bot.AUTO_REPLIES:
            if not reply:
                continue  # مجموعة التحية ردها الترحيب نفسه
            if name == "payment":
                self.assertEqual(reply.count(order_bot.VODAFONE_CASH_NUMBER), 1)
            else:
                self.assertNotIn(order_bot.VODAFONE_CASH_NUMBER, reply, name)
        # رسالة الشكر فيها سطر الدفع (اتوافق عليه قبل كده)، ومفيش حاجة تانية
        thank = order_bot.thank_you({"service": "single", "price": "60", "name": "أ",
                                     "phone": "01012345678", "students": 1,
                                     "subject": "اللغة العربية"})
        self.assertEqual(thank.count(order_bot.VODAFONE_CASH_NUMBER), 1)

    def test_a_short_keyword_does_not_match_inside_another_word(self):
        """«صف» مش جوه «وصف»: الرسالة بتروح لصاحب المشروع كسؤال، مش لرد المستوى."""
        with mock.patch.object(order_bot, "_notify_owner", return_value=True) as notify:
            for q in ("وصف طويل", "صفقة"):
                self.assertEqual(self._ask(q), order_bot.MSG_QUESTION_ACK, q)
        self.assertEqual(notify.call_count, 2)

    def test_common_spelling_variants_still_match(self):
        # ة/ه و أ/ا و ى/ي
        self.assertEqual(self._ask("الخدمه ايه"), order_bot.MSG_AUTO_SERVICE)
        self.assertEqual(self._ask("بتعملوا إيه"), order_bot.MSG_AUTO_SERVICE)
        self.assertEqual(self._ask("إزاي أطلب"), order_bot.MSG_AUTO_HOWTO)
        self.assertEqual(self._ask("كام يوم التسليم"), order_bot.MSG_AUTO_DURATION)

    def test_only_one_group_answers(self):
        """«كام يوم» تغلب «كام»: رد واحد بس ومفيش تركيب ردود."""
        out = self._ask("بكام وكام يوم التسليم")
        self.assertEqual(out, order_bot.MSG_AUTO_DURATION)
        self.assertNotIn("60", out)

    def test_commands_still_win_over_keywords(self):
        with _env():
            self.assertEqual(order_bot.reply_for("/help", chat=101), order_bot.MSG_HELP)
            self.assertEqual(order_bot.reply_for("/pricing", chat=101), order_bot.MSG_PRICING)
            self.assertEqual(order_bot.reply_for("/start", chat=101),
                             order_bot.welcome_text(""))

    def test_mid_order_a_question_is_an_answer_not_a_keyword(self):
        with _env():
            order_bot._order_start(102, "group")
            # «بكام» هنا اسم الطالب، مش سؤال سعر
            self.assertEqual(order_bot.reply_for("بكام", chat=102), order_bot.MSG_ASK_PHONE)
            self.assertEqual(order_bot._order_get(102)["data"]["name"], "بكام")
            # وبعد كده كمان الرسايل بتتحسب إجابات
            order_bot.reply_for("01012345678", chat=102)
            self.assertEqual(order_bot._order_get(102)["step"], "students")
            self.assertEqual(order_bot.reply_for("كام يوم", chat=102), order_bot.MSG_BAD_COUNT)

    def test_unknown_question_goes_to_the_owner_and_gets_an_ack(self):
        with mock.patch.object(order_bot, "_notify_owner", return_value=True) as notify:
            out = self._ask("ينفع تستلموا البحث يوم الجمعة؟")
        self.assertEqual(out, order_bot.MSG_QUESTION_ACK)
        self.assertEqual(notify.call_count, 1)
        notice = notify.call_args[0][0]
        self.assertIn("❓ سؤال من طالب (مش طلب)", notice)
        self.assertIn("السؤال: ينفع تستلموا البحث يوم الجمعة؟", notice)
        self.assertIn("الشات: 100", notice)
        self.assertIn("اليوزر: مفيش يوزر", notice)

    def test_question_notice_carries_the_sender_identity(self):
        with mock.patch.object(order_bot, "_notify_owner", return_value=True) as notify:
            with _env():
                order_bot.reply_for("فيه خصم للفريق؟", chat=200,
                                    username="sara", full_name="سارة أحمد")
        notice = notify.call_args[0][0]
        self.assertIn("السؤال: فيه خصم للفريق؟", notice)
        self.assertIn("الاسم: سارة أحمد", notice)
        self.assertIn("اليوزر: @sara", notice)
        self.assertIn("الشات: 200", notice)

    def test_policy_questions_route_to_the_owner_not_to_a_made_up_answer(self):
        for q in ("ينفع تعدلوا بعد التسليم؟", "فيه استرداد للفلوس؟",
                  "بتدوا ضمان؟", "فيه خصم؟", "ممكن تأجيل التسليم؟"):
            with mock.patch.object(order_bot, "_notify_owner", return_value=True) as notify:
                self.assertEqual(self._ask(q), order_bot.MSG_QUESTION_ACK, q)
            self.assertEqual(notify.call_count, 1, q)

    def test_noise_and_unknown_commands_still_get_the_hint(self):
        with mock.patch.object(order_bot, "_notify_owner", return_value=True) as notify:
            for q in ("", "   ", "؟؟", "!!", "🙂", "/site", "/stats"):
                self.assertEqual(self._ask(q), order_bot.MSG_HINT, q)
        self.assertEqual(notify.call_count, 0, "التوجيه من غير إزعاج")


class TestGreetings(unittest.TestCase):
    """التحية بترد بالترحيب، ومش بتزعج صاحب المشروع."""

    def setUp(self):
        order_bot._ORDERS.clear()
        self.addCleanup(order_bot._ORDERS.clear)

    def test_greetings_answer_with_the_welcome(self):
        with _env(), mock.patch.object(order_bot, "_notify_owner", return_value=True) as notify:
            for q in ("السلام عليكم", "سلام عليكم", "اهلا", "أهلا", "هاي", "hi",
                      "hello", "صباح الخير", "مساء الخير", "ازيك", "إزيك", "عامل ايه"):
                self.assertEqual(order_bot.reply_for(q, chat=300, full_name="سارة أحمد"),
                                 order_bot.welcome_text("سارة أحمد"), q)
        self.assertEqual(notify.call_count, 0, "التحية مش سؤال: مفيش إشعار")

    def test_greetings_carry_the_service_buttons(self):
        for q in ("السلام عليكم", "hi"):
            self.assertEqual(order_bot.buttons_for(q), order_bot.welcome_buttons(), q)

    def test_a_greeting_mid_order_is_an_answer(self):
        with _env():
            order_bot._order_start(301, "group")
            self.assertEqual(order_bot.reply_for("السلام عليكم", chat=301),
                             order_bot.MSG_ASK_PHONE)
            self.assertEqual(order_bot._order_get(301)["data"]["name"], "السلام عليكم")


class TestAdminButtons(unittest.TestCase):
    """أزرار الإدارة تحت إشعار الطلب: لصاحب المشروع بس، ومرة واحدة."""

    OWNER = "777"

    def setUp(self):
        order_bot._ORDERS.clear()
        order_bot._ORDER_STATES.clear()
        order_bot._ORDER_COUNTER[0] = 0
        self.addCleanup(order_bot._ORDER_STATES.clear)
        self.cfg = mock.patch.object(order_bot, "_cfg", return_value=("tok", self.OWNER))
        self.cfg.start()
        self.addCleanup(self.cfg.stop)
        # تأكيد التحويل بينشئ مهمة بحث حقيقية؛ هنا مش بنقيس ده.
        paper = mock.patch.object(order_bot, "_create_paper_for_order",
                                  return_value=("started", ""), create=True)
        paper.start()
        self.addCleanup(paper.stop)

    def _order(self, chat="555"):
        with _env(), mock.patch.object(order_bot, "_notify_owner", return_value=True) as notify:
            order_bot._order_start(chat, "single")
            order_bot.reply_for("منى", chat=chat)
            order_bot.reply_for("01012345678", chat=chat)
            order_bot.reply_for("اللغة العربية", chat=chat)
            order_bot.reply_for("أثر القراءة على التحصيل", chat=chat)
        order_id = list(order_bot._ORDER_STATES)[-1]
        return order_id, notify

    def _press(self, order_id, action, sender=None):
        sent = []
        cb = {"id": "cb1", "data": "adm:%s:%s" % (action, order_id),
              "from": {"id": int(sender or self.OWNER)},
              "message": {"chat": {"id": int(self.OWNER)}}}
        with mock.patch.object(order_bot, "_api", return_value={"ok": True}):
            result = order_bot.handle_callback("tok", cb,
                                               send=lambda *a, **k: sent.append(a))
        return result, sent

    def test_notification_carries_the_three_admin_buttons(self):
        order_id, notify = self._order()
        buttons = notify.call_args[0][1]
        labels = [row[0]["text"] for row in buttons]
        self.assertEqual(labels, ["تأكيد التحويل", "رفض التحويل", "تم التسليم"])
        for row in buttons:
            self.assertEqual(row[0]["callback_data"].split(":")[2], order_id)

    def test_only_the_owner_can_act(self):
        order_id, _ = self._order()
        result, sent = self._press(order_id, "paid", sender="999")
        self.assertEqual(result, "")
        self.assertEqual(sent, [])
        self.assertEqual(order_bot._ORDER_STATES[order_id]["state"], "new")

    def test_confirm_sends_exactly_one_student_message(self):
        order_id, _ = self._order()
        result, sent = self._press(order_id, "paid")
        self.assertEqual(result, "paid")
        self.assertEqual(len(sent), 2, sent)  # الطالب + تأكيد لصاحب المشروع
        student = [c for c in sent if str(c[1]) == "555"]
        self.assertEqual(len(student), 1)
        self.assertEqual(student[0][2], order_bot.MSG_STUDENT_PAID)
        self.assertEqual(order_bot._ORDER_STATES[order_id]["state"], "paid")

    def test_reject_sends_the_rejection_once(self):
        order_id, _ = self._order()
        result, sent = self._press(order_id, "rejected")
        self.assertEqual(result, "rejected")
        student = [c for c in sent if str(c[1]) == "555"]
        self.assertEqual(len(student), 1)
        self.assertEqual(student[0][2], order_bot.MSG_STUDENT_REJECTED)

    def test_repeat_press_is_a_no_op(self):
        order_id, _ = self._order()
        self._press(order_id, "paid")
        result, sent = self._press(order_id, "paid")
        self.assertEqual(result, "")
        self.assertEqual(sent, [], "الضغطة التانية مبعتناش حاجة تاني")
        self.assertEqual(order_bot._ORDER_STATES[order_id]["state"], "paid")

    def test_delivered_closes_the_order_and_cannot_go_backwards(self):
        order_id, _ = self._order()
        self._press(order_id, "paid")
        result, sent = self._press(order_id, "delivered")
        self.assertEqual(result, "delivered")
        student = [c for c in sent if str(c[1]) == "555"]
        self.assertEqual(len(student), 1, sent)
        self.assertEqual(student[0][2], order_bot.MSG_STUDENT_DELIVERED)
        owner = [c for c in sent if str(c[1]) == self.OWNER]
        self.assertEqual(len(owner), 1)
        self.assertIn("اتقفل", owner[0][2])
        self.assertEqual(order_bot._ORDER_STATES[order_id]["state"], "delivered")
        # مفيش رجوع: مرفوض بعد التسليم أو دفع تاني
        for action in ("paid", "rejected", "delivered"):
            result, sent = self._press(order_id, action)
            self.assertEqual(result, "", action)
            self.assertEqual(sent, [], action)

    def test_order_state_survives_a_restart(self):
        path = os.path.join(tempfile.mkdtemp(), "state.json")
        with mock.patch.object(order_bot, "ORDER_STATE_PATH", path):
            order_id, _ = self._order()
            self._press(order_id, "paid")
            self.assertTrue(os.path.exists(path))
            saved = json.load(open(path, encoding="utf-8"))
            self.assertEqual(saved[order_id]["state"], "paid")

            # إعادة تشغيل: بنمسح اللي في الذاكرة ونحمّل من نفس الملف
            order_bot._ORDER_STATES.clear()
            order_bot._ORDER_COUNTER[0] = 0
            self.assertEqual(order_bot.load_order_states(path), 1)
            self.assertEqual(order_bot._ORDER_STATES[order_id]["state"], "paid")

            # الضغطة المتكررة بعد إعادة التشغيل لسه مبيعملش حاجة
            result, sent = self._press(order_id, "paid")
            self.assertEqual(result, "")
            self.assertEqual(sent, [])

            # والأوردر الجديد بياخد رقم جديد مش مكرر
            self.assertNotEqual(order_bot._new_order_id(), order_id)

    def test_a_corrupt_state_file_does_not_stop_the_bot(self):
        path = os.path.join(tempfile.mkdtemp(), "state.json")
        with open(path, "w", encoding="utf-8") as f:
            f.write("{ مش JSON خالص")
        with mock.patch.object(order_bot, "ORDER_STATE_PATH", path):
            order_bot._ORDER_STATES.clear()
            self.assertEqual(order_bot.load_order_states(path), 0)
            self.assertEqual(order_bot._ORDER_STATES, {})
            # ولسه بيقدر يسجل ويحفظ عادي
            order_bot._ORDER_STATES["ORD-0007"] = {"state": "new", "chat": "5", "ts": 0}
            self.assertTrue(order_bot.save_order_states(path))

    def test_delivery_message_is_exact(self):
        self.assertEqual(order_bot.MSG_STUDENT_DELIVERED, "تم تسليم بحثك، بالتوفيق.")

    def test_unknown_order_id_is_refused(self):
        result, sent = self._press("ORD-9999", "paid")
        self.assertEqual(result, "")
        self.assertEqual(sent, [])

    def _boot(self, admin):
        """تشغيل main() بآي دي إدارة معيّن، من غير أي شبكة."""
        token = "123456789:" + "A" * 35
        buf = io.StringIO()
        with mock.patch.dict(os.environ, {"ORDER_BOT_TOKEN": token,
                                          "QUREO_TG_CHAT": admin}, clear=True), \
                mock.patch.object(order_bot, "_cfg", return_value=(token, admin)), \
                mock.patch.object(order_bot, "_api", return_value={
                    "ok": True, "result": {"username": "BahthLabEgBot"}}), \
                mock.patch.object(order_bot, "register_commands", return_value=True), \
                mock.patch.object(order_bot.threading, "Thread"), \
                redirect_stdout(buf):
            code = order_bot.main()
        return code, buf.getvalue()

    def test_startup_fails_loudly_without_the_owner_chat(self):
        code, out = self._boot("")
        self.assertEqual(code, 1)
        self.assertIn(order_bot.MSG_NO_OWNER_CHAT, out)
        self.assertIn("ADMIN_ID", order_bot.MSG_NO_OWNER_CHAT)

    def test_startup_refuses_a_non_numeric_admin_id(self):
        for bad in ("abc", "sara", "77 7"):
            code, out = self._boot(bad)
            self.assertEqual(code, 1, bad)
            self.assertIn(order_bot.MSG_BAD_ADMIN_ID, out, bad)

    def test_startup_refuses_the_bots_own_id_as_admin(self):
        code, out = self._boot("123456789")  # آي دي البوت من التوكن
        self.assertEqual(code, 1)
        self.assertIn(order_bot.MSG_BAD_ADMIN_ID, out)

    def test_startup_accepts_the_real_owner_id(self):
        code, out = self._boot("777")
        self.assertEqual(code, 0, out)
        self.assertIn("order_bot شغال كـ @BahthLabEgBot", out)


class TestNoLinksAnywhere(unittest.TestCase):
    """قاعدة صاحب المشروع: البوت مبيخرجش منه أي رابط لأي حد، في أي رسالة."""

    MARKERS = ("http", "ngrok", "www.", ".com", ".org", ".net", ".io", ".dev",
               ".app", ".site", ".xyz", "bit.ly")

    def _all_texts(self):
        texts = []
        for name in dir(order_bot):
            if name.startswith("MSG_") and isinstance(getattr(order_bot, name), str):
                texts.append(getattr(order_bot, name))
        data = {"service": "group", "price": "300", "name": "منى حسن",
                "phone": "01012345678", "students": 3, "subject": "اللغة العربية"}
        texts += [
            order_bot.welcome_text("منى"),
            order_bot.thank_you(data),
            order_bot._order_text(555, data, username="s2", full_name="منى حسن"),
            order_bot._order_text(555, data, username="", full_name=""),
            order_bot.MSG_BOT_RUNNING.format(username="@BahthLabEgBot"),
        ]
        hostile = ("HTTPSConnectionPool(host='api.telegram.org', port=443): Max retries "
                   "exceeded with url: /bot123/getMe https://abc.ngrok.io/x www.site.com")
        for msg in (order_bot.MSG_BOT_NETWORK, order_bot.MSG_BOT_NO_CONNECTION):
            texts.append(msg.format(reason=order_bot._safe_reason(
                Exception(hostile), "123")))
        order_bot._ORDERS.clear()
        for cmd in ("/start", "/طلب", "/order", "/help", "/pricing", "/about",
                    "/الغاء", "/cancel", "/site", "/stats", "السلام عليكم", ""):
            texts.append(order_bot.reply_for(cmd, chat=90, full_name="سارة"))
        order_bot._ORDERS.clear()
        return texts

    def test_no_reply_contains_a_link_or_a_domain(self):
        for text in self._all_texts():
            low = str(text).lower()
            for marker in self.MARKERS:
                self.assertNotIn(marker, low, "رابط في رسالة: " + str(text)[:120])

    def test_error_reasons_are_scrubbed(self):
        hostile = ("HTTPSConnectionPool(host='api.telegram.org', port=443): url: "
                   "/botSECRET/getMe https://abc.ngrok.io/x")
        reason = order_bot._safe_reason(order_bot.urllib.error.URLError(hostile), "SECRET")
        self.assertNotIn("http", reason.lower())
        self.assertNotIn("telegram.org", reason)
        self.assertNotIn("ngrok", reason)
        self.assertNotIn("SECRET", reason)


class TestOrderBotLeaksNothing(unittest.TestCase):
    def setUp(self):
        order_bot._ORDERS.clear()
        self.addCleanup(order_bot._ORDERS.clear)

    def test_has_no_admin_surface(self):
        for name in ("_site_url", "_stats", "_welcome", "_help", "_allowed_chats"):
            self.assertFalse(hasattr(order_bot, name), name)

    def test_admin_commands_get_only_the_order_hint(self):
        with _env():
            for cmd in ("/site", "/stats", "/count", "/الموقع"):
                out = order_bot.reply_for(cmd, chat=42)
                self.assertEqual(out, order_bot.MSG_HINT, cmd)
                self.assertNotIn("http", out)
                self.assertNotIn("ngrok", out)

    def test_plain_text_from_a_stranger_gets_no_site_details(self):
        with _env(), mock.patch.object(order_bot, "_notify_owner", return_value=True):
            out = order_bot.reply_for("فيه حاجة تانية؟", chat=43)
        self.assertEqual(out, order_bot.MSG_QUESTION_ACK)
        self.assertNotIn("http", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
