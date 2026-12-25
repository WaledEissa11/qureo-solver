"""tests/test_style_and_sources.py — الأسلوب البشري والمصادر الحقيقية."""
import socket
import unittest
from unittest import mock

import source_check
import style_guard


class TestStyleGuard(unittest.TestCase):
    def test_banned_phrase_is_detected(self):
        data = {"introduction": "من الجدير بالذكر أن التعليم تغير.", "conclusion": "", "practical_application": ""}
        issues = style_guard.find_ai_patterns(data)
        self.assertTrue(any(i["kind"] == "banned_phrase" for i in issues))

    def test_bullet_inside_prose_is_detected(self):
        data = {"introduction": "نص.\n- نقطة أولى\n- نقطة تانية", "conclusion": "", "practical_application": ""}
        self.assertTrue(any(i["kind"] == "bullet_in_prose" for i in style_guard.find_ai_patterns(data)))

    def test_repeated_opener_is_detected(self):
        data = {"introduction": "يعد التعليم أساس التقدم. يعد التعليم بوابة المستقبل.",
                "conclusion": "", "practical_application": ""}
        self.assertTrue(any(i["kind"] == "repeated_opener" for i in style_guard.find_ai_patterns(data)))

    def test_clean_prose_has_no_issues(self):
        data = {"introduction": "التعليم تغير. لكن هل تغير للأفضل؟ الأرقام تقول إن نصف الطلاب يقرأون على الشاشة.",
                "conclusion": "النتيجة أن القراءة الرقمية غيرت عادة القراءة نفسها.",
                "practical_application": "استبيان على 40 طالبا كشف أن 28 منهم يقرأون أقل من ساعة أسبوعيا."}
        self.assertEqual(style_guard.find_ai_patterns(data), [])

    def test_offending_sentences_targets_repeated_openers(self):
        data = {"introduction": "يعد التعليم أساس التقدم. يعد التعليم بوابة المستقبل.",
                "conclusion": "", "practical_application": ""}
        issues = style_guard.find_ai_patterns(data)
        targets = style_guard.offending_sentences(data, issues)
        self.assertIn("يعد التعليم بوابة المستقبل.", targets)

    def test_apply_rewrites_replaces_in_place(self):
        data = {"introduction": "من الجدير بالذكر أن التعليم تغير.", "conclusion": "", "practical_application": "",
                "individual_research": [{"paragraphs": ["لا شك أن الطلاب تعبوا."]}]}
        n = style_guard.apply_rewrites(data, {
            "من الجدير بالذكر أن التعليم تغير.": "التعليم تغير فعلا.",
            "لا شك أن الطلاب تعبوا.": "الطلاب تعبوا.",
        })
        self.assertEqual(n, 2)
        self.assertEqual(data["introduction"], "التعليم تغير فعلا.")
        self.assertEqual(data["individual_research"][0]["paragraphs"][0], "الطلاب تعبوا.")


class FakeResponse:
    def __init__(self, status_code, url="https://example.org"):
        self.status_code = status_code
        self.url = url

    def close(self):
        pass


class _FakeResp:
    """رد HTTP بسيط لطبقة فحص المراجع: الحالة والمحتوى والنوع."""

    def __init__(self, status_code=200, body="", ctype="text/html; charset=utf-8"):
        self.status_code = status_code
        self.headers = {"Content-Type": ctype}
        self.content = body.encode("utf-8")
        self.url = "https://example.org/"


