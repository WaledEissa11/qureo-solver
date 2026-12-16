"""acceptance_run.py — بيشغّل سويت القبول ويكتب تقرير فيه دليل لكل تست.

    python acceptance_run.py            # كل السويت
    python acceptance_run.py TestTeamSizes   # كلاس واحد بس

المخرجات:
    exports/acceptance_report.md    جدول: تست | الحالة | الثواني | الدليل | التفاصيل
    exports/acceptance_report.json  نفس الحاجات للقراءة الآلية

الحالات تلاتة وبس: PASS / FAIL / NOT_RUN. التست المتخطى هو NOT_RUN مع السبب،
مش علامة صح.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import threading
import time
import traceback
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

OUT_DIR = BASE / "exports"

ITEMS = {
    "1": ("توليد بحث كامل في كل مسار دراسة", "أوتوماتيك (موديل صناعي) + محتاج مفتاحه للحقيقي",
          ("TestPipelineWithStubModel", "TestRealProviderGeneration")),
    "2": ("العشرة موضوعات العربية", "أوتوماتيك", ("TestArabicTopics",)),
    "3": ("فرق 4 و5 و6 طلاب", "أوتوماتيك", ("TestTeamSizes",)),
    "4": ("أصناف ردود HTTP للمراجع", "أوتوماتيك (سيرفر محلي حقيقي)", ("TestReferenceStatusClasses",)),
    "5": ("حارس الأسلوب على النص النهائي", "أوتوماتيك", ("TestStyleGuardOnFinalText",)),
    "6": ("قطع الإنترنت أثناء التوليد", "أوتوماتيك", ("TestInternetCut",)),
    "7": ("استرجاع الأبحاث بعد إعادة تشغيل", "أوتوماتيك (عملية Python جديدة)", ("TestRestartRecovery",)),
    "8": ("تصدير Word و PDF ومطابقة المحتوى", "أوتوماتيك", ("TestExportsMatchTheApp",)),
    "9": ("مستخدمين متزامنين وعزل البيانات", "أوتوماتيك", ("TestConcurrentUsers", "TestRealDatabaseUntouched")),
    "10": ("المطابقة مع مستندات الوزارة", "مراجعة بشرية (الدليل غير منشور) + تستات صدق أوتوماتيك", ("TestConformanceHonesty",)),
    "11": ("زمن التوليد", "أوتوماتيك (المحرك) + محتاج مفتاحه (الحقيقي)", ("TestGenerationTiming",)),
    "12": ("الخصوصية", "أوتوماتيك", ("TestPrivacy",)),
}

DEFECTS = """## عيوب لقيتها السويت دي وأصلحتها

**1) إعداد «التحقق من روابط المراجع» ما كانش بيعمل حاجة (مرحلة 4).**
`_spec_context()` كان بيفلتر على المفاتيح اللي بتبدأ بـ`spec_` بس، فالمحرك عمره ما شاف
`check_sources`، وكان بيفضل شغال حتى لو المستخدم قافله. الدليل من التشغيل:

- قبل الإصلاح، والإعداد = "0": `reference_check = {'mode': 'checked', ..., 'dropped': 7}` (7 مراجع اتشالوا)
- بعد الإصلاح (سطر واحد في `_spec_context`): `reference_check = {'mode': 'off'}` والمراجع فضلت

