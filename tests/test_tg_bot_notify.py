# -*- coding: utf-8 -*-
"""tg_bot.notify — إشعار «البحث خلص» للشاتات المسموحة.

اللي بيتقاس:
- كل شات مسموح بياخد سطر واحد بالعنوان وصاحب البحث.
- شات صاحب الموقع مش بياخده من هنا (tg_notify بيبعته ومعاه الملفات).
- مفيش رابط ولا رقم تليفون في النص.
- من غير توكن أو عنوان مفيش أي إرسال، وشات بيفشل مش بيوقف الباقي.
- الـworker نفسه بينادي الإشعار لما المهمة تخلص (المسار الحقيقي).
"""
import os
import re
import threading
import unittest
from unittest import mock

import research_engine
import task_manager as tm
import tg_bot
import tg_notify
import tests.test_acceptance as acc

ENV = {
    "QUREO_TG_TOKEN": "111:tok",
    "QUREO_TG_CHAT": "900",
    "QUREO_TG_ALLOWED_CHATS": "111, 222",
}

EXPECTED = "خلص البحث ✅\nالعنوان: أثر التحول الرقمي\nصاحب البحث: وليد عيسى"


class _Base(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self._start(mock.patch.dict(os.environ, ENV, clear=False))
        self._start(mock.patch.object(tg_bot, "ENV_PATH", "/nonexistent/bahthlab.env"))
        self._start(mock.patch.object(tg_bot, "OLD_CFG", "/nonexistent/tg_notify"))
        self._start(mock.patch.object(
            tg_bot, "_send",
            side_effect=lambda token, chat, text: self.sent.append((str(chat), text))))

    def _start(self, patcher):
        patcher.start()
        self.addCleanup(patcher.stop)

    def chats(self):
        return [chat for chat, _ in self.sent]


class TestNotifyMessage(_Base):

    def test_every_allowed_chat_gets_the_notice(self):
        self.assertEqual(tg_bot.notify("أثر التحول الرقمي", "وليد عيسى"), 2)
        self.assertEqual(self.chats(), ["111", "222"])
        for _chat, text in self.sent:
            self.assertEqual(text, EXPECTED)

    def test_the_owner_chat_is_not_told_twice(self):
        """tg_notify بيبعت لشات صاحب الموقع الرسالة + الملفات، فمش يتكرر."""
        tg_bot.notify("أثر التحول الرقمي", "وليد عيسى")
        self.assertNotIn("900", self.chats())

    def test_without_a_name_the_third_line_is_dropped(self):
        tg_bot.notify("أثر التحول الرقمي")
        self.assertEqual(self.sent[0][1], "خلص البحث ✅\nالعنوان: أثر التحول الرقمي")

    def test_the_notice_has_no_link_and_no_phone_number(self):
        tg_bot.notify("أثر التحول الرقمي", "وليد عيسى")
        text = self.sent[0][1]
        self.assertIsNone(re.search(r"https?://|www\.|t\.me/", text), text)
        self.assertIsNone(re.search(r"01[0-9]{9}", text), text)

    def test_no_token_means_no_send(self):
        with mock.patch.dict(os.environ, {"QUREO_TG_TOKEN": ""}, clear=False):
            self.assertEqual(tg_bot.notify("أثر التحول الرقمي", "وليد عيسى"), 0)
        self.assertEqual(self.sent, [])

    def test_no_title_means_no_send(self):
        self.assertEqual(tg_bot.notify("   ", "وليد عيسى"), 0)
        self.assertEqual(self.sent, [])

    def test_one_failing_chat_does_not_stop_the_others(self):
        def flaky(token, chat, text):
            if str(chat) == "111":
                raise OSError("تيليجرام رفض")
            self.sent.append((str(chat), text))

        with mock.patch.object(tg_bot, "_send", side_effect=flaky):
            self.assertEqual(tg_bot.notify("أثر التحول الرقمي", "وليد عيسى"), 1)
        self.assertEqual(self.chats(), ["222"])


class TestWorkerSendsIt(_Base, acc.TempDB):
    """المسار الحقيقي: المهمة بتخلص في الـworker، والإشعار بيتبعت."""

    def setUp(self):
        _Base.setUp(self)
        acc.TempDB.setUp(self)

    def test_a_completed_task_notifies_the_allowed_chats(self):
        task_id = tm.create_task(
            {"task_type": "research", "title": "أثر التحول الرقمي",
             "team": ", ".join(acc.TEAM4), "mode": "express"},
            created_by="وليد عيسى")
        tm.update_task(task_id, status="running")
        result = {"title": "أثر التحول الرقمي", "individual_research": []}
        with mock.patch.object(research_engine.ResearchEngine, "generate_project",
                               return_value=result), \
                mock.patch.object(tm, "prebuild_pdf", return_value=None), \
                mock.patch.object(tg_notify, "_env", return_value=("", "")):
            tm._ai_worker(task_id, threading.Event())
        self.assertEqual(tm.get_task(task_id)["status"], "completed")
        self.assertEqual(self.chats(), ["111", "222"])
        self.assertEqual(self.sent[0][1], EXPECTED)


if __name__ == "__main__":
    unittest.main()
