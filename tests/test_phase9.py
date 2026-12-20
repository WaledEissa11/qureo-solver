"""tests/test_phase9.py — تشخيص المزوّدين + الحدود المجانية.

اللي بيتقاس هنا:
- أي فشل من مزوّد بيطلع بكوده وموديله وحجم الطلب وجسم الرد الخام — مش «رد غير مفهوم».
- الفاصلة الزايدة في JSON الموديل بتتصلّح، والنصوص اللي جواها ",]" مابتتلمسش.
- 429 بينقل للمزوّد اللي بعده، ولو الكل رد 429 بيستنى ويعيد عدد محدود (مش لا نهائي).
- فيه فاصل بين النداءات وبيكبر مع 429 وبيحترم Retry-After.
- الافتراضي على OpenRouter مجاني (:free).
"""
import json
import os
import tempfile
import unittest
from unittest import mock

import requests

import ai_providers


class _Resp:
    def __init__(self, status=200, payload=None, text=None, headers=None, url="https://api.test/x"):
        self.status_code = status
        self._payload = payload
        if text is not None:
            self.text = text
        elif payload is not None:
            self.text = json.dumps(payload, ensure_ascii=False)
        else:
            self.text = ""
        self.headers = headers or {}
        self.url = url

    def json(self):
        if self._payload is None:
            raise ValueError("No JSON object could be decoded")
        return self._payload


def _chat(text):
    return {"choices": [{"message": {"content": text}}]}


class _Clock:
    """ساعة وهمية: النوم بيتسجّل والوقت بيتقدّم بدل ما التست يستنى فعلاً."""

    def __init__(self):
        self.now = 1000.0
        self.sleeps = []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += max(0.0, float(seconds))


class ProviderTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._old_log = ai_providers.LOG_DIR
        ai_providers.LOG_DIR = self.tmp.name
        self.addCleanup(setattr, ai_providers, "LOG_DIR", self._old_log)
        # الـcooldown المشترك بين المزوّدين على مستوى الموديول: من غير تصفيره هنا،
        # أي اختبار بياخد 429 بيسجّل المفتاح في الـcooldown فيخلّي الاختبار اللي بعده
        # يتخطى المزوّد من غير ما يبعت أصلًا — فيفشل بسبب اختبار تاني مش بسببه.
        ai_providers._SHARED_KEY_COOLDOWN.clear()
        self.addCleanup(ai_providers._SHARED_KEY_COOLDOWN.clear)
        # الـpacer كمان مشترك على مستوى الموديول وبياخد AI_CALL_MIN_INTERVAL مرة واحدة
        # أول ما بيتعمل — فمن غير تصفيره، اختبار الفاصل بيورث فاصل اختبار تاني.
        ai_providers._SHARED_PACER = None
        self.addCleanup(setattr, ai_providers, "_SHARED_PACER", None)
        self.clock = _Clock()
        for name in ("monotonic", "sleep"):
            patcher = mock.patch.object(ai_providers.time, name,
                                        getattr(self.clock, name))
            patcher.start()
            self.addCleanup(patcher.stop)

    def env(self, **values):
        base = {k: v for k, v in os.environ.items()
                if k not in ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY",
                             "GEMINI_MODEL", "GROQ_MODEL", "OPENROUTER_MODEL",
                             "AI_CHAIN_ORDER", "AI_CALL_MIN_INTERVAL",
                             "AI_RATE_LIMIT_ROUNDS")}
        base["AI_CALL_MIN_INTERVAL"] = "0"
        base.update(values)
        patcher = mock.patch.dict(os.environ, base, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def log_records(self):
        path = os.path.join(self.tmp.name, ai_providers.ERROR_LOG_NAME)
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]


