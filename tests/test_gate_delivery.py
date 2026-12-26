# -*- coding: utf-8 -*-
"""البوابة على كل مسار بيسلّم ورقة، وعلى تيليجرام كمان.

اللي بيتقاس:
- تيليجرام: ورقة واقعة = تنبيه لصاحب الموقع بس، ومفيش أي ملف بيروح لحد.
- الزرار: الـ503 مش فشل شبكة، فالواجهة مابتعملش fallback ومابتسلّمش PDF.
- كل مسار تنزيل (PDF، Word، نسخ المكتبة) بيعدي من البوابة.
- رسالة واحدة لكل ورقة لكل سبب، مهما اتضغط على التحميل.
- pypdf مش منصّب = البوابة مش شغالة، الأوراق بتعدي، وصاحب الموقع بياخد
  رسالة واحدة.
"""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

BASE = Path(__file__).resolve().parent.parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import delivery_gate as dg
import tg_notify
import tests.gate_fixtures as fx


def _no_pypdf():
    """زي خدمة ناقصها المكتبة: أي `import pypdf` بيرمي."""
    return mock.patch.dict(sys.modules, {"pypdf": None})


class _PdfCache(unittest.TestCase):
    """ورقتين حقيقيتين لكل الكلاس، مبنية مرة واحدة."""

    @classmethod
    def setUpClass(cls):
        cls.good = fx.passing_result()
        cls.bad = fx.failing_result()
        cls.good_pdf = fx.pdf_of(cls.good)
        cls.bad_pdf = fx.pdf_of(cls.bad)

    def setUp(self):
        dg.reset_notices()


class TestTheGateOnRealPapers(_PdfCache):

    def test_the_clean_paper_passes_with_no_failures(self):
        ok, fails = dg.gate(self.good_pdf, self.good, "clean")
        self.assertTrue(ok, fails)
        self.assertEqual(fails, [])

    def test_the_broken_paper_is_blocked_for_its_own_reasons(self):
        ok, fails = dg.gate(self.bad_pdf, self.bad, "broken")
        self.assertFalse(ok)
        checks = [f["check"] for f in fails]
        self.assertIn("empty_brackets", checks)
        self.assertIn("references_empty", checks)


class TestTheTelegramPath(_PdfCache):

    def setUp(self):
        super().setUp()
        self.messages, self.documents = [], []
        for name, target in (("send_message", self.messages),
                             ("send_document", self.documents)):
            patcher = mock.patch.object(
                tg_notify, name,
                side_effect=lambda *a, _t=target, **k: _t.append(a) or True)
            patcher.start()
            self.addCleanup(patcher.stop)
        env = mock.patch.object(tg_notify, "_env", return_value=("tok", "chat"))
        env.start()
        self.addCleanup(env.stop)

    def test_a_blocked_paper_sends_the_owner_a_notice_and_no_files(self):
        sent = tg_notify.notify_task_done("task-1", self.bad, pdf=self.bad_pdf)
        self.assertFalse(sent)
        self.assertEqual(self.documents, [])
        self.assertEqual(len(self.messages), 1)
        notice = self.messages[0][0]
        self.assertIn("ورقة اتوقفت", notice)
        self.assertIn("task-1", notice)
        self.assertNotIn("خلص البحث", notice)

    def test_a_passing_paper_still_sends_the_summary_and_both_files(self):
        sent = tg_notify.notify_task_done("task-2", self.good, pdf=self.good_pdf)
        self.assertTrue(sent)
        self.assertEqual(len(self.documents), 2)
        names = [d[0] for d in self.documents]
        self.assertTrue(names[0].endswith(".pdf"), names)
        self.assertTrue(names[1].endswith(".docx"), names)
        self.assertIn("خلص البحث", self.messages[0][0])

    def test_it_gates_even_when_the_worker_hands_it_an_unchecked_pdf(self):
        sent = tg_notify.notify_task_done("task-3", self.bad, pdf=self.bad_pdf)
        self.assertFalse(sent)
        self.assertEqual(self.documents, [])

    def test_with_pypdf_missing_the_files_still_go_out(self):
        with _no_pypdf():
            sent = tg_notify.notify_task_done("task-4", self.bad, pdf=self.bad_pdf)
        self.assertTrue(sent)
        self.assertEqual(len(self.documents), 2)


