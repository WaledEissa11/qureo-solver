#!/usr/bin/env python3
"""build_library.py — يبني مكتبة جاهزة: N نسخة لكل موضوع.

الاستخدام:
    python scripts/build_library.py --subject "اللغة العربية" \
        --topic "التحول الرقمي والهوية" --team "وليد, مروان, محمد, زياد" \
        --variants 5
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from research_engine import ResearchEngine
from config import BASE_DIR

LIB_DIR = Path(BASE_DIR) / "data" / "ready_projects"


def project_id(subject, topic):
    key = f"{subject}::{topic}".strip()
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]


def update_index(pid, subject, topic, variants):
    LIB_DIR.mkdir(parents=True, exist_ok=True)
    idx_path = LIB_DIR / "index.json"
    if idx_path.exists():
        try:
            idx = json.loads(idx_path.read_text(encoding="utf-8"))
        except Exception:
            idx = {"projects": []}
    else:
        idx = {"projects": []}
    idx["projects"] = [p for p in idx.get("projects", []) if p.get("id") != pid]
    idx["projects"].append({
        "id": pid,
        "subject": subject,
        "topic": topic,
        "variants": [f"{pid}_v{i}" for i in range(variants)],
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    })
    idx_path.write_text(json.dumps(idx, ensure_ascii=False, indent=2),
                        encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--subject", required=True)
    ap.add_argument("--topic", required=True)
    ap.add_argument("--team", required=True, help="أسماء مفصولة بفواصل")
    ap.add_argument("--variants", type=int, default=5)
    ap.add_argument("--sub-questions", default="")
    args = ap.parse_args()

    variants = max(1, min(5, args.variants))
    LIB_DIR.mkdir(parents=True, exist_ok=True)
    pid = project_id(args.subject, args.topic)
    print(f"📚 project_id: {pid} | variants: {variants}")

    for i in range(variants):
        out = LIB_DIR / f"{pid}_v{i}.json"
        if out.exists():
            print(f"  ⏭️ variant {i} موجود بالفعل — تخطي")
            continue
        print(f"  ▶ variant {i + 1}/{variants} ...")
        eng = ResearchEngine()
        data = {
            "title": args.topic,
            "subject": args.subject,
            "team": args.team,
            "sub_questions": args.sub_questions,
            "variation_index": i,
            "mode": "express",
        }
        result = eng.generate_project(data)
        if result.get("error"):
            print(f"  ❌ فشل: {result['error']}")
            continue
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2),
                       encoding="utf-8")
        wc = result.get("word_count_estimate")
        print(f"  ✅ {out.name} — {wc} كلمة")
        if i < variants - 1:
            print("  ⏳ انتظار 15 ثانية قبل النسخة التالية...")
            time.sleep(15)

    update_index(pid, args.subject, args.topic, variants)
    print("✅ المكتبة اتحدّثت")


if __name__ == "__main__":
    main()
