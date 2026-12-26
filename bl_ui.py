# -*- coding: utf-8 -*-
"""bl_ui.py — إصلاح كروت سجل المهام.
شغّله من جوه فولدر المشروع:  python3 bl_ui.py

المشكلة اللي في السكرين شوت:
  عنوان البحث كان متحط جوه نفس سطر الحالة والتاريخ، فاتقطع (...lation)
  والكروت باينة راكبة على بعض.

الحل: العنوان ينزل سطر لوحده تحت، ويلتف على أكتر من سطر بدل ما يتقطع.
بيعدّل ملف واحد (static/js/app.js) وبيزوّد رقم نسخة الملف عشان البراوزر ما يقراش النسخة القديمة.
"""
import io, os, re, shutil, sys, time

REPO = os.getcwd()
STAMP = time.strftime("%Y%m%d-%H%M%S")
JS = os.path.join(REPO, "static", "js", "app.js")
IDX = os.path.join(REPO, "templates", "index.html")

PAIRS = [
    ('<div class="flex justify-between items-center mb-1.5">',
     '<div class="flex justify-between items-center gap-2 mb-1.5 min-w-0">'),
    ('<div class="flex items-center gap-2">',
     '<div class="flex items-center gap-2 min-w-0">'),
    ("""+'</div><div class="text-[13.5px] font-bold text-gray-100 truncate">'+(t.kind==='research'?'📄':'💻')+' '+esc(t.title||'مهمة')+'</div></div>').join('');}""",
     """+'</div></div><div class="text-[13.5px] font-bold text-gray-100 leading-6 break-words mt-1">'+(t.kind==='research'?'📄':'💻')+' '+esc(t.title||'مهمة')+'</div></div>').join('');}"""),
]

if not os.path.isfile(JS):
    print("  !! مش لاقي static/js/app.js — شغّل السكربت من جوه فولدر المشروع")
    sys.exit(1)

src = io.open(JS, encoding="utf-8").read()
applied = 0
for old, new in PAIRS:
    if new in src:
        continue
    if old not in src:
        print("  !! ملقيتش تعديل من التلاتة — الملف مختلف عن اللي شفته")
        sys.exit(1)
    src = src.replace(old, new, 1)
    applied += 1

if not applied:
    print("  [app.js] متطبق قبل كده — مش هعمل حاجة")
    print("\nمفيش تغيير. اعمل restart لو لسه: bash ~/fix.sh")
    sys.exit(0)

shutil.copy(JS, JS + ".bak-" + STAMP)
io.open(JS, "w", encoding="utf-8").write(src)
print("  [app.js] تم — العنوان بقى سطر لوحده ويلتف بدل ما يتقطع")

if os.path.isfile(IDX):
    h = io.open(IDX, encoding="utf-8").read()
    m = re.search(r"app\.js\?v=(\d+)", h)
    if m:
        old_v = m.group(1)
        new_v = str(int(old_v) + 1)
        h2 = h.replace("app.js?v=" + old_v, "app.js?v=" + new_v, 1)
        shutil.copy(IDX, IDX + ".bak-" + STAMP)
        io.open(IDX, "w", encoding="utf-8").write(h2)
        print("  [index.html] نسخة app.js اتزودت: %s -> %s" % (old_v, new_v))
    else:
        print("  [index.html] مفيش رقم نسخة لـapp.js")
else:
    print("  !! مش لاقي templates/index.html")

print("\nاعمل restart: bash ~/fix.sh")
print("وبعدها افتح السجل واعمل تحديث — الكروت لازم تبان مرتاحة والعنوان كامل.")
