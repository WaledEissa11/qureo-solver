# -*- coding: utf-8 -*-
"""بوت MARWAL بيرد على الأوامر على Railway، وبولنج واحد بس.

اللي بيتقاس:
- دور الويب هو اللي بيشغّل البولنج (QUREO_ROLE=web)، ودور البوت مابيشغّلهوش.
- start() مرة واحدة بس في العملية: نداء تاني مابيعملش ثريد تاني (409).
- من غير توكن مفيش ثريد.
- لو البوت وقع أو الاستيراد فشل، الموقع بيفضل شغال.
"""
import sys
import unittest
from unittest import mock

import start
import tg_bot


class _Stop(BaseException):
    pass


class TestStartIsIdempotent(unittest.TestCase):

    def setUp(self):
        patcher = mock.patch.object(tg_bot, "_STARTED", False)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_second_call_does_not_start_a_second_poller(self):
        with mock.patch.object(tg_bot, "_cfg", return_value=("tok", "chat")), \
                mock.patch.object(tg_bot.threading, "Thread") as thread:
            self.assertTrue(tg_bot.start())
            self.assertFalse(tg_bot.start())
        self.assertEqual(thread.call_count, 1)

    def test_without_a_token_nothing_starts(self):
        with mock.patch.object(tg_bot, "_cfg", return_value=("", "")), \
                mock.patch.object(tg_bot.threading, "Thread") as thread:
            self.assertFalse(tg_bot.start())
        self.assertFalse(thread.called)


class TestWhichRolePolls(unittest.TestCase):

    def _run_web(self):
        def serve(*args, **kwargs):
            raise _Stop()
        fake_app = mock.Mock()
        fake_app.app = mock.Mock()
        with mock.patch.dict(sys.modules, {"app": fake_app,
                                           "waitress": mock.Mock(serve=serve)}):
            with self.assertRaises(_Stop):
                start.run_web()

    def test_the_web_role_starts_the_poller(self):
        with mock.patch("tg_bot.start") as poller:
            self._run_web()
        self.assertEqual(poller.call_count, 1)

    def test_the_bot_role_never_starts_it(self):
        fake_bot = mock.Mock(main=mock.Mock(return_value=1))
        with mock.patch.dict(sys.modules, {"order_bot": fake_bot}), \
                mock.patch("tg_bot.start") as poller:
            self.assertEqual(start.run_bot(), 1)
        self.assertFalse(poller.called)

    def test_a_broken_poller_does_not_stop_the_site(self):
        """البوت لو وقع، الموقع لازم يفضل شغال."""
        with mock.patch("tg_bot.start", side_effect=RuntimeError("وقع")):
            self._run_web()


if __name__ == "__main__":
    unittest.main()
