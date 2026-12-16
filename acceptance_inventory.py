"""acceptance_inventory.py — جرد التستات الموجودة: كل تست بيأكد على إيه فعلاً."""
import ast
import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
OUT = BASE / "exports"

ASSERT_KINDS = ("assertEqual", "assertTrue", "assertFalse", "assertIn", "assertNotIn",
                "assertGreater", "assertGreaterEqual", "assertLess", "assertLessEqual",
                "assertRaises", "assertIsNone", "assertIsNotNone", "assertAlmostEqual",
                "assertCountEqual", "assertNotEqual", "assertRegex")


def describe(node):
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute) \
                and sub.func.attr in ASSERT_KINDS:
            return "self." + ast.unparse(sub)[len("self."):]
    return ""


def main():
    rows = []
    for path in sorted((BASE / "tests").glob("test_*.py")):
        if path.name == "test_acceptance.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for cls in [n for n in tree.body if isinstance(n, ast.ClassDef)]:
            for fn in [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test")]:
                asserts = [n for n in ast.walk(fn) if isinstance(n, ast.Call)
                           and isinstance(n.func, ast.Attribute) and n.func.attr in ASSERT_KINDS]
                rows.append({"file": path.name, "class": cls.name, "test": fn.name,
                             "assertions": len(asserts), "first": describe(fn)[:160],
                             "lines": f"{fn.lineno}-{fn.end_lineno}"})
    OUT.mkdir(exist_ok=True)
    (OUT / "acceptance_inventory.json").write_text(
        json.dumps({"count": len(rows), "tests": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["# جرد التستات الموجودة", "", f"العدد: {len(rows)}", "",
             "| الملف | الكلاس | التست | assertions | أول تأكيد |", "|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['file']} | {r['class']} | `{r['test']}` | {r['assertions']} | `{r['first']}` |")
    (OUT / "acceptance_inventory.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"التستات الموجودة: {len(rows)}")
    for r in rows:
        print(f"{r['class'][:30]:30} {r['test'][:50]:50} {r['assertions']:2} {r['first'][:80]}")
    print("\nالتقرير: exports/acceptance_inventory.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
