"""tests/test_acceptance.py — لجنة قبول للـ12 بند اللي واليد رجعهم في المراجعة.

قواعد الملف:
- كل تست بيشغّل الكود الحقيقي: المحرك، قاعدة البيانات، باير الـPDF والوورد،
  سيرفر HTTP محلي حقيقي للردود (200/403/404/429/500/timeout/redirect).
- الموديل الوهمي مستخدم في TestPipelineWithStubModel بس، واسم الكلاس بيقول
  كده: المسار الحقيقي اتجرّب، النص نفسه مولّد صناعيًا مش من موديل حقيقي.
- اللي محتاج مفتاح AI حقيقي أو جهاز واليد بيتخطى بـ skipTest ورسالة بتقول
  الأمر اللي يتشغل. مفيش تست بيعدّي وهو مش بيقيس حاجة.
"""
import os
import io
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import requests

BASE = Path(__file__).resolve().parent.parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import ai_providers
import database
import docx_builder
import pdf_builder
import research_engine
import reference_verify
import research_spec
import source_check
import style_guard
import task_manager as tm

BANNED = ["في ختام هذا البحث", "من الجدير بالذكر", "لا يخفى على أحد", "لا شك أن",
          "تجدر الإشارة إلى أن", "سنتناول في هذا البحث", "في عصر التكنولوجيا",
          "مما لا شك فيه", "خلاصة القول"]

from config import PORT

HOST_HEADERS = {"Host": f"localhost:{PORT}"}


def form_subjects():
    """المواد زي ما هي مكتوبة في الفورم بالظبط — مش قايمة مكتوبة هنا."""
    html = (BASE / "templates" / "index.html").read_text(encoding="utf-8")
    found = re.findall(r'<option value="([^"]+)">', html)
    return [s for s in found if s.strip()]


SUBJECTS = form_subjects()
CORE_SUBJECTS = ["اللغة العربية", "التاريخ", "الرياضيات", "العلوم المتكاملة"]

OLD_MODULES = ["tests.test_api", "tests.test_phase3",
               "tests.test_style_and_sources", "tests.test_task_manager"]
MODES = ["express", "guided"]

TEAM4 = ["وليد عيسى", "محمد أحمد", "سارة علي", "عمر حسن"]
TEAM5 = TEAM4 + ["نورهان سامي"]
TEAM6 = TEAM5 + ["كريم فؤاد"]


def words(text):
    return [w for w in re.split(r"\s+", str(text or "")) if w.strip()]


def walk_strings(node, out=None):
    """كل النصوص في أي بنية JSON — عشان نفحص البحث كله، مش حقول مختارة."""
    if out is None:
        out = []
    if isinstance(node, str):
        out.append(node)
    elif isinstance(node, dict):
        for v in node.values():
            walk_strings(v, out)
    elif isinstance(node, (list, tuple)):
        for v in node:
            walk_strings(v, out)
    return out


def norm_ar(text):
    """توحيد عربي للمقارنة: أشكال العرض، التشكيل، الألف/الياء، علامات الترقيم."""
    text = unicodedata.normalize("NFKC", str(text or ""))
    text = re.sub(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]", "", text)
    text = text.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    text = text.replace("ى", "ي").replace("ة", "ه")
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


class Case(unittest.TestCase):
    """قاعدة لكل تست في الملف: بتسجل الدليل (البيانات/المتوقع/الفعلي) للريبورت."""

    def note(self, **fields):
        if not hasattr(self, "_evidence"):
            self._evidence = []
        self._evidence.append(fields)

    def evidence_list(self):
        return getattr(self, "_evidence", [])