class TestSourceCheck(unittest.TestCase):
    def setUp(self):
        # example.org is reserved for documentation; give test fixtures a
        # deterministic public DNS answer without changing production checks.
        self.dns = mock.patch(
            "source_check.socket.getaddrinfo",
            return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, "",
                          ("93.184.216.34", 443))],
        )
        self.dns.start()
        self.addCleanup(self.dns.stop)

    def test_extracts_doi_and_url(self):
        self.assertEqual(source_check.extract_locator("x doi:10.1038/nature12373 y"), ("doi", "10.1038/nature12373"))
        self.assertEqual(source_check.extract_locator("see https://example.org/a."), ("url", "https://example.org/a"))
        self.assertEqual(source_check.extract_locator("كتاب بلا رابط (2019)."), (None, None))

    def test_verified_and_dropped(self):
        def fake_get(url, **kw):
            return FakeResponse(200 if "good" in url else 404, url)

        with mock.patch.object(source_check.requests, "get", side_effect=fake_get):
            res = source_check.check_references([
                "A (2020). Good source. https://good.example.org/x",
                "B (2021). Dead source. https://dead.example.org/y",
                "C (2019). كتاب بدون رابط.",
            ])
        self.assertEqual(res["mode"], "checked")
        self.assertEqual(len(res["verified"]), 1)
        self.assertEqual(len(res["dropped"]), 1)
        self.assertEqual(len(res["no_locator"]), 1)

    def test_network_error_is_not_a_dead_reference(self):
        def boom(url, **kw):
            raise source_check.requests.ConnectionError("no route")

        with mock.patch.object(source_check.requests, "get", side_effect=boom):
            res = source_check.check_references(["A (2020). X. https://a.example.org"])
        self.assertEqual(res["mode"], "offline")
        self.assertEqual(len(res["errored"]), 1)
        self.assertEqual(len(res["dropped"]), 0)

    def test_dns_resolution_failure_is_error_and_offline(self):
        with mock.patch(
            "source_check.socket.getaddrinfo",
            side_effect=socket.gaierror("temporary DNS failure"),
        ):
            result = source_check.check_references([
                "A (2020). DNS unavailable. https://unresolved.example.org"
            ])
        self.assertEqual(result["mode"], "offline")
        self.assertEqual(len(result["errored"]), 1)
        self.assertEqual(len(result["blocked"]), 0)
        self.assertEqual(len(result["dropped"]), 0)
        self.assertEqual(result["details"][0]["status"], "error")

    def test_blocked_site_is_kept_for_review_not_dropped(self):
        def fake_get(url, **kw):
            return FakeResponse(403 if "blocked" in url else 200, url)

        with mock.patch.object(source_check.requests, "get", side_effect=fake_get):
            res = source_check.check_references(["A (2020). X. https://blocked.example.org/a"])
        self.assertEqual(len(res["blocked"]), 1)
        self.assertEqual(len(res["dropped"]), 0)

    def test_dedupe_and_apa_shape(self):
        self.assertEqual(source_check.dedupe(["a (2020)", "a (2020)", "b (2021)"]), ["a (2020)", "b (2021)"])
        self.assertEqual(len(source_check.apa_shape_issues(["قصير", "Smith, J. (2020). A long enough title."])), 1)


