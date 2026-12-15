from pathlib import Path
import re

p = Path("templates/index.html")
html = p.read_text(encoding="utf-8")

if "activeId=id;renderResearch(res);" in html:
    print("✅ already applied — nothing to do")
else:
    # 1) محاولة النمط الحرفي
    old = "if(res&&res.individual_research){renderResearch(res);}"
    new = "if(res&&res.individual_research){activeId=id;renderResearch(res);}"
    if old in html:
        html = html.replace(old, new)
        p.write_text(html, encoding="utf-8")
        print("✅ activeId fix applied (literal)")
    else:
        # 2) محاولة regex أوسع
        pattern = re.compile(
            r'(if\s*\(\s*res\s*&&\s*res\.individual_research\s*\)\s*\{\s*)(renderResearch\(res\);)'
        )
        html2, n = pattern.subn(r'\1activeId=id;\2', html)
        if n > 0:
            p.write_text(html2, encoding="utf-8")
            print(f"✅ activeId fix applied (regex, {n} matches)")
        else:
            # 3) fallback: أي مكان بيستدعي renderResearch(res) وليس بداخله activeId
            pattern2 = re.compile(r'(\brenderResearch\(res\);)')
            html3, n2 = pattern2.subn(r'activeId=id;\1', html)
            if n2 > 0:
                p.write_text(html3, encoding="utf-8")
                print(f"✅ activeId fix applied (fallback, {n2} matches)")
            else:
                print("⚠️ لم أجد renderResearch(res) — أرسل لي tail آخر 15 سطر من index.html")