class TestTheDownloadRoutes(_PdfCache):

    def setUp(self):
        super().setUp()
        import app as app_module
        self.app = app_module
        self.app.app.config["TESTING"] = True
        self.client = self.app.app.test_client()
        from config import PORT
        self.headers = {"Host": "localhost:%s" % PORT}
        self.owner_notices = []
        import order_bot
        patcher = mock.patch.object(order_bot, "_notify_owner",
                                    side_effect=lambda msg, buttons=None:
                                    self.owner_notices.append(msg))
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = mock.patch.object(self.app, "_pdf_cache_file", return_value=None)
        patcher.start()
        self.addCleanup(patcher.stop)
        # الورقة بتتبنى مرة واحدة في setUpClass؛ المسار نفسه هو اللي بيتقاس هنا.
        patcher = mock.patch.object(
            self.app, "_pdf_bytes_for",
            side_effect=lambda result, template="ministry", cache=None:
            self.bad_pdf if not result.get("references") else self.good_pdf)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _task(self, result):
        return {"id": "t1", "status": "completed",
                "checkpoint_data": json.dumps({"result": result})}

    def _with_task(self, result):
        patcher = mock.patch.object(self.app.tm, "get_task",
                                    return_value=self._task(result))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_pdf_route_blocks_a_bad_paper_without_leaking_why(self):
        self._with_task(self.bad)
        resp = self.client.get("/api/tasks/t1/pdf", headers=self.headers)
        self.assertEqual(resp.status_code, 503)
        body = json.loads(resp.data.decode("utf-8"))
        self.assertEqual(body["error"], self.app.GATE_BLOCKED_MESSAGE)
        self.assertNotIn("empty_brackets", resp.data.decode("utf-8"))

    def test_the_pdf_route_serves_a_good_paper(self):
        self._with_task(self.good)
        resp = self.client.get("/api/tasks/t1/pdf", headers=self.headers)
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data.startswith(b"%PDF"))

    def test_the_docx_route_is_gated_too(self):
        self._with_task(self.bad)
        resp = self.client.get("/api/tasks/t1/docx", headers=self.headers)
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(json.loads(resp.data.decode("utf-8"))["error"],
                         self.app.GATE_BLOCKED_MESSAGE)

    def test_the_docx_route_serves_a_good_paper(self):
        self._with_task(self.good)
        resp = self.client.get("/api/tasks/t1/docx", headers=self.headers)
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data.startswith(b"PK"))

    def test_the_owner_gets_one_notice_not_one_per_click(self):
        self._with_task(self.bad)
        for _ in range(3):
            self.client.get("/api/tasks/t1/pdf", headers=self.headers)
        self.assertEqual(len(self.owner_notices), 1, self.owner_notices)
        self.assertIn("ورقة اتوقفت", self.owner_notices[0])

    def test_a_second_reason_notifies_again(self):
        """لو الورقة وقعت بسبب تاني، الرسالة التانية ليها لزمة."""
        sent = []
        first = [{"check": "empty_brackets", "page": 1, "detail": ""}]
        second = [{"check": "blank_page", "page": 3, "detail": ""}]
        with mock.patch.object(dg, "gate", side_effect=[(False, first),
                                                        (False, second)]):
            dg.gate_or_block(b"x", {}, "paper", notify=sent.append)
            dg.gate_or_block(b"x", {}, "paper", notify=sent.append)
        self.assertEqual(len(sent), 2, sent)

    def test_once_false_always_notifies(self):
        """مسار تيليجرام تسليم حدث، مش دوسة — رسالته مش بتتخزن."""
        sent = []
        fails = [{"check": "empty_brackets", "page": 1, "detail": ""}]
        with mock.patch.object(dg, "gate", return_value=(False, fails)):
            for _ in range(2):
                dg.gate_or_block(b"x", {}, "paper", notify=sent.append, once=False)
        self.assertEqual(len(sent), 2)

    def test_with_pypdf_missing_the_download_still_works(self):
        self._with_task(self.bad)
        with _no_pypdf():
            resp = self.client.get("/api/tasks/t1/pdf", headers=self.headers)
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data.startswith(b"%PDF"))
        self.assertEqual(self.owner_notices, [])


class TestTheLibraryRoutes(_PdfCache):

    def setUp(self):
        super().setUp()
        import app as app_module
        self.app = app_module
        self.app.app.config["TESTING"] = True
        self.client = self.app.app.test_client()
        from config import PORT
        self.headers = {"Host": "localhost:%s" % PORT}
        dg.reset_notices()
        patcher = mock.patch.object(
            self.app, "_pdf_bytes_for",
            side_effect=lambda result, template="ministry", cache=None:
            self.bad_pdf if not result.get("references") else self.good_pdf)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _library(self, result):
        tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False,
                                          encoding="utf-8")
        json.dump(result, tmp)
        tmp.close()
        self.addCleanup(os.unlink, tmp.name)
        patcher = mock.patch.object(self.app, "_library_file",
                                    return_value=Path(tmp.name))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_blocked_variant_pdf_is_503(self):
        self._library(self.bad)
        resp = self.client.get("/api/library/project/abc/variant/1/pdf",
                               headers=self.headers)
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(json.loads(resp.data.decode("utf-8"))["error"],
                         self.app.GATE_BLOCKED_MESSAGE)

    def test_a_blocked_variant_docx_is_503(self):
        self._library(self.bad)
        resp = self.client.get("/api/library/project/abc/variant/1/docx",
                               headers=self.headers)
        self.assertEqual(resp.status_code, 503)

    def test_a_good_variant_still_downloads(self):
        self._library(self.good)
        pdf = self.client.get("/api/library/project/abc/variant/1/pdf",
                              headers=self.headers)
        docx = self.client.get("/api/library/project/abc/variant/1/docx",
                               headers=self.headers)
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.data.startswith(b"%PDF"))
        self.assertEqual(docx.status_code, 200)
        self.assertTrue(docx.data.startswith(b"PK"))


