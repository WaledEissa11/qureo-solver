"""acceptance_phone.py — بنود القبول اللي محتاجة مفتاح AI حقيقي (جهاز واليد).

    python acceptance_phone.py

بيولّد بحثين حقيقيين (واحد Express وواحد Guided) بمفتاحك، ويقيس الزمن وعدد
الكلمات والمراجع، ويصدّر Word و PDF، ويعيد قراءة البحث بعد "إعادة تشغيل"
(عملية Python جديدة على نفس قاعدة البيانات).

بيستهلك توليدين كاملين من مفتاحك. لو مفيش مفتاح، بيطبع NOT_RUN مع السبب
وبيخرج بكود 0 — مش بيدّعي نجاح.

المخرجات: exports/acceptance_report_phone.md و .json و exports/acceptance_*.docx/.pdf
"""
import io
import json
import os
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

OUT = BASE / "exports"
TEAM = "وليد عيسى, محمد أحمد, سارة علي, عمر حسن"

records = []


def rec(item, name, status, detail="", **data):
    records.append({"item": item, "test": name, "status": status, "detail": detail, **data})
    print(f"{status:8} [{item}] {name}" + (f" — {detail}" if detail else ""))


def no_key_reason():
    return ("مفيش مفتاح AI متظبط في .env على الجهاز ده. حط GEMINI_API_KEY (أو GROQ/OPENROUTER) "
            "وشغّل نفس الأمر تاني.")