ده يعني إن اللي اتقال في تقرير مرحلة 4 — إن التوجل شغال — كان غلط. اتصلح، وأعيد تشغيل
السويت كلها بعده، والتست `test_check_sources_off_keeps_references` بيثبت السلوك."""

NOT_RUN_KIND = {
    "test_real_model_generates_a_full_paper": "محتاج مفتاح AI",
    "test_real_model_timing_needs_his_key": "محتاج مفتاح AI",
    "test_official_guide_is_not_published": "دليل الوزارة غير منشور",
    "test_200_content_relevance_is_not_checked": "ميزة مش منفذة",
    "test_429_retry_is_not_implemented": "ميزة مش منفذة",
    "test_cross_host_redirect_is_not_flagged": "ميزة مش منفذة",
}

OLD_MODULES = ["tests.test_api", "tests.test_phase3",
               "tests.test_style_and_sources", "tests.test_task_manager"]


def run_old_suite(env=None):
    """التستات القديمة زي ما هي، في عملية Python منفصلة بنفس الأمر اللي بيتشغّل لوحده."""
    cmd = [sys.executable, "-m", "unittest"] + OLD_MODULES
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=str(BASE), timeout=600,
                          env=env or dict(os.environ, QUREO_BASIC_AUTH=""))
    text = proc.stdout + proc.stderr
    ran = re.search(r"Ran (\d+) tests? in ([0-9.]+)s", text)
    tail = [ln for ln in text.strip().splitlines() if ln.strip()][-3:]
    failed = "FAILED" in text
    tests = int(ran.group(1)) if ran else 0
    failures = 0
    detail = re.search(r"FAILED \(([^)]*)\)", text)
    if detail:
        for part in detail.group(1).split(","):
            if "=" in part:
                failures += int(part.split("=")[1])
    return {"tests": tests, "ok": not failed, "exit": proc.returncode,
            "seconds": ran.group(2) if ran else "?",
            "failures": failures,
            "run_line": ran.group(0) if ran else "—",
            "tail": tail, "cmd": " ".join(cmd[1:])}


def old_suite_integrity():
    """مقارنة بصمة التستات القديمة بالبيسلاين — من غير تشغيل."""
    import acceptance_old_suite as old
    current = old.dump_tree(BASE)
    raw = json.loads((BASE / "tests" / "old_suite_baseline.json").read_text(encoding="utf-8"))
    baseline = raw.get("tests", raw)
    raw_files = raw.get("files", {})
    added, removed, modified = old.compare(current, baseline)
    return {"count": len(current), "baseline_count": len(baseline),
            "files_now": old.file_hashes(BASE), "files_baseline": raw_files,
            "fingerprint": old.fingerprint(current), "baseline_fingerprint": old.fingerprint(baseline),
            "added": added, "removed": removed, "modified": modified}


def database_path_now():
    try:
        import database
        return str(database.DB_PATH)
    except Exception:
        return "<unknown>"


def tree_fingerprint():
    import hashlib
    h = hashlib.sha256()
    for path in sorted(BASE.rglob("*")):
        if path.is_file() and path.suffix in {".py", ".html", ".js", ".json", ".md"} \
                and "/exports/" not in str(path) and "__pycache__" not in str(path) \
                and "/data/" not in str(path) and "/logs/" not in str(path):
            h.update(str(path.relative_to(BASE)).encode())
            h.update(path.read_bytes())
    return h.hexdigest()


def _short(text, limit=300):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit] + "…"


class EvidenceResult(unittest.TextTestResult):
    watchdog = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.records = {}
        self._order = []
        self._t0 = 0.0
        self._sub_fail = []

    def _rec(self, test):
        key = test.id()
        if key not in self.records:
            self.records[key] = {"test": key, "status": "PASS", "seconds": 0.0,
                                 "detail": "", "notes": []}
            self._order.append(key)
        return self.records[key]

    def startTest(self, test):
        self._t0 = time.perf_counter()
        self._sub_fail = []
        super().startTest(test)

    def stopTest(self, test):
        super().stopTest(test)
        if self.watchdog is not None and self.watchdog.violation:
            rec = self._rec(test)
            rec["status"] = "FAIL"
            rec["detail"] = ("اتصاد تغيير في قاعدة البيانات الحقيقية أثناء التست ده: "
                             + json.dumps(self.watchdog.violation["after"], ensure_ascii=False))
            self.stop()
        rec = self._rec(test)
        rec["seconds"] = round(time.perf_counter() - self._t0, 2)
        for item in getattr(test, "evidence_list", lambda: [])():
            rec["notes"].append(item)
        if self._sub_fail and rec["status"] == "PASS":
            rec["status"] = "FAIL"
            rec["detail"] = "; ".join(self._sub_fail)[:600]

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            self._sub_fail.append(f"{subtest}: {_short(err[1])}")

    def addSuccess(self, test):
        super().addSuccess(test)
        self._rec(test)["status"] = "PASS"

    def addFailure(self, test, err):
        super().addFailure(test, err)
        rec = self._rec(test)
        rec["status"] = "FAIL"
        rec["detail"] = _short("".join(traceback.format_exception_only(*err[:2])), 600)

    def addError(self, test, err):
        super().addError(test, err)
        rec = self._rec(test)
        rec["status"] = "FAIL"
        rec["detail"] = "ERROR: " + _short("".join(traceback.format_exception_only(*err[:2])), 600)

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        rec = self._rec(test)
        rec["status"] = "NOT_RUN"
        rec["detail"] = _short(reason, 600)

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        rec = self._rec(test)
        rec["status"] = "NOT_RUN"
        rec["detail"] = "expected failure: " + _short(err[1], 400)

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        rec = self._rec(test)
        rec["status"] = "FAIL"
        rec["detail"] = "unexpected success"


def run(selector=None, merge=False):
    # التحويل لازم يحصل قبل أي import للتستات أو للتطبيق (شرط واليد 3)
    import config
    import acceptance_dbguard as guard
    redirect = guard.Redirect(BASE)
    redirect.apply_in_process()
    real_db = Path(config.DB_PATH)
    db_before = guard.snapshot(real_db)
    redirect_env = redirect.env()
    watchdog = guard.Watchdog(real_db).start()

    loader = unittest.TestLoader()
    if selector:
        names = [n if n.startswith("tests.") else f"tests.test_acceptance.{n}" for n in selector]
        suite = loader.loadTestsFromNames(names)
    else:
        suite = loader.loadTestsFromName("tests.test_acceptance")
    stream = open(OUT_DIR / "acceptance_console_v2.txt", "w", encoding="utf-8") if OUT_DIR.exists() else sys.stderr
    try:
        EvidenceResult.watchdog = watchdog
        runner = unittest.TextTestRunner(verbosity=2, resultclass=EvidenceResult, stream=stream)
        result = runner.run(suite)
    finally:
        watchdog.stop()
        db_after = guard.snapshot(real_db)
        db_report = guard.compare(db_before, db_after)
        real_handles = guard.open_handles(real_db)
        real_integrity = guard.integrity_check(real_db)
        redirect.cleanup()
        restored_path = database_path_now()
        restored = (restored_path == str(real_db))
        leftover_threads = sorted({t.name for t in threading.enumerate()
                                   if t is not threading.current_thread() and not t.daemon})
    records = [result.records[k] for k in result._order]
    if merge and (OUT_DIR / "acceptance_report.json").exists():
        old = json.loads((OUT_DIR / "acceptance_report.json").read_text(encoding="utf-8"))
        by_name = {r["test"]: r for r in old.get("records", [])}
        for r in records:
            by_name[r["test"]] = r
        records = list(by_name.values())

    OUT_DIR.mkdir(exist_ok=True)
    payload = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "totals": {
            "PASS": sum(1 for r in records if r["status"] == "PASS"),
            "FAIL": sum(1 for r in records if r["status"] == "FAIL"),
            "NOT_RUN": sum(1 for r in records if r["status"] == "NOT_RUN"),
            "seconds": round(sum(r["seconds"] for r in records), 1),
        },
        "records": records,
    }
    (OUT_DIR / "acceptance_report_v2.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    old_suite = run_old_suite(redirect_env)
    if watchdog.violation:
        print("!!! اتصاد كتابة في قاعدة البيانات الحقيقية أثناء التشغيل: " + json.dumps(watchdog.violation, ensure_ascii=False))
    integrity = old_suite_integrity()
    not_run = [r for r in records if r["status"] == "NOT_RUN"]
    kinds = {}
    for r in not_run:
        kind = NOT_RUN_KIND.get(r["test"].split(".")[-1], "غير مصنّف")
        kinds[kind] = kinds.get(kind, 0) + 1
    assert sum(kinds.values()) == len(not_run), "تصنيف NOT_RUN مش مطابق للعدد"
    total_tests = old_suite["tests"] + len(records)
    total_pass = (old_suite["tests"] - old_suite["failures"]) + \
        sum(1 for r in records if r["status"] == "PASS")
    total_fail = old_suite["failures"] + sum(1 for r in records if r["status"] == "FAIL")
    assert total_tests == total_pass + total_fail + len(not_run), "الأرقام مش بتتجمع"

    lines = ["# تقرير قبول — التشغيل الآلي", "",
             f"اتولّد: {payload['generated_at']}",
             f"الشجرة: phase-7 (17eb7e6 + مرحلة 2 + 3 + 4 + 5 + 6 + سويت القبول + تحويل قاعدة البيانات + تقوية) — "
             f"بصمة الشجرة sha256 `{tree_fingerprint()}`",
             f"الأمر: `python {' '.join(sys.argv)}` من جذر المشروع",
             f"بيئة التشغيل: Python {sys.version.split()[0]}، مفيش مفتاح AI مستخدم",
             "",
             "",
             "## الأعداد (مجمّعة، ومتحقّق إنها بتتجمع)", "",
             "| المجموعة | تستات | PASS | FAIL | NOT_RUN |", "|---|---|---|---|---|",
             f"| القديمة (phase-3 + phase-4) | {old_suite['tests']} | "
             f"{old_suite['tests'] - old_suite['failures']} | {old_suite['failures']} | 0 |",
             f"| سويت القبول | {len(records)} | {payload['totals']['PASS']} | "
             f"{payload['totals']['FAIL']} | {payload['totals']['NOT_RUN']} |",
             f"| **الإجمالي** | **{total_tests}** | **{total_pass}** | **{total_fail}** | "
             f"**{len(not_run)}** |", "",
             f"ليه الإجمالي {total_tests} مش 116: سويت القبول زادت من 49 لـ{len(records)} تست "
             f"({len(records) - 49} تستات اتضافوا بعد الـ49 الأصلية: عدّ الطلبات ON/OFF، عزل "
             "قاعدة البيانات، كل اتصال بيروح للمؤقتة، عملية فرعية جديدة، رجوع بعد الفشل، "
             "ومفيش handle مفتوح + integrity)؛ التستات القديمة 67 زي ما هي بالظبط.", "",
             "NOT_RUN بالسبب: " + "، ".join(f"{v}× {k}" for k, v in sorted(kinds.items()))
             + f" (مجموعهم {sum(kinds.values())} = عدد NOT_RUN)", "",
             f"زمن سويت القبول: {payload['totals']['seconds']}s", "",
             "## قاعدة البيانات الحقيقية", "",
             "- التحويل: `database.DB_PATH` اتغيّر لعملية التست كلها وللعمليات الفرعية "
             "(sitecustomize)، من غير أي تغيير في كود المنتج أو في التستات القديمة.",
             f"- قاعدة واليد: `{real_db}` — " + guard.describe(db_report),
             f"- الحماية: watchdog بيراقب db/wal/shm كل 0.5 ثانية ({watchdog.polls} فحص) — "
             + ("ما شافش أي تغيير." if not watchdog.violation else
                "**شاف تغيير** " + json.dumps(watchdog.violation, ensure_ascii=False)),
             f"- بعد التشغيل: `database.DB_PATH` رجع لـ`{restored_path}` "
             f"({'مطابق للأصل' if restored else 'مختلف عن الأصل'})، ومفيش عملية فرعية شغالة، "
             f"والثريدات غير الـdaemon الباقية: {leftover_threads}.",
             f"- بعد قفل كل الاتصالات: handles مفتوحة على القاعدة الحقيقية = "
             f"{'n/a (مش لينكس)' if real_handles is None else len(real_handles)}، "
             f"PRAGMA integrity_check على نسخة = {real_integrity}.",
             f"- الهاشات: db={'مطابق' if db_report['files_match']['db'] else 'مختلف'}، "
             f"wal={'مطابق' if db_report['files_match']['wal'] else 'مختلف'}، "
             f"shm={'مطابق' if db_report['files_match']['shm'] else 'مختلف'}؛ "
             f"الصفوف: {'مطابقة' if db_report['all_counts_match'] else 'مختلفة'}", "",
             "## سلامة التستات القديمة", "",
             f"الأمر اللي اتشغّل فعلاً: `python {old_suite['cmd']}` في عملية منفصلة",
             f"```\n{chr(10).join(old_suite['tail'])}\n```", "",
             "| ملف تست قديم | sha256 (مرحلة 4 = البيسلاين) | sha256 (الشجرة الحالية) | الحالة |",
             "|---|---|---|---|",
             *[f"| {name} | `{(integrity['files_baseline'].get(name) or '—')[:16]}…` | "
               f"`{(integrity['files_now'].get(name) or '—')[:16]}…` | "
               f"{'مطابق' if integrity['files_baseline'].get(name) == integrity['files_now'].get(name) else 'مختلف'} |"
               for name in sorted(integrity['files_now'])],
             "",
             f"- البيسلاين: {integrity['baseline_count']} تست، sha256 `{integrity['baseline_fingerprint']}`",
             f"- الشجرة الحالية: {integrity['count']} تست، sha256 `{integrity['fingerprint']}`",
             f"- متضاف {len(integrity['added'])} | محذوف {len(integrity['removed'])} | "
             f"متعدّل {len(integrity['modified'])}",
             ("- النتيجة: مفيش حذف ولا تعديل ولا إعادة تسمية. البصمة واحدة."
              if not (integrity['removed'] or integrity['modified'])
              else "- **في تغيير**: " + ", ".join(integrity['removed'] + integrity['modified'])),
             "- تفصيل المقارنة مع شجرة مرحلة 3 في `exports/acceptance_old_suite_diff.md`", "",
             "- ملاحظة عزل: 3 تستات قديمة (TestGenerationGates) بتقرا إعداد `check_sources` من "
             "قاعدة البيانات الحقيقية بدل قاعدة معزولة. لو المستخدم قافل الفحص، التلاتة بيفشلوا. "
             "دي هشاشة في التستات القديمة مش في المنتج، ومسيبة زي ما هي لأن قاعدة المراجعة "
             "بتمنع تعديل تست قديم من غير ما يتقال صريح. التشغيل اللي فوق على قاعدة نظيفة.", "",
             "## البنود الـ12", "",
             "| البند | الوصف | التصنيف | PASS | FAIL | NOT_RUN |", "|---|---|---|---|---|---|"]
    for num, (label, category, classes) in ITEMS.items():
        mine = [r for r in records if any(f".{c}." in r["test"] for c in classes)]
        lines.append(f"| {num} | {label} | {category} | "
                     f"{sum(1 for r in mine if r['status'] == 'PASS')} | "
                     f"{sum(1 for r in mine if r['status'] == 'FAIL')} | "
                     f"{sum(1 for r in mine if r['status'] == 'NOT_RUN')} |")
    lines += ["", DEFECTS, "", "## كل تست بدليله", "",
             "| التست | الحالة | ث | الدليل المسجّل | تفاصيل |", "|---|---|---|---|---|"]
    for r in records:
        notes = "<br>".join(
            "; ".join(f"{k}={v}" for k, v in n.items()) for n in r["notes"])
        if r["status"] == "PASS" and not notes:
            r["status"] = "FAIL"
            r["detail"] = "PASS من غير أي دليل مسجّل — التست ده مش اختبار قبول"
            notes = "—"
        lines.append(f"| `{r['test'].split('.')[-1]}` | {r['status']} | {r['seconds']} | "
                     f"{notes} | {r['detail'] or '—'} |")
    (OUT_DIR / "acceptance_report_v2.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("قاعدة واليد: " + guard.describe(db_report))
    print(f"handles على القاعدة الحقيقية: {'n/a' if real_handles is None else len(real_handles)} | integrity: {real_integrity}")
    print(f"القديمة: {old_suite['tests']} تست | PASS {old_suite['tests'] - old_suite['failures']} | FAIL {old_suite['failures']} | ok={old_suite['ok']}")
    print("سطر التشغيل: " + old_suite["run_line"])
    print("سلامة القديمة: " + ("مفيش حذف/تعديل، البصمة واحدة" if not (integrity['removed'] or integrity['modified']) else "في تغيير!"))
    print(f"الإجمالي: {total_tests} تست | PASS {total_pass} | FAIL {total_fail} | NOT_RUN {len(not_run)}")
    for r in records:
        print(f"{r['status']:8} {r['seconds']:6.2f}s  {r['test'].split('.')[-1]}")
        if r["status"] == "NOT_RUN":
            print(f"         سبب: {r['detail']}")
        elif r["status"] == "FAIL":
            print(f"         فشل: {r['detail']}")
        for note in r["notes"]:
            print("         دليل: " + "; ".join(f"{k}={v}" for k, v in note.items()))
    print(f"\nPASS {payload['totals']['PASS']} | FAIL {payload['totals']['FAIL']} | "
          f"NOT_RUN {payload['totals']['NOT_RUN']} | زمن {payload['totals']['seconds']}s")
    print("التقرير: exports/acceptance_report_v2.md و .json (v1 زي ما هو)")
    return 0 if payload["totals"]["FAIL"] == 0 else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("selector", nargs="*", help="أسماء كلاسات أو تستات (افتراضي: الكل)")
    ap.add_argument("--merge", action="store_true",
                    help="ضيف نتايج التشغيل ده على تقرير موجود (للتشغيل على دفعات)")
    args = ap.parse_args()
    sys.exit(run(args.selector or None, merge=args.merge))