class TestWhenPypdfIsMissing(unittest.TestCase):

    def test_the_gate_lets_the_paper_through(self):
        with _no_pypdf():
            ok, fails = dg.gate(b"not even a pdf", {"references": []}, "x")
        self.assertTrue(ok)
        self.assertEqual(fails, [])

    def test_the_owner_hears_once_and_it_says_papers_are_unchecked(self):
        sent = []
        with tempfile.TemporaryDirectory() as tmp, _no_pypdf(), \
                mock.patch.object(dg, "_state_dir", return_value=tmp), \
                redirect_stdout(io.StringIO()):
            first = dg.announce_if_off(send=sent.append)
            second = dg.announce_if_off(send=sent.append)
        self.assertTrue(first)
        self.assertFalse(second)
        self.assertEqual(len(sent), 1)
        self.assertIn("pypdf", sent[0])
        self.assertIn("من غير فحص", sent[0])

    def test_nothing_happens_when_pypdf_is_there(self):
        sent = []
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertFalse(dg.announce_if_off(send=sent.append))
        self.assertEqual(sent, [])
        self.assertEqual(buf.getvalue(), "")


class TestTheWorkerHoldsThePaper(_PdfCache):
    """المهمة نفسها: الطالب مايتقالوش خلص، ومايوصلوش ملف، لو الورقة وقفت."""

    def setUp(self):
        super().setUp()
        import tests.test_acceptance as acc
        self.acc = acc
        self.db = acc.TempDB("setUp")
        self.db.setUp()
        self.addCleanup(self.db.tearDown)
        self.messages, self.documents, self.student_notices = [], [], []
        for name, target in (("send_message", self.messages),
                             ("send_document", self.documents)):
            patcher = mock.patch.object(
                tg_notify, name,
                side_effect=lambda *a, _t=target, **k: _t.append(a) or True)
            patcher.start()
            self.addCleanup(patcher.stop)
        env = mock.patch.object(tg_notify, "_env", return_value=("tok", "chat"))
        env.start()
        self.addCleanup(env.stop)
        patcher = mock.patch("tg_bot.notify",
                             side_effect=lambda *a, **k:
                             self.student_notices.append(a))
        patcher.start()
        self.addCleanup(patcher.stop)

    def _run(self, result):
        import task_manager as tm
        import research_engine
        task_id = tm.create_task({"task_type": "research",
                                  "title": "أثر التحول الرقمي",
                                  "origin_chat": "555"}, created_by="وليد عيسى")
        tm.update_task(task_id, status="running")
        with mock.patch.object(research_engine.ResearchEngine, "generate_project",
                               return_value=result), \
                mock.patch.object(tm, "prebuild_pdf", return_value=None):
            tm._ai_worker(task_id, __import__("threading").Event())
        return task_id

    def test_a_blocked_paper_reaches_nobody(self):
        task_id = self._run(self.bad)
        self.assertEqual(self.documents, [])
        self.assertEqual(self.student_notices, [])
        self.assertEqual(len(self.messages), 1)
        self.assertIn("ورقة اتوقفت", self.messages[0][0])
        self.assertIn(task_id, self.messages[0][0])

    def test_a_passing_paper_still_notifies_and_sends(self):
        self._run(self.good)
        self.assertEqual(len(self.documents), 2)
        self.assertEqual(len(self.student_notices), 1)
        self.assertTrue(any("خلص البحث" in m[0] for m in self.messages))


class TestTheDownloadButtonNeverHandsOutABlockedPaper(unittest.TestCase):
    """الزرار: 503 من البوابة مش فشل شبكة — مفيش fallback لـhtml2pdf.
    (التشغيل الفعلي للدوال بينود في tests/button_proof.js، وده الحرس اللي بيتشغل في CI.)
    """

    @classmethod
    def setUpClass(cls):
        cls.js = (BASE / "static" / "js" / "app.js").read_text(encoding="utf-8")

    def _fn(self, name):
        for line in self.js.splitlines():
            if line.startswith(name):
                return line
        self.fail("مش لاقي %s في app.js" % name)

    def test_the_server_pdf_reports_blocked_separately(self):
        fn = self._fn("async function _serverPDF(")
        self.assertIn("r.status===503", fn)
        self.assertIn("return 'blocked'", fn)

    def test_both_download_buttons_stop_on_blocked(self):
        for name in ("async function dlPDF(", "async function dlPDFFromTask("):
            with self.subTest(name=name):
                self.assertIn("st==='blocked'", self._fn(name))

    def test_the_fallback_still_exists_for_real_failures(self):
        self.assertIn("html2pdf()", self._fn("async function dlPDF("))
        self.assertIn("dlPDFFrom('hPaper')", self._fn("async function dlPDFFromTask("))


if __name__ == "__main__":
    unittest.main()
