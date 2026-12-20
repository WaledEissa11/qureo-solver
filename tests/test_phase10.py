"""tests/test_phase10.py — الحصة المجانية مش بتفشّل البحث: بيتحفظ ويكمّل لوحده.

اللي بيتقاس:
- نفاد الحصة بعد حفظ الهيكل/قسم فردي يرجّع نتيجة جزئية محفوظة مع تحذير؛ قبل وجود شغل محفوظ يظل الاستثناء قابلًا للرفع.
- الاستكمال من الحالة المحفوظة مابيعيدش كتابة الأقسام اللي خلصت.
- الـworker بيحوّل 429 إلى حالة «مستنية الحصة» + رجوع تلقائي، مش «فشل».
- الانتظار بيكبر تدريجياً وبيحترم Retry-After، ومحدود بسقف.
- السلسلة بترمي QuotaExhausted لما كل المزوّدين يردوا 429.
"""
import json
import threading
import time
import unittest
from unittest import mock

import ai_providers
import research_engine
import task_manager as tm
import tests.test_acceptance as acc

DATA = {
    "title": "أثر التحول الرقمي على اللغة العربية",
    "subject": "اللغة العربية",
    "team": ", ".join(acc.TEAM4),
    "mode": "express",
    "output_language": "العربية",
}


class _QuotaChain:
    """بينجح عادي، وبيرمي QuotaExhausted في النداء رقم fail_at بالظبط."""

    def __init__(self, stub, fail_at):
        self.stub = stub
        self.fail_at = fail_at
        self.calls = 0
        self.prompts = []

    def call_json(self, prompt, max_tokens=8192, required_keys=None):
        self.calls += 1
        if self.calls == self.fail_at:
            raise ai_providers.QuotaExhausted(
                "groq: الحصة خلصت (HTTP 429)", retry_after=42, providers=["groq"])
        self.prompts.append(prompt)
        return self.stub.call_json(prompt, max_tokens, required_keys)


