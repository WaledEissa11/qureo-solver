# -*- coding: utf-8 -*-
"""خطأ شبكة عند الناشر مش معناه إن المرجع مش موجود.

قبل كده كان `dropped = unverified + blocked + errored + no_locator`، فـtimeout
واحد من EKB كان بيشيل كل مراجع الورقة، والورقة توصل بقسم مراجع فاضي.
"""
import unittest
from unittest import mock

import reference_verify as rv


REFS = ["مرجع أول (2025). عنوان. https://doi.org/10.21608/a",
        "مرجع تاني (2026). عنوان. https://doi.org/10.21608/b",
        "مرجع تالت (2026). عنوان. https://doi.org/10.21608/c"]


def _all(status):
    return mock.patch.object(
        rv, "check_ref", side_effect=lambda ref, cache=None: {"ref": ref, "status": status})


class TestNetworkErrors(unittest.TestCase):

    def test_a_timeout_never_drops_a_reference(self):
        with _all("error"):
            out = rv.verify_references(REFS)
        self.assertEqual(len(out["errored"]), 3)
        self.assertEqual(len(out["dropped"]), 0, "خطأ الشبكة مش إسقاط")
        self.assertEqual(len(out["kept"]), 3, "المراجع بتفضل في الورقة")

    def test_a_timeout_is_recorded_so_the_admin_sees_it(self):
        with _all("error"):
            out = rv.verify_references(REFS)
        self.assertEqual(len(out["could_not_check"]), 3)

    def test_a_reference_that_does_not_exist_is_still_dropped(self):
        with _all("unverified"):
            out = rv.verify_references(REFS)
        self.assertEqual(len(out["dropped"]), 3)
        self.assertEqual(len(out["kept"]), 0)

    def test_a_blocked_page_is_still_dropped(self):
        with _all("blocked"):
            out = rv.verify_references(REFS)
        self.assertEqual(len(out["dropped"]), 3)

    def test_verified_references_are_kept(self):
        with _all("verified"):
            out = rv.verify_references(REFS)
        self.assertEqual(len(out["kept"]), 3)
        self.assertEqual(len(out["could_not_check"]), 0)

    def test_a_mixed_result_keeps_only_verified_and_network_errors(self):
        statuses = {"https://doi.org/10.21608/a": "verified",
                    "https://doi.org/10.21608/b": "error",
                    "https://doi.org/10.21608/c": "unverified"}

        def fake(ref, cache=None):
            for url, st in statuses.items():
                if url in ref:
                    return {"ref": ref, "status": st}
            return {"ref": ref, "status": "unverified"}

        with mock.patch.object(rv, "check_ref", side_effect=fake):
            out = rv.verify_references(REFS)
        self.assertEqual(len(out["kept"]), 2)   # متحقق + خطأ شبكة
        self.assertEqual(len(out["dropped"]), 1)  # اللي مش موجود


if __name__ == "__main__":
    unittest.main()
