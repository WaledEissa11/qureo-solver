# -*- coding: utf-8 -*-
"""مدخل واحد: البوت افتراضيًا، والموقع لما QUREO_ROLE=web."""
import os
import unittest
from unittest import mock

import start


class TestRoleSelection(unittest.TestCase):

    def test_bot_is_the_default(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(start._role(), "bot")

    def test_web_role_is_read(self):
        with mock.patch.dict(os.environ, {"QUREO_ROLE": "web"}, clear=True):
            self.assertEqual(start._role(), "web")

    def test_the_role_is_case_insensitive(self):
        with mock.patch.dict(os.environ, {"QUREO_ROLE": " WEB "}, clear=True):
            self.assertEqual(start._role(), "web")

    def test_bot_role_runs_the_order_bot(self):
        with mock.patch.dict(os.environ, {"QUREO_ROLE": "bot"}, clear=True), \
                mock.patch("order_bot.main", return_value=1) as m:
            self.assertEqual(start.main(), 1)
            m.assert_called_once()

    def test_web_role_binds_to_the_platform_port(self):
        calls = []

        def fake_serve(app, host=None, port=None, threads=None):
            calls.append((host, port))

        with mock.patch.dict(os.environ, {"QUREO_ROLE": "web", "PORT": "8080"}, clear=True), \
                mock.patch("waitress.serve", side_effect=fake_serve), \
                mock.patch("app.init_db"), \
                mock.patch("app.tm"), \
                mock.patch("app.app"), \
                mock.patch("tg_bot.start"):
            start.main()
        self.assertEqual(calls, [("0.0.0.0", 8080)])

    def test_the_web_role_starts_the_command_bot_once(self):
        """بوت الأوامر بيتشغّل من دور الويب مرة واحدة بس؛ دور البوت مالوش دعوة بيه
        (لو اتنين عملوا getUpdates بنفس التوكن تيليجرام بيرجّع 409 والاتنين بيقفوا)."""
        with mock.patch.dict(os.environ, {"QUREO_ROLE": "web", "PORT": "8081"}, clear=True), \
                mock.patch("waitress.serve"), \
                mock.patch("app.init_db"), mock.patch("app.tm"), mock.patch("app.app"), \
                mock.patch("tg_bot.start", create=True) as tg:
            start.main()
        self.assertEqual(tg.call_count, 1)

    def test_the_bot_role_never_starts_the_command_bot(self):
        with mock.patch.dict(os.environ, {"QUREO_ROLE": "bot"}, clear=True), \
                mock.patch("order_bot.main", return_value=1), \
                mock.patch("tg_bot.start", create=True) as tg:
            start.main()
        tg.assert_not_called()

    def test_the_role_is_printed_on_boot(self):
        """اللوج لازم يقول الدور، عشان خدمة غلط تبان من أول سطر."""
        import io as _io
        from contextlib import redirect_stdout
        for role, expected in (("web", "BAHTHLAB role: web"),
                               ("bot", "BAHTHLAB role: bot"),
                               ("", "BAHTHLAB role: bot")):
            env = {"QUREO_ROLE": role} if role else {}
            buf = _io.StringIO()
            with mock.patch.dict(os.environ, env, clear=True), \
                    mock.patch("order_bot.main", return_value=1), \
                    mock.patch("waitress.serve"), mock.patch("app.init_db"), \
                    mock.patch("app.tm"), mock.patch("app.app"), \
                    mock.patch("tg_bot.start"), \
                    redirect_stdout(buf):
                start.main()
            self.assertIn(expected, buf.getvalue())


if __name__ == "__main__":
    unittest.main()