class TestGenerationGates(unittest.TestCase):
    """The gate that stops AI-shaped text and unverifiable sources."""

    def setUp(self):
        self.dns = mock.patch(
            "source_check.socket.getaddrinfo",
            return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, "",
                          ("93.184.216.34", 443))],
        )
        self.dns.start()
        self.addCleanup(self.dns.stop)
        # طبقة الشبكة بتاعة فحص المراجع بتستبدل: مفيش طلبات على النت هنا.
        import reference_verify
        self.refv = reference_verify
        self._gap = reference_verify.MIN_GAP
        reference_verify.MIN_GAP = 0.0
        reference_verify.reset_cache()
        self.addCleanup(reference_verify.reset_cache)
        self.addCleanup(setattr, reference_verify, "MIN_GAP", self._gap)
        self.served = {}
        self._patch_http()
        import research_engine
        self.re = research_engine
        self.chain = mock.Mock()
        self.chain.call_json.side_effect = self._respond
        self.prompts = []

    def _respond(self, prompt, max_tokens=8192, required_keys=None):
        self.prompts.append(prompt)
        if '"rewrites"' in prompt:
            return {"rewrites": [{"old": "من الجدير بالذكر أن التعليم تغير.",
                                  "new": "التعليم تغير، والسبب ليس التكنولوجيا وحدها."}]}
        if '"references"' in prompt and "اقترح 5 مراجع" in prompt:
            return {"references": ["C (2022). Another good source. https://good.example.org/z"]}
        if "البحث الفردي للطالب" in prompt:
            return {"student_name": "وليد", "question": "س", "heading": "ع",
                    "paragraphs": ["فقرة " * 180] * 4, "key_points": ["نقطة " * 12] * 4}
        if '{"text"' in prompt:
            return {"text": "نص موسع " * 420}
        return {
            "title": "عنوان", "subject": "اللغة العربية", "language": "العربية", "theme_color": "x",
            "ai_disclosure": "إقرار", "index": ["الغلاف"],
            "cover": {"team": ["وليد", "محمد"], "ministry": "وزارة", "directorate": "إدارة",
                      "grade": "الصف الثاني الثانوي", "academic_year": "2026 / 2027",
                      "subject": "اللغة العربية", "title": "عنوان", "supervisor": "معلم"},
            "introduction": "من الجدير بالذكر أن التعليم تغير. " + "نص " * 400,
            "conclusion": "الخلاصة أن القراءة تغيرت. " + "نص " * 400,
            "practical_application": "استبيان " * 260,
            "references": ["A (2020). Good. https://good.example.org/x",
                           "B (2021). Dead. https://dead.example.org/y"],
            "slides": [{"slide_title": "س", "bullets": ["ن"]}] * 6,
        }

    def _page(self, words):
        body = ("<html><head><title>%s</title></head><body>" % words
                + ("<p>%s صفحة فيها نص كفاية للمطابقة.</p>" % words) * 12
                + "</body></html>")
        return body

    def _patch_http(self):
        def head(url, timeout=None):
            status, _ = self.served.get(url, (404, ""))
            return _FakeResp(status, "")

        def get(url, timeout=None):
            status, body = self.served.get(url, (404, ""))
            return _FakeResp(status, body)

        for name, fn in (("_head", head), ("_get", get)):
            patcher = mock.patch.object(self.refv, name, side_effect=fn)
            patcher.start()
            self.addCleanup(patcher.stop)
        guard = mock.patch.object(self.refv, "_is_public_http_url", return_value=True)
        guard.start()
        self.addCleanup(guard.stop)

    def _engine(self):
        eng = self.re.ResearchEngine.__new__(self.re.ResearchEngine)
        eng.chain = self.chain
        return eng

    def test_dead_reference_is_removed_and_style_is_rewritten(self):
        self.served["https://good.example.org/x"] = (200, self._page("Good source"))
        result = self._engine().generate_project(
            {"title": "عنوان", "subject": "اللغة العربية", "team": "وليد, محمد"})

        self.assertGreaterEqual(result["reference_check"]["dropped"], 1)
        self.assertNotIn("B (2021). Dead. https://dead.example.org/y", result["references"])
        self.assertEqual(result["references"], ["A (2020). Good. https://good.example.org/x"])
        self.assertTrue(any("اتشال" in w for w in result["warnings"]))
        # مفيش مراجع بديلة من الموديل: التكميل من قواعد بيانات بس
        self.assertFalse(any("اقترح 5 مراجع" in p for p in self.prompts))
        self.assertNotIn("من الجدير بالذكر", result["introduction"])
        self.assertIn("style_check", result)
        self.assertIn("spec_check", result)

    def test_blocked_reference_is_dropped_not_shipped_with_a_note(self):
        inner = self._respond

        def respond(prompt, *a, **kw):
            r = inner(prompt, *a, **kw)
            if isinstance(r, dict) and "slides" in r:
                r["references"] = ["A (2020). Good. https://good.example.org/x",
                                   "D (2021). Blocked. https://blocked.example.org/q"]
            return r

        self.chain.call_json.side_effect = respond
        self.served["https://good.example.org/x"] = (200, self._page("Good"))
        self.served["https://blocked.example.org/q"] = (403, "")

        result = self._engine().generate_project(
            {"title": "عنوان", "subject": "اللغة العربية", "team": "وليد, محمد"})

        ref = "D (2021). Blocked. https://blocked.example.org/q"
        self.assertEqual(result["reference_check"]["blocked"], 1)
        self.assertNotIn(ref, result["references"], "المرجع المرفوض لازم يتشال مش يتسلم بعلامة")
        self.assertTrue(any("اتشال" in w for w in result["warnings"]))

    def test_offline_keeps_references_but_warns(self):
        def boom(url, timeout=None):
            raise self.refv.requests.ConnectionError("offline")

        with mock.patch.object(self.refv, "_head", side_effect=boom), \
                mock.patch.object(self.refv, "_get", side_effect=boom):
            result = self._engine().generate_project(
                {"title": "عنوان", "subject": "اللغة العربية", "team": "وليد, محمد"})
        self.assertEqual(result["reference_check"]["mode"], "offline")
        self.assertTrue(any("تعذر التحقق" in w for w in result["warnings"]))
        self.assertEqual(len(result["references"]), 2)

    def test_top_up_comes_from_real_sources_and_stops_at_three(self):
        """اللي اتشال بيتكمّل من قواعد بيانات حقيقية لحد 3، مش من الموديل."""
        extra = ["E (2022). Another good source. https://good.example.org/e",
                 "F (2023). A third good source. https://good.example.org/f",
                 "G (2024). A fourth good source. https://good.example.org/g"]
        for ref in extra:
            self.served[ref.split()[-1]] = (200, self._page("good source"))
        self.served["https://good.example.org/x"] = (200, self._page("Good"))

        with mock.patch.object(self.refv, "_default_finder",
                               return_value=extra) as finder:
            result = self._engine().generate_project(
                {"title": "عنوان", "subject": "اللغة العربية", "team": "وليد, محمد"})

        finder.assert_called()
        self.assertEqual(len(result["references"]), 3, result["references"])
        self.assertEqual(result["reference_check"]["topped_up"], 2)
        self.assertTrue(all(f == "verified" for f in result["reference_flags"]))
        # كل مرجع في القايمة موجود في الدخل: مفيش اختراع
        self.assertTrue(set(result["references"]) <= {"A (2020). Good. https://good.example.org/x"} | set(extra))


