# -*- coding: utf-8 -*-
"""حاجات صاحب المشروع بس: أمر الطلبات المفتوحة، وإثباتات التحويل.

اللي بيتقاس:
- /orders بيروح لصاحب المشروع بس، وفيه الطلبات اللي لسه جديدة أو مدفوعة
  بالأقدم الأول، مع مدة الانتظار والاسم والرقم والشات.
- صورة أو ملف من طالب بيوصل لصاحب المشروع بالطلب بتاعه، والطالب بيطمن.
- المرفق مش بيلمس خطوة الأسئلة، وشغال حتى لو مفيش طلب خالص.
"""
import json
import os
import time
import unittest
from unittest import mock

import order_bot

OWNER_CHAT = "777"
STUDENT = "555"


def _env(**extra):
    base = {"ORDER_BOT_TOKEN": "order-tok", "QUREO_TG_CHAT": OWNER_CHAT}
    base.update(extra)
    return mock.patch.dict(os.environ, base, clear=False)


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def read(self):
        return self._payload


def _run_loop(updates):
    """بيلف اللوب دورة لكل update ويرجّع (الرسايل، المرفقات)."""
    sent, media = [], []
    queue = list(updates)

    def fake_urlopen(url, timeout=None):
        if not queue:
            raise KeyboardInterrupt
        return _FakeResponse(json.dumps({"result": [queue.pop(0)]}).encode())

    def fake_send(token, chat, text, buttons=None):
        sent.append((str(chat), text))

    def fake_media(token, chat, file_id, caption="", kind="photo"):
        media.append((str(chat), file_id, caption, kind))

    with _env(), \
            mock.patch.object(order_bot.urllib.request, "urlopen", side_effect=fake_urlopen), \
            mock.patch.object(order_bot, "_api", side_effect=lambda *a, **k: {"ok": True}), \
            mock.patch.object(order_bot, "_send", side_effect=fake_send), \
            mock.patch.object(order_bot, "_send_media", side_effect=fake_media):
        try:
            order_bot._loop()
        except KeyboardInterrupt:
            pass
    return sent, media


def _text_update(chat, text, username="student1", name="أحمد"):
    return {"update_id": 1,
            "message": {"chat": {"id": chat}, "text": text,
                        "from": {"username": username, "first_name": name}}}


def _photo_update(chat, file_id="photo-big", username="student1", name="أحمد"):
    return {"update_id": 1,
            "message": {"chat": {"id": chat},
                        "photo": [{"file_id": "photo-small", "file_size": 100},
                                  {"file_id": file_id, "file_size": 9000}],
                        "from": {"username": username, "first_name": name}}}


def _document_update(chat, file_id="doc-1"):
    return {"update_id": 1,
            "message": {"chat": {"id": chat},
                        "document": {"file_id": file_id, "file_name": "تحويل.jpg"},
                        "from": {"username": "student1", "first_name": "أحمد"}}}


class _Base(unittest.TestCase):
    def setUp(self):
        order_bot._ORDERS.clear()
        order_bot._ORDER_STATES.clear()
        self.addCleanup(order_bot._ORDERS.clear)
        self.addCleanup(order_bot._ORDER_STATES.clear)

    def add_order(self, order_id, chat=STUDENT, state="new", ts=None,
                  name="أحمد علي", phone="01012345678"):
        order_bot._ORDER_STATES[order_id] = {
            "state": state, "chat": str(chat),
            "ts": time.time() - 3600 if ts is None else ts,
            "name": name, "phone": phone, "subject": "اللغة العربية",
            "students": "3", "price": "300", "service": "group",
        }
        return order_bot._ORDER_STATES[order_id]


