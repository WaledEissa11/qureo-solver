#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MARWAL - إصلاح 7 ملاحظات واجهة، النسخة الناقصة بعد دمج PR #6 (master 4280960).
التشغيل من جذر المشروع:   python3 patch_ui_fixes.py
أو:                        python3 patch_ui_fixes.py /path/to/qureo-solver

- بياخد نسخة .bak من كل ملف قبل التعديل.
- بيطبع [OK] أو [FAIL] لكل تعديل.
- لو أي تعديل واحد فشل: مفيش أي ملف بيتكتب خالص.
- السكربت ده فيه التعديلات اللي لسه ناقصة بس. اللي اتعمل في الدمج مش موجود فيه.
"""
import os
import re
import sys
import shutil
import subprocess

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.getcwd())

IDX = 'templates/index.html'
CSS = 'static/css/style.css'
APP = 'static/js/app.js'
FEA = 'static/js/features.js'
GAT = 'static/js/marwal_gate_v2.js'
CMP = 'static/js/compare.js'
MGH = 'marwal_gate.html'

AR_TAG = ('استوديو بحث البكالوريا: اكتب عنوان البحث وبيانات فريقك، '
          'ونولّد لك مشروع كامل جاهز للتحميل PDF و Word.')
EN_TAG = ('Baccalaureate research studio: enter your topic and team, and get a '
          'full project ready to download as PDF and Word.')

EDITS = []


def E(tag, path, pat, rep, n=1, marker=None):
    EDITS.append(dict(tag=tag, path=path, pat=re.compile(pat, re.S), rep=rep, n=n,
                      marker=marker))


def gate_markup(tag, path):
    E(tag, path,
      r'<p class="mrwl-line" data-i18n="startLine">',
      '<p class="mrwl-tag" data-i18n="startTag">' + AR_TAG + '</p>\n'
      '      <p class="mrwl-line" data-i18n="startLine">',
      marker='mrwl-tag" data-i18n="startTag"')


def gate_css(tag, path):
    E(tag, path,
      r'#mrwl-gate\s+\.mrwl-line\s*\{[^}]*\}',
      lambda m: m.group(0) + '\n#mrwl-gate .mrwl-tag { margin: 0 0 10px; font-size: 13.5px;'
                             ' line-height: 1.7; color: #c9b8f5; }',
      marker='#mrwl-gate .mrwl-tag')


def gate_ar(tag, path):
    E(tag, path,
      r'startLine:\s*"اضغط «ستارت» للدخول إلى موقعنا",',
      'startLine: "اضغط «ستارت» للدخول إلى موقعنا",\n      startTag: "' + AR_TAG + '",',
      marker='startTag: "' + AR_TAG[:20])


def gate_en(tag, path):
    E(tag, path,
      r'startLine:\s*"Tap[^"]*enter our site",',
      'startLine: "Tap \u201cStart\u201d to enter our site",\n      startTag: "' + EN_TAG + '",',
      marker='startTag: "' + EN_TAG[:20])


# ---------------------------------------------------------------- 1) زر المكتبة
E('1-FAB', FEA,
  r'position:fixed;bottom:86px;left:12px;z-index:9998;padding:6px 12px;',
  'position:fixed;bottom:calc(78px + env(safe-area-inset-bottom));left:12px;'
  'z-index:9997;padding:10px 14px;',
  marker='env(safe-area-inset-bottom));left:12px;z-index:9997')

# ------------------------------------------------- 2) تعريب PROGRESS و agent.log
E('2-PROGRESS', IDX, r'<span>\s*PROGRESS\s*</span>', '<span>التقدم</span>',
  marker='<span>التقدم</span>')
E('2-LOGHEAD', IDX, r'mr-1">\s*agent\.log\s*</span>', 'mr-1">سجل التنفيذ</span>',
  marker='mr-1">سجل التنفيذ</span>')

# ------------------------------------------------------ 3) توسيط شاشة الإعدادات
E('3-SET-OPEN', IDX,
  r'<section id="v-settings"[^>]*>\s*<h2 class="text-xl font-extrabold gold mb-4">\s*'
  r'الإعدادات\s*</h2>\s*<div class="glass rounded-2xl p-5 max-w-xl">',
  '<section id="v-settings" class="hidden">\n'
  '<div class="max-w-2xl mx-auto">\n'
  '<h2 class="text-xl font-extrabold gold mb-4">الإعدادات</h2>\n'
  '<div class="glass rounded-2xl p-5">',
  marker='<div class="max-w-2xl mx-auto">')
E('3-SET-CLOSE', IDX,
  r'حفظ الإعدادات\s*</button>\s*</div>\s*</section>',
  'حفظ الإعدادات</button>\n</div>\n</div>\n</section>',
  marker='حفظ الإعدادات</button>\n</div>\n</div>\n</section>')

# ----------------------------------------- 7) ألوان أزرار التحميل (ذهبي / بنفسجي)
E('7-HERO-PDF', IDX,
  r'from-red-700\s+to-red-900\s+border\s+border-red-500/50\s+hover:border-red-400\s+'
  r'transition-all\s+shadow-lg\s+shadow-red-900/30',
  'from-amber-500 to-amber-700 border border-amber-400/60 hover:border-amber-300 '
  'transition-all shadow-lg shadow-amber-900/30',
  marker='from-amber-500 to-amber-700')
E('7-HERO-PDF-TXT', IDX, r'text-\[10\.5px\]\s+text-red-200',
  'text-[10.5px] text-amber-100', marker='text-[10.5px] text-amber-100')
E('7-HERO-PDF-ICO', IDX, r'w-5 h-5 text-red-200', 'w-5 h-5 text-amber-100',
  marker='w-5 h-5 text-amber-100')
E('7-HERO-DOC', IDX,
  r'from-blue-700\s+to-blue-900\s+border\s+border-blue-500/50\s+hover:border-blue-400\s+'
  r'transition-all\s+shadow-lg\s+shadow-blue-900/30',
  'from-purple-600 to-purple-900 border border-purple-400/60 hover:border-purple-300 '
  'transition-all shadow-lg shadow-purple-900/30',
  marker='from-purple-600 to-purple-900')
E('7-HERO-DOC-TXT', IDX, r'text-\[10\.5px\]\s+text-blue-200',
  'text-[10.5px] text-purple-200', marker='text-[10.5px] text-purple-200')
E('7-HERO-DOC-ICO', IDX, r'w-5 h-5 text-blue-200', 'w-5 h-5 text-purple-200',
  marker='w-5 h-5 text-purple-200')
E('7-APP-PDF', APP, r'text-xs font-bold text-red-300">PDF</button>',
  'text-xs font-bold text-amber-300">PDF</button>',
  marker='font-bold text-amber-300">PDF</button>')
E('7-APP-DOC', APP, r'text-xs font-bold text-blue-300">Word \(docx\)</button>',
  'text-xs font-bold text-purple-300">Word (docx)</button>',
  marker='font-bold text-purple-300">Word (docx)</button>')
E('7-DOCX-BTN', FEA,
  r'border:1px solid #3b82f6;background:#0b1e3a;color:#93c5fd',
  'border:1px solid #a855f7;background:#1e1035;color:#e9d5ff',
  marker='#a855f7;background:#1e1035;color:#e9d5ff;font-size:12px')
E('7-DOCX-BTN-LIB', FEA,
  r'border:1px solid #3b82f6;background:#0b1e3a;color:#bfdbfe',
  'border:1px solid #a855f7;background:#1e1035;color:#e9d5ff',
  marker='#a855f7;background:#1e1035;color:#e9d5ff;font-size:13px')
E('7-DOCX-BTN-CMP', CMP,
  r'border:1px solid #3b82f6;background:#0b1e3a;color:#93c5fd',
  'border:1px solid #a855f7;background:#1e1035;color:#e9d5ff',
  marker='border:1px solid #a855f7;background:#1e1035')

# ------------------------------------------- 4) سكرول متداخل في قائمة الموضوعات
E('4-TOPICS-INLINE', APP,
  r'minmax\(240px,1fr\)\);gap:6px;max-height:300px;overflow-y:auto;',
  'minmax(240px,1fr));gap:6px;', marker='gap:6px;"></div>')

# ------------------------------------------------- 5) سطر تعريفي في شاشة الدخول
E('5-GATE-V2-TXT', GAT,
  r'<section id="mg-s1"><p class="mg-line">\s*اضغط ستارت للدخول إلى موقعنا\s*</p>',
  '<section id="mg-s1"><p class="mg-tag">' + AR_TAG + '</p>'
  '<p class="mg-line">اضغط ستارت للدخول إلى موقعنا</p>',
  marker='<p class="mg-tag">')
E('5-GATE-V2-CSS', GAT,
  r"'#marwal-gate \.mg-line\{[^']*\}',",
  lambda m: m.group(0) + "\n    '#marwal-gate .mg-tag{margin:0 0 14px;text-align:center;"
                          "font-size:13.5px;line-height:1.75;color:#c9b8f5}',",
  marker='.mg-tag{margin:0 0 14px')
gate_markup('5-GATE-HTML', MGH)
gate_css('5-GATE-HTML-CSS', MGH)
gate_ar('5-GATE-HTML-AR', MGH)
gate_en('5-GATE-HTML-EN', MGH)
gate_markup('5-GATE-IDX', IDX)
gate_css('5-GATE-IDX-CSS', IDX)
gate_ar('5-GATE-IDX-AR', IDX)
gate_en('5-GATE-IDX-EN', IDX)

# --------------------------------------------------- 6) الحالة الفاضية لغرفة العمليات
E('6-TERM-BOX', IDX,
  r'<div class="term flex flex-col overflow-hidden flex-1" style="min-height:240px">',
  '<div id="opsTerm" class="term flex flex-col overflow-hidden flex-1" '
  'style="min-height:200px">',
  marker='id="opsTerm"')
E('6-IDLE', IDX,
  r'<div class="logline text-gray-600">&gt;\s*في انتظار الأوامر\s*\.{3}</div>',
  '<div class="bh-idle">\n'
  '          <div class="bh-idle-ico">🛰️</div>\n'
  '          <div class="bh-idle-t">غرفة العمليات جاهزة</div>\n'
  '          <div class="bh-idle-s">املأ بيانات البحث واضغط «توليد المشروع الآن»، '
  'وهنا هيظهر سجل التنفيذ خطوة بخطوة.</div>\n'
  '        </div>',
  marker='bh-idle-t')

# ------------------------------------- CSS مشترك: مساحات الموبايل + الحالة الفاضية
CSS_BLOCK = """

