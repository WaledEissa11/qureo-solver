# -*- coding: utf-8 -*-
"""keep-alive: البوت بيقرص على /health كل 9 دقايق عشان الموقع ماينامش.

اللي بيتقاس هنا:
- من غير QUREO_WEB_URL مفيش ثريد ومفيش لوج ومفيش خطأ.
- أول قرصة بعد 60 ثانية، وبعد كده كل 540 ثانية.
- قرصة فاشلة بتتسجل في سطر واحد ومابتطلعش استثناء ومابتوقفش اللوب.
- المسار اللي بيتقرص عليه /health (الصفحة الرئيسية بترجع 401 لما فيه باسورد).
- خدمة الويب نفسها مالهاش دعوة بالثريد ده.
"""
import io
import os
import sys
import threading
import time
import types
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

import start


class _Stop(BaseException):
    """إشارة إيقاف للوب. BaseException عشان اللوب ميمسكهاش."""


class _Base(unittest.TestCase):

    def setUp(self):
        patcher = mock.patch.dict(os.environ, {}, clear=False)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("QUREO_WEB_URL", None)

    def fake_clock(self, sleeps, stop_after=4):
        """بديل لـtime في start: بيسجل النوم ويوقف اللوب بعد كام لفة."""
        def sleep(seconds):
            sleeps.append(seconds)
            if len(sleeps) >= stop_after:
                raise _Stop()
        return types.SimpleNamespace(sleep=sleep, time=time.time)


class TestNothingWhenUnset(_Base):

    def test_unset_starts_nothing_at_all(self):
        buf = io.StringIO()
        with mock.patch.object(start.threading, "Thread") as thread, \
                redirect_stdout(buf):
            self.assertIsNone(start.start_keepalive())
        self.assertFalse(thread.called)
        self.assertEqual(buf.getvalue(), "")

    def test_empty_or_spaces_starts_nothing_at_all(self):
        for raw in ("", "   ", "\t\n "):
            with self.subTest(raw=raw):
                os.environ["QUREO_WEB_URL"] = raw
                buf = io.StringIO()
                with mock.patch.object(start.threading, "Thread") as thread, \
                        redirect_stdout(buf):
                    self.assertIsNone(start.start_keepalive())
                self.assertFalse(thread.called, raw)
                self.assertEqual(buf.getvalue(), "", raw)


class TestTheTarget(_Base):

    def test_a_bare_service_url_gets_the_health_path(self):
        os.environ["QUREO_WEB_URL"] = "https://qureo-web.up.railway.app"
        self.assertEqual(start._keepalive_target(),
                         "https://qureo-web.up.railway.app/health")

    def test_a_trailing_slash_still_lands_on_health(self):
        os.environ["QUREO_WEB_URL"] = "https://qureo-web.up.railway.app/"
        self.assertEqual(start._keepalive_target(),
                         "https://qureo-web.up.railway.app/health")

    def test_an_explicit_path_is_left_alone(self):
        os.environ["QUREO_WEB_URL"] = "https://example.test/ping"
        self.assertEqual(start._keepalive_target(), "https://example.test/ping")

    def test_a_url_without_a_scheme_still_works(self):
        os.environ["QUREO_WEB_URL"] = "qureo-web.up.railway.app"
        self.assertEqual(start._keepalive_target(),
                         "https://qureo-web.up.railway.app/health")

    def test_credentials_leave_the_url_and_become_a_header(self):
        os.environ["QUREO_WEB_URL"] = "https://waled:secret@example.test"
        self.assertEqual(start._keepalive_target(), "https://example.test/health")
        headers = start._keepalive_auth("https://example.test/health")
        self.assertEqual(headers.get("Authorization"), "Basic d2FsZWQ6c2VjcmV0")

    def test_no_credentials_means_no_auth_header(self):
        os.environ["QUREO_WEB_URL"] = "https://example.test"
        self.assertEqual(start._keepalive_auth("https://example.test/health"), {})