class TestOrdersReport(_Base):

    def test_the_owner_gets_the_open_orders(self):
        now = 1_700_000_000
        self.add_order("ORD-0001", ts=now - 3 * 3600)
        self.add_order("ORD-0002", chat="666", ts=now - 150, name="منى حسن",
                       phone="01098765432", state="paid")
        with _env():
            text = order_bot.orders_report(now=now)
        self.assertIn("طلبات لسه مفتوحة: 2", text)
        self.assertIn("ORD-0001 — جديد — مستني 3 ساعات", text)
        self.assertIn("أحمد علي — 01012345678", text)
        self.assertIn("شات: 555", text)
        self.assertIn("ORD-0002 — مدفوع — مستني دقيقتين", text)
        self.assertIn("منى حسن — 01098765432", text)
        self.assertIn("شات: 666", text)

    def test_the_newest_order_is_last(self):
        now = 1_700_000_000
        self.add_order("ORD-0001", ts=now - 7200)
        self.add_order("ORD-0002", ts=now - 60)
        self.add_order("ORD-0003", ts=now - 3600)
        with _env():
            text = order_bot.orders_report(now=now)
        self.assertLess(text.index("ORD-0001"), text.index("ORD-0003"))
        self.assertLess(text.index("ORD-0003"), text.index("ORD-0002"))

    def test_delivered_and_rejected_orders_are_not_listed(self):
        self.add_order("ORD-0001", state="delivered")
        self.add_order("ORD-0002", state="rejected")
        with _env():
            self.assertEqual(order_bot.orders_report(), order_bot.MSG_ORDERS_EMPTY)

    def test_the_owner_command_returns_the_list(self):
        self.add_order("ORD-0001")
        with _env():
            self.assertIn("ORD-0001", order_bot.reply_for("/orders", chat=OWNER_CHAT))
            self.assertIn("ORD-0001", order_bot.reply_for("/الطلبات", chat=OWNER_CHAT))

    def test_a_stranger_gets_the_hint_and_nothing_else(self):
        self.add_order("ORD-0001")
        with _env(), mock.patch.object(order_bot, "_notify_owner", return_value=True):
            for cmd in ("/orders", "/الطلبات"):
                out = order_bot.reply_for(cmd, chat=STUDENT)
                self.assertEqual(out, order_bot.MSG_HINT, cmd)
                self.assertNotIn("ORD-0001", out)

    def test_the_command_still_works_in_the_middle_of_an_order(self):
        """صاحب المشروع لو فتح طلب بنفسه، الأمر مش بيتحول لإجابة سؤال."""
        with _env():
            order_bot._order_start(OWNER_CHAT, "group")
            self.assertIn("مفيش طلبات مفتوحة",
                          order_bot.reply_for("/orders", chat=OWNER_CHAT))


