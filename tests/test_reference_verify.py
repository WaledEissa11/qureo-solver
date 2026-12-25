# -*- coding: utf-8 -*-
"""تستات فحص المراجع الحقيقي (reference_verify.py).

طبقة HTTP مستبدلة بالكامل: مفيش أي طلب على النت. اللي بنقيسه هو القرار:
الرابط اتفتح ولا لأ، والصفحة هي المصدر ولا لأ، والمرجع بيتشال ولا بيفضل،
والتكميل بيقف عند 3 من غير أي اختراع.
"""
import contextlib
import unittest
from unittest import mock

import reference_verify as rv

GOOD_HTML = ("<html><head><title>معجم المصطلحات العربية</title></head><body>"
             + "<p>الصفحة دي فيها نص كفاية عن معجم المصطلحات العربية وتاريخه.</p>" * 12
             + "</body></html>")
LOGIN_HTML = ("<html><head><title>تسجيل الدخول</title></head><body>"
              + "<p>من فضلك سجل الدخول الأول عشان تكمل للصفحة.</p>" * 12 + "</body></html>")
NOTFOUND_HTML = ("<html><head><title>Page not found</title></head><body>"
                 + "<p>The page you asked for does not exist on this site.</p>" * 12
                 + "</body></html>")
HOME_HTML = ("<html><head><title>Example Domain</title></head><body>"
             + "<p>This domain is for use in illustrative examples in documents.</p>" * 12
             + "</body></html>")

GOOD_REF = ("مجمع اللغة العربية (2024). معجم المصطلحات العربية. القاهرة. "
            "https://good.example.org/a")
DEAD_REF = ("دراسة ميتة (2023). معجم المصطلحات العربية. القاهرة. "
            "https://dead.example.org/b")


class _Resp:
    def __init__(self, status=200, body="", ctype="text/html; charset=utf-8", url="https://x/"):
        self.status_code = status
        self.headers = {"Content-Type": ctype}
        self.content = body.encode("utf-8")
        self.url = url


class Site:
    """طبقة HTTP مستبدلة: routes = {url: (status, html, content_type)}."""

    def __init__(self, routes):
        self.routes = dict(routes)
        self.heads = []
        self.gets = []

    def head(self, url, timeout=None):
        self.heads.append(url)
        status, _, _ = self.routes.get(url, (404, "", "text/html"))
        return _Resp(status, "", url=url)

    def get(self, url, timeout=None):
        self.gets.append(url)
        status, body, ctype = self.routes.get(url, (404, "", "text/html"))
        return _Resp(status, body, ctype, url)

    def patch(self, stack):
        stack.enter_context(mock.patch.object(rv, "_head", side_effect=self.head))
        stack.enter_context(mock.patch.object(rv, "_get", side_effect=self.get))
        stack.enter_context(mock.patch.object(rv, "_is_public_http_url", return_value=True))


class ReferenceVerifyCase(unittest.TestCase):
    def setUp(self):
        self._gap = rv.MIN_GAP
        rv.MIN_GAP = 0.0
        rv.reset_cache()
        self.addCleanup(setattr, rv, "MIN_GAP", self._gap)
        self.addCleanup(rv.reset_cache)

    def site(self, routes):
        site = Site(routes)
        stack = contextlib.ExitStack()
        stack.__enter__()
        self.addCleanup(stack.close)
        site.patch(stack)
        return site


class TestOneReference(ReferenceVerifyCase):
    def test_matching_page_is_kept(self):
        self.site({GOOD_REF.split()[-1]: (200, GOOD_HTML, "text/html")})
        res = rv.check_ref(GOOD_REF)
        self.assertEqual(res["status"], "verified", res)
        self.assertTrue(res["content_verified"])

    def test_dead_link_is_dropped(self):
        self.site({DEAD_REF.split()[-1]: (404, NOTFOUND_HTML, "text/html")})
        res = rv.check_ref(DEAD_REF)
        self.assertEqual(res["status"], "unverified", res)
        self.assertIn("404", res["reason"])

    def test_head_runs_first_and_get_is_skipped_when_head_says_404(self):
        site = self.site({DEAD_REF.split()[-1]: (404, NOTFOUND_HTML, "text/html")})
        rv.check_ref(DEAD_REF)
        self.assertEqual(len(site.heads), 1, site.heads)
        self.assertEqual(len(site.gets), 0, "الـGET مش المفروض يتعمل لو الـHEAD قال 404")

    def test_200_login_wall_is_rejected(self):
        self.site({GOOD_REF.split()[-1]: (200, LOGIN_HTML, "text/html")})
        res = rv.check_ref(GOOD_REF)
        self.assertEqual(res["status"], "unverified", res)
        self.assertIn("دخول", res["reason"])

    def test_404_page_served_with_200_is_rejected(self):
        self.site({GOOD_REF.split()[-1]: (200, NOTFOUND_HTML, "text/html")})
        res = rv.check_ref(GOOD_REF)
        self.assertEqual(res["status"], "unverified", res)

    def test_generic_homepage_is_rejected(self):
        self.site({GOOD_REF.split()[-1]: (200, HOME_HTML, "text/html")})
        res = rv.check_ref(GOOD_REF)
        self.assertEqual(res["status"], "unverified", res)

    def test_reference_without_a_locator_is_dropped(self):
        res = rv.check_ref("كتاب بلا رابط ولا DOI (2019).")
        self.assertEqual(res["status"], "no_locator", res)

    def test_same_url_is_fetched_once_per_run(self):
        site = self.site({GOOD_REF.split()[-1]: (200, GOOD_HTML, "text/html")})
        cache = {}
        rv.check_ref(GOOD_REF, cache)
        rv.check_ref(GOOD_REF, cache)
        rv.check_ref("نفس المصدر (2024). معجم المصطلحات العربية. القاهرة. "
                     "https://good.example.org/a", cache)
        self.assertEqual(len(site.heads), 1, site.heads)
        self.assertEqual(len(site.gets), 1, site.gets)