class TestEngineParksAndResumes(acc.TempDB):
    def _engine(self, chain):
        engine = research_engine.ResearchEngine()
        engine.chain = chain
        return engine

    def test_quota_after_saved_section_returns_partial_result(self):
        # العقد اتغير عمدًا: بعد حفظ الهيكل وقسم فردي، لا نفشل البحث كله
        # ولا نرمي QuotaExhausted للـworker؛ نرجع المحفوظ ونوضح أن النتيجة جزئية.
        chain = _QuotaChain(acc.StubModel(), fail_at=3)
        result = self._engine(chain).generate_project(DATA)
        self.assertEqual(result.get("status"), "success")
        self.assertTrue(result.get("delivery_gate", {}).get("ok"))
        self.assertTrue(result["delivery_gate"].get("partial"))
        self.assertEqual(len(result.get("individual_research") or []), 1)
        self.assertTrue(any("نفاد رصيد" in w for w in result.get("warnings", [])))

    def test_resume_does_not_rewrite_sections_that_already_finished(self):
        # نبني checkpoint من النتيجة الجزئية الجديدة بدل الاعتماد على استثناء
        # لم يعد جزءًا من العقد بعد حفظ قسم مكتمل.
        partial = self._engine(_QuotaChain(acc.StubModel(), fail_at=3)).generate_project(DATA)
        saved = {
            "title": DATA["title"], "subject": DATA["subject"],
            "language": DATA["output_language"], "mode": DATA["mode"],
            "theme_color": "أخضر زيتي / ذهبي", "grade": research_engine.DEFAULT_GRADE,
            "team": list(acc.TEAM4),
            "questions": [s.get("question", f"سؤال {i}") for i, s in
                          enumerate(partial["individual_research"], 1)]
                         + [f"سؤال {i}" for i in range(2, len(acc.TEAM4) + 1)],
            "warnings": list(partial.get("warnings") or []),
            "master": partial,
            "individual": list(partial["individual_research"]),
            "real_refs": [], "expand_done": True,
        }
        fresh = acc.StubModel()
        result = self._engine(fresh).generate_project({}, resume=saved)
        self.assertEqual(len(result["individual_research"]), len(acc.TEAM4))
        written = [p for p in fresh.prompts if "اكتب البحث الفردي للطالب رقم" in p]
        self.assertEqual(len(written), len(acc.TEAM4) - 1)
        names = [s["student_name"] for s in result["individual_research"]]
        self.assertEqual(names, list(acc.TEAM4))

    def test_resume_keeps_the_original_inputs(self):
        # النتيجة الجزئية تحتفظ ببيانات البحث الأصلية حتى لو الفورم فاضي عند الاستكمال.
        # fail_at=3 يقع بعد حفظ أول قسم؛ fail_at=2 لا يملك محتوى فرديًا محفوظًا
        # ولذلك يجب أن يظل يرفع QuotaExhausted وفق العقد.
        partial = self._engine(_QuotaChain(acc.StubModel(), fail_at=3)).generate_project(DATA)
        self.assertEqual(partial["title"], DATA["title"])
        saved = {
            "title": DATA["title"], "subject": DATA["subject"],
            "language": DATA["output_language"], "mode": DATA["mode"],
            "theme_color": "أخضر زيتي / ذهبي", "grade": research_engine.DEFAULT_GRADE,
            "team": list(acc.TEAM4), "questions": [f"سؤال {i}" for i in range(1, len(acc.TEAM4) + 1)],
            "warnings": list(partial.get("warnings") or []), "master": partial,
            "individual": list(partial.get("individual_research") or []),
            "real_refs": [], "expand_done": True,
        }
        result = self._engine(acc.StubModel()).generate_project({}, resume=saved)
        self.assertEqual(result["title"], DATA["title"])
        self.assertEqual(len(result["individual_research"]), len(acc.TEAM4))

    def test_quota_during_expansion_returns_saved_research_with_warning(self):
        # الـ429 في التوسيع اختياري بعد اكتمال الأقسام الفردية؛ نحتفظ بها
        # ونرجع partial success بدل إعادة فشل المهمة كلها.
        engine = self._engine(acc.StubModel(short_individual=True))
        with mock.patch.object(engine, "_expand_individual",
                               side_effect=ai_providers.QuotaExhausted("quota exhausted")):
            result = engine.generate_project(DATA)
        self.assertTrue(result.get("delivery_gate", {}).get("ok"))
        self.assertEqual(len(result.get("individual_research") or []), len(acc.TEAM4))
        self.assertTrue(any("نفاد الرصيد" in w for w in result.get("warnings", [])))


class TestWorkerParksInsteadOfFailing(acc.TempDB):
    def _task(self):
        task_id = tm.create_task({"task_type": "research", "title": DATA["title"],
                                  "team": DATA["team"], "mode": "express"})
        tm.update_task(task_id, status="running")
        return task_id

    def test_429_saves_the_checkpoint_and_schedules_a_resume(self):
        task_id = self._task()
        state = {"title": DATA["title"], "team": list(acc.TEAM4),
                 "individual": [{"student_name": "وليد عيسى"}]}
        boom = ai_providers.QuotaExhausted("429 عند كل المزوّدين", retry_after=30,
                                           providers=["groq"], state=state)
        with mock.patch.object(research_engine.ResearchEngine, "generate_project",
                               side_effect=boom):
            with mock.patch.object(tm, "_schedule_resume") as sched:
                tm._ai_worker(task_id, threading.Event())
        task = tm.get_task(task_id)
        self.assertEqual(task["status"], "interrupted")
        self.assertNotEqual(task["status"], "failed")
        saved = json.loads(task["checkpoint_data"])
        self.assertEqual(saved["state"], state)
        self.assertGreater(saved["retry_at"], time.time())
        self.assertEqual(saved["resume_attempts"], 1)
        sched.assert_called_once()
        logs = [row["message"] for row in tm.get_task_logs(task_id)]
        self.assertTrue(any("هيكمّل لوحده" in line for line in logs), logs)

    def test_auto_resume_finishes_the_task(self):
        task_id = self._task()
        state = {"title": DATA["title"], "team": list(acc.TEAM4), "individual": []}
        tm.save_checkpoint(task_id, checkpoint=1,
                           data={"task_type": "research",
                                 "original_data": {"task_type": "research"},
                                 "state": state, "resume_attempts": 1})
        tm.update_task(task_id, status="interrupted", error="مستنية الحصة")
        result = {"title": DATA["title"], "individual_research": [], "word_count_estimate": 0}
        with mock.patch.object(research_engine.ResearchEngine, "generate_project",
                               return_value=result):
            tm._auto_resume(task_id)
            deadline = time.time() + 10
            while time.time() < deadline:
                if tm.get_task(task_id)["status"] in ("completed", "failed"):
                    break
                time.sleep(0.05)
        self.assertEqual(tm.get_task(task_id)["status"], "completed")

    def test_auto_resume_stops_after_the_attempt_cap(self):
        task_id = self._task()
        boom = ai_providers.QuotaExhausted("429", retry_after=5,
                                           providers=["groq"], state={})
        with mock.patch.object(research_engine.ResearchEngine, "generate_project",
                               side_effect=boom):
            with mock.patch.object(tm, "_schedule_resume") as sched:
                tm._ai_worker(task_id, threading.Event())
                tm.update_task(task_id, status="running")
                # محاولة رقم MAX_AUTO_RESUMES+1: مفيش جدولة جديدة
                tm.save_checkpoint(task_id, checkpoint=1,
                                   data={"task_type": "research",
                                         "original_data": {"task_type": "research"},
                                         "state": {}, "resume_attempts": tm.MAX_AUTO_RESUMES})
                tm._ai_worker(task_id, threading.Event())
        self.assertEqual(tm.get_task(task_id)["status"], "interrupted")
        self.assertEqual(sched.call_count, 1)
        logs = [row["message"] for row in tm.get_task_logs(task_id)]
        self.assertTrue(any("اضغط استئناف" in line for line in logs), logs)


