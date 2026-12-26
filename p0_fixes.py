#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""qureo-solver — إصلاحات أولوية 0 السبعة (تقرير الحصر).

بيعدّل الملفات في مكانها جوه الريبو. بياخد نسخة .bak من كل ملف قبل ما يلمسه،
وبيطبع [OK] أو [FAIL] لكل تعديل. لو أي تعديل واحد فشل، مفيش أي ملف بيتكتب
خالص (كل التعديلات بتتحسب في الذاكرة الأول).

الاستخدام:
    python3 apply_p0_fixes.py            # من جوه مجلد الريبو
    python3 apply_p0_fixes.py /path/to/qureo-solver

تشغيل تاني على نفس النسخة آمن (idempotent): بيطبع [SKIP] لكل تعديل متطبّق
بالفعل، ومش بيكتب أي ملف.

مش بيلمس: source_check.py، content_guard.py، ministry_pdf.py، ملفات البوت،
ولا أي ملف في tests/. ومفيش commit ولا push.
"""

import sys
from pathlib import Path

# ---------------------------------------------------------------- المحرّك

EDITS = []  # (رقم, اسم, ملف, نوع, قديم, جديد, علامة-التطبيق)


def edit(eid, title, path, old, new, marker=None, kind="replace"):
    EDITS.append({
        "id": eid,
        "title": title,
        "path": path,
        "kind": kind,
        "old": old,
        "new": new,
        "marker": marker if marker is not None else new,
    })


def read_text(p):
    # newline='' عشان نقرا ونكتب نفس نهايات السطور بالظبط (LF زي ما هي في الريبو،
    # ومتحوّلهاش CRLF لو السكربت اتشغّل على ويندوز).
    with open(p, "r", encoding="utf-8", newline="") as f:
        return f.read()


def write_text(p, text):
    with open(p, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def find_root(argv):
    cand = Path(argv[1]) if len(argv) > 1 else Path.cwd()
    cand = cand.resolve()
    if (cand / "static" / "js" / "app.js").is_file() and (cand / "app.py").is_file():
        return cand
    # لو اتشغّل من جوه مجلد فرعي
    for parent in [cand] + list(cand.parents):
        if (parent / "static" / "js" / "app.js").is_file() and (parent / "app.py").is_file():
            return parent
    return None


# ---------------------------------------------------------------- P0-1
# زرار «PDF قالب الوزارة» كان بيتثبت على أول مهمة اتفتحت، فبعد كده كان
# بينزّل بحث تاني غير اللي على الشاشة.

edit(
    "P0-1a",
    "ensureMinistryBtn يقرأ activeId الحالي كل مرة",
    "static/js/features.js",
    """  function ensureMinistryBtn(tid) {
    if (tid) ministryBtnTaskId = tid;
    else if (!ministryBtnTaskId && typeof activeId !== 'undefined') ministryBtnTaskId = activeId;
""",
    """  function ensureMinistryBtn(tid) {
    // الزرار بيخدم المهمة اللي على الشاشة — كل نداء بيقرأ activeId الحالي،
    // مش أول مهمة اتفتحت وخلاص.
    var cur = tid || (typeof activeId !== 'undefined' ? activeId : null);
    if (cur) ministryBtnTaskId = cur;
""",
    marker="var cur = tid || (typeof activeId !== 'undefined' ? activeId : null);",
)

edit(
    "P0-1b",
    "onclick يقرأ activeId وقت الضغط",
    "static/js/features.js",
    "      var id = ministryBtnTaskId || (typeof activeId !== 'undefined' ? activeId : null);\n",
    "      var id = (typeof activeId !== 'undefined' && activeId) ? activeId : ministryBtnTaskId;\n",
    marker="var id = (typeof activeId !== 'undefined' && activeId) ? activeId : ministryBtnTaskId;",
)

edit(
    "P0-1c",
    "مزامنة ministryBtnTaskId مع كل renderResearch",
    "static/js/features.js",
    "  function observeResults() {\n",
    """  // كل renderResearch بيرسم بحث جديد على الشاشة، فمعرّف المهمة لازم يتزامن
  // معاه في نفس اللحظة.
  function syncMinistryTaskId() {
    if (typeof activeId !== 'undefined' && activeId) ministryBtnTaskId = activeId;
    ensureMinistryBtn();
  }

  (function hookRenderResearch() {
    var orig = (typeof window.renderResearch === 'function') ? window.renderResearch : null;
    if (!orig || orig.__bhMinistrySync) return;
    var wrapped = function () {
      var out = orig.apply(this, arguments);
      try { syncMinistryTaskId(); } catch (e) {}
      return out;
    };
    wrapped.__bhMinistrySync = true;
    window.renderResearch = wrapped;
  })();

  function observeResults() {
""",
    marker="function hookRenderResearch()",
)

# ---------------------------------------------------------------- P0-2
# الفورم كان بيقبل 6 أسماء والسيرفر بيرفضهم بـ400. القرار: الحد 5 في الاتنين،
# بنفس رسالة السيرفر، ومن غير ما يبدأ إرسال أصلاً.

edit(
    "P0-2a",
    "validateForm يرفض أكبر من 5 برسالة السيرفر",
    "static/js/app.js",
    "if(names.length>6)return{msg:'الحد الأقصى 6 أسماء',focus:'rTeam'};",
    "if(names.length>5)return{msg:'الحد الأقصى 5 طلاب في الفريق؛ لم يتم حذف أي اسم',focus:'rTeam'};",
    marker="if(names.length>5)return{msg:'الحد الأقصى 5 طلاب في الفريق؛ لم يتم حذف أي اسم',focus:'rTeam'};",
)

edit(
    "P0-2b",
    "عداد الفريق يحمرّ فوق 5",
    "static/js/app.js",
    "names.length>6?'text-red-400'",
    "names.length>5?'text-red-400'",
    marker="names.length>5?'text-red-400'",
)

edit(
    "P0-2c",
    "startResearch يرفض أكبر من 5 قبل أي إرسال",
    "static/js/app.js",
    "if((names.length<4||names.length>5)&&!confirm('المواصفات المعلنة للوزارة بتقول الفريق من 4 إلى 5 طلاب.\\nانت اخترت '+names.length+' طالب.\\nتحب تكمل زي ما هو؟')){return;}",
    "if(names.length>5){toast('الحد الأقصى 5 طلاب في الفريق؛ لم يتم حذف أي اسم','err');if($('rTeam'))$('rTeam').focus();return;}if(names.length<4&&!confirm('المواصفات المعلنة للوزارة بتقول الفريق من 4 إلى 5 طلاب.\\nانت اخترت '+names.length+' طالب.\\nتحب تكمل زي ما هو؟')){return;}",
    marker="if(names.length>5){toast('الحد الأقصى 5 طلاب في الفريق؛ لم يتم حذف أي اسم','err');",
)

# ---------------------------------------------------------------- P0-3
# فشل بدء التوليد كان بيسيب الشاشة «قيد التنفيذ» وزرار الإيقاف ظاهر.

edit(
    "P0-3a",
    "دالة إرجاع الشاشة لحالة «جاهز»",
    "static/js/app.js",
    "async function startResearch(){",
    """function resetResearchIdle(msg){
  try{setGenBusy(false);}catch(e){}
  const b=$('rStatusBadge');if(b){b.className='badge b-mute';b.textContent='جاهز';}
  const sb=$('rStopBtn');if(sb)sb.classList.add('hidden');
  const lg=$('rLogs');if(lg)lg.innerHTML='<div class="logline text-red-300">&gt; تعذر بدء التوليد.</div>';
  if(msg)showError(msg);
}
async function startResearch(){""",
    marker="function resetResearchIdle(msg){",
)

edit(
    "P0-3b",
    "رد غير ناجح: بادج «جاهز» + رسالة على الشاشة",
    "static/js/app.js",
    "});const d=await r.json();if(!d.success){setGenBusy(false);toast(d.error||'تعذر بدء المهمة','err');return;}localStorage.setItem('active_task',",
    "});const d=await r.json().catch(()=>({}));if(!r.ok||!d.success){const em=d.error||('تعذر بدء المهمة'+(r.ok?'':' — كود '+r.status));resetResearchIdle(em);toast(em,'err');return;}localStorage.setItem('active_task',",
    marker="if(!r.ok||!d.success){const em=d.error||",
)

edit(
    "P0-3c",
    "استثناء في بدء التوليد: نفس الإرجاع",
    "static/js/app.js",
    "startPollResearch(d.task_id);}catch(e){setGenBusy(false);toast('تعذر الاتصال بالسيرفر','err');}}",
    "startPollResearch(d.task_id);}catch(e){resetResearchIdle('تعذر الاتصال بالسيرفر — جرّب تاني');toast('تعذر الاتصال بالسيرفر','err');}}",
    marker="resetResearchIdle('تعذر الاتصال بالسيرفر — جرّب تاني');",
)

# ---------------------------------------------------------------- P0-4
# فشل تحميل الإعدادات كان بيسيب الحقول فاضية والحفظ شغال، فأي حفظ بيمسح
# القيم المحفوظة على السيرفر.

edit(
    "P0-4a",
    "id لزرار حفظ الإعدادات",
    "templates/index.html",
    '<button onclick="saveSettings()" class="btn btn-royal w-full py-3 rounded-xl font-extrabold">حفظ الإعدادات</button>',
    '<button id="sSaveBtn" onclick="saveSettings()" class="btn btn-royal w-full py-3 rounded-xl font-extrabold">حفظ الإعدادات</button>',
    marker='id="sSaveBtn" onclick="saveSettings()"',
)

edit(
    "P0-4b",
    "مساعدات حالة الإعدادات (تعطيل الحفظ + رسالة على الشاشة)",
    "static/js/app.js",
    "async function loadSettings(){",
    """let settingsLoaded=false;
function settingsSaveBtn(){return $('sSaveBtn')||document.querySelector('[onclick="saveSettings()"]');}
function setSettingsSaveEnabled(on){const b=settingsSaveBtn();if(!b)return;b.disabled=!on;b.style.opacity=on?'':'0.5';b.style.cursor=on?'pointer':'not-allowed';b.title=on?'':'الإعدادات لسه ما اتحمّلتش — الحفظ متوقف';}
function settingsErrBox(){let b=$('sErrBox');if(b)return b;const btn=settingsSaveBtn();if(!btn||!btn.parentNode)return null;b=document.createElement('div');b.id='sErrBox';b.setAttribute('role','alert');b.className='mb-3 rounded-xl border border-red-500/40 bg-red-950/30 p-3 text-sm text-red-200';btn.parentNode.insertBefore(b,btn);return b;}
function showSettingsErr(msg){const b=settingsErrBox();if(!b)return;b.textContent='';const t=document.createElement('div');t.textContent=msg;b.appendChild(t);const r=document.createElement('button');r.type='button';r.textContent='↻ إعادة المحاولة';r.className='mt-2 text-[12px] font-bold text-red-100 underline';r.onclick=function(){loadSettings();};b.appendChild(r);b.style.display='';}
function hideSettingsErr(){const b=$('sErrBox');if(b){b.textContent='';b.style.display='none';}}
async function loadSettings(){""",
    marker="let settingsLoaded=false;",
)

edit(
    "P0-4c",
    "loadSettings: تحقق من الرد + تعطيل الحفظ عند الفشل",
    "static/js/app.js",
    "async function loadSettings(){try{const r=await fetch('/api/settings');const d=await r.json();",
    "async function loadSettings(){settingsLoaded=false;setSettingsSaveEnabled(false);hideSettingsErr();try{const r=await fetch('/api/settings',{headers:{'Accept':'application/json'},cache:'no-store'});if(!r.ok)throw new Error('HTTP '+r.status);const d=await r.json();",
    marker="settingsLoaded=false;setSettingsSaveEnabled(false);hideSettingsErr();try{const r=await fetch('/api/settings'",
)

edit(
    "P0-4d",
    "loadSettings: فشل = رسالة واضحة + الحفظ مقفول",
    "static/js/app.js",
    "$('sCheckSources').checked=(d.check_sources!=='0');}catch(e){toast('تعذر تحميل الإعدادات','err');}}",
    "$('sCheckSources').checked=(d.check_sources!=='0');settingsLoaded=true;setSettingsSaveEnabled(true);}catch(e){settingsLoaded=false;setSettingsSaveEnabled(false);showSettingsErr('تعذر تحميل الإعدادات من السيرفر — زرار الحفظ متوقف لحد ما التحميل ينجح. اضغط «إعادة المحاولة» أو حدّث الصفحة.');toast('تعذر تحميل الإعدادات','err');}}",
    marker="settingsLoaded=true;setSettingsSaveEnabled(true);",
)

edit(
    "P0-4e",
    "saveSettings: ممنوع يحفظ وهو مش متحمّل",
    "static/js/app.js",
    "async function saveSettings(){try{const r=await fetch('/api/settings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({default_team:$('sTeam').value,default_subject:$('sSubject').value,spec_words_min:$('sWordsMin').value,spec_words_max:$('sWordsMax').value,spec_citation_style:$('sCitation').value,",
    "async function saveSettings(){if(!settingsLoaded){showSettingsErr('الإعدادات مش متحمّلة — الحفظ متوقف. اضغط «إعادة المحاولة» الأول.');toast('الإعدادات مش متحمّلة — الحفظ متوقف','err');return;}const payload={default_team:$('sTeam').value,default_subject:$('sSubject').value,spec_words_min:$('sWordsMin').value,spec_words_max:$('sWordsMax').value,spec_citation_style:$('sCitation').value,",
    marker="if(!settingsLoaded){showSettingsErr('الإعدادات مش متحمّلة — الحفظ متوقف.",
)

edit(
    "P0-4f",
    "saveSettings: ممنوع يبعت حقول فاضية + نتيجة الرد",
    "static/js/app.js",
    "check_sources:$('sCheckSources').checked?'1':'0'})});const d=await r.json();if(d.success)toast('تم حفظ الإعدادات ✓','ok',2000);else toast(d.error||'تعذر الحفظ','err');}catch(e){toast('تعذر الحفظ','err');}}",
    "check_sources:$('sCheckSources').checked?'1':'0'};const empty=Object.keys(payload).filter(k=>k!=='check_sources'&&!String(payload[k]==null?'':payload[k]).trim());if(empty.length){showSettingsErr('في حقول فاضية ('+empty.join(', ')+') — الحفظ متوقف عشان ما نمسحش قيم محفوظة على السيرفر.');toast('في حقول فاضية — الحفظ متوقف','err');return;}try{const r=await fetch('/api/settings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});const d=await r.json().catch(()=>({}));if(r.ok&&d.success){hideSettingsErr();toast('تم حفظ الإعدادات ✓','ok',2000);}else{showSettingsErr(d.error||'تعذر الحفظ');toast(d.error||'تعذر الحفظ','err');}}catch(e){showSettingsErr('تعذر الحفظ — الاتصال بالسيرفر فشل');toast('تعذر الحفظ','err');}}",
    marker="const empty=Object.keys(payload).filter(",
)

# ---------------------------------------------------------------- P0-5
# قاعدة ذهبية عامة على h1,h2,h3 كانت بتحوّل عناوين ورقة البحث للذهبي.
# ورقة البحث (.a4) ألوانها الأصلية في style.css: عناوينها #0f5257.

edit(
    "P0-5",
    "اللمعة الذهبية لعناصر الواجهة بس، ورقة البحث بلونها",
    "static/js/ui-polish.js",
    "    'h1,h2,h3,.gold,.gold-text,#mrwl-brand,.mg-brand{background-image:linear-gradient(90deg,#f6e3a1,#e8b84b 40%,#fff3c4 55%,#d9a63a 75%)!important;background-size:100% 100%!important;-webkit-background-clip:text!important;background-clip:text!important;-webkit-text-fill-color:transparent!important}',",
    """    /* اللمعة الذهبية دي لعناصر الواجهة بس. ورقة البحث (.a4) عناوينها
       لونها الأصلي من style.css (#0f5257)، والقاعدة العامة كانت بتخليها
       ذهبية — ده كان بيغيّر شكل البحث المطبوع. */
    'h1,h2,h3,.gold,.gold-text,#mrwl-brand,.mg-brand{background-image:linear-gradient(90deg,#f6e3a1,#e8b84b 40%,#fff3c4 55%,#d9a63a 75%)!important;background-size:100% 100%!important;-webkit-background-clip:text!important;background-clip:text!important;-webkit-text-fill-color:transparent!important}',
    '.a4 h1,.a4 h2,.a4 h3{background-image:none!important;background-clip:border-box!important;-webkit-background-clip:border-box!important;-webkit-text-fill-color:currentColor!important}',""",
    marker=".a4 h1,.a4 h2,.a4 h3{background-image:none!important",
)

# ---------------------------------------------------------------- P0-6
# سطر script بيشاور على ملف مش موجود في الريبو (404 كل فتحة).

edit(
    "P0-6",
    "شيل سطر bh_ui_stage.js الميت",
    "templates/index.html",
    '<script src="/static/js/bh_ui_stage.js?v=1"></script>\n',
    "",
    marker=None,
    kind="delete",
)

# ---------------------------------------------------------------- P0-7
# compare.js كان بيقرا مفتاح localStorage مفيش حاجة بتكتبه، فبيقارن آخر 5
# مهام بدل الدفعة الحالية.

edit(
    "P0-7a",
    "تسجيل ids الدفعة الحالية (نفس مصدر شاشة البحث)",
    "static/js/features.js",
    """        resp.clone().json().then(function (d) {
          if (d && Array.isArray(d.task_ids) && d.task_ids.length > 1) {
            startMultiPoll(d.task_ids);
          }
        }).catch(function(){});""",
    """        resp.clone().json().then(function (d) {
          if (!d) return;
          // الدفعة الحالية = اللي رجعت من نفس الطلب اللي بيغذّي شاشة البحث
          if (Array.isArray(d.task_ids) && d.task_ids.length) window.__bhBatchIds = d.task_ids.slice();
          else if (d.task_id) window.__bhBatchIds = [d.task_id];
          if (Array.isArray(d.task_ids) && d.task_ids.length > 1) {
            startMultiPoll(d.task_ids);
          }
        }).catch(function(){});""",
    marker="window.__bhBatchIds = d.task_ids.slice();",
)

edit(
    "P0-7b",
    "يقرا الدفعة الحالية بدل مفتاح ميت",
    "static/js/compare.js",
    "      var ids=[];try{ids=JSON.parse(localStorage.getItem('bahthlab_last_variants')||'[]');}catch(e){}",
    """      var ids=[];
      try{
        // مصدر واحد للدفعة الحالية: features.js بيسجّل ids اللي رجعت من
        // /api/research (نفس اللي بتغذّي شاشة البحث)، وactiveId هو المهمة
        // المعروضة دلوقتي على الشاشة.
        if(window.__bhBatchIds&&window.__bhBatchIds.length)ids=window.__bhBatchIds.slice();
        else if(typeof activeId!=='undefined'&&activeId)ids=[activeId];
      }catch(e){ids=[];}""",
    marker="window.__bhBatchIds&&window.__bhBatchIds.length",
)

# ---------------------------------------------------------------- التشغيل


def main(argv):
    root = find_root(argv)
    if root is None:
        print("[FAIL] مش لاقي ريبو qureo-solver (المسار غلط؟ شغّل السكربت من جوه الريبو)")
        return 2

    print("qureo-solver — إصلاحات أولوية 0")
    print("المسار: %s" % root)
    print("")

    # 1) نجمع محتوى كل ملف في الذاكرة
    contents = {}
    for e in EDITS:
        p = root / e["path"]
        if not p.is_file():
            print("[FAIL] %-6s %s — الملف مش موجود: %s" % (e["id"], e["title"], e["path"]))
            print("")
            print("مفيش أي ملف اتكتب. العملية اتلغت.")
            return 1
        if e["path"] not in contents:
            contents[e["path"]] = read_text(p)

    # 2) نطبّق كل تعديل على نسخة الذاكرة
    failures = []
    report = []
    for e in EDITS:
        cur = contents[e["path"]]
        marker = e["marker"]
        if e["kind"] == "delete":
            already = e["old"] not in cur
        else:
            already = marker is not None and marker in cur
        if already:
            report.append(("SKIP", e, "متطبّق بالفعل"))
            continue
        if e["old"] not in cur:
            report.append(("FAIL", e, "النص الأصلي مش موجود في الملف"))
            failures.append(e)
            continue
        if e["kind"] == "delete":
            newcur = cur.replace(e["old"], "", 1)
        else:
            newcur = cur.replace(e["old"], e["new"], 1)
        if newcur == cur:
            report.append(("FAIL", e, "التعديل مش بيغيّر حاجة"))
            failures.append(e)
            continue
        contents[e["path"]] = newcur
        report.append(("OK", e, ""))

    for status, e, note in report:
        line = "[%s] %-6s %s — %s" % (status, e["id"], e["path"], e["title"])
        if note:
            line += " (%s)" % note
        print(line)

    print("")
    if failures:
        print("فشل %d تعديل — مفيش أي ملف اتكتب. العملية اتلغت." % len(failures))
        return 1

    # 3) نكتب الملفات اللي اتغيّرت (ونسخة .bak قبلها)
    written = []
    for rel, text in contents.items():
        p = root / rel
        original = read_text(p)
        if text == original:
            continue
        bak = p.with_suffix(p.suffix + ".bak")
        if not bak.exists():
            write_text(bak, original)
        write_text(p, text)
        written.append(rel)

    if not written:
        print("كل التعديلات متطبّقة بالفعل — مفيش أي ملف اتغيّر (idempotent).")
    else:
        print("اتكتب %d ملف:" % len(written))
        for rel in written:
            print("  - %s (+ %s.bak)" % (rel, rel))
    print("")
    print("مفيش commit ومفيش push — الملفات معدّلة في مكانها بس.")
    print("بعد التطبيق: أعد تشغيل السيرفر واعمل تحديث للصفحة (Ctrl+F5) عشان المتصفح يجيب الـJS الجديد.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
