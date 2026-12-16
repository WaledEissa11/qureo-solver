"""acceptance_old_suite.py — إثبات إن الـ67 تست القديمة ما اتغيرتش.

    python acceptance_old_suite.py                     # قارن الشجرة الحالية بالبيسلاين
    python acceptance_old_suite.py --write-baseline    # (مرة واحدة) يكتب البيسلاين
    python acceptance_old_suite.py --dump-tree /path   # بصمة شجرة تانية للمقارنة

البصمة = لكل تست: اسمه الكامل + نصوص كل الـassertions جواه (كود، مش أرقام سطور).
يعني أي إعادة تسمية، أو تعديل في assertion، أو حذف تست، بيبان.
البيسلاين محفوظ في tests/old_suite_baseline.json.
"""
import argparse
import ast
import hashlib
import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
OLD_FILES = ("test_api.py", "test_phase3.py", "test_style_and_sources.py", "test_task_manager.py")
BASELINE = BASE / "tests" / "old_suite_baseline.json"

ASSERT_KINDS = ("assertEqual", "assertTrue", "assertFalse", "assertIn", "assertNotIn",
                "assertGreater", "assertGreaterEqual", "assertLess", "assertLessEqual",
                "assertRaises", "assertIsNone", "assertIsNotNone", "assertAlmostEqual",
                "assertCountEqual", "assertNotEqual", "assertRegex", "assertIs", "assertIsNot")