class TestQuotaWait(unittest.TestCase):
    def test_wait_honours_retry_after_and_grows(self):
        exc = ai_providers.QuotaExhausted("429", retry_after=30)
        self.assertEqual(tm.quota_wait_seconds(exc, 0), 30)
        self.assertEqual(tm.quota_wait_seconds(exc, 1), 60)
        self.assertEqual(tm.quota_wait_seconds(exc, 3), 240)

    def test_wait_is_capped(self):
        exc = ai_providers.QuotaExhausted("429", retry_after=600)
        self.assertLessEqual(tm.quota_wait_seconds(exc, 9), tm.QUOTA_WAIT_CAP)

    def test_no_retry_after_falls_back_to_the_base(self):
        exc = ai_providers.QuotaExhausted("429")
        self.assertEqual(tm.quota_wait_seconds(exc, 0), tm.QUOTA_WAIT_BASE)


class TestChainRaisesQuotaExhausted(unittest.TestCase):
    def test_all_providers_limited_is_not_a_plain_failure(self):
        class Limited(ai_providers.BaseProvider):
            name = "limited"
            def available(self): return True
            def call_json(self, *a, **k):
                raise ai_providers.ProviderRateLimited(
                    "limited: HTTP 429", provider="limited", model="m",
                    status=429, retry_after=9)

        chain = ai_providers.AIChain.__new__(ai_providers.AIChain)
        chain.providers = [Limited(), Limited()]
        chain._rate_rounds = 0
        with self.assertRaises(ai_providers.QuotaExhausted) as ctx:
            chain.call_json("x")
        self.assertEqual(ctx.exception.retry_after, 9)

    def test_a_hard_error_is_still_a_plain_failure(self):
        class Broken(ai_providers.BaseProvider):
            name = "broken"
            def available(self): return True
            def call_json(self, *a, **k):
                raise ai_providers.ProviderError("broken: HTTP 400", provider="broken",
                                                 model="m", status=400)

        class Limited(ai_providers.BaseProvider):
            name = "limited"
            def available(self): return True
            def call_json(self, *a, **k):
                raise ai_providers.ProviderRateLimited("limited: HTTP 429",
                                                       provider="limited", model="m",
                                                       status=429)

        chain = ai_providers.AIChain.__new__(ai_providers.AIChain)
        chain.providers = [Broken(), Limited()]
        chain._rate_rounds = 0
        with self.assertRaises(RuntimeError) as ctx:
            chain.call_json("x")
        self.assertNotIsInstance(ctx.exception, ai_providers.QuotaExhausted)


if __name__ == "__main__":
    unittest.main()
