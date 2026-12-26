# selfcheck.py — بيشغّل تستات BahthLab وبيتأكد إن كل تعديلاتنا موجودة
import os, subprocess, sys
from pathlib import Path

R = Path.home() / "qureo-solver"
if len(sys.argv) > 1:
    R = Path(sys.argv[1]).expanduser()
os.chdir(R)

def txt(name):
    try:
        return (R / name).read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""

def has(name, *pats):
    s = txt(name)
    return bool(s) and all(p in s for p in pats)

checks = [
    ("باتش المراجع (DOI السليم مايتوسمش غلط)", has("content_guard.py", "has_doi")),
    ("باتش الفهرس (المراجع + الإقرار صفحتين)", has("ministry_pdf.py", "_split_idx")),
    ("الخط الأكبر والأغمق", has("ministry_pdf.py", "set_text_color(45, 45, 45)")),
    ("توجيه المواد الـ26", (R / "subject_guidance.py").exists()),
    ("أسماء المواد بالإنجليزي", (R / "subject_names.py").exists()),
    ("تسجيل صاحب البحث (owner)", has("database.py", "owner")),
    ("البوت (/stats)", has("tg_bot.py", "/stats")),
    ("الوضع الإنجليزي في الـPDF", has("pdf_builder.py", "subject_names") or has("pdf_builder.py", "en")),
]

ok_all = True
for name, ok in checks:
    print(("✅ " if ok else "❌ ") + name)
    ok_all = ok_all and ok

print("\n" + "-" * 40)
print("بشغّل التستات...")
r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."],
                   capture_output=True, text=True)
out = (r.stderr or "") + (r.stdout or "")
lines = [l for l in out.strip().splitlines() if l.strip()]
print("\n".join(lines[-6:]))
print("-" * 40)
if r.returncode == 0 and ok_all:
    print("النتيجة: كله تمام ✅")
else:
    print("النتيجة: فيه حاجة ناقصة ❌ (شوف ❌ فوق)")
