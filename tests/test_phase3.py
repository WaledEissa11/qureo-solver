"""tests/test_phase3.py — الحالات اللي كانت مش مغطاة: مدخلات غلط، فشل، تصدير، ذاكرة التخزين."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import app as app_module
import database
import stats as stats_module
import task_manager as tm
from config import PORT

HOST = f"localhost:{PORT}"


def headers():
    return {"Host": HOST}


class TestResearchPayloadValidation(unittest.TestCase):
    def setUp(self):
        app_module.app.config["TESTING"] = True
        self.client = app_module.app.test_client()

    def post(self, payload):
        return self.client.post("/api/research", json=payload, headers=headers())

    def test_empty_title_rejected(self):
        r = self.post({"title": "   ", "team": "وليد, محمد"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("عنوان", r.get_json()["error"])

    def test_single_name_accepted(self):
        # فريق من طالب واحد مسموح — الحد الأدنى بقى 1
        with mock.patch("app.tm.start_research_tasks", return_value=["task-1"]) as start:
            r = self.post({"title": "عنوان", "team": "وليد"})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(start.call_args[0][0][0]["team"], "وليد")

    def test_no_names_rejected(self):
        r = self.post({"title": "عنوان", "team": "   "})
        self.assertEqual(r.status_code, 400)
        self.assertIn("اسم واحد", r.get_json()["error"])

    def test_six_names_rejected(self):
        r = self.post({"title": "عنوان", "team": "a, b, c, d, e, f"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("5", r.get_json()["error"])

    def test_duplicate_names_rejected(self):
        r = self.post({"title": "عنوان", "team": "وليد, محمد, وليد"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("متكرر", r.get_json()["error"])

    def test_name_without_letters_rejected(self):
        r = self.post({"title": "عنوان", "team": "123, 456"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("حروف", r.get_json()["error"])

    def test_overlong_title_rejected(self):
        r = self.post({"title": "ع" * 301, "team": "وليد, محمد"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("طويل", r.get_json()["error"])

    def test_overlong_sub_questions_rejected(self):
        r = self.post({"title": "عنوان", "team": "وليد, محمد", "sub_questions": "س" * 2001})
        self.assertEqual(r.status_code, 400)

    def test_arabic_comma_and_newlines_split_the_team(self):
        with mock.patch("app.tm.start_research_tasks", return_value=["task-1"]) as start:
            r = self.post({"title": "عنوان", "team": "وليد، محمد\nسارة"})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(start.call_args[0][0][0]["team"], "وليد, محمد, سارة")

    def test_valid_payload_starts_a_task(self):
        # المسار الحالي يبدأ دفعة مهام؛ نعمل mock للواجهة الفعلية بدل الدالة القديمة
        # start_research_task. الـID الحقيقي UUID قصير، فلا نختبر قيمة عشوائية هنا.
        with mock.patch("app.tm.start_research_tasks", return_value=["task-9"]) as start:
            r = self.post({"title": "أثر التحول الرقمي", "team": "وليد, محمد",
                           "subject": "اللغة العربية", "mode": "guided"})
        self.assertEqual(r.status_code, 201)
        self.assertTrue(r.get_json()["success"])
        self.assertEqual(r.get_json()["task_id"], "task-9")
        self.assertEqual(start.call_args[0][0][0]["title"], "أثر التحول الرقمي")


class TestJSONExport(unittest.TestCase):
    def setUp(self):
        app_module.app.config["TESTING"] = True
        self.client = app_module.app.test_client()

    def _task(self, status="completed", payload=None):
        return {"id": "t1", "status": status,
                "checkpoint_data": json.dumps(payload) if payload is not None else None}

    def test_completed_task_returns_json_file(self):
        payload = {"result": {"title": "عنوان", "subject": "اللغة العربية"}, "original_data": {"title": "عنوان"}}
        with mock.patch("app.tm.get_task", return_value=self._task(payload=payload)):
            r = self.client.get("/api/tasks/t1/json", headers=headers())
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.mimetype, "application/json")
        self.assertIn("attachment", r.headers["Content-Disposition"])
        body = json.loads(r.get_data(as_text=True))
        self.assertEqual(body["result"]["title"], "عنوان")
        self.assertEqual(body["task_id"], "t1")

    def test_running_task_has_no_export(self):
        with mock.patch("app.tm.get_task", return_value=self._task(status="running")):
            r = self.client.get("/api/tasks/t1/json", headers=headers())
        self.assertEqual(r.status_code, 400)

    def test_missing_task_is_404(self):
        with mock.patch("app.tm.get_task", return_value=None):
            r = self.client.get("/api/tasks/nope/json", headers=headers())
        self.assertEqual(r.status_code, 404)


class TestTopicsCache(unittest.TestCase):
    def setUp(self):
        app_module.app.config["TESTING"] = True
        self.client = app_module.app.test_client()

    def test_known_subject_returns_ten_topics(self):
        r = self.client.get("/api/research/topics?subject=اللغة العربية", headers=headers())
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.get_json()["topics"]), 10)

    def test_unknown_subject_returns_empty_list(self):
        r = self.client.get("/api/research/topics?subject=مادة غير موجودة", headers=headers())
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["topics"], [])

    def test_second_read_comes_from_cache(self):
        first = app_module.load_topics()
        second = app_module.load_topics()
        self.assertIs(first, second)


class TestLogTail(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.old_db_path = database.DB_PATH
        database.DB_PATH = Path(self.temp_dir.name) / "test.db"
        database.init_db()
        self.addCleanup(setattr, database, "DB_PATH", self.old_db_path)
        self.addCleanup(self.temp_dir.cleanup)

    def test_limit_returns_newest_lines_in_order(self):
        task_id = tm.create_task()
        for i in range(10):
            tm.add_log(task_id, f"سطر {i}")
        tail = tm.get_task_logs(task_id, limit=3)
        self.assertEqual([row["message"] for row in tail], ["سطر 7", "سطر 8", "سطر 9"])
        self.assertEqual(len(tm.get_task_logs(task_id)), 10)


class TestBuilders(unittest.TestCase):
    def test_docx_builder_returns_zip(self):
        from docx_builder import build_docx_bytes
        data = {"cover": {"team": ["وليد", "محمد"], "ministry": "وزارة"},
                "subject": "اللغة العربية", "title": "عنوان",
                "index": ["الغلاف"], "introduction": "مقدمة",
                "individual_research": [{"student_name": "وليد", "question": "س",
                                         "heading": "ع", "paragraphs": ["ف"], "key_points": ["ن"]}],
                "practical_application": "ت", "conclusion": "خ",
                "references": ["ر1"], "ai_disclosure": "إ"}
        out = build_docx_bytes(data)
        self.assertTrue(out.startswith(b"PK"))
        self.assertGreater(len(out), 500)

    def test_pdf_builder_returns_pdf(self):
        import pdf_builder
        try:
            pdf_builder._pick_font()
        except Exception:
            self.skipTest("no Arabic font on this machine")
        data = {"cover": {"team": ["وليد", "محمد"], "ministry": "وزارة"},
                "subject": "اللغة العربية", "title": "عنوان", "index": ["الغلاف"],
                "introduction": "مقدمة", "individual_research": [],
                "practical_application": "", "conclusion": "خلاصة",
                "references": ["ر1"], "ai_disclosure": "إقرار"}
        out = pdf_builder.build_pdf_bytes(data)
        self.assertTrue(out.startswith(b"%PDF"))
        self.assertGreater(len(out), 800)


class TestStats(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.old_db_path = database.DB_PATH
        database.DB_PATH = Path(self.temp_dir.name) / "test.db"
        database.init_db()
        self.addCleanup(setattr, database, "DB_PATH", self.old_db_path)
        self.addCleanup(self.temp_dir.cleanup)

    def test_empty_database_returns_zeros(self):
        s = stats_module.compute_stats()
        self.assertEqual(s["total"], 0)
        self.assertEqual(s["success_rate"], 0)
        self.assertEqual(s["bad_rows"], 0)

    def test_broken_checkpoint_is_counted_not_swallowed(self):
        task_id = tm.create_task()
        with database.get_db() as db:
            db.execute("UPDATE tasks SET status='completed', checkpoint_data='{not json' WHERE id=?",
                       (task_id,))
        s = stats_module.compute_stats()
        self.assertEqual(s["total"], 1)
        self.assertEqual(s["bad_rows"], 1)


class TestHTTPErrors(unittest.TestCase):
    def setUp(self):
        app_module.app.config["TESTING"] = True
        self.client = app_module.app.test_client()

    def test_method_not_allowed_is_json(self):
        r = self.client.put("/health", headers=headers())
        self.assertEqual(r.status_code, 405)
        self.assertEqual(r.get_json()["error"], "Method not allowed")


class TestResearchSpec(unittest.TestCase):
    def _data(self, **over):
        data = {
            "subject": "اللغة العربية", "title": "عنوان",
            "cover": {"ministry": "وزارة", "directorate": "إدارة", "grade": "الصف الثاني الثانوي",
                      "academic_year": "2026 / 2027", "subject": "اللغة العربية", "title": "عنوان",
                      "team": ["وليد", "محمد", "سارة", "عمر"]},
            "index": ["الغلاف"], "introduction": "مقدمة",
            "main_question": "إلى أي مدى أثر التحول الرقمي على الهوية اللغوية؟",
            "word_budget": {"shared": 900, "individual": 2400, "total": 3300},
            "presentation_plan": {"total_minutes": 15, "per_student_minutes": 3},
            "individual_research": [
                {"student_name": "وليد", "role": "جمع المصادر", "executed_part": "تحليل الاستبيان",
                 "question": "س1", "paragraphs": ["ف"]},
                {"student_name": "محمد", "role": "كتابة الفصول", "executed_part": "مراجعة المراجع",
                 "question": "س2", "paragraphs": ["ف"]},
                {"student_name": "سارة", "role": "التحليل", "executed_part": "تحليل البيانات",
                 "question": "س3", "paragraphs": ["ف"]},
                {"student_name": "عمر", "role": "المراجع", "executed_part": "توثيق المصادر",
                 "question": "س4", "paragraphs": ["ف"]}],
            "practical_application": "تطبيق", "conclusion": "خلاصة",
            "references": ["مرجع موثق بالكامل (2020). دار النشر، القاهرة."], "ai_disclosure": "إقرار",
        }
        data.update(over)
        return data

    def _ctx(self, **over):
        ctx = {"topics": {"اللغة العربية": ["عنوان"]}, "spec_words_min": 3000, "spec_words_max": 5000}
        ctx.update(over)
        return ctx

    def test_confirmed_rules_pass_on_a_complete_paper(self):
        import research_spec
        result = research_spec.check(self._data(), ctx=self._ctx())
        fails = [i["id"] for i in result["items"] if i["status"] == "fail"]
        self.assertNotIn("individual_attribution", fails)
        self.assertNotIn("topic_from_suggested", fails)
        self.assertNotIn("team_size_4_5", fails)

    def test_missing_role_fails_attribution(self):
        import research_spec
        data = self._data(individual_research=[
            {"student_name": "وليد", "question": "س1", "paragraphs": ["ف"]},
            {"student_name": "محمد", "question": "س2", "paragraphs": ["ف"]},
            {"student_name": "سارة", "question": "س3", "paragraphs": ["ف"]},
            {"student_name": "عمر", "question": "س4", "paragraphs": ["ف"]}])
        result = research_spec.check(data, ctx=self._ctx())
        self.assertIn("individual_attribution", [i["id"] for i in result["items"] if i["status"] == "fail"])

    def test_six_members_flag_the_ministry_ceiling(self):
        import research_spec
        data = self._data()
        data["cover"]["team"] = ["a", "b", "c", "d", "e", "f"]
        result = research_spec.check(data, ctx=self._ctx())
        item = [i for i in result["items"] if i["id"] == "team_size_4_5"][0]
        self.assertEqual(item["status"], "fail")
        self.assertIn("4-5", item["detail"])

    def test_manual_and_default_rules_are_never_counted_as_pass(self):
        import research_spec
        result = research_spec.check(self._data(), ctx=self._ctx())
        self.assertGreater(result["manual"], 0)
        self.assertGreater(result["defaults"], 0)
        self.assertEqual(result["enforced"], result["passed"] + result["failed"])
        self.assertNotIn("manual", [i["status"] for i in result["items"] if i["status"] == "pass"])

    def test_unconfirmed_rules_carry_no_official_source(self):
        import research_spec
        for rule in research_spec.SPEC["rules"]:
            if rule["tier"] == research_spec.TIER_UNCONFIRMED:
                self.assertIn("مفيش مصدر", rule["source"])
            if rule["tier"] == research_spec.TIER_CONFIRMED:
                self.assertIn("قرار وزاري", rule["source"])

    def test_editable_default_is_used_when_set(self):
        import research_spec
        result = research_spec.check(self._data(), ctx=self._ctx(spec_citation_style="APA 7"))
        item = [i for i in result["items"] if i["id"] == "citation_style"][0]
        self.assertEqual(item["status"], "default")
        self.assertEqual(item["detail"], "APA 7")


if __name__ == "__main__":
    unittest.main(verbosity=2)


class TestTeamSizeGate(unittest.TestCase):
    def _data(self, n):
        names = ["a", "b", "c", "d", "e", "f"][:n]
        return {"subject": "اللغة العربية", "title": "عنوان",
                "cover": {"ministry": "و", "directorate": "د", "grade": "ص",
                          "academic_year": "2026 / 2027", "subject": "اللغة العربية",
                          "title": "عنوان", "team": names},
                "index": ["x"], "introduction": "مقدمة",
                "main_question": "سؤال رئيسي", "word_budget": {"total": 3500},
                "presentation_plan": {"total_minutes": 15, "per_student_minutes": 3},
                "individual_research": [{"student_name": n_, "role": "دور", "executed_part": "جزء",
                                         "question": "س", "paragraphs": ["ف"]} for n_ in names],
                "practical_application": "ت", "conclusion": "خ" * 400,
                "references": ["مرجع موثق بالكامل (2020). دار النشر، القاهرة."],
                "ai_disclosure": "إقرار"}

    def test_three_members_fail_the_published_team_size(self):
        import research_spec
        result = research_spec.check(self._data(3), ctx={"topics": {}, "spec_words_min": 3000,
                                                         "spec_words_max": 5000})
        item = [i for i in result["items"] if i["id"] == "team_size_4_5"][0]
        self.assertEqual(item["status"], "fail")
        self.assertIn("4-5", item["detail"])

    def test_four_members_pass(self):
        import research_spec
        result = research_spec.check(self._data(4), ctx={"topics": {}, "spec_words_min": 3000,
                                                         "spec_words_max": 5000})
        item = [i for i in result["items"] if i["id"] == "team_size_4_5"][0]
        self.assertEqual(item["status"], "pass")


class TestTeamSizeConsistency(unittest.TestCase):
    """الرقم المعلن (4-5) لازم يبقى واحد في الفورم والإنچين والسبيك — مش وصف، ده فحص."""

    def setUp(self):
        import research_spec
        self.spec = research_spec
        self.root = Path(__file__).resolve().parent.parent

    def test_form_counter_matches_spec(self):
        js = (self.root / "static" / "js" / "app.js").read_text(encoding="utf-8")
        import re
        m = re.search(r"من (\d+)-(\d+) طلاب", js)
        self.assertIsNotNone(m, "عداد الفريق مش موجود في app.js")
        self.assertEqual((int(m.group(1)), int(m.group(2))),
                         (self.spec.TEAM_MIN, self.spec.TEAM_MAX))

    def test_confirm_dialog_matches_spec(self):
        js = (self.root / "static" / "js" / "app.js").read_text(encoding="utf-8")
        import re
        m = re.search(r"الفريق من (\d+) إلى (\d+) طلاب", js)
        self.assertIsNotNone(m, "رسالة التأكيد مش موجودة في app.js")
        self.assertEqual((int(m.group(1)), int(m.group(2))),
                         (self.spec.TEAM_MIN, self.spec.TEAM_MAX))

    def test_form_label_and_hint_match_spec(self):
        html = (self.root / "templates" / "index.html").read_text(encoding="utf-8")
        import re
        found = re.findall(r"(\d+)-(\d+) (?:طلاب|أسماء)", html)
        self.assertTrue(found, "مفيش لابل 4-5 في index.html")
        for lo, hi in found:
            self.assertEqual((int(lo), int(hi)), (self.spec.TEAM_MIN, self.spec.TEAM_MAX))

    def test_engine_warning_fires_outside_the_published_range(self):
        import research_engine
        for n in (2, 3, 6):
            self.assertTrue(research_engine.team_size_warning(["x"] * n),
                            f"مفيش تحذير عند {n} أعضاء")
        for n in (4, 5):
            self.assertEqual(research_engine.team_size_warning(["x"] * n), "",
                             f"تحذير مش في محله عند {n} أعضاء")

    def test_six_members_are_not_silently_dropped(self):
        import research_engine
        self.assertGreater(research_engine.MAX_TEAM_HARD_CAP, self.spec.TEAM_MAX,
                           "الحد الصلب لازم يعدّي 5 عشان الفريق 6 يتكتب فيه تحذير بدل ما يتقص")
        self.assertIn("6", research_engine.team_size_warning(["x"] * 6))