def main():
    OUT.mkdir(exist_ok=True)
    import ai_providers
    chain = ai_providers.AIChain()
    if not getattr(chain, "providers", None):
        reason = no_key_reason()
        for item, name in (("1", "توليد بحث كامل في كل مسار (Express / Guided)"),
                           ("5", "حارس الأسلوب على نص موديل حقيقي"),
                           ("8", "تصدير Word/PDF مطابق للتطبيق"),
                           ("11", "زمن التوليد الحقيقي"),
                           ("12", "الخصوصية: المفتاح مش بيتسرّب في الناتج")):
            rec(item, name, "NOT_RUN", reason)
        write_report()
        return 0

    import database
    import docx
    import docx_builder
    import pdf_builder
    import research_engine
    import research_spec
    import style_guard
    import task_manager as tm

    database.init_db()
    topics = json.loads((BASE / "topics.json").read_text(encoding="utf-8"))
    title = topics["اللغة العربية"][0]

    timings = []
    results = {}
    for mode in ("express", "guided"):
        started = time.perf_counter()
        try:
            result = research_engine.ResearchEngine().generate_project({
                "title": title, "subject": "اللغة العربية", "team": TEAM,
                "mode": mode, "output_language": "العربية"})
        except Exception as exc:  # noqa: BLE001
            rec("1", f"توليد بحث كامل ({mode})", "FAIL", f"{type(exc).__name__}: {exc}")
            continue
        seconds = time.perf_counter() - started
        timings.append(seconds)
        results[mode] = result
        sections = len(result.get("individual_research") or [])
        words = result.get("word_count_estimate")
        ok = (result.get("ministry_compliance") or {}).get("ok")
        rec("1", f"توليد بحث كامل ({mode})", "PASS" if sections == 4 else "FAIL",
            f"{sections} أبحاث فردية، {words} كلمة، الفحوصات ok={ok}، {seconds:.1f} ثانية",
            mode=mode, seconds=round(seconds, 1), words=words, sections=sections)

        remaining = (result.get("style_check") or {}).get("remaining")
        recount = len(style_guard.find_ai_patterns(result))
        rec("5", f"حارس الأسلوب على نص موديل حقيقي ({mode})",
            "PASS" if remaining == recount else "FAIL",
            f"المعلن {remaining} = إعادة العدّ {recount}",
            remaining=remaining, recount=recount)

        docx_bytes = docx_builder.build_docx_bytes(result)
        pdf_bytes = pdf_builder.build_pdf_bytes(result)
        (OUT / f"acceptance_{mode}.docx").write_bytes(docx_bytes)
        (OUT / f"acceptance_{mode}.pdf").write_bytes(pdf_bytes)
        doc_text = "\n".join(p.text for p in docx.Document(io.BytesIO(docx_bytes)).paragraphs)
        names = [s["student_name"] for s in result.get("individual_research") or []]
        missing_docx = [n for n in names if n not in doc_text]
        rec("8", f"Word فيه كل الطلاب ({mode})", "PASS" if not missing_docx else "FAIL",
            f"{len(names)} أسماء، ناقص {missing_docx or 'ولا اسم'}",
            bytes=len(docx_bytes))

        try:
            import pypdf
            reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
            pdf_text = " ".join((p.extract_text() or "") for p in reader.pages)
            rec("8", f"PDF صفحات + نص ({mode})",
                "PASS" if len(reader.pages) >= 5 and pdf_text.strip() else "FAIL",
                f"{len(reader.pages)} صفحة، {len(pdf_text)} حرف مستخرج", pages=len(reader.pages))
        except ImportError:
            rec("8", f"PDF مطابقة نصية ({mode})", "NOT_RUN",
                "pypdf مش منصّب. على Termux: pip install pypdf ثم نفس الأمر. "
                "البديل: افتح exports/acceptance_%s.pdf بص عينك." % mode)

        task_id = tm.create_task({"task_type": "research", "title": title, "mode": mode})
        tm.update_task(task_id, status="running")
        tm.save_checkpoint(task_id, 99, {"original_data": {"mode": mode}, "result": result})
        tm.update_task(task_id, status="completed")
        probe = subprocess.run(
            [sys.executable, "-c",
             "import json, os, pathlib, database, task_manager as tm\n"
             "database.DB_PATH = pathlib.Path(os.environ['ACCEPT_DB'])\n"
             "task = tm.get_task(os.environ['ACCEPT_TASK'])\n"
             "data = json.loads(task['checkpoint_data'] or '{}')\n"
             "print(json.dumps({'status': task['status'], 'sections': "
             "len((data.get('result') or {}).get('individual_research') or [])}))\n"],
            capture_output=True, text=True, cwd=str(BASE), timeout=120,
            env=dict(os.environ, ACCEPT_DB=str(database.DB_PATH), ACCEPT_TASK=task_id,
                     PYTHONPATH=str(BASE)))
        if probe.returncode == 0:
            info = json.loads(probe.stdout.strip().splitlines()[-1])
            rec("7", f"البحث رجع بعد إعادة تشغيل ({mode})",
                "PASS" if info["status"] == "completed" and info["sections"] == 4 else "FAIL",
                f"عملية جديدة قرأت: status={info['status']} أقسام={info['sections']}")
        else:
            rec("7", f"البحث رجع بعد إعادة تشغيل ({mode})", "FAIL", probe.stderr[-300:])

        exported = json.dumps(result, ensure_ascii=False)
        leaked = [p for p in ("api_key", "API_KEY", "GEMINI_API_KEY", "GROQ_API_KEY") if p in exported]
        rec("12", f"المفتاح مش في ناتج البحث ({mode})", "PASS" if not leaked else "FAIL",
            f"ظاهر: {leaked or 'ولا واحد'}")

    if timings:
        rec("11", "زمن التوليد الحقيقي",
            "PASS" if all(t > 0 for t in timings) else "FAIL",
            f"Express {timings[0]:.1f}s" + (f"، Guided {timings[1]:.1f}s" if len(timings) > 1 else "")
            + f"، متوسط {sum(timings)/len(timings):.1f}s",
            timings=[round(t, 1) for t in timings])

    rec("10", "المطابقة مع مستندات الوزارة", "NOT_RUN",
        "دليل الوزارة غير منشور. مفيش مستند رسمي تتقارن بيه — الحكم لمراجع بشري.")

    write_report()
    return 0


def write_report():
    passed = sum(1 for r in records if r["status"] == "PASS")
    failed = sum(1 for r in records if r["status"] == "FAIL")
    not_run = sum(1 for r in records if r["status"] == "NOT_RUN")
    (OUT / "acceptance_report_phone.json").write_text(
        json.dumps({"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    "totals": {"PASS": passed, "FAIL": failed, "NOT_RUN": not_run},
                    "records": records}, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["# تقرير القبول على جهاز واليد", "",
             f"PASS {passed} | FAIL {failed} | NOT_RUN {not_run}", "",
             "| البند | التست | الحالة | الدليل |", "|---|---|---|---|"]
    for r in records:
        lines.append(f"| {r['item']} | {r['test']} | {r['status']} | {r['detail'] or '—'} |")
    (OUT / "acceptance_report_phone.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nPASS {passed} | FAIL {failed} | NOT_RUN {not_run}")
    print("التقرير: exports/acceptance_report_phone.md")


if __name__ == "__main__":
    sys.exit(main())