class TempDB(Case):
    """قاعدة بيانات معزولة لكل تست — مفيش لمس لبيانات واليد."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._old_db = database.DB_PATH
        database.DB_PATH = Path(self.tmp.name) / "acceptance.db"
        database.init_db()
        self.addCleanup(setattr, database, "DB_PATH", self._old_db)
        # فحص المراجع الشبكي بيتقفل هنا عن قصد: بيتقاس لوحده في
        # TestReferenceStatusClasses على سيرفر محلي حقيقي.
        database.set_setting("check_sources", "0")
        # المحرك بينام ثانية بين كل طالب وطالب (تهدئة للـAPI الحقيقي). في
        # التستات اللي مش بتقيس الزمن بنعدّ النداءات بدل ما نستنى — والنداء
        # نفسه متأكد في test_engine_pauses_between_students.
        self._sleep = mock.patch("research_engine.time.sleep", return_value=None)
        self._sleep.start()
        self.addCleanup(self._sleep.stop)


# --------------------------------------------------------------------------
# الموديل الوهمي: بيرد على برومبتات المحرك الحقيقية
# --------------------------------------------------------------------------
class StubModel:
    """موديل صناعي. المسار (المحرك، الحقول، الحفظ، البناء) حقيقي؛ النص مش من موديل."""

    def __init__(self, team=None, inject_banned=False, stubborn=False,
                 fail_on=None, short_individual=False, refs=None):
        self.team = list(team or TEAM4)
        self.inject_banned = inject_banned
        self.stubborn = stubborn
        self.fail_on = fail_on
        self.short_individual = short_individual
        self.refs = refs
        self.practical_list = False
        self.prompts = []

    # --- نصوص الاختبار ---
    def _words_text(self, seed, n):
        unit = f"{seed} قرأ الطلاب 40 نصا قصير على الشاشة ولاحظوا فرق واضح في السرعة والفهم."
        parts = []
        while len(" ".join(parts).split()) < n:
            parts.append(unit)
        text = " ".join(parts)
        if self.inject_banned:
            text = "من الجدير بالذكر أن التعليم تغير. " + text
        return text

    def _practical_with_broken_list(self):
        """نفس الشكل اللي ظهر على جهاز واليد: ترقيم بيرجع لـ1 على جملة ختامية."""
        return ("1. مسطرة\n2. خيط\n3. موبايل\n"
                "1. كل الأدوات دي موجودة في البيت، مش هتشتري حاجة غالية\n"
                + self._long("التطبيق العملي", 260))

    def _para(self, seed, n=180):
        return self._words_text(seed, n)

    def _long(self, seed, n=480):
        return self._words_text(seed, n)

    def _rewrite_of(self, sentence):
        if self.stubborn:
            return "لا شك أن التعليم تغير."
        return "الطلاب قرأوا أكتر لما القراءة بقت على الشاشة، والفرق بان في السرعة."

    # --- الردود ---
    def call_json(self, prompt, max_tokens=8192, required_keys=None):
        self.prompts.append(prompt)
        if self.fail_on and self.fail_on in prompt:
            raise requests.exceptions.ConnectionError("شبكة مقطوعة (اختبار)")

        if "أنت محرر لغوي عربي" in prompt:
            block = prompt.split("الجمل:", 1)[1].split("أرجع JSON فقط", 1)[0]
            sentences = json.loads(block.strip())
            return {"rewrites": [{"old": s, "new": self._rewrite_of(s)} for s in sentences]}

        if "اقترح 5 مراجع" in prompt:
            return {"references": self.refs or [
                f"مرجع بديل {i} (202{i}). دار النشر، القاهرة. https://example.org/r{i}"
                for i in range(1, 6)]}

        if "اكتب البحث الفردي للطالب رقم" in prompt:
            name = prompt.split("الطالب: ", 1)[1].split(" |", 1)[0].strip()
            paras = [self._para(f"{name} {i}", 20) for i in range(4)] if self.short_individual \
                else [self._para(f"{name} {i}") for i in range(4)]
            return {"student_name": name, "question": "سؤال فرعي", "heading": "عنوان البحث",
                    "role": f"دور {name} في الفريق",
                    "executed_part": f"الجزء اللي {name} نفذه بنفسه",
                    "paragraphs": paras,
                    "key_points": [f"نقطة {i} لـ{name}" for i in range(1, 5)]}

        if "لدينا بحث فردي للطالب" in prompt:
            name = prompt.split("لدينا بحث فردي للطالب ", 1)[1].split(" في مشروع", 1)[0].strip()
            return {"student_name": name, "question": "سؤال فرعي", "heading": "عنوان البحث",
                    "paragraphs": [self._para(f"توسيع {name} {i}") for i in range(4)],
                    "key_points": [f"نقطة موسعة {i} لـ{name}" for i in range(1, 5)]}

        if "لدينا قسم" in prompt or "لدينا نص بعنوان" in prompt:
            return {"text": self._long("توسيع")}

        return self._master(prompt)

    def _master(self, prompt):
        match = re.search(r"الفريق: (\[.*?\])\s*\|", prompt, re.S)
        team = json.loads(match.group(1)) if match else self.team
        return {
            "title": "أثر التحول الرقمي على اللغة العربية", "subject": "اللغة العربية",
            "language": "العربية", "theme_color": "أخضر زيتي / ذهبي",
            "ai_disclosure": "تم استخدام أدوات الذكاء الاصطناعي في تنظيم الأفكار.",
            "index": ["المقدمة", "البحث الفردي", "التطبيق العملي", "الخلاصة", "المراجع"],
            "cover": {"ministry": "وزارة التربية والتعليم والتعليم الفني",
                      "directorate": "الإدارة التعليمية", "grade": "الصف الثاني الثانوي - نظام البكالوريا",
                      "academic_year": "2026 / 2027", "subject": "اللغة العربية",
                      "title": "أثر التحول الرقمي على اللغة العربية", "team": team,
                      "supervisor": "تحت إشراف معلم المادة"},
            "introduction": self._long("المقدمة"),
            "main_question": "إزاي التحول الرقمي أثر على اللغة العربية عند الشباب؟",
            "word_budget": {"total": 3500},
            "presentation_plan": {"total_minutes": 15,
                                  "per_student_minutes": max(1, 15 // max(1, len(team)))},
            "practical_application": (self._practical_with_broken_list()
                                      if self.practical_list
                                      else self._long("التطبيق العملي", 320)),
            "conclusion": self._long("الخلاصة"),
            "references": self.refs or [
                "مجمع اللغة العربية (2024). معجم المصطلحات. القاهرة. https://example.org/a",
                "دراسة أثر التقنية (2023). مجلة محكمة. https://example.org/b"],
            "slides": [{"slide_title": f"شريحة {i}", "bullets": [f"نقطة {i}"]} for i in range(1, 7)],
        }


def engine_with(stub):
    engine = research_engine.ResearchEngine()
    engine.chain = stub
    return engine


def run_paper(stub, mode="express", subject="اللغة العربية", team=None):
    return engine_with(stub).generate_project({
        "title": "أثر التحول الرقمي على اللغة العربية",
        "subject": subject,
        "team": ", ".join(team or stub.team),
        "mode": mode,
        "output_language": "العربية",
    })


# --------------------------------------------------------------------------
# 1) بحث كامل في كل مسار دراسة
# --------------------------------------------------------------------------
class TestPipelineWithStubModel(TempDB):
    """المحرك الحقيقي، الموديل صناعي. البنية والفحوصات والحفظ حقيقية."""

    def test_full_paper_in_every_mode_and_subject(self):
        ran = []
        for mode in MODES:
            for subject in CORE_SUBJECTS[:3]:
                with self.subTest(mode=mode, subject=subject):
                    result = run_paper(StubModel(), mode=mode, subject=subject)
                    ran.append((mode, subject))
                    self.assertEqual(len(result["individual_research"]), len(TEAM4))
                    for sec in result["individual_research"]:
                        self.assertTrue(sec.get("role"), "دور الطالب ناقص")
                        self.assertTrue(sec.get("executed_part"), "الجزء المنفذ ناقص")
                        self.assertGreaterEqual(sec.get("word_count", 0), 580)
                        self.assertGreaterEqual(len(sec.get("paragraphs") or []), 4)
                    self.assertGreaterEqual(len(result.get("references") or []), 2)
                    self.assertTrue(result.get("introduction"))
                    self.assertTrue(result.get("conclusion"))
                    self.assertTrue(result.get("practical_application"))
                    self.assertIn("spec_check", result)
                    self.assertIn("ministry_compliance", result)
        self.assertEqual(len(ran), len(MODES) * len(CORE_SUBJECTS[:3]))
        self.note(papers=len(ran), modes="+".join(MODES), subjects=len(CORE_SUBJECTS[:3]), students_per_paper=len(TEAM4), sections=len(result["individual_research"]), refs=len(result["references"]))

    def test_check_sources_setting_reaches_the_engine(self):
        """الإعداد لازم يوصل للمحرك فعلاً: ده كان عيب في مرحلة 4 (اتحفظ واتقرا غلط)."""
        database.set_setting("check_sources", "0")
        ctx_off = research_engine._spec_context().get("check_sources")
        result = run_paper(StubModel())
        mode_off = result["reference_check"]["mode"]
        database.set_setting("check_sources", "1")
        ctx_on = research_engine._spec_context().get("check_sources")
        self.assertEqual(ctx_off, "0")
        self.assertEqual(ctx_on, "1")
        self.assertEqual(mode_off, "off", "الإعداد مقفول والمحرك لسه بيفحص")
        self.assertGreaterEqual(len(result["references"]), 2, "المراجع اتشالت رغم إن الفحص مقفول")
        self.note(ctx_off=ctx_off, mode_with_off=mode_off, ctx_on=ctx_on,
                  refs_kept=len(result["references"]))

    def test_paper_survives_a_full_generate_and_store_roundtrip(self):
        result = run_paper(StubModel())
        task_id = tm.create_task({"task_type": "research", "title": "عنوان", "team": ", ".join(TEAM4)})
        tm.update_task(task_id, status="running")
        tm.save_checkpoint(task_id, 99, {"original_data": {"task_type": "research"},
                                         "result": result}, progress=100)
        tm.update_task(task_id, status="completed")
        stored = tm.get_task(task_id)
        self.assertEqual(stored["status"], "completed")
        back = json.loads(stored["checkpoint_data"])["result"]
        self.assertEqual(back["individual_research"][0]["student_name"],
                         result["individual_research"][0]["student_name"])
        self.note(task=task_id, status=stored["status"], sections=len(back["individual_research"]), checkpoint_bytes=len(stored["checkpoint_data"]))


class TestRealProviderGeneration(TempDB):
    """محتاج مفتاح AI حقيقي — بيتخطى هنا عن قصد."""

    def test_real_model_generates_a_full_paper(self):
        if os.getenv("BAHTHLAB_REAL_AI") != "1":
            self.skipTest("تست الموديل الحقيقي — BAHTHLAB_REAL_AI=1 لتشغيله")
        chain = ai_providers.AIChain()
        if not getattr(chain, "providers", None):
            self.skipTest("مفيش مفتاح AI على الجهاز ده. الأمر: python acceptance_phone.py "
                          "(بيقرا المفتاح من .env ويكتب exports/acceptance_report.txt)")
        result = research_engine.ResearchEngine().generate_project({
            "title": "أثر التحول الرقمي على اللغة العربية", "subject": "اللغة العربية",
            "team": ", ".join(TEAM4), "mode": "express", "output_language": "العربية"})
        self.assertEqual(len(result["individual_research"]), 4)


# --------------------------------------------------------------------------
# 2) العشرة موضوعات العربية
# --------------------------------------------------------------------------
class TestArabicTopics(TempDB):
    def setUp(self):
        super().setUp()
        self.topics = json.loads((BASE / "topics.json").read_text(encoding="utf-8"))

    def test_ten_topics_for_arabic(self):
        self.assertIn("اللغة العربية", self.topics)
        self.assertEqual(len(self.topics["اللغة العربية"]), 10)
        self.note(count=len(self.topics["اللغة العربية"]), sample=self.topics["اللغة العربية"][0][:45])

    def test_every_subject_in_the_form_has_ten_topics(self):
        """كل مادة في الفورم لازم يكون لها 10 موضوعات — ده اللي الطالب بيشوفه."""
        self.assertTrue(SUBJECTS, "مفيش مواد مقروءة من الفورم")
        for subject in SUBJECTS:
            with self.subTest(subject=subject):
                self.assertEqual(len(self.topics.get(subject) or []), 10,
                                 f"{subject} في الفورم ومفيش لها موضوعات")
        self.note(subjects_in_form=len(SUBJECTS), min_topics=min(len(self.topics.get(x) or []) for x in SUBJECTS), max_topics=max(len(self.topics.get(x) or []) for x in SUBJECTS))

    def test_each_arabic_topic_passes_the_topic_check(self):
        ctx = {"topics": self.topics}
        for topic in self.topics["اللغة العربية"]:
            with self.subTest(topic=topic):
                ok, detail = research_spec._check_topic_from_list(
                    {"title": topic, "subject": "اللغة العربية"}, ctx)
                self.assertTrue(ok, detail)
        self.note(topics_checked=len(self.topics["اللغة العربية"]), failed=0)

    def test_topics_endpoint_returns_ten(self):
        import app as app_module
        app_module.app.config["TESTING"] = True
        client = app_module.app.test_client()
        resp = client.get("/api/research/topics?subject=اللغة العربية", headers=HOST_HEADERS)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.get_json()["topics"]), 10)
        self.note(status=resp.status_code, topics=len(resp.get_json()["topics"]))


# --------------------------------------------------------------------------
# 3) فرق 4 و5 و6 طلاب
# --------------------------------------------------------------------------
class TestTeamSizes(TempDB):
    def test_four_and_five_are_clean_and_six_warns(self):
        for team, expected_warning in ((TEAM4, False), (TEAM5, False), (TEAM6, True)):
            with self.subTest(team=len(team)):
                result = run_paper(StubModel(team=team), team=team)
                self.assertEqual(len(result["individual_research"]), len(team),
                                 "عدد الأبحاث الفردية لازم يساوي عدد الطلاب (مفيش قص صامت)")
                names = [s["student_name"] for s in result["individual_research"]]
                self.assertEqual(sorted(names), sorted(team))
                self.assertEqual(len(set(names)), len(team), "اسم متكرر")
                warnings = " | ".join(result["warnings"])
                has_team_warning = "عدد أفراد الفريق" in warnings
                self.assertEqual(has_team_warning, expected_warning, warnings)
        self.note(teams="4,5,6", last_sections=len(result["individual_research"]), warning_at_6=("عدد أفراد الفريق" in " | ".join(result["warnings"])))

    def test_spec_gate_matches_the_engine(self):
        for team, status in ((TEAM4, "pass"), (TEAM5, "pass"), (TEAM6, "fail")):
            with self.subTest(team=len(team)):
                result = run_paper(StubModel(team=team), team=team)
                item = [i for i in result["spec_check"]["items"] if i["id"] == "team_size_4_5"][0]
                self.assertEqual(item["status"], status)
        self.note(expected="4:pass 5:pass 6:fail", last=item["status"], detail=item.get("detail", ""))

    def test_all_team_names_reach_the_word_file(self):
        import docx
        team = TEAM6
        result = run_paper(StubModel(team=team), team=team)
        doc = docx.Document(io.BytesIO(docx_builder.build_docx_bytes(result)))
        text = "\n".join(p.text for p in doc.paragraphs)
        for name in team:
            self.assertIn(name, text, f"{name} مش في الوورد")
        self.note(names=len(team), missing=0, docx_bytes=len(docx_builder.build_docx_bytes(result)))


# --------------------------------------------------------------------------
# 4) أصناف ردود HTTP للمراجع — سيرفر محلي حقيقي
# --------------------------------------------------------------------------
class _RefHandler(BaseHTTPRequestHandler):
    other_port = None
    served = 0          # كام طلب وصل السيرفر فعلًا (عدّاد مستقل عن عدّاد العميل)

    def log_message(self, *args):
        pass

    def _send(self, code, body="x", ctype="text/plain; charset=utf-8"):
        payload = body.encode("utf-8")
        try:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError):
            # العميل قفل الاتصال (حالة الـtimeout) — ده هو اللي التست بيقيسه
            pass

    def do_GET(self):
        type(self).served += 1
        path = self.path.split("?")[0]
        if path.startswith("/ok"):
            # صفحة فيها عنوان المصدر فعلاً: ده اللي الفحص الجديد بيطابقه.
            self._send(200, "<html><head><title>صفحة اختبار المصدر</title></head><body>"
                            + "<p>صفحة اختبار المصدر فيها نص كفاية للمطابقة.</p>" * 12
                            + "</body></html>", "text/html; charset=utf-8")
        elif path.startswith("/forbidden"):
            self._send(403, "forbidden")
        elif path.startswith("/missing"):
            self._send(404, "missing")
        elif path.startswith("/ratelimit"):
            self._send(429, "slow down")
        elif path.startswith("/error"):
            self._send(500, "boom")
        elif path.startswith("/slow"):
            # مش time.sleep عشان التستات بتلغي النوم المقصود للمحرك
            threading.Event().wait(2.0)
            self._send(200, "late")
        elif path.startswith("/redirect"):
            self.send_response(302)
            self.send_header("Location", f"http://localhost:{self.other_port}/ok")
            self.end_headers()
        else:
            self._send(404, "?")


def start_ref_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _RefHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


class TestReferenceStatusClasses(TempDB):
    """المتطلبات من المراجعة، كل صنف لوحده، على سوكيت حقيقي مش mock."""

    @classmethod
    def setUpClass(cls):
        cls._old_test_flag = os.environ.get("BAHTHLAB_TEST_ALLOW_LOCAL")
        os.environ["BAHTHLAB_TEST_ALLOW_LOCAL"] = "1"
        cls.other = start_ref_server()
        cls.server = start_ref_server()
        _RefHandler.other_port = cls.other.server_address[1]
        cls.port = cls.server.server_address[1]

        # Test-only exception: allow only the two ephemeral loopback ports
        # owned by these acceptance servers. Production source_check is untouched.
        cls._production_url_guard = staticmethod(source_check._is_public_http_url)
        allowed_ports = {cls.port, cls.other.server_address[1]}

        def test_url_guard(url):
            parsed = source_check.urlsplit(str(url))
            if (os.environ.get("BAHTHLAB_TEST_ALLOW_LOCAL") == "1"
                    and parsed.hostname == "127.0.0.1"
                    and parsed.port in allowed_ports):
                return True
            return cls._production_url_guard(url)

        cls._guard_patch = mock.patch.object(
            source_check, "_is_public_http_url", side_effect=test_url_guard
        )
        cls._guard_patch.start()
        cls._rv_guard_patch = mock.patch.object(
            reference_verify, "_is_public_http_url", side_effect=test_url_guard
        )
        cls._rv_guard_patch.start()
        reference_verify.reset_cache()

    @classmethod
    def tearDownClass(cls):
        cls._guard_patch.stop()
        cls._rv_guard_patch.stop()
        for srv in (cls.server, cls.other):
            srv.shutdown()
            srv.server_close()
        if cls._old_test_flag is None:
            os.environ.pop("BAHTHLAB_TEST_ALLOW_LOCAL", None)
        else:
            os.environ["BAHTHLAB_TEST_ALLOW_LOCAL"] = cls._old_test_flag

    def setUp(self):
        super().setUp()
        database.set_setting("check_sources", "1")

    def url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def check(self, path, timeout=1.0):
        return source_check.check_one(f"مرجع (2020). {self.url(path)}", timeout=timeout)

    def test_200_is_verified(self):
        res = self.check("/ok")
        self.assertEqual(res["status"], "verified")
        self.assertEqual(res["http"], 200)
        self.note(http=res["http"], status=res["status"], url=self.url("/ok"))

    def test_200_with_a_different_page_is_not_verified(self):
        """200 لوحدها مش دليل: الصفحة لازم تكون هي المصدر فعلاً."""
        res = reference_verify.check_ref(
            f"مرجع (2020). عنوان مالوش علاقة بالصفحة. {self.url('/ok')}", timeout=1.0)
        self.assertEqual(res["status"], "unverified", res)

    def test_200_page_that_matches_the_title_is_verified(self):
        res = reference_verify.check_ref(
            f"مرجع (2020). صفحة اختبار المصدر. {self.url('/ok')}", timeout=1.0)
        self.assertEqual(res["status"], "verified", res)

    def test_403_is_kept_and_marked_for_review(self):
        res = self.check("/forbidden")
        self.assertEqual(res["status"], "blocked")
        self.assertEqual(res["http"], 403)
        self.note(http=res["http"], status=res["status"])

    def test_404_is_recorded_as_not_found(self):
        res = self.check("/missing")
        self.assertEqual(res["status"], "unverified")
        self.assertEqual(res["http"], 404)
        self.note(http=res["http"], status=res["status"])

    def test_429_is_temporarily_unverifiable_not_dead(self):
        res = self.check("/ratelimit")
        self.assertEqual(res["status"], "blocked")
        self.assertEqual(res["http"], 429)
        self.note(http=res["http"], status=res["status"])

    def test_429_retry_is_not_implemented(self):
        self.skipTest("مش منفّذ: مفيش إعادة محاولة عند 429. الحالي إن المرجع بيتعلم "
                      "'محجوب' ويفضل في القايمة. إضافة retry خاصية جديدة — PROPOSED.")

    def test_500_is_temporarily_unverifiable(self):
        res = self.check("/error")
        self.assertEqual(res["status"], "blocked")
        self.assertEqual(res["http"], 500)
        self.note(http=res["http"], status=res["status"])

    def test_timeout_is_not_treated_as_dead(self):
        res = self.check("/slow", timeout=0.4)
        self.assertEqual(res["status"], "error")
        self.assertIn("reason", res)
        self.note(status=res["status"], timeout="0.4s", reason=res["reason"][:50])

    def test_redirect_to_localhost_is_blocked_before_second_request(self):
        before = _RefHandler.served
        res = self.check("/redirect")
        self.assertEqual(res["status"], "blocked")
        self.assertEqual(_RefHandler.served - before, 1,
                         "التحويل المحلي اترفض قبل أي طلب للوجهة")
        self.assertIn("محلي", res["reason"])
        self.note(status=res["status"], destination="localhost", second_request_sent=False)

    def test_private_ip_redirects_are_blocked_before_second_request(self):
        for destination in ("http://192.168.1.10/private",
                            "http://10.0.0.7/private",
                            "http://127.0.0.1:1/private"):
            with self.subTest(destination=destination):
                response = mock.Mock(status_code=302, url=self.url("/start"),
                                     headers={"Location": destination})
                with mock.patch.object(source_check.requests, "get", return_value=response) as get:
                    result = source_check.check_one(
                        f"مرجع (2020). {self.url('/start')}", timeout=0.2
                    )
                self.assertEqual(result["status"], "blocked")
                self.assertEqual(get.call_count, 1,
                                 "لازم نرفض الوجهة قبل إرسال الطلب الثاني")
                self.assertFalse(get.call_args.kwargs["allow_redirects"])
        self.note(destinations=3, blocked=3, follow_up_requests=0)

    def test_local_and_private_targets_are_rejected_by_production_guard(self):
        guard = source_check._is_public_http_url
        targets = (
            "http://localhost/",
            "http://localhost.local/",
            "http://192.168.1.10/",
            "http://10.0.0.7/",
            "http://172.16.0.5/",
            "http://169.254.169.254/latest/meta-data/",
            "http://127.0.0.1:1/",
            "http://[::1]/",
        )
        for url in targets:
            with self.subTest(url=url):
                self.assertFalse(guard(url), url)

        with mock.patch.object(
            source_check.socket, "getaddrinfo",
            return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, "",
                          ("10.12.0.9", 443))],
        ):
            self.assertFalse(guard("https://public-name.example.org/"))

        self.note(targets=len(targets) + 1, rejected=len(targets) + 1)

    def test_redirect_to_public_name_resolving_private_is_blocked(self):
        destination = "https://redirect-private.example.org/secret"
        response = mock.Mock(status_code=302, url=self.url("/start"),
                             headers={"Location": destination})
        with mock.patch.object(
            source_check.socket, "getaddrinfo",
            return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, "",
                          ("192.168.4.20", 443))],
        ), mock.patch.object(
            source_check.requests, "get", return_value=response
        ) as get:
            result = source_check.check_one(
                f"مرجع (2020). {self.url('/start')}", timeout=0.2
            )
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(get.call_count, 1)
        self.assertFalse(get.call_args.kwargs["allow_redirects"])
        self.note(destination=destination, blocked=True, follow_up_requests=0)

    def test_cross_host_redirect_is_not_flagged(self):
        self.skipTest("مش منفّذ: الوجهة النهائية بتتسجل في final_url بس، ومفيش علامة "
                      "في البحث إن المرجع اتحوّل لدومين تاني. PROPOSED.")

    def test_check_references_groups_every_class(self):
        refs = [f"مرجع {i} (2020). {self.url(p)}" for i, p in enumerate(
            ["/ok", "/forbidden", "/missing", "/ratelimit", "/error"])]
        res = source_check.check_references(refs, timeout=1.0)
        self.assertEqual(res["mode"], "checked")
        self.assertEqual(len(res["verified"]), 1)
        self.assertEqual(len(res["blocked"]), 3)
        self.assertEqual(len(res["dropped"]), 1)
        self.assertEqual(len(res["no_locator"]), 0)
        self.note(verified=len(res["verified"]), blocked=len(res["blocked"]), dropped=len(res["dropped"]), mode=res["mode"])

    def test_engine_keeps_only_the_page_that_matches_and_drops_the_rest(self):
        refs = [f"مرجع أ (2020). صفحة اختبار المصدر. {self.url('/ok')}",
                f"مرجع ب (2021). صفحة مرفوضة. {self.url('/forbidden')}",
                f"مرجع ج (2022). صفحة مش موجودة. {self.url('/missing')}",
                f"مرجع د (2023). صفحة بطيئة. {self.url('/slow')}"]
        stub = StubModel(refs=refs)
        result = run_paper(stub)
        joined = " | ".join(result["references"])
        self.assertIn("/ok", joined, "الصفحة اللي فيها عنوان المصدر لازم تفضل")
        self.assertNotIn("/forbidden", joined, "403 مش متحقق: لازم يتشال")
        self.assertNotIn("/missing", joined, "404 لازم يتشال")
        self.assertNotIn("/slow", joined, "صفحة مش مطابقة للعنوان لازم تتشال")
        self.assertEqual(result["reference_check"]["mode"], "checked")
        self.assertGreaterEqual(result["reference_check"]["dropped"], 3)
        self.assertEqual(result["reference_check"]["content_verified"],
                         len(result["references"]))
        self.note(refs_kept=len(result["references"]), blocked=result["reference_check"]["blocked"], dropped=result["reference_check"]["dropped"])


class TestCheckSourcesNetworkCost(TempDB):
    """عداد طلبات شبكة حقيقي: الإعداد ON بيعمل طلبات، وOFF مبيعملش ولا طلب."""

    @classmethod
    def setUpClass(cls):
        cls._old_test_flag = os.environ.get("BAHTHLAB_TEST_ALLOW_LOCAL")
        os.environ["BAHTHLAB_TEST_ALLOW_LOCAL"] = "1"
        cls.server = start_ref_server()
        cls.port = cls.server.server_address[1]
        cls._production_url_guard = staticmethod(source_check._is_public_http_url)

        def test_url_guard(url):
            parsed = source_check.urlsplit(str(url))
            if (os.environ.get("BAHTHLAB_TEST_ALLOW_LOCAL") == "1"
                    and parsed.hostname == "127.0.0.1"
                    and parsed.port == cls.port):
                return True
            return cls._production_url_guard(url)

        cls._guard_patch = mock.patch.object(
            source_check, "_is_public_http_url", side_effect=test_url_guard
        )
        cls._guard_patch.start()
        cls._rv_guard_patch = mock.patch.object(
            reference_verify, "_is_public_http_url", side_effect=test_url_guard
        )
        cls._rv_guard_patch.start()

    @classmethod
    def tearDownClass(cls):
        cls._guard_patch.stop()
        cls._rv_guard_patch.stop()
        cls.server.shutdown()
        cls.server.server_close()
        if cls._old_test_flag is None:
            os.environ.pop("BAHTHLAB_TEST_ALLOW_LOCAL", None)
        else:
            os.environ["BAHTHLAB_TEST_ALLOW_LOCAL"] = cls._old_test_flag

    def _run_with_counter(self, check_on):
        database.set_setting("check_sources", "1" if check_on else "0")
        _RefHandler.served = 0
        refs = [f"مرجع {i} (2020). http://127.0.0.1:{self.port}/ok?ref={i}" for i in range(1, 4)]
        stub = StubModel(refs=refs)
        calls = []
        real_get = source_check.requests.get

        def counted(*args, **kwargs):
            calls.append(args[0] if args else kwargs.get("url"))
            return real_get(*args, **kwargs)

        with mock.patch.object(source_check.requests, "get", side_effect=counted):
            result = run_paper(stub)
        return len(calls), _RefHandler.served, result

    def test_on_performs_requests_and_off_performs_none(self):
        on_count, on_served, on_result = self._run_with_counter(True)
        off_count, off_served, off_result = self._run_with_counter(False)
        self.assertEqual(on_count, 3, f"الفحص شغال والمتوقع 3 طلبات (مرجع لكل)، طلع {on_count}")
        self.assertEqual(off_count, 0, f"الفحص مقفول ولازم صفر طلبات، طلع {off_count}")
        self.assertEqual(on_served, on_count, f"السيرفر استقبل {on_served} والعميل بعت {on_count}")
        self.assertEqual(off_served, 0, f"الفحص مقفول والسيرفر استقبل {off_served}")
        self.assertEqual(on_result["reference_check"]["mode"], "checked")
        self.assertEqual(off_result["reference_check"]["mode"], "off")
        self.assertEqual(len(off_result["references"]), 3, "المراجع لازم تفضل زي ما هي مع OFF")
        # مع ON الصفحة اللي رجعت مش مطابقة لعنوان المرجع، فبتتشال — والعدّاد
        # الحقيقي بيبان في reference_check.
        self.assertEqual(on_result["reference_check"]["candidates"], 3)
        self.assertEqual(on_result["reference_check"]["content_verified"],
                         len(on_result["references"]))
        self.note(requests_made_on=on_count, requests_served_on=on_served,
                  requests_made_off=off_count, requests_served_off=off_served,
                  refs_kept_on=len(on_result["references"]),
                  refs_kept_off=len(off_result["references"]), refs_sent=3,
                  mode_on=on_result["reference_check"]["mode"],
                  mode_off=off_result["reference_check"]["mode"])


# --------------------------------------------------------------------------
# 5) حارس الأسلوب على النص النهائي
# --------------------------------------------------------------------------
class TestStyleGuardOnFinalText(TempDB):
    def assert_no_banned(self, result):
        for text in walk_strings(result):
            for phrase in BANNED:
                self.assertNotIn(phrase, text,
                                 f"عبارة ممنوعة وصلت للنص النهائي: {phrase!r} في {text[:80]!r}")

    def test_banned_phrases_in_every_section_are_removed_before_output(self):
        stub = StubModel(inject_banned=True)
        result = run_paper(stub)
        self.assert_no_banned(result)
        self.note(actual=f"صفر عبارة ممنوعة في {len(walk_strings(result))} نص؛ "
                         f"العدد الباقي المعلن {result['style_check']['remaining']}")

    def test_guard_runs_after_expansion_not_only_on_the_draft(self):
        stub = StubModel(inject_banned=True, short_individual=True)
        result = run_paper(stub)
        expand_prompts = [p for p in stub.prompts if "لدينا بحث فردي للطالب" in p]
        self.assertTrue(expand_prompts, "التوسيع ما اشتغلش، التست مش بيقيس اللي بيدّعي")
        self.assert_no_banned(result)
        self.note(actual=f"{len(expand_prompts)} جولة توسيع اشتغلت، وبعدها مفيش عبارة ممنوعة")

    def test_reported_remaining_count_matches_an_independent_recount(self):
        """العدد اللي التطبيق بيقوله لازم يساوي إعادة عدّ مستقلة على النص النهائي."""
        result = run_paper(StubModel(inject_banned=True))
        independent = len(style_guard.find_ai_patterns(result))
        self.assertEqual(result["style_check"]["remaining"], independent)
        self.note(actual=f"المعلن {result['style_check']['remaining']} = إعادة العدّ {independent}")

    def test_clean_text_reaches_zero(self):
        clean = {"introduction": "الطلاب في مدرسة حكومية قرأوا 40 نصا على الشاشة. الوقت اللي بيقضوه زاد 12 دقيقة.",
                 "conclusion": "النتيجة إن القراءة الرقمية غيرت عادة القراءة نفسها، والأرقام بتقول كده.",
                 "practical_application": "استبيان على 40 طالبا كشف إن 28 منهم بيقروا أقل من ساعة في الأسبوع."}
        issues = style_guard.find_ai_patterns(clean)
        self.assertEqual(issues, [])
        self.note(actual=f"{len(issues)} نمط في نص نظيف مكتوب بالإيد")

    def test_guard_reports_the_true_remaining_count_when_rewrite_fails(self):
        result = run_paper(StubModel(inject_banned=True, stubborn=True))
        self.assertGreater(result["style_check"]["remaining"], 0,
                           "الموديل رجّع نفس العبارة الممنوعة، فلازم العدد الباقي يبان")
        self.assertTrue(any("نمط أسلوبي" in w for w in result["warnings"]))
        self.note(remaining=result["style_check"]["remaining"], warning=[w for w in result["warnings"] if "نمط" in w][:1])

    def test_no_separate_summary_field_exists(self):
        result = run_paper(StubModel())
        self.assertNotIn("summary", result)
        for field in ("introduction", "conclusion", "practical_application"):
            self.assertTrue(result.get(field), f"{field} ناقص")
        self.note(fields="introduction, conclusion, practical_application", conclusion_words=len(words(result["conclusion"])))


# --------------------------------------------------------------------------
# 6) قطع الإنترنت أثناء التوليد
# --------------------------------------------------------------------------
class TestInternetCut(TempDB):
    def test_generation_raises_instead_of_faking_a_paper(self):
        stub = StubModel(fail_on="أنت مصمم مشروعات بحثية معتمد")
        with self.assertRaises(requests.exceptions.ConnectionError):
            run_paper(stub)
        self.note(raised="ConnectionError", prompts_before_cut=len(stub.prompts))

    def test_cut_mid_generation_does_not_save_a_completed_paper(self):
        def boom(prompt, *a, **kw):
            raise requests.exceptions.ConnectionError("شبكة مقطوعة")
        with mock.patch.object(ai_providers.AIChain, "call_json", side_effect=boom):
            task_id = tm.start_research_task({"task_type": "research", "title": "عنوان",
                                              "team": ", ".join(TEAM4)})
            deadline = time.time() + 20
            while time.time() < deadline:
                task = tm.get_task(task_id)
                if task["status"] in {"failed", "completed", "stopped", "interrupted"}:
                    break
                time.sleep(0.2)
        task = tm.get_task(task_id)
        self.assertEqual(task["status"], "failed", task["status"])
        self.assertTrue(task["error"], "مفيش رسالة خطأ محفوظة")
        data = json.loads(task["checkpoint_data"] or "{}")
        self.assertNotIn("result", data)
        self.note(task=task_id, status=task["status"], error=(task["error"] or "")[:45], has_result=("result" in data))

    def test_network_cut_during_source_check_keeps_references(self):
        # استخدم اسمًا عامًا مع فشل DNS صريح؛ لا تستخدم loopback لأن الجارد
        # لازم يرفضه كعنوان محظور قبل محاولة الاتصال.
        refs = ["مرجع (2020). https://network-cut.example.org/x"]
        with mock.patch(
            "source_check.socket.getaddrinfo",
            side_effect=socket.gaierror("simulated network/DNS outage"),
        ):
            res = source_check.check_references(refs, timeout=0.5)
        self.assertEqual(res["mode"], "offline")
        self.assertEqual(len(res["errored"]), 1)
        self.assertEqual(len(res["dropped"]), 0, "انقطاع النت مش دليل إن المرجع ميت")
        self.note(host="network-cut.example.org", mode=res["mode"],
                  errored=len(res["errored"]), dropped=len(res["dropped"]))


# --------------------------------------------------------------------------
# 7) استرجاع الأبحاث بعد إعادة تشغيل الجهاز
# --------------------------------------------------------------------------
class TestRestartRecovery(TempDB):
    def _restart_probe(self, task_id, script):
        env = dict(**{k: v for k, v in __import__("os").environ.items() if not k.startswith("QUREO_")})
        env["ACCEPT_DB"] = str(database.DB_PATH)
        env["ACCEPT_TASK"] = task_id
        env["PYTHONPATH"] = str(BASE)
        out = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True,
                             timeout=60, cwd=str(BASE), env=env)
        self.assertEqual(out.returncode, 0, out.stderr[-800:])
        return json.loads(out.stdout.strip().splitlines()[-1])

    def test_completed_paper_is_readable_after_a_real_process_restart(self):
        result = run_paper(StubModel())
        task_id = tm.create_task({"task_type": "research", "title": "عنوان"})
        tm.update_task(task_id, status="running")
        tm.save_checkpoint(task_id, 99, {"original_data": {"task_type": "research"}, "result": result})
        tm.update_task(task_id, status="completed")

        script = (
            "import json, os, pathlib, database, task_manager as tm\n"
            "database.DB_PATH = pathlib.Path(os.environ['ACCEPT_DB'])\n"
            "task = tm.get_task(os.environ['ACCEPT_TASK'])\n"
            "data = json.loads(task['checkpoint_data'] or '{}')\n"
            "print(json.dumps({'status': task['status'],\n"
            "  'students': [s['student_name'] for s in (data.get('result') or {}).get('individual_research', [])]}))\n"
        )
        probe = self._restart_probe(task_id, script)
        self.assertEqual(probe["status"], "completed")
        self.assertEqual(sorted(probe["students"]), sorted(TEAM4))
        self.note(task=task_id, status=probe["status"], students=len(probe["students"]))

    def test_running_task_becomes_resumable_after_restart(self):
        task_id = tm.create_task({"task_type": "research", "title": "عنوان"})
        tm.update_task(task_id, status="running")

        script = (
            "import json, os, pathlib, database, task_manager as tm\n"
            "database.DB_PATH = pathlib.Path(os.environ['ACCEPT_DB'])\n"
            "recovered = tm.recover_interrupted_tasks()\n"
            "task = tm.get_task(os.environ['ACCEPT_TASK'])\n"
            "logs = [l['message'] for l in tm.get_task_logs(os.environ['ACCEPT_TASK'])]\n"
            "print(json.dumps({'status': task['status'], 'recovered': recovered, 'logs': logs[-2:]}))\n"
        )
        probe = self._restart_probe(task_id, script)
        self.assertEqual(probe["status"], "interrupted")
        self.assertIn(task_id, probe["recovered"])
        self.assertTrue(any("انقطاع" in m for m in probe["logs"]))
        self.note(task=task_id, status=probe["status"], recovered=(probe["recovered"] == [task_id]), log=probe["logs"][-1][:45])


# --------------------------------------------------------------------------
# 8) تصدير الوورد والـPDF ومطابقة المحتوى
# --------------------------------------------------------------------------
class TestExportsMatchTheApp(TempDB):
    def setUp(self):
        super().setUp()
        self.result = run_paper(StubModel())
        self.task_id = tm.create_task({"task_type": "research", "title": "عنوان"})
        tm.update_task(self.task_id, status="running")
        tm.save_checkpoint(self.task_id, 99, {"original_data": {"task_type": "research"},
                                             "result": self.result})
        tm.update_task(self.task_id, status="completed")
        import app as app_module
        app_module.app.config["TESTING"] = True
        self.client = app_module.app.test_client()

    def _expected_strings(self):
        exp = [self.result["title"], self.result["cover"]["team"][0]]
        exp += [sec["student_name"] for sec in self.result["individual_research"]]
        exp += [sec["role"] for sec in self.result["individual_research"]]
        exp += self.result["references"]
        exp += [self.result["conclusion"][:40], self.result["introduction"][:40]]
        return exp

    def test_docx_export_contains_the_same_content(self):
        import docx
        # البوابة بتفحص الورقة قبل التسليم، وورقة الاختبار دي مراجعها بتتشال (زي تست الـPDF).
        # هنا بنعزلها عشان التست يفضل عن محتوى التصدير؛ منع البوابة ليه تستاته تحت.
        import app as app_module
        with mock.patch.object(app_module, "_gate_pdf_or_block",
                               return_value=(True, [])):
            resp = self.client.get(f"/api/tasks/{self.task_id}/docx",
                                   headers=HOST_HEADERS)
        self.assertEqual(resp.status_code, 200)
        doc = docx.Document(io.BytesIO(resp.data))
        text = "\n".join(p.text for p in doc.paragraphs)
        for expected in self._expected_strings():
            self.assertIn(expected.strip(), text, f"ناقص من الوورد: {expected[:60]!r}")
        self.note(bytes=len(resp.data), paragraphs=len(doc.paragraphs), strings_checked=len(self._expected_strings()))

    def test_pdf_export_contains_the_same_content(self):
        try:
            import pypdf
        except ImportError:
            self.skipTest("pypdf مش منصّب (اختياري، مش من متطلبات التطبيق). "
                          "على الموبايل: pip install pypdf ثم نفس التست. "
                          "البديل البصري: افتح الـPDF وشوف الأقسام.")
        # بوابة التسليم بتفحص الورقة قبل خروجها. الورقة دي مراجعها بتتشال
        # (روابط example.org مش بتتفتح)، فالبوابة بتمنعها بحق؛ هنا بنعزل
        # البوابة عشان الاختبار يفضل عن محتوى التصدير نفسه. منع البوابة
        # نفسه ليه اختبار تاني تحت.
        import app as app_module
        with mock.patch.object(app_module, "_gate_pdf_or_block",
                               return_value=(True, [])):
            resp = self.client.get(f"/api/tasks/{self.task_id}/pdf", headers=HOST_HEADERS)
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data.startswith(b"%PDF"))
        reader = pypdf.PdfReader(io.BytesIO(resp.data))
        pdf_text = norm_ar(" ".join((page.extract_text() or "") for page in reader.pages))
        for expected in self._expected_strings():
            probe = norm_ar(expected)
            # الأسماء والأدوار: كل كلمة مهمة لازم تكون موجودة (الترتيب في الـPDF بيتقلب)
            important = [w for w in probe.split() if len(w) > 2] or probe.split()
            self.assertTrue(important, probe)
            missing = [w for w in important if w not in pdf_text]
            self.assertLessEqual(len(missing), max(1, len(important) // 5),
                                 f"ناقص من الـPDF: {missing[:5]} من {probe[:60]!r}")
        self.note(pages=len(reader.pages), bytes=len(resp.data), strings_checked=len(self._expected_strings()))

    def test_the_pdf_route_blocks_when_the_gate_fails(self):
        """البوابة بتمنع: الطالب بيشوف انتظار عادي، مش تفاصيل الفشل."""
        import app as app_module
        with mock.patch.object(app_module, "_gate_pdf_or_block",
                               return_value=(False, [{"check": "empty_brackets",
                                                      "page": 12, "detail": "x"}])):
            resp = self.client.get(f"/api/tasks/{self.task_id}/pdf", headers=HOST_HEADERS)
        self.assertEqual(resp.status_code, 503)
        body = json.loads(resp.data.decode("utf-8"))
        self.assertEqual(body.get("error"), app_module.GATE_BLOCKED_MESSAGE)
        self.assertNotIn("empty_brackets", resp.data.decode("utf-8"))

    def test_export_routes_refuse_unfinished_tasks(self):
        unfinished = tm.create_task({"task_type": "research", "title": "عنوان"})
        dx = self.client.get(f"/api/tasks/{unfinished}/docx", headers=HOST_HEADERS).status_code
        pf = self.client.get(f"/api/tasks/{unfinished}/pdf", headers=HOST_HEADERS).status_code
        self.assertEqual(dx, 400)
        self.assertEqual(pf, 400)
        self.note(docx_status=dx, pdf_status=pf, task=unfinished)


# --------------------------------------------------------------------------
# 9) أكتر من مستخدم في نفس الوقت وعزل البيانات
# --------------------------------------------------------------------------
class TestConcurrentUsers(TempDB):
    def test_three_papers_at_once_stay_separate(self):
        teams = [["وليد عيسى", "محمد أحمد", "سارة علي", "عمر حسن"],
                 ["نورهان سامي", "كريم فؤاد", "هالة منير", "أيمن رشاد"],
                 ["سلمى عادل", "طارق يوسف", "منى صابر", "حسام نبيل"]]
        results, errors = {}, []

        def worker(idx, team):
            try:
                stub = StubModel(team=team)
                task_id = tm.create_task({"task_type": "research", "title": f"عنوان {idx}",
                                          "team": ", ".join(team)})
                tm.update_task(task_id, status="running")
                tm.add_log(task_id, f"بدء {idx}")
                result = run_paper(stub, team=team)
                tm.save_checkpoint(task_id, 99, {"original_data": {"team": team}, "result": result})
                tm.update_task(task_id, status="completed")
                results[idx] = (task_id, team, result)
            except Exception as exc:  # noqa: BLE001 - التست بيفشل بالرسالة
                errors.append(f"{idx}: {exc!r}")

        threads = [threading.Thread(target=worker, args=(i, t)) for i, t in enumerate(teams)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=120)
        self.assertEqual(errors, [])
        self.assertEqual(len(results), 3)
        for idx, (task_id, team, result) in results.items():
            names = [s["student_name"] for s in result["individual_research"]]
            self.assertEqual(sorted(names), sorted(team))
            others = {n for j, t2 in enumerate(teams) if j != idx for n in t2}
            for other in others:
                self.assertNotIn(other, json.dumps(result, ensure_ascii=False),
                                 f"بيانات فريق تاني ظهرت في بحث {idx}")
            stored = json.loads(tm.get_task(task_id)["checkpoint_data"])["result"]
            self.assertEqual([s["student_name"] for s in stored["individual_research"]],
                             names)
        self.note(papers=len(results), threads=3, sections=[len(r[2]["individual_research"]) for r in results.values()])


# --------------------------------------------------------------------------
# 10) المطابقة مع المستندات الرسمية
# --------------------------------------------------------------------------
class TestConformanceHonesty(TempDB):
    def test_no_output_claims_ministry_conformance(self):
        import docx
        result = run_paper(StubModel())
        texts = walk_strings(result)
        doc = docx.Document(io.BytesIO(docx_builder.build_docx_bytes(result)))
        texts += [p.text for p in doc.paragraphs]
        for text in texts:
            self.assertNotIn("مطابق للوزارة", text)
            self.assertNotIn("مطابقة كاملة", text)
        self.note(strings_scanned=len(texts), banned_claims_found=0)

    def test_spec_reports_manual_and_default_items(self):
        result = run_paper(StubModel())
        spec = result["spec_check"]
        self.assertGreater(spec.get("manual", 0), 0, "فيه بنود لازم تتحقق يدويًا")
        self.assertGreater(spec.get("defaults", 0), 0, "فيه بنود مالهاش مصدر منشور")
        self.assertTrue(any("مفيش له مواصفات رسمية" in w or "افتراضات" in w
                            for w in result["warnings"]))
        self.note(manual=spec.get("manual"), defaults=spec.get("defaults"), warnings=len(result["warnings"]))

    def test_official_guide_is_not_published(self):
        self.skipTest("دليل الوزارة الرسمي غير منشور. مفيش مستند رسمي تتقارن بيه، "
                      "فالبند ده مش 'ناجح' ولا 'فاشل' — هو غير قابل للإثبات حاليًا.")


# --------------------------------------------------------------------------
# 11) زمن التوليد
# --------------------------------------------------------------------------
class TestGenerationTiming(TempDB):
    def test_three_papers_record_time_and_call_count(self):
        timings, calls = [], []
        for i in range(3):
            stub = StubModel()
            started = time.perf_counter()
            run_paper(stub, mode=MODES[i % 2])
            timings.append(time.perf_counter() - started)
            calls.append(len(stub.prompts))
        print("\n[timing] موديل صناعي، 3 أبحاث: "
              + ", ".join(f"{t*1000:.0f}ms" for t in timings)
              + f" | متوسط {sum(timings)/len(timings)*1000:.0f}ms | نداءات الموديل: {calls}")
        self.assertEqual(len(set(calls)), 1, f"عدد النداءات مش ثابت: {calls}")
        self.assertLess(max(timings), 30, "زمن المحرك نفسه انفجر — ده مش زمن الموديل")
        self.note(papers=len(timings), avg_ms=round(sum(timings) / len(timings) * 1000), model_calls=calls)

    def test_engine_pauses_between_students(self):
        """المحرك بينادي time.sleep(1) مرة لكل طالب — الوقفة المقصودة للـAPI."""
        calls = []
        stub = StubModel()
        with mock.patch("research_engine.time.sleep", side_effect=lambda x: calls.append(x)):
            run_paper(stub)
        self.assertEqual(len(calls), len(TEAM4), f"نداءات النوم: {calls}")
        self.assertTrue(all(float(x) == 1.0 for x in calls), calls)
        self.note(sleep_calls=len(calls), seconds_each=1.0, students=len(TEAM4))

    def test_real_model_timing_needs_his_key(self):
        self.skipTest("زمن التوليد الحقيقي بيتقاس بالمفتاح: python acceptance_phone.py "
                      "— بيكتب exports/acceptance_report_phone.md")


class TestRealDatabaseUntouched(Case):
    """الـ67 بتشتغل على قاعدة مؤقتة، وقاعدة واليد الحقيقية ما بتتغيرش — بالهاش والصفوف."""

    def test_every_connection_goes_to_the_redirected_database(self):
        """كل اتصال SQLite لازم يروح للقاعدة المؤقتة، ولا اتصال واحد على قاعدة واليد."""
        import config
        import acceptance_dbguard as guard

        real = str(Path(config.DB_PATH))
        redirect = guard.Redirect(BASE)
        redirect.apply_in_process()
        seen = []
        orig = database.sqlite3.connect

        def spy(path, *a, **k):
            seen.append(str(path))
            return orig(path, *a, **k)

        try:
            with mock.patch.object(database.sqlite3, "connect", side_effect=spy):
                task_id = tm.create_task({"task_type": "research", "title": "فحص"})
                tm.get_task(task_id)
                database.set_setting("probe", "1")
                with database.get_db() as db:
                    db.execute("SELECT count(*) FROM tasks").fetchone()
            redirected_to = str(database.DB_PATH)
        finally:
            redirect.cleanup()

        self.assertTrue(seen, "مفيش أي اتصال اتسجل")
        self.assertTrue(all(real not in path for path in seen),
                        f"فيه اتصال على القاعدة الحقيقية: {seen}")
        self.assertTrue(all(redirected_to in path for path in seen), seen)
        self.note(connections=len(seen), real_db_connections=0,
                  target=Path(redirected_to).name)

    def test_fresh_subprocess_cannot_touch_the_real_database(self):
        """عملية Python جديدة تمامًا: مسارها مؤقت، وأي محاولة على القاعدة الحقيقية بترمي."""
        import config
        import acceptance_dbguard as guard

        real = Path(config.DB_PATH)
        before = guard.snapshot(real)
        redirect = guard.Redirect(BASE)
        child = (
            "import sqlite3, config\n"
            "real = str(config.DB_PATH)\n"
            "orig = sqlite3.connect\n"
            "attempts = []\n"
            "def guard_connect(path, *a, **k):\n"
            "    if real in str(path):\n"
            "        attempts.append(str(path))\n"
            "        raise RuntimeError('محاولة فتح القاعدة الحقيقية')\n"
            "    return orig(path, *a, **k)\n"
            "sqlite3.connect = guard_connect\n"
            "import database, task_manager as tm\n"
            "database.init_db()\n"
            "tid = tm.create_task({'task_type': 'research', 'title': 'من عملية جديدة'})\n"
            "print('DBFILE=' + str(database.DB_PATH))\n"
            "print('ATTEMPTS=%d' % len(attempts))\n"
            "print('TASK=' + tid)\n")
        try:
            proc = subprocess.run([sys.executable, "-c", child], capture_output=True, text=True,
                                  cwd=str(BASE), env=redirect.env(), timeout=180)
            temp_counts = guard.snapshot(redirect.db_path)["counts"]
            temp_path = str(redirect.db_path)
        finally:
            redirect.cleanup()
        after = guard.snapshot(real)
        out = proc.stdout + proc.stderr

        self.assertEqual(proc.returncode, 0, out[-500:])
        self.assertIn("ATTEMPTS=0", proc.stdout, out[-400:])
        self.assertIn("DBFILE=" + temp_path, proc.stdout)
        self.assertEqual(temp_counts.get("tasks"), 1, "المهمة ما اتكتبتش في القاعدة المؤقتة")
        self.assertEqual(before["counts"].get("tasks"), after["counts"].get("tasks"))
        self.assertEqual(before["files"], after["files"])
        self.note(child_db=Path(temp_path).name, real_open_attempts=0,
                  temp_tasks=temp_counts.get("tasks"),
                  real_tasks_before=before["counts"].get("tasks"),
                  real_tasks_after=after["counts"].get("tasks"),
                  real_db_hash_match=True)

    def test_cleanup_restores_everything_when_the_run_dies(self):
        """فشل متعمد جوه التشغيل: المسار بيرجع، الملف المؤقت بيتمسح، مفيش عمليات أو ثريدات فاضلة."""
        import config
        import acceptance_dbguard as guard

        real = str(Path(config.DB_PATH))
        path_before = str(database.DB_PATH)   # اللي كان قبل التست (الحقيقي، أو تحويل الرانر)
        before = guard.snapshot(Path(real))
        inside = {}
        with self.assertRaises(RuntimeError):
            with guard.redirected(BASE) as redirect:
                inside["db"] = str(database.DB_PATH)
                inside["tmpdir"] = str(redirect.tmp.name)
                inside["child"] = subprocess.run(
                    [sys.executable, "-c", "print('child ok')"],
                    capture_output=True, text=True).returncode
                raise RuntimeError("فشل متعمد في نص التشغيل")
        after = guard.snapshot(Path(real))
        restored = str(database.DB_PATH)
        temp_gone = not Path(inside["tmpdir"]).exists()
        leftovers = sorted({t.name for t in threading.enumerate()
                            if t is not threading.current_thread() and not t.daemon})

        self.assertNotEqual(inside["db"], path_before, "التحويل ما اشتغلش جوه السياق")
        self.assertEqual(restored, path_before, "المسار ما رجعش بعد الفشل")
        self.assertTrue(temp_gone, "الملف المؤقت لسه موجود")
        self.assertEqual(leftovers, [], f"ثريدات فاضلة: {leftovers}")
        self.assertEqual(before["files"], after["files"])
        self.note(failure_injected="RuntimeError", child_exit=inside["child"],
                  restored_to=Path(restored).name, restored_path_matches=True,
                  temp_removed=temp_gone, leftover_threads=0, real_db_hash_match=True)

    def test_no_open_handle_and_integrity_after_a_writing_run(self):
        """بعد كتابة حقيقية: مفيش handle مفتوح على القاعدة الحقيقية، والملف سليم."""
        import config
        import acceptance_dbguard as guard

        real = Path(config.DB_PATH)
        if not real.exists():
            # على نسخة نضيفة (CI أو clone جديد) مفيش قاعدة حقيقية أصلًا، فمفيش
            # حاجة نحميها — الاختبار معناه "متلمسش قاعدة وليد"، مش "اتأكد إنها موجودة".
            self.skipTest("مفيش قاعدة بيانات حقيقية على النسخة دي — مفيش حاجة تتحمي")
        before = guard.snapshot(real)
        with guard.redirected(BASE):
            task_id = tm.create_task({"task_type": "research", "title": "كتابة"})
            with database.get_db() as db:
                db.execute("SELECT count(*) FROM tasks WHERE id = ?", (task_id,)).fetchone()
        handles = guard.open_handles(real)
        integrity = guard.integrity_check(real)
        after = guard.snapshot(real)

        if handles is not None:
            self.assertEqual(handles, [], f"فيه handle مفتوح على القاعدة الحقيقية: {handles}")
        self.assertEqual(integrity, "ok", integrity)
        self.assertEqual(before["files"], after["files"])
        self.note(open_handles_on_real=0 if handles is not None else "n/a",
                  integrity_check=integrity,
                  db_hash_match=before["files"]["db"] == after["files"]["db"],
                  wal_hash_match=before["files"]["wal"] == after["files"]["wal"],
                  shm_hash_match=before["files"]["shm"] == after["files"]["shm"])

    def test_redirected_full_run_leaves_his_database_untouched(self):
        import config
        import acceptance_dbguard as guard

        real_db = Path(config.DB_PATH)
        before = guard.snapshot(real_db)
        redirect = guard.Redirect(BASE)
        code = (
            "import json, sys, unittest, database\n"
            "print('SETTINGS=' + json.dumps(database.get_all_settings(), ensure_ascii=False))\n"
            "print('DBFILE=' + str(database.DB_PATH))\n"
            "loader = unittest.TestLoader()\n"
            "suite = unittest.TestSuite([loader.loadTestsFromName(m) for m in "
            + repr(OLD_MODULES) + "])\n"
            "res = unittest.TextTestRunner(verbosity=1, stream=sys.stderr).run(suite)\n"
            "print('RAN=%d' % res.testsRun)\n"
            "sys.exit(0 if res.wasSuccessful() else 1)\n")
        try:
            proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                                  cwd=str(BASE), env=redirect.env(), timeout=600)
            temp_after = guard.snapshot(redirect.db_path)
            temp_exists = Path(redirect.db_path).exists()
        finally:
            redirect.cleanup()
        after = guard.snapshot(real_db)
        report = guard.compare(before, after)

        out = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, out[-600:])
        self.assertIn("OK", proc.stderr)
        self.assertIn("RAN=70", proc.stdout)
        settings_seen = [ln for ln in proc.stdout.splitlines() if ln.startswith("SETTINGS=")]
        self.assertEqual(settings_seen, ["SETTINGS={}"], "التستات شافت إعدادات مش افتراضية")
        self.assertTrue(temp_exists, "القاعدة المؤقتة ما اتعملتش — التستات كتبت فين؟")
        self.assertNotIn("error", temp_after["counts"], "القاعدة المؤقتة مش سليمة")
        self.assertIsNotNone(temp_after["counts"].get("tasks"),
                             "الجداول مش موجودة في القاعدة المؤقتة — التحويل ما اشتغلش")
        self.assertTrue(report["all_files_match"], guard.describe(report))
        self.assertTrue(report["all_counts_match"], guard.describe(report))

        self.note(tasks_before=report["before"]["counts"].get("tasks"),
                  tasks_after=report["after"]["counts"].get("tasks"),
                  logs_before=report["before"]["counts"].get("task_logs"),
                  logs_after=report["after"]["counts"].get("task_logs"),
                  settings_before=report["before"]["counts"].get("settings"),
                  settings_after=report["after"]["counts"].get("settings"),
                  db_hash_match=report["files_match"]["db"],
                  wal_hash_match=report["files_match"]["wal"],
                  shm_hash_match=report["files_match"]["shm"],
                  old_suite_ran=70,
                  settings_seen="{}",
                  temp_db_initialised=True,
                  temp_db_rows={"tasks": temp_after["counts"].get("tasks"),
                                "task_logs": temp_after["counts"].get("task_logs")})


# --------------------------------------------------------------------------
# 12) الخصوصية
# --------------------------------------------------------------------------
class TestPrivacy(TempDB):
    def setUp(self):
        super().setUp()
        import app as app_module
        app_module.app.config["TESTING"] = True
        self.client = app_module.app.test_client()

    def test_settings_endpoint_never_returns_keys(self):
        resp = self.client.get("/api/settings", headers=HOST_HEADERS)
        self.assertEqual(resp.status_code, 200)
        body = json.dumps(resp.get_json(), ensure_ascii=False)
        for pattern in ("api_key", "API_KEY", "token", "secret", "GEMINI", "GROQ", "OPENROUTER"):
            self.assertNotIn(pattern, body)
        self.note(status=resp.status_code, patterns_checked=6, found=0)

    def test_health_endpoint_has_no_key(self):
        body = json.dumps(self.client.get("/health", headers=HOST_HEADERS).get_json(), ensure_ascii=False)
        for pattern in ("api_key", "API_KEY", "GEMINI_API_KEY", "secret"):
            self.assertNotIn(pattern, body)
        self.note(status=200, patterns_checked=4, found=0)

    def test_frontend_files_do_not_carry_a_key(self):
        for rel in ("static/js/app.js", "templates/index.html"):
            text = (BASE / rel).read_text(encoding="utf-8")
            self.assertNotIn("GEMINI_API_KEY", text)
            self.assertNotIn("GROQ_API_KEY", text)
            self.assertNotIn("OPENROUTER_API_KEY", text)
        self.note(files="static/js/app.js, templates/index.html", patterns_checked=3, found=0)

    def test_exported_json_has_no_key(self):
        result = run_paper(StubModel())
        task_id = tm.create_task({"task_type": "research", "title": "عنوان"})
        tm.update_task(task_id, status="running")
        tm.save_checkpoint(task_id, 99, {"original_data": {"task_type": "research"}, "result": result})
        tm.update_task(task_id, status="completed")
        body = self.client.get(f"/api/tasks/{task_id}/json", headers=HOST_HEADERS).get_data(as_text=True)
        for pattern in ("api_key", "API_KEY", "GEMINI", "secret"):
            self.assertNotIn(pattern, body)
        self.note(bytes=len(body), patterns_checked=4, found=0)

    def test_one_teams_paper_is_not_visible_in_anothers_task(self):
        a = run_paper(StubModel(team=TEAM4), team=TEAM4)
        b = run_paper(StubModel(team=["سلمى عادل", "طارق يوسف", "منى صابر", "حسام نبيل"]),
                      team=["سلمى عادل", "طارق يوسف", "منى صابر", "حسام نبيل"])
        ids = {}
        for key, res in (("a", a), ("b", b)):
            tid = tm.create_task({"task_type": "research", "title": key})
            tm.update_task(tid, status="running")
            tm.save_checkpoint(tid, 99, {"original_data": {}, "result": res})
            tm.update_task(tid, status="completed")
            ids[key] = tid
        body_a = self.client.get(f"/api/tasks/{ids['a']}", headers=HOST_HEADERS).get_data(as_text=True)
        body_b = self.client.get(f"/api/tasks/{ids['b']}", headers=HOST_HEADERS).get_data(as_text=True)
        for name in ("سلمى عادل", "طارق يوسف"):
            self.assertNotIn(name, body_a)
        for name in TEAM4:
            self.assertNotIn(name, body_b)
        self.note(bytes_a=len(body_a), bytes_b=len(body_b), cross_team_hits=0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