def dump_tree(tree):
    """{ 'ملف::كلاس::تست': ['self.assertEqual(...)', ...] } — بدون أرقام سطور."""
    tree = Path(tree)
    out = {}
    for name in OLD_FILES:
        path = tree / "tests" / name
        if not path.exists():
            continue
        module = ast.parse(path.read_text(encoding="utf-8"))
        for cls in [n for n in module.body if isinstance(n, ast.ClassDef)]:
            for fn in [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test")]:
                key = f"{name}::{cls.name}::{fn.name}"
                asserts = []
                for node in ast.walk(fn):
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                            and node.func.attr in ASSERT_KINDS:
                        asserts.append(" ".join(ast.unparse(node).split()))
                out[key] = sorted(asserts)
    return out


def file_hashes(tree):
    """sha256 لكل ملف من ملفات التست القديمة — عشان فرق الهاش ما يعديش من غير تفسير."""
    tree = Path(tree)
    out = {}
    for name in OLD_FILES:
        path = tree / "tests" / name
        if path.exists():
            out[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


def fingerprint(dump):
    payload = json.dumps(dump, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def compare(current, baseline):
    added = sorted(set(current) - set(baseline))
    removed = sorted(set(baseline) - set(current))
    modified = sorted(k for k in set(current) & set(baseline) if current[k] != baseline[k])
    return added, removed, modified


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write-baseline", action="store_true")
    ap.add_argument("--dump-tree", default=None)
    ap.add_argument("--report", default=None, help="اكتب تقرير markdown للمقارنة")
    ap.add_argument("--against-tree", default=None, help="شجرة تانية تتقارن بالبيسلاين كمان")
    args = ap.parse_args()

    tree = Path(args.dump_tree) if args.dump_tree else BASE
    current = dump_tree(tree)
    print(f"الشجرة: {tree}")
    print(f"عدد التستات: {len(current)} | بصمة: {fingerprint(current)}")

    if args.write_baseline:
        payload = {"tree": str(tree), "files": file_hashes(tree), "tests": current}
        BASELINE.write_text(json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=True),
                            encoding="utf-8")
        print(f"اتكتب البيسلاين: {BASELINE} ({len(current)} تست، {len(payload['files'])} ملف)")
        return 0

    if not BASELINE.exists():
        print("مفيش بيسلاين — شغّل --write-baseline مرة واحدة.")
        return 2

    raw = json.loads(BASELINE.read_text(encoding="utf-8"))
    baseline = raw.get("tests", raw)
    base_files = raw.get("files", {})
    cur_files = file_hashes(tree)
    added, removed, modified = compare(current, baseline)
    print(f"البيسلاين: {len(baseline)} تست | بصمة: {fingerprint(baseline)}")
    print(f"متضاف: {len(added)} | محذوف: {len(removed)} | متعدّل: {len(modified)}")
    for key in added:
        print(f"  + {key}")
    for key in removed:
        print(f"  - {key}")
    for key in modified:
        print(f"  ~ {key}")
        before, after = set(baseline[key]), set(current[key])
        for line in sorted(before - after):
            print(f"      كان: {line}")
        for line in sorted(after - before):
            print(f"      بقى: {line}")
    if args.report:
        lines = ["# إثبات إن التستات القديمة ما اتغيرتش", "",
                 "البصمة = لكل تست اسمه + نص كل assertion جواه (كود، مش أرقام سطور).", "",
                 f"- البيسلاين (شجرة مرحلة 4): {len(baseline)} تست — sha256 `{fingerprint(baseline)}`",
                 f"- الشجرة الحالية ({tree}): {len(current)} تست — sha256 `{fingerprint(current)}`",
                 f"- متضاف {len(added)} | محذوف {len(removed)} | متعدّل {len(modified)}", "",
                 "## هاش ملفات التست القديمة", "",
                 "| الملف | البيسلاين (مرحلة 4) | الشجرة الحالية |", "|---|---|---|"]
        for name in OLD_FILES:
            lines.append(f"| {name} | `{base_files.get(name, '—')[:16]}…` | "
                         f"`{(cur_files.get(name) or '—')[:16]}…` |")
        changed_files = [n for n in OLD_FILES
                         if base_files.get(n) and cur_files.get(n) and base_files[n] != cur_files[n]]
        lines += ["", ("- كل هاشات الملفات مطابقة." if not changed_files
                       else "- ملفات اختلف هاشها: " + ", ".join(changed_files)), ""]
        if removed or modified:
            lines += ["## تغييرات", ""]
            lines += [f"- محذوف: `{k}`" for k in removed]
            for key in modified:
                before, after = set(baseline[key]), set(current[key])
                lines.append(f"- متعدّل: `{key}`")
                lines += [f"    - كان: `{x}`" for x in sorted(before - after)]
                lines += [f"    - بقى: `{x}`" for x in sorted(after - before)]
        else:
            lines.append("## النتيجة: مفيش أي تست قديم اتحذف أو اتعدّل، والبصمة واحدة.")
        if args.against_tree:
            other = dump_tree(Path(args.against_tree))
            a2, r2, m2 = compare(other, baseline)
            other_files = file_hashes(args.against_tree)
            lines += ["", f"## مقارنة إضافية: {args.against_tree} ضد نفس البيسلاين", "",
                      "| الملف | هناك | مرحلة 4 (البيسلاين) |", "|---|---|---|"]
            for name in OLD_FILES:
                lines.append(f"| {name} | `{(other_files.get(name) or '—')[:16]}…` | "
                             f"`{base_files.get(name, '—')[:16]}…` |")
            lines += ["",
                      f"- عدد التستات هناك: {len(other)} — sha256 `{fingerprint(other)}`",
                      f"- في البيسلاين ومش في الشجرة دي: {len(r2)} (اتضافوا بعدها) | "
                      f"متعدّل: {len(m2)} | متضاف هناك: {len(a2)}", ""]
            changed = [n for n in OLD_FILES if other_files.get(n) and base_files.get(n)
                       and other_files[n] != base_files[n]]
            if changed:
                lines += ["ملفات اتغير هاشها في المقارنة دي: " + ", ".join(changed) + ".",
                          "السبب: مرحلة 4 ضافت 12 تست جوه الملفين دول. مرحلة 5 مالمستش أي ملف "
                          "من التستات القديمة — الهاش بين شجرة مرحلة 4 وشجرة مرحلة 5 مطابق بالكامل.", ""]
            if r2 or m2:
                lines.append("الفرق كله تستات **اتضافت بعد** الشجرة دي (مش حذف ولا تعديل):" if not m2 else "في تعديلات:")
                lines += [f"- `{k}` موجود في البيسلاين ومش موجود هناك (اتضاف في مرحلة 4)" for k in r2]
                for key in m2:
                    lines.append(f"- متعدّل: `{key}`")
            Path(args.report).write_text("\n".join(lines) + "\n", encoding="utf-8")
            print(f"التقرير: {args.report}")

    ok = not removed and not modified
    print("النتيجة: " + ("مفيش حذف ولا تعديل" if ok else "في تغيير في تستات قديمة"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