/* ===== MARWAL UI FIXES v1 - 7 ملاحظات واجهة ===== */
/* 1) زر المكتبة العائم: فوق الشريط السفلي بمسافة كافية، والمحتوى بيحجز مساحته */
@media (max-width: 767px) {
  body { padding-bottom: calc(136px + env(safe-area-inset-bottom)); }
  #btnLibrary { left: 10px !important; bottom: calc(78px + env(safe-area-inset-bottom)) !important; }
}
/* 4) قائمة الموضوعات: على الموبايل تتمدد طبيعي بدل سكرول داخلي */
#bhTopicsFinalList { max-height: 300px; overflow-y: auto; overscroll-behavior: contain; }
@media (max-width: 767px) { #bhTopicsFinalList { max-height: none; overflow-y: visible; } }
/* 6) الحالة الفاضية في غرفة العمليات */
.bh-idle { display: flex; flex-direction: column; align-items: center; justify-content: center;
  text-align: center; gap: 5px; padding: 16px 10px; min-height: 118px; height: 100%; }
.bh-idle-ico { font-size: 22px; line-height: 1; opacity: .9; }
.bh-idle-t { font-size: 12.5px; font-weight: 800; color: #d9d2ea; }
.bh-idle-s { font-size: 11px; line-height: 1.75; color: #8f89a3; max-width: 300px; }
@media (max-width: 767px) {
  #opsTerm { min-height: 150px !important; }
  .bh-idle { min-height: 96px; padding: 12px 8px; }
}
"""
E('CSS-BLOCK', CSS, r'\Z', CSS_BLOCK, marker='MARWAL UI FIXES v1')


# ------------------------------------------------------------------ التنفيذ
def read(path):
    with open(path, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def write(path, text):
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text)


def main():
    if not os.path.isdir(os.path.join(ROOT, 'templates')):
        print('[FAIL] مش لاقي مجلد templates جوه: %s' % ROOT)
        print('       شغّل السكربت من جذر المشروع أو مرّر المسار كوسيط.')
        return 1

    orig, cur, results = {}, {}, []
    for e in EDITS:
        path = os.path.join(ROOT, e['path'])
        if path not in cur:
            cur[path] = read(path) if os.path.isfile(path) else None
            orig[path] = cur[path]
        text = cur[path]
        if text is None:
            results.append((e['tag'], 'FAIL', 'الملف مش موجود'))
            continue
        if e['marker'] and e['marker'] in text:
            results.append((e['tag'], 'OK', 'متطبق قبل كده  - اتجاهل'))
            continue
        n = len(e['pat'].findall(text))
        if n != e['n']:
            results.append((e['tag'], 'FAIL', 'لقيت %d مطابقة والمتوقع %d' % (n, e['n'])))
            continue
        cur[path] = e['pat'].sub(
            (lambda m: e['rep'](m)) if callable(e['rep']) else (lambda m: e['rep']), text)
        results.append((e['tag'], 'OK', 'اتطبق'))

    for tag, st, msg in results:
        print('[%s] %-20s %s' % (st, tag, msg))

    fails = [r for r in results if r[1] == 'FAIL']
    if fails:
        print('\n[FAIL] %d تعديل فشل  - مفيش أي ملف اتعدل ومفيش أي .bak اتعمل.' % len(fails))
        return 1

    changed = [p for p in cur if cur[p] is not None and cur[p] != orig[p]]
    if not changed:
        print('\n[OK] كل التعديلات كانت متطبقة قبل كده  - مفيش حاجة اتكتبت.')
        return 0

    for p in changed:
        shutil.copy2(p, p + '.bak')
        write(p, cur[p])
        print('[OK] اتكتب: %s  (نسخة قبل التعديل: %s.bak)' % (os.path.relpath(p, ROOT),
                                                              os.path.basename(p)))

    # تحقق بعد الكتابة
    bad = []
    for e in EDITS:
        p = os.path.join(ROOT, e['path'])
        if p in changed and e['marker'] and e['marker'] not in read(p):
            bad.append(e['tag'])
    if bad:
        print('\n[FAIL] التحقق بعد الكتابة فشل في: %s  - برجّع النسخ الأصلية.' % ', '.join(bad))
        for p in changed:
            shutil.copy2(p + '.bak', p)
        return 2

    # فحص صياغة الـJS لو node متاح
    js = [p for p in changed if p.endswith('.js')]
    if js and shutil.which('node'):
        for p in js:
            r = subprocess.run(['node', '--check', p], capture_output=True, text=True)
            print('[%s] node --check %s' % ('OK' if r.returncode == 0 else 'FAIL',
                                            os.path.basename(p)))
            if r.returncode != 0:
                print(r.stderr.strip()[:600])
    elif js:
        print('[SKIP] node مش موجود  - افحص الـJS يدويًا.')

    print('\n[OK] خلص: %d تعديل في %d ملف.' % (len(EDITS), len(changed)))
    print('     الخطوة اللي بعدها: وقف السيرفر وشغّله تاني، وبعدها اعمل Hard Refresh '
          '(Ctrl+Shift+R) للمتصفح.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