class TestRound(ReferenceVerifyCase):
    def test_unverified_references_are_removed_from_the_list(self):
        good = GOOD_REF.split()[-1]
        dead = DEAD_REF.split()[-1]
        self.site({good: (200, GOOD_HTML, "text/html"),
                   dead: (404, NOTFOUND_HTML, "text/html")})
        res = rv.verify_references([GOOD_REF, DEAD_REF], topic="معجم المصطلحات",
                                   finder=lambda *a: [])
        self.assertEqual(res["mode"], "checked")
        self.assertEqual(res["verified"], [GOOD_REF])
        self.assertEqual(len(res["dropped"]), 1)
        self.assertEqual(res["candidates"], 2)
        self.assertEqual(res["content_verified"], 1)

    def _extra(self, n, title):
        return ("جهة %d (202%d). %s. القاهرة. https://good.example.org/%d"
                % (n, n, title, n))

    def _extra_page(self, title):
        return ("<html><head><title>%s</title></head><body>" % title
                + ("<p>%s صفحة المصدر وفيها نص كفاية للمطابقة.</p>" % title) * 12
                + "</body></html>")

    def test_top_up_stops_at_three(self):
        titles = ["دليل المعلم", "تقييم المناهج", "تعليم اللغة", "مناهج البحث", "طرق التدريس"]
        extra = [self._extra(i + 1, t) for i, t in enumerate(titles)]
        routes = {GOOD_REF.split()[-1]: (200, GOOD_HTML, "text/html")}
        for cand, title in zip(extra, titles):
            routes[cand.split()[-1]] = (200, self._extra_page(title), "text/html")
        site = self.site(routes)
        res = rv.verify_references([GOOD_REF], topic="معجم", finder=lambda *a: extra)
        self.assertEqual(len(res["verified"]), 3, res["verified"])
        self.assertEqual(len(res["topped_up"]), 2, res["topped_up"])
        self.assertLessEqual(len(site.gets), 3, "لازم يقف عند 3 من غير ما يلف على الباقي")

    def test_top_up_does_not_add_the_same_title_twice(self):
        """مرشح بنفس عنوان مرجع متحقق مش مرجع جديد."""
        same_title = ("مجمع اللغة العربية (2019). معجم المصطلحات العربية. القاهرة. "
                      "https://good.example.org/same")
        routes = {GOOD_REF.split()[-1]: (200, GOOD_HTML, "text/html"),
                  same_title.split()[-1]: (200, GOOD_HTML, "text/html")}
        self.site(routes)
        res = rv.verify_references([GOOD_REF], finder=lambda *a: [same_title])
        self.assertEqual(res["verified"], [GOOD_REF])
        self.assertEqual(res["topped_up"], [])

    def test_top_up_never_adds_unverified_candidates(self):
        good = GOOD_REF.split()[-1]
        self.site({good: (200, GOOD_HTML, "text/html")})
        dead = ["مجمع اللغة العربية (2024). معجم المصطلحات العربية. القاهرة. "
                "https://dead.example.org/%d" % i for i in (1, 2, 3)]
        res = rv.verify_references([GOOD_REF], topic="معجم", finder=lambda *a: dead)
        self.assertEqual(res["verified"], [GOOD_REF])
        self.assertEqual(res["topped_up"], [])

    def test_when_three_cannot_be_reached_it_says_so_and_invents_nothing(self):
        good = GOOD_REF.split()[-1]
        self.site({good: (200, GOOD_HTML, "text/html")})
        res = rv.verify_references([GOOD_REF], topic="معجم", finder=lambda *a: [])
        self.assertEqual(len(res["verified"]), 1)
        self.assertLess(len(res["verified"]), rv.MIN_REFERENCES)
        self.assertEqual(res["topped_up"], [])
        # اللي رجع كله موجود في الدخل: مفيش مرجع اتولد من الفراغ
        self.assertTrue(set(res["verified"]) <= {GOOD_REF})

    def test_network_failure_is_offline_not_a_dead_reference(self):
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(
                rv, "_head", side_effect=rv.requests.ConnectionError("no route")))
            stack.enter_context(mock.patch.object(
                rv, "_get", side_effect=rv.requests.ConnectionError("no route")))
            stack.enter_context(mock.patch.object(
                rv, "_is_public_http_url", return_value=True))
            res = rv.verify_references([GOOD_REF, DEAD_REF], finder=lambda *a: [])
        self.assertEqual(res["mode"], "offline")
        self.assertEqual(res["verified"], [])
        self.assertEqual(len(res["errored"]), 2)

    def test_verified_reference_is_not_fetched_twice_across_rounds(self):
        site = self.site({GOOD_REF.split()[-1]: (200, GOOD_HTML, "text/html")})
        cache = {}
        rv.verify_references([GOOD_REF], cache=cache, finder=lambda *a: [])
        rv.verify_references([GOOD_REF], cache=cache, finder=lambda *a: [])
        self.assertEqual(len(site.gets), 1, site.gets)


if __name__ == "__main__":
    unittest.main(verbosity=2)
