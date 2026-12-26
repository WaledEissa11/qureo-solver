#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gate_audit.py — البوابة على أوراق حقيقية: مين بيوقع، وبأي سبب، وكام مرة.

ده بيقيس الفحص اللي بيغلط على ورقة سليمة. مدخلاته: مجلد فيه ملفات PDF
اللي الموقع سلّمها، وجنب كل واحد ملف JSON بنفس الاسم فيه نفس الـresult
اللي الورقة اتبنت منه (مش لازم؛ من غيره البوابة بتقرا العدد المطبوع).

    python scripts/gate_audit.py /path/to/papers
    python scripts/gate_audit.py /path/to/papers --show 5

بيطبع:
- عدد الأوراق اللي عدّت واللي وقفت.
- كل فحص: كام ورقة وقفت بسببه.
- جدول عدد الكلمات: اللي الورقة بتقوله، واللي المتن المرسوم فيه فعلاً، والنسبة.

النسبة فوق 1.10 = مرشح قوي لإن الفحص غلط على ورقة سليمة، لأن
validators.count_total_words بيعدّ المراجع والمتن المرسوم بيستثنيها.
"""
import argparse
import collections
import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import delivery_gate as dg  # noqa: E402
import validators           # noqa: E402


def _body_words(pages):
    """نفس حساب البوابة: كلمات الصفحات اللي مش مراجع."""
    refs = set(dg._ref_pages(pages))
    total = 0
    for i, text in enumerate(pages, 1):
        if i in refs:
            continue
        total += dg._words("\n".join(
            ln for ln in text.splitlines() if not dg._PAGE_NUM.match(ln.strip())))
    return total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", help="مجلد فيه ملفات PDF")
    ap.add_argument("--show", type=int, default=3,
                    help="كام ورقة تتعرض تفاصيلها لكل فحص")
    args = ap.parse_args()

    root = Path(args.folder)
    pdfs = sorted(root.glob("*.pdf"))
    if not pdfs:
        print("مفيش ملفات PDF في %s" % root)
        return 1

    if not dg.pypdf_ready():
        print("pypdf مش منصّب — البوابة مش شغالة، والفحص كله بلا معنى.")
        return 1

    passed = blocked = 0
    reasons = collections.Counter()
    examples = collections.defaultdict(list)
    rows = []

    for pdf_path in pdfs:
        data = None
        side = pdf_path.with_suffix(".json")
        if side.exists():
            try:
                data = json.loads(side.read_text(encoding="utf-8"))
                data = data.get("result") if isinstance(data, dict) and "result" in data else data
            except Exception:
                data = None
        raw = pdf_path.read_bytes()
        ok, fails = dg.gate(raw, data, pdf_path.stem)
        try:
            pages = dg.page_texts(raw)
        except Exception:
            pages = []
        body = _body_words(pages) if pages else 0
        claimed = validators.count_total_words(data) if isinstance(data, dict) else 0
        refs_words = (validators._words((data or {}).get("references") or [])
                      if isinstance(data, dict) else 0)
        # المقارنة اللي البوابة بتعملها فعلاً: المراجع مشالة من المعلن
        prose = max(0, claimed - refs_words)
        ratio = (prose / float(body)) if body else 0.0
        rows.append((pdf_path.name, len(pages), claimed, prose, body, ratio,
                     "PASS" if ok else "BLOCKED"))
        if ok:
            passed += 1
        else:
            blocked += 1
        for f in fails:
            reasons[f["check"]] += 1
            if len(examples[f["check"]]) < args.show:
                examples[f["check"]].append(
                    "%s — صفحة %s — %s" % (pdf_path.name, f["page"],
                                           str(f["detail"])[:70]))

    print("أوراق: %d | عدّت: %d | وقفت: %d" % (len(pdfs), passed, blocked))
    if reasons:
        print("\nكل فحص وقف كام ورقة:")
        for check, count in reasons.most_common():
            print("  %-22s %d" % (check, count))
            for ex in examples[check]:
                print("      %s" % ex)

    print("\nعدد الكلمات (نسبة > 1.10 = مرشح لإن الفحص غلط):")
    print("  %-30s %-4s %-6s %-6s %-6s %-5s %s" % (
        "الملف", "صفح", "معلن", "متن", "مرسوم", "نسبة", "الحكم"))
    for name, pages, claimed, prose, body, ratio, verdict in rows:
        print("  %-30s %-4d %-6d %-6d %-6d %-5.2f %s" % (
            name[:30], pages, claimed, prose, body, ratio, verdict))
    return 0


if __name__ == "__main__":
    sys.exit(main())
