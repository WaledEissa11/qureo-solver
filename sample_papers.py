"""sample_papers.py — يولّد بحثين كاملين على موضوعين مختلفين ويحفظهم PDF + JSON.

بيستخدم نفس المحرك اللي التطبيق بيستخدمه (والمفاتيح اللي في .env)، عشان تقدر
تقرا الناتج الحقيقي وتقارن أسلوب البحثين قبل ما تسلّم لأي حد.

    python sample_papers.py
    python sample_papers.py --subject "التاريخ" --out exports

مخرجات: exports/sample_1.pdf / .json و exports/sample_2.pdf / .json
"""
import argparse
import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

TOPICS = [
    ("اللغة العربية", "أثر التحول الرقمي على الهوية اللغوية لدى الشباب"),
    ("التاريخ", "أثر سياسات محمد علي على بنية الاقتصاد المصري في القرن التاسع عشر"),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="exports")
    ap.add_argument("--team", default="وليد عيسى, محمد أحمد, سارة علي")
    ap.add_argument("--subject", default=None, help="استخدم مادة واحدة بدل الموضوعين الافتراضيين")
    args = ap.parse_args()

    from research_engine import ResearchEngine
    from pdf_builder import build_pdf_bytes

    out = Path(args.out)
    if not out.is_absolute():
        out = BASE / out
    out.mkdir(parents=True, exist_ok=True)

    pairs = TOPICS if not args.subject else [(args.subject, TOPICS[0][1])]
    engine = ResearchEngine()

    for i, (subject, title) in enumerate(pairs, 1):
        print(f"[{i}/{len(pairs)}] {subject} — {title}")
        result = engine.generate_project({
            "title": title,
            "subject": subject,
            "output_language": "العربية",
            "team": args.team,
            "mode": "express",
            "sub_questions": "",
        }, progress_cb=lambda step, total, msg: print("   ", msg))
        if result.get("error"):
            print("فشل:", result["error"])
            continue
        (out / f"sample_{i}.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            (out / f"sample_{i}.pdf").write_bytes(build_pdf_bytes(result))
        except Exception as exc:
            print("تعذر بناء PDF:", exc)
        print(f"   كلمات: {result.get('word_count_estimate')} | "
              f"مراجع: {len(result.get('references') or [])} | "
              f"مواصفات: {result.get('spec_check', {}).get('passed')}/"
              f"{result.get('spec_check', {}).get('enforced')}")
        for w in result.get("warnings") or []:
            print("   ⚠", w)

    print("تم. الملفات في", out)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("وقفت:", exc)
        print("لو الرسالة عن مفاتيح الذكاء الاصطناعي، ضيف GEMINI_API_KEY في .env الأول.")
        sys.exit(1)