class TestTiming(_Base):

    def test_first_ping_after_a_minute_then_every_nine(self):
        sleeps, pings = [], []
        os.environ["QUREO_WEB_URL"] = "https://qureo-web.up.railway.app"
        with mock.patch.object(start, "_keepalive_ping",
                               side_effect=lambda url: pings.append(url)), \
                mock.patch.object(start, "time", self.fake_clock(sleeps)):
            with self.assertRaises(_Stop):
                start._keepalive_loop(start._keepalive_target())
        self.assertEqual(sleeps, [60, 540, 540, 540])
        self.assertEqual(len(pings), 3)
        self.assertEqual(set(pings), {"https://qureo-web.up.railway.app/health"})

    def test_a_failing_ping_logs_one_line_and_keeps_going(self):
        sleeps, calls = [], []

        def boom(url):
            calls.append(url)
            raise OSError("الشبكة واقعة")

        buf = io.StringIO()
        with mock.patch.object(start, "_keepalive_ping", side_effect=boom), \
                mock.patch.object(start, "time", self.fake_clock(sleeps)), \
                redirect_stdout(buf):
            with self.assertRaises(_Stop):
                start._keepalive_loop("https://example.test/health")
        self.assertEqual(len(calls), 3)
        lines = [ln for ln in buf.getvalue().splitlines() if ln.strip()]
        self.assertEqual(len(lines), 3, buf.getvalue())
        self.assertIn("keepalive: ping failed", lines[0])

    def test_an_http_error_is_logged_with_its_code(self):
        from urllib.error import HTTPError
        sleeps = []

        def refused(url):
            raise HTTPError(url, 502, "Bad Gateway", {}, None)

        buf = io.StringIO()
        with mock.patch.object(start, "_keepalive_ping", side_effect=refused), \
                mock.patch.object(start, "time", self.fake_clock(sleeps, 2)), \
                redirect_stdout(buf):
            with self.assertRaises(_Stop):
                start._keepalive_loop("https://example.test/health")
        self.assertIn("502", buf.getvalue())

    def test_the_url_never_reaches_the_log(self):
        """الرابط ممكن يكون فيه باسورد، فمايظهرش في اللوج."""
        sleeps = []
        os.environ["QUREO_WEB_URL"] = "https://waled:secret@example.test"

        def refused(url):
            raise OSError("فشل")

        buf = io.StringIO()
        with mock.patch.object(start, "_keepalive_ping", side_effect=refused), \
                mock.patch.object(start, "time", self.fake_clock(sleeps, 2)), \
                redirect_stdout(buf):
            with self.assertRaises(_Stop):
                start._keepalive_loop(start._keepalive_target())
        self.assertNotIn("secret", buf.getvalue())
        self.assertNotIn("waled", buf.getvalue())


class TestARealRequest(_Base):

    def test_the_thread_really_requests_health(self):
        hits = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                hits.append(self.path)
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"ok")

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        port = server.server_address[1]
        os.environ["QUREO_WEB_URL"] = "http://127.0.0.1:%d" % port

        real_ping = start._keepalive_ping

        def ping_then_stop(url):
            if len(hits) >= 2:
                raise SystemExit  # بيقفل الثريد بهدوء
            return real_ping(url)

        with mock.patch.object(start, "KEEPALIVE_FIRST_DELAY", 0.01), \
                mock.patch.object(start, "KEEPALIVE_INTERVAL", 0.02), \
                mock.patch.object(start, "_keepalive_ping", side_effect=ping_then_stop):
            thread = start.start_keepalive()
            deadline = time.time() + 5
            while len(hits) < 2 and time.time() < deadline:
                time.sleep(0.01)
            if thread:
                thread.join(5)
        self.assertIsNotNone(thread)
        self.assertGreaterEqual(len(hits), 2)
        self.assertEqual(set(hits), {"/health"})


class TestRoles(_Base):

    def test_the_bot_role_starts_it_once_the_bot_is_up(self):
        os.environ["QUREO_WEB_URL"] = "https://qureo-web.up.railway.app"
        fake_bot = mock.Mock(main=mock.Mock(return_value=0))
        with mock.patch.dict(sys.modules, {"order_bot": fake_bot}), \
                mock.patch.object(start, "start_keepalive") as keepalive, \
                mock.patch.object(start, "time", self.fake_clock([], 1)):
            with self.assertRaises(_Stop):
                start.run_bot()
        self.assertTrue(keepalive.called)

    def test_a_bot_that_did_not_start_pings_nothing(self):
        os.environ["QUREO_WEB_URL"] = "https://qureo-web.up.railway.app"
        fake_bot = mock.Mock(main=mock.Mock(return_value=1))
        with mock.patch.dict(sys.modules, {"order_bot": fake_bot}), \
                mock.patch.object(start, "start_keepalive") as keepalive:
            self.assertEqual(start.run_bot(), 1)
        self.assertFalse(keepalive.called)

    def test_the_web_role_never_starts_it(self):
        os.environ["QUREO_WEB_URL"] = "https://qureo-web.up.railway.app"
        fake_app = mock.Mock()
        fake_app.app = mock.Mock()

        def serve(*args, **kwargs):
            raise _Stop()

        with mock.patch.dict(sys.modules, {"app": fake_app,
                                           "waitress": mock.Mock(serve=serve)}), \
                mock.patch.object(start, "start_keepalive") as keepalive:
            with self.assertRaises(_Stop):
                start.run_web()
        self.assertFalse(keepalive.called)


if __name__ == "__main__":
    unittest.main()
