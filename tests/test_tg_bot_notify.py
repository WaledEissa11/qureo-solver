# -*- coding: utf-8 -*-
"""tg_bot.notify — إشعار «البحث خلص» للشات اللي طلب البحث + شات صاحب الموقع.

اللي بيتقاس:
- المستلم هو الشات اللي اتعمل منه الطلب، مش كل شات في QUREO_TG_ALLOWED_CHATS
  (دي تحكّم في مين يكلم البوت، مش قايمة مستلمين).
- مهمة من غير شات طالب مبيتبعتلهاش حاجة، ومفيش اسم حد بيظهر لحد تاني.
- النص نفسه: العنوان وصاحب البحث، من غير روابط ولا أرقام.
- الشات اللي طلب البحث بيتحفظ مع المهمة وبيرجع في الـworker.
"""
import json
import os
import re
import threading
import unittest
from unittest import mock

import delivery_gate
import research_engine
import task_manager as tm
import tg_bot
import tg_notify
import tests.test_acceptance as acc

ENV = {
    "QUREO_TG_TOKEN": "111:tok",
    "QUREO_TG_CHAT": "900",
    # شاتين مسموح لهم يكلموا البوت — مش معناها إنهم بياخدوا إشعارات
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


class TestNotifyRecipients(_Base):

    def test_the_requesting_chat_and_the_owner_get_it(self):
        self.assertEqual(tg_bot.notify("أثر التحول الرقمي", "وليد عيسى", "555"), 2)
        self.assertEqual(self.chats(), ["555", "900"])
        for _chat, text in self.sent:
            self.assertEqual(text, EXPECTED)

    def test_an_allowed_chat_that_did_not_ask_gets_nothing(self):
        """111 و222 في قايمة السماح، وبرضه مش مستلمين."""
        tg_bot.notify("أثر التحول الرقمي", "وليد عيسى", "555")
        self.assertNotIn("111", self.chats())
        self.assertNotIn("222", self.chats())

    def test_a_task_without_a_requesting_chat_notifies_nobody(self):
        self.assertEqual(tg_bot.notify("أثر التحول الرقمي", "وليد عيسى"), 0)
        self.assertEqual(self.sent, [])

    def test_the_owner_is_not_told_twice_when_he_asked_himself(self):
        self.assertEqual(tg_bot.notify("أثر التحول الرقمي", "وليد عيسى", "900"), 1)
        self.assertEqual(self.chats(), ["900"])

    def test_without_a_name_the_third_line_is_dropped(self):
        tg_bot.notify("أثر التحول الرقمي", "", "555")
        self.assertEqual(self.sent[0][1], "خلص البحث ✅\nالعنوان: أثر التحول الرقمي")

    def test_the_notice_has_no_link_and_no_phone_number(self):
        tg_bot.notify("أثر التحول الرقمي", "وليد عيسى", "555")
        text = self.sent[0][1]
        self.assertIsNone(re.search(r"https?://|www\.|t\.me/", text), text)
        self.assertIsNone(re.search(r"01[0-9]{9}", text), text)

    def test_no_token_means_no_send(self):
        with mock.patch.dict(os.environ, {"QUREO_TG_TOKEN": ""}, clear=False):
            self.assertEqual(tg_bot.notify("أثر التحول الرقمي", "وليد عيسى", "555"), 0)
        self.assertEqual(self.sent, [])

    def test_no_title_means_no_send(self):
        self.assertEqual(tg_bot.notify("   ", "وليد عيسى", "555"), 0)
        self.assertEqual(self.sent, [])

    def test_one_failing_chat_does_not_stop_the_other(self):
        def flaky(token, chat, text):
            if str(chat) == "555":
                raise OSError("تيليجرام رفض")
            self.sent.append((str(chat), text))

        with mock.patch.object(tg_bot, "_send", side_effect=flaky):
            self.assertEqual(tg_bot.notify("أثر التحول الرقمي", "وليد عيسى", "555"), 1)
        self.assertEqual(self.chats(), ["900"])


class TestTheChatIsRecorded(_Base, acc.TempDB):
    """الشات اللي طلب البحث بيتحفظ مع المهمة، والـworker بيبعته للإشعار."""

    def setUp(self):
        _Base.setUp(self)
        acc.TempDB.setUp(self)

    def _run(self, task_data, result=None):
        task_id = tm.create_task(task_data, created_by="وليد عيسى")
        tm.update_task(task_id, status="running")
        result = result or {"title": "أثر التحول الرقمي", "individual_research": []}
        # التست ده عن مين بيتبعتله الإشعار، مش عن البوابة؛ الورقة هنا فاضية
        # والبوابة بتمنعها بحق، فبنعزلها ومنعها ليه تستاته في test_gate_delivery.
        with mock.patch.object(research_engine.ResearchEngine, "generate_project",
                               return_value=result), \
                mock.patch.object(tm, "prebuild_pdf", return_value=None), \
                mock.patch.object(delivery_gate, "gate_result",
                                  return_value=(True, [], b"%PDF-1.4\n%%EOF\n")), \
                mock.patch.object(tg_notify, "_env", return_value=("", "")):
            tm._ai_worker(task_id, threading.Event())
        self.assertEqual(tm.get_task(task_id)["status"], "completed")
        return task_id

    def test_the_chat_is_saved_with_the_task(self):
        task_id = tm.create_task({"task_type": "research", "title": "أثر التحول الرقمي"},
                                 origin_chat="555")
        saved = json.loads(tm.get_task(task_id)["checkpoint_data"])
        self.assertEqual(saved["origin_chat"], "555")

    def test_a_completed_task_notifies_its_own_chat_and_the_owner(self):
        self._run({"task_type": "research", "title": "أثر التحول الرقمي",
                   "team": ", ".join(acc.TEAM4), "mode": "express",
                   "origin_chat": "555"})
        self.assertEqual(self.chats(), ["555", "900"])
        self.assertEqual(self.sent[0][1], EXPECTED)

    def test_a_task_from_the_site_notifies_nobody(self):
        self._run({"task_type": "research", "title": "أثر التحول الرقمي",
                   "team": ", ".join(acc.TEAM4), "mode": "express"})
        self.assertEqual(self.sent, [])

    def test_the_chat_survives_a_checkpoint(self):
        """بعد أول checkpoint البيانات بتبقى wrapper؛ الشات لازم يفضل معاها."""
        task_id = tm.create_task({"task_type": "research", "title": "أثر التحول الرقمي",
                                  "origin_chat": "555"}, created_by="وليد عيسى")
        tm.update_task(task_id, status="running")
        tm.save_checkpoint(task_id, checkpoint=1,
                           data={"task_type": "research",
                                 "original_data": {"task_type": "research",
                                                   "title": "أثر التحول الرقمي",
                                                   "origin_chat": "555"},
                                 "state": {}, "resume_attempts": 0})
        result = {"title": "أثر التحول الرقمي", "individual_research": []}
        with mock.patch.object(research_engine.ResearchEngine, "generate_project",
                               return_value=result), \
                mock.patch.object(tm, "prebuild_pdf", return_value=None), \
                mock.patch.object(delivery_gate, "gate_result",
                                  return_value=(True, [], b"%PDF-1.4\n%%EOF\n")), \
                mock.patch.object(tg_notify, "_env", return_value=("", "")):
            tm._ai_worker(task_id, threading.Event())
        self.assertEqual(self.chats(), ["555", "900"])


if __name__ == "__main__":
    unittest.main()
