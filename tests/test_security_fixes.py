# -*- coding: utf-8 -*-
"""تستات انحدار لثغرات المكتبة والبوت ومطابقة مسار المصادقة.

- مسارات المكتبة كانت بتبني اسم الملف من project_id زي ما هو.
- بوت تليجرام كان بيرد على أي شات، فأي حد ياخد لينك الموقع والإحصائيات.
- استثناء المصادقة كان startswith بدل مطابقة تامة.
"""

import json
import os
import unittest
from unittest import mock

import app as webapp
import tg_bot
import variant_score
from config import PORT


def _local():
    return {"Host": "localhost:%d" % PORT}


class TestLibraryPathsAreConfined(unittest.TestCase):
    def test_hostile_ids_never_escape_the_library_dir(self):
        root = os.path.realpath(webapp._library_dir())
        for pid in ("..", "../..", "..\\..\\x", "a/b", "%2e%2e", "x" * 200):
            f = webapp._library_file(pid, 0)
            if f is None:
                continue
            self.assertEqual(os.path.dirname(os.path.realpath(f)), root, pid)

    def test_empty_id_is_rejected(self):
        self.assertIsNone(webapp._library_file("", 0))
        self.assertIsNone(webapp._library_file("..", 0))

    def test_real_id_still_maps_to_the_library_dir(self):
        f = webapp._library_file("0123456789ab", 3)
        self.assertIsNotNone(f)
        self.assertTrue(str(f).endswith("0123456789ab_v3.json"))
        self.assertEqual(os.path.dirname(os.path.realpath(f)),
                         os.path.realpath(webapp._library_dir()))

    def test_route_returns_404_for_a_hostile_id(self):
        client = webapp.app.test_client()
        with mock.patch.object(webapp, "BASIC_AUTH", ""):
            r = client.get("/api/library/project/..%5C..%5Cetc/variant/0",
                           headers=_local())
        self.assertEqual(r.status_code, 404)


class TestLibraryStillServesRealVariants(unittest.TestCase):
    def test_valid_variant_is_served(self):
        lib = webapp._library_dir()
        lib.mkdir(parents=True, exist_ok=True)
        f = lib / "deadbeefcafe_v0.json"
        f.write_text('{"title": "t", "individual_research": []}', encoding="utf-8")
        self.addCleanup(lambda: f.unlink() if f.exists() else None)
        client = webapp.app.test_client()
        with mock.patch.object(webapp, "BASIC_AUTH", ""), \
                mock.patch.object(variant_score, "score_result", return_value={"score": 1}):
            r = client.get("/api/library/project/deadbeefcafe/variant/0",
                           headers=_local())
        self.assertEqual(r.status_code, 200)
        self.assertIn("result", r.get_json())


class TestAuthExemptionIsExact(unittest.TestCase):
    def test_only_the_exact_paths_skip_auth(self):
        client = webapp.app.test_client()
        with mock.patch.object(webapp, "BASIC_AUTH", "user:pass"):
            topics = client.get("/api/research/topics", headers=_local())
            health = client.get("/health", headers=_local())
            lookalike = client.get("/api/research/topicsXYZ", headers=_local())
        self.assertEqual(topics.status_code, 200)
        self.assertEqual(health.status_code, 200)
        self.assertEqual(lookalike.status_code, 401)


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def read(self):
        return self._payload


class TestTelegramAllowList(unittest.TestCase):
    def test_configured_chat_is_allowed_by_default(self):
        with mock.patch.dict(os.environ, {"QUREO_TG_TOKEN": "tok",
                                          "QUREO_TG_CHAT": "12345"}, clear=False):
            self.assertIn("12345", tg_bot._allowed_chats())

    def test_extra_chats_can_be_added(self):
        with mock.patch.dict(os.environ, {"QUREO_TG_TOKEN": "tok",
                                          "QUREO_TG_CHAT": "1",
                                          "QUREO_TG_ALLOWED_CHATS": "2, 3"}, clear=False):
            allowed = tg_bot._allowed_chats()
        self.assertEqual({"1", "2", "3"}, allowed)

    def test_stranger_is_refused(self):
        self.assertTrue(tg_bot._allowed(1, {"1", "2"}))
        self.assertFalse(tg_bot._allowed(999, {"1", "2"}))

    def _run_loop_once(self, chat_id):
        """بيلف دورة واحدة من اللوب برسالة واحدة من الشات المحدد."""
        payload = json.dumps({"result": [
            {"update_id": 1, "message": {"chat": {"id": chat_id}, "text": "/site"}}]}
        ).encode()
        state = {"calls": 0}
        sent = []

        def fake_urlopen(url, timeout=None):
            state["calls"] += 1
            if state["calls"] > 1:
                raise KeyboardInterrupt  # خروج من اللوب بعد أول دفعة
            return _FakeResponse(payload)

        env = {"QUREO_TG_TOKEN": "tok", "QUREO_TG_CHAT": "1"}
        with mock.patch.dict(os.environ, env, clear=False), \
                mock.patch.object(tg_bot.urllib.request, "urlopen",
                                  side_effect=fake_urlopen), \
                mock.patch.object(tg_bot, "_send",
                                  side_effect=lambda *a: sent.append(a)):
            with self.assertRaises(KeyboardInterrupt):
                tg_bot._loop()
        return sent

    def test_loop_ignores_strangers(self):
        self.assertEqual(self._run_loop_once(999), [])

    def test_loop_still_answers_the_configured_chat(self):
        sent = self._run_loop_once(1)
        self.assertEqual(len(sent), 1)
        self.assertEqual(str(sent[0][1]), "1")


if __name__ == "__main__":
    unittest.main(verbosity=2)