class TestProviderFailuresAreNotSwallowed(ProviderTestBase):
    """البند 1: جسم الـ400 الحقيقي كامل + الموديل + حجم الطلب."""

    RAW = ('{"error":{"message":"Failed to validate JSON","type":"invalid_request_error",'
           '"code":"json_validate_failed","failed_generation":"{\\"a\\": 1,}"}}')

    def test_http_400_carries_status_model_payload_size_and_raw_body(self):
        self.env(GROQ_API_KEY="test-key", GROQ_MODEL="openai/gpt-oss-120b")
        resp = _Resp(status=400, payload=json.loads(self.RAW), text=self.RAW)
        provider = ai_providers.GroqProvider()
        with mock.patch.object(ai_providers.requests, "post", return_value=resp):
            with self.assertRaises(ai_providers.ProviderError) as ctx:
                provider.call_json("اشرح")
        message = str(ctx.exception)
        self.assertIn("HTTP 400", message)
        self.assertIn("openai/gpt-oss-120b", message)
        self.assertIn("بايت", message)
        self.assertIn("json_validate_failed", message)
        self.assertIn("failed_generation", message)
        self.assertGreater(ctx.exception.payload_bytes, 0)

    def test_full_raw_body_is_logged(self):
        self.env(GROQ_API_KEY="test-key", GROQ_MODEL="openai/gpt-oss-120b")
        resp = _Resp(status=400, payload=json.loads(self.RAW), text=self.RAW)
        provider = ai_providers.GroqProvider()
        with mock.patch.object(ai_providers.requests, "post", return_value=resp):
            with self.assertRaises(ai_providers.ProviderError):
                provider.call_json("اشرح")
        records = self.log_records()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["status"], 400)
        self.assertEqual(records[0]["model"], "openai/gpt-oss-120b")
        self.assertIn("json_validate_failed", records[0]["body"])
        self.assertGreater(records[0]["payload_bytes"], 0)

    def test_rate_limit_headers_are_recorded(self):
        self.env(GROQ_API_KEY="test-key", GROQ_MODEL="openai/gpt-oss-120b")
        resp = _Resp(status=429, payload={"error": {"message": "rate limited"}},
                     headers={"retry-after": "12",
                              "x-ratelimit-remaining-requests": "3",
                              "x-ratelimit-remaining-tokens": "2500"})
        provider = ai_providers.GroqProvider()
        with mock.patch.object(ai_providers.requests, "post", return_value=resp):
            with self.assertRaises(ai_providers.ProviderRateLimited) as ctx:
                provider.call_json("اشرح")
        self.assertEqual(ctx.exception.retry_after, 12.0)
        record = self.log_records()[0]
        self.assertEqual(record["headers"]["x-ratelimit-remaining-requests"], "3")

    def test_non_json_body_is_shown_not_hidden(self):
        self.env(GROQ_API_KEY="test-key", GROQ_MODEL="openai/gpt-oss-120b")
        resp = _Resp(status=502, payload=None, text="<html>bad gateway</html>")
        provider = ai_providers.GroqProvider()
        with mock.patch.object(ai_providers.requests, "post", return_value=resp):
            with self.assertRaises(ai_providers.ProviderError) as ctx:
                provider.call_json("اشرح")
        self.assertIn("bad gateway", str(ctx.exception))
        self.assertIn("502", str(ctx.exception))

    def test_response_without_choices_names_the_body(self):
        self.env(GROQ_API_KEY="test-key", GROQ_MODEL="openai/gpt-oss-120b")
        resp = _Resp(status=200, payload={"id": "x", "object": "chat.completion"})
        provider = ai_providers.GroqProvider()
        with mock.patch.object(ai_providers.requests, "post", return_value=resp):
            with self.assertRaises(ai_providers.ProviderError) as ctx:
                provider.call_json("اشرح")
        self.assertIn("choices", str(ctx.exception))
        self.assertIn("chat.completion", str(ctx.exception))

    def test_network_error_names_the_provider_and_the_reason(self):
        self.env(GROQ_API_KEY="test-key", GROQ_MODEL="openai/gpt-oss-120b")
        provider = ai_providers.GroqProvider()
        boom = requests.ConnectionError("SSL: UNEXPECTED_EOF_WHILE_READING")
        with mock.patch.object(ai_providers.requests, "post", side_effect=boom):
            with self.assertRaises(ai_providers.ProviderUnreachable) as ctx:
                provider.call_json("اشرح")
        self.assertIn("groq", str(ctx.exception))
        self.assertIn("SSL", str(ctx.exception))