if __name__ == "__main__":
    unittest.main(verbosity=2)


class TestProviderErrors(unittest.TestCase):
    def test_429_becomes_an_arabic_hint(self):
        import ai_providers
        msg = ai_providers.friendly_error("gemini: HTTP 429")
        self.assertIn("مشغول", msg)

    def test_unknown_error_has_no_hint(self):
        import ai_providers
        self.assertEqual(ai_providers.friendly_error("weird thing"), "")

    def test_chain_failure_headline_is_arabic_and_detail_follows(self):
        import ai_providers

        class Boom(ai_providers.BaseProvider):
            name = "boom"
            def available(self): return True
            def call_json(self, *a, **k): raise RuntimeError("HTTP 429 too many requests")

        chain = ai_providers.AIChain.__new__(ai_providers.AIChain)
        chain.providers = [Boom()]
        with self.assertRaises(RuntimeError) as ctx:
            chain.call_json("x")
        text = str(ctx.exception)
        self.assertIn("مشغول", text.split("||")[0])
        self.assertIn("HTTP 429", text)


class TestRewriteActuallyChangesText(unittest.TestCase):
    """A guard that can silently no-op is worse than no guard."""

    def test_spacing_and_diacritics_difference_still_replaces(self):
        import style_guard
        original = "من الجدير بالذكر أن  التعليم تغيّر."
        mapping = {"من الجدير بالذكر أن التعليم تغير.": "التعليم تغير فعلا."}
        data = {"introduction": original, "conclusion": "", "practical_application": ""}
        changed = style_guard.apply_rewrites(data, mapping)
        self.assertEqual(changed, 1)
        self.assertNotIn("الجدير", data["introduction"])
        self.assertIn("التعليم تغير فعلا.", data["introduction"])

    def test_guard_reports_true_remaining_count_after_rewrite(self):
        import style_guard
        data = {"introduction": "من الجدير بالذكر أن التعليم تغير. " + "نص طويل هنا. " * 3,
                "conclusion": "", "practical_application": ""}
        before = style_guard.find_ai_patterns(data)
        self.assertTrue(before)
        style_guard.apply_rewrites(data, {
            "من الجدير بالذكر أن التعليم تغير.": "التعليم تغير، والسبب أعمق من التكنولوجيا."})
        after = style_guard.find_ai_patterns(data)
        self.assertLess(len(after), len(before))

    def test_no_match_reports_zero_changes(self):
        import style_guard
        data = {"introduction": "نص عادي تماما.", "conclusion": "", "practical_application": ""}
        self.assertEqual(style_guard.apply_rewrites(data, {"غير موجود.": "بديل."}), 0)