class TestProofPhotos(_Base):

    def test_a_photo_with_an_open_order_reaches_the_owner_with_its_id(self):
        self.add_order("ORD-0007")
        with _env():
            forward = mock.Mock()
            out = order_bot.handle_attachment("tok", STUDENT, "photo", "photo-big",
                                              forward=forward)
        self.assertEqual(out, order_bot.MSG_PROOF_ACK)
        forward.assert_called_once()

    def test_the_caption_carries_the_order_id_and_the_name(self):
        order = self.add_order("ORD-0007")
        with _env():
            forward = mock.Mock()
            order_bot.handle_attachment("tok", STUDENT, "photo", "photo-big",
                                        forward=forward)
        args, kwargs = forward.call_args
        self.assertEqual(args[0], "tok")
        self.assertEqual(str(args[1]), OWNER_CHAT)
        self.assertEqual(args[2], "photo-big")
        caption = args[3]
        self.assertIn("إثبات تحويل", caption)
        self.assertIn("ORD-0007", caption)
        self.assertIn("أحمد علي", caption)
        self.assertIn("01012345678", caption)
        self.assertEqual(kwargs.get("kind"), "photo")

    def test_a_photo_mid_qa_is_forwarded_and_the_step_does_not_move(self):
        order_bot._order_start(STUDENT, "group")
        st = order_bot._ORDERS[STUDENT]
        st["step"] = "phone"
        st["data"]["name"] = "أحمد علي"
        with _env():
            forward = mock.Mock()
            out = order_bot.handle_attachment("tok", STUDENT, "photo", "photo-big",
                                              forward=forward)
            self.assertEqual(out, order_bot.MSG_PROOF_ACK)
            self.assertEqual(order_bot._ORDERS[STUDENT]["step"], "phone")
            caption = forward.call_args[0][3]
            self.assertIn("قبل ما الطلب يكمل", caption)
            self.assertIn("أحمد علي", caption)
            # الأسئلة زي ما هي: الرد على الخطوة نفسها لسه شغال
            self.assertEqual(order_bot.reply_for("01012345678", chat=STUDENT),
                             order_bot.MSG_ASK_COUNT)

    def test_a_photo_with_no_order_tells_the_student_what_to_do(self):
        with _env():
            forward = mock.Mock()
            out = order_bot.handle_attachment("tok", STUDENT, "photo", "photo-big",
                                              forward=forward)
        self.assertEqual(out, order_bot.MSG_NO_OPEN_ORDER)
        self.assertNotEqual(out, order_bot.MSG_HINT)
        forward.assert_not_called()

    def test_a_document_goes_out_as_a_document(self):
        self.add_order("ORD-0007")
        with _env():
            forward = mock.Mock()
            order_bot.handle_attachment("tok", STUDENT, "document", "doc-1",
                                        forward=forward)
        self.assertEqual(forward.call_args[1].get("kind"), "document")
        self.assertIn("ملف من طالب", forward.call_args[0][3])

    def test_the_owner_sending_a_photo_gets_no_forward(self):
        with _env():
            forward = mock.Mock()
            out = order_bot.handle_attachment("tok", OWNER_CHAT, "photo", "photo-big",
                                              forward=forward)
        self.assertEqual(out, "")
        forward.assert_not_called()

    def test_a_delivered_order_is_not_a_target_for_a_proof(self):
        self.add_order("ORD-0001", state="delivered")
        with _env():
            forward = mock.Mock()
            out = order_bot.handle_attachment("tok", STUDENT, "photo", "photo-big",
                                              forward=forward)
        self.assertEqual(out, order_bot.MSG_NO_OPEN_ORDER)
        forward.assert_not_called()


class TestThroughTheLoop(_Base):
    """نفس الحاجة من فوق، بس من خلال اللوب بتاع تيليجرام."""

    def test_a_photo_mid_qa_is_forwarded_and_the_qa_continues(self):
        order_bot._order_start(STUDENT, "group")
        order_bot._ORDERS[STUDENT]["step"] = "phone"
        sent, media = _run_loop([_photo_update(STUDENT),
                                 _text_update(STUDENT, "01012345678")])
        self.assertEqual(len(media), 1, media)
        chat, file_id, caption, kind = media[0]
        self.assertEqual(chat, OWNER_CHAT)
        self.assertEqual(file_id, "photo-big")
        self.assertEqual(kind, "photo")
        self.assertIn("قبل ما الطلب يكمل", caption)
        to_student = [text for c, text in sent if c == STUDENT]
        self.assertEqual(to_student, [order_bot.MSG_PROOF_ACK, order_bot.MSG_ASK_COUNT])
        self.assertEqual(order_bot._ORDERS[STUDENT]["step"], "students")

    def test_a_photo_with_no_order_gets_the_line_not_the_hint(self):
        sent, media = _run_loop([_photo_update(STUDENT)])
        self.assertEqual(media, [])
        self.assertEqual([text for c, text in sent if c == STUDENT],
                         [order_bot.MSG_NO_OPEN_ORDER])

    def test_a_photo_after_an_order_carries_the_order_id(self):
        self.add_order("ORD-0003")
        sent, media = _run_loop([_document_update(STUDENT)])
        self.assertEqual(len(media), 1, media)
        self.assertIn("ORD-0003", media[0][2])
        self.assertEqual(media[0][3], "document")

    def test_the_owner_gets_the_list_through_the_loop(self):
        self.add_order("ORD-0005")
        sent, _media = _run_loop([_text_update(OWNER_CHAT, "/orders")])
        self.assertEqual(len(sent), 1, sent)
        self.assertEqual(sent[0][0], OWNER_CHAT)
        self.assertIn("ORD-0005", sent[0][1])


if __name__ == "__main__":
    unittest.main()