class TestModelJsonRepair(ProviderTestBase):
    """البند 2: الفاصلة الزايدة قبل ] أو }."""

    def test_trailing_comma_before_array_end_is_repaired(self):
        self.env(GROQ_API_KEY="test-key", GROQ_MODEL="openai/gpt-oss-120b")
        content = '{"paragraphs": ["أ", "ب",],"key_points": ["ن",]}'
        resp = _Resp(status=200, payload=_chat(content))
        provider = ai_providers.GroqProvider()
        with mock.patch.object(ai_providers.requests, "post", return_value=resp):
            parsed = provider.call_json("اشرح")
        self.assertEqual(parsed["paragraphs"], ["أ", "ب"])
        self.assertEqual(parsed["key_points"], ["ن"])

    def test_commas_inside_strings_are_not_touched(self):
        self.env(GROQ_API_KEY="test-key", GROQ_MODEL="openai/gpt-oss-120b")
        content = '{"note": "الفاصلة هنا ,] جوه النص مش خطأ", "n": 2}'
        resp = _Resp(status=200, payload=_chat(content))
        provider = ai_providers.GroqProvider()
        with mock.patch.object(ai_providers.requests, "post", return_value=resp):
            parsed = provider.call_json("اشرح")
        self.assertEqual(parsed["note"], "الفاصلة هنا ,] جوه النص مش خطأ")

    def test_broken_json_says_where_and_keeps_the_text(self):
        self.env(GROQ_API_KEY="test-key", GROQ_MODEL="openai/gpt-oss-120b")
        content = '{"a": "ب", "b": }'
        resp = _Resp(status=200, payload=_chat(content))
        provider = ai_providers.GroqProvider()
        with mock.patch.object(ai_providers.requests, "post", return_value=resp):
            with self.assertRaises(RuntimeError) as ctx:
                provider.call_json("اشرح")
        message = str(ctx.exception)
        self.assertIn("openai/gpt-oss-120b", message)
        self.assertIn("الموضع", message)
        self.assertIn("حرف", message)

    def test_strip_helper_only_touches_real_trailing_commas(self):
        self.assertEqual(ai_providers.strip_trailing_commas('{"a": [1, 2, ]}'), '{"a": [1, 2 ]}')
        self.assertEqual(ai_providers.strip_trailing_commas('{"a": "x,]" }'), '{"a": "x,]" }')


class TestRateLimitFallback(ProviderTestBase):
    """البند 2 من رسالة واليد: 429 بينقل للمزوّد اللي بعده ويكمّل."""

    def test_429_moves_to_the_next_provider_and_the_call_succeeds(self):
        self.env(GROQ_API_KEY="g", OPENROUTER_API_KEY="o", AI_CHAIN_ORDER="groq,openrouter",
                 AI_RATE_LIMIT_ROUNDS="0")
        chain = ai_providers.AIChain()
        self.assertEqual(chain.available_providers(), ["groq", "openrouter"])
        limited = _Resp(status=429, payload={"error": {"message": "quota"}},
                        headers={"retry-after": "3"})
        ok = _Resp(status=200, payload=_chat('{"references": ["م1"]}'))
        with mock.patch.object(ai_providers.requests, "post", side_effect=[limited, ok]):
            parsed = chain.call_json("اشرح", required_keys=["references"])
        self.assertEqual(parsed["references"], ["م1"])

    def test_all_rate_limited_waits_then_retries_a_bounded_number_of_times(self):
        self.env(GROQ_API_KEY="g", OPENROUTER_API_KEY="o", AI_CHAIN_ORDER="groq,openrouter",
                 AI_RATE_LIMIT_ROUNDS="1")
        chain = ai_providers.AIChain()
        limited = _Resp(status=429, payload={"error": {"message": "quota"}},
                        headers={"retry-after": "7"})
        posts = []

        def fake_post(*args, **kwargs):
            posts.append(1)
            return limited

        with mock.patch.object(ai_providers.requests, "post", side_effect=fake_post):
            with self.assertRaises(RuntimeError) as ctx:
                chain.call_json("اشرح")
        # جولتين × مزوّدين اتنين = 4 نداءات، وبعدها بيقف
        self.assertEqual(len(posts), 4)
        self.assertIn("429", str(ctx.exception))
        # استنى اللي المزوّد قاله على الأقل مرة
        self.assertTrue(any(s >= 7 for s in self.clock.sleeps), self.clock.sleeps)

    def test_success_after_one_rate_limit_round(self):
        self.env(GROQ_API_KEY="g", AI_CHAIN_ORDER="groq", AI_RATE_LIMIT_ROUNDS="1")
        chain = ai_providers.AIChain()
        limited = _Resp(status=429, payload={"error": {"message": "quota"}})
        ok = _Resp(status=200, payload=_chat('{"text": "تم"}'))
        with mock.patch.object(ai_providers.requests, "post", side_effect=[limited, ok]):
            parsed = chain.call_json("اشرح")
        self.assertEqual(parsed["text"], "تم")

    def test_unreachable_everywhere_also_gets_one_bounded_retry(self):
        self.env(GROQ_API_KEY="g", AI_CHAIN_ORDER="groq", AI_RATE_LIMIT_ROUNDS="1")
        chain = ai_providers.AIChain()
        posts = []

        def fake_post(*args, **kwargs):
            posts.append(1)
            raise requests.ConnectionError("SSL EOF")

        with mock.patch.object(ai_providers.requests, "post", side_effect=fake_post):
            with self.assertRaises(RuntimeError):
                chain.call_json("اشرح")
        self.assertEqual(len(posts), 2)

    def test_a_plain_error_is_not_retried(self):
        self.env(GROQ_API_KEY="g", AI_CHAIN_ORDER="groq", AI_RATE_LIMIT_ROUNDS="2")
        chain = ai_providers.AIChain()
        posts = []

        def fake_post(*args, **kwargs):
            posts.append(1)
            return _Resp(status=404, payload={"error": {"message": "no such model"}})

        with mock.patch.object(ai_providers.requests, "post", side_effect=fake_post):
            with self.assertRaises(RuntimeError):
                chain.call_json("اشرح")
        self.assertEqual(len(posts), 1)


class TestPacing(ProviderTestBase):
    """البند 1: فاصل بين النداءات، بيكبر مع 429، وبيحترم Retry-After."""

    def test_calls_are_spaced(self):
        self.env(GROQ_API_KEY="g", GROQ_MODEL="openai/gpt-oss-120b",
                 AI_CHAIN_ORDER="groq", AI_CALL_MIN_INTERVAL="6")
        chain = ai_providers.AIChain()
        ok = _Resp(status=200, payload=_chat('{"text": "أ"}'))
        with mock.patch.object(ai_providers.requests, "post", return_value=ok):
            chain.call_json("1")
            chain.call_json("2")
        self.assertTrue(any(abs(s - 6.0) < 0.001 for s in self.clock.sleeps), self.clock.sleeps)

    def test_429_grows_the_gap_and_honours_retry_after(self):
        self.env(GROQ_API_KEY="g", GROQ_MODEL="openai/gpt-oss-120b",
                 AI_CHAIN_ORDER="groq", AI_CALL_MIN_INTERVAL="6",
                 AI_RATE_LIMIT_ROUNDS="0")
        chain = ai_providers.AIChain()
        pacer = chain._pacer
        self.assertEqual(pacer.interval, 6.0)
        limited = _Resp(status=429, payload={"error": {"message": "quota"}},
                        headers={"retry-after": "30"})
        ok = _Resp(status=200, payload=_chat('{"text": "تم"}'))
        with mock.patch.object(ai_providers.requests, "post", side_effect=[limited, ok]):
            with self.assertRaises(RuntimeError):
                chain.call_json("اشرح")
            # الفاصل كبر، والنداء اللي بعده استنى اللي المزوّد قاله
            self.assertGreater(pacer.interval, 6.0)
            chain.call_json("تاني")
        self.assertTrue(any(s >= 30 for s in self.clock.sleeps), self.clock.sleeps)

    def test_retry_after_accepts_ms_and_second_suffixes(self):
        self.assertEqual(ai_providers.retry_after(_Resp(headers={"retry-after": "3"})), 3.0)
        self.assertEqual(ai_providers.retry_after(_Resp(headers={"x-ratelimit-reset-requests": "2s"})), 2.0)
        self.assertEqual(ai_providers.retry_after(_Resp(headers={"retry-after-ms": "1500ms"})), 1.5)


class TestFreeDefaults(ProviderTestBase):
    """قرار واليد: كل الافتراضيات مجانية."""

    def test_openrouter_default_is_a_free_model(self):
        import inspect
        import re
        src = inspect.getsource(ai_providers.OpenRouterProvider.__init__)
        default = re.search(r'os\.getenv\("OPENROUTER_MODEL", "([^"]+)"\)', src)
        self.assertIsNotNone(default)
        self.assertTrue(default.group(1).endswith(":free"), default.group(1))

    def test_groq_default_is_a_model_that_exists_for_the_account(self):
        import inspect
        import re
        src = inspect.getsource(ai_providers.GroqProvider.__init__)
        default = re.search(r'os\.getenv\("GROQ_MODEL", "([^"]+)"\)', src)
        self.assertIsNotNone(default)
        self.assertEqual(default.group(1), "openai/gpt-oss-120b")

    def test_chain_default_interval_is_not_zero(self):
        self.env(GROQ_API_KEY="g")
        os.environ.pop("AI_CALL_MIN_INTERVAL", None)
        chain = ai_providers.AIChain()
        self.assertGreater(chain._pacer.base, 0)


if __name__ == "__main__":
    unittest.main()
