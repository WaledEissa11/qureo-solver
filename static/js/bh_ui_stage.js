/* BahthLab — أربع تحسينات في الواجهة، ملف مستقل بالكامل.
   1) مراحل البحث بالاسم بدل النسبة المئوية لوحدها.
   2) كارت البحث الجاهز: العنوان + المادة + عدد الطلاب + عدد الصفحات + تحميل PDF / Word.
   3) عناوين رسمية جاهزة أول ما خانة العنوان تبقى فاضية.
   4) حركة ناعمة لظهور الأقسام + مؤشر «بيكتب دلوقتي».

   كل العناصر بتتبني من هنا (DOM)، فالمطلوب في index.html سطر <script> واحد بس.
   مفيش أي لمس للباك-إند ولا للـPDF/Word ولا لألوان الموقع ولا لأقسامه. */
(function () {
  'use strict';
  if (window.__bhStageUi) return;
  window.__bhStageUi = true;

  var DOC = document;

  function byId(id) { return DOC.getElementById(id); }

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function say(msg, type, ms) {
    try {
      if (typeof window.toast === 'function') { window.toast(msg, type || 'info', ms || 2500); }
    } catch (e) {}
  }

  function callGlobal(name) {
    try {
      if (typeof window[name] === 'function') {
        window[name].apply(window, Array.prototype.slice.call(arguments, 1));
        return true;
      }
    } catch (e) {}
    return false;
  }

  /* ============================================================
     الحركة والستايل — نفس بالِت الموقع (ذهبي/بنفسجي)، مفيش لون جديد
     ============================================================ */
  var CSS = [
    '@keyframes bhStagePulse{0%,100%{box-shadow:0 0 0 2px rgba(233,196,106,.16)}50%{box-shadow:0 0 0 4px rgba(233,196,106,.30)}}',
    '@keyframes bhDot{0%,80%,100%{transform:translateY(0);opacity:.35}40%{transform:translateY(-3px);opacity:1}}',
    '@keyframes bhChipIn{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:translateY(0)}}',
    '@keyframes bhCardIn{from{opacity:0;transform:translateY(-10px) scale(.99)}to{opacity:1;transform:translateY(0) scale(1)}}',
    '@keyframes bhFadeRow{from{opacity:0;transform:translateY(4px)}to{opacity:1;transform:translateY(0)}}',

    /* --- 3) العناوين الجاهزة --- */
    '.bh-quick{margin:0 0 8px;padding:6px 8px;border:1px solid rgba(233,196,106,.26);background:rgba(0,0,0,.35);border-radius:12px;animation:bhFadeRow .35s ease both}',
    '.bh-quick-head{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:5px;font-size:10.5px;font-weight:800;color:#e9c46a}',
    '.bh-quick-more{display:block;width:100%;text-align:center;font-size:11px;font-weight:800;color:#e9c46a;background:transparent;border:0;cursor:pointer;padding:6px 0 1px}',
    '.bh-quick-more:hover{color:#e9c46a}',
    '.bh-quick-list{display:flex;flex-direction:column;gap:5px;max-height:230px;overflow-y:auto}',
    '.bh-chip{display:block;width:100%;text-align:right;padding:7px 10px;border-radius:9px;background:rgba(255,255,255,.045);border:1px solid rgba(255,255,255,.09);color:#e7e3f0;font-size:11.5px;font-weight:600;line-height:1.45;cursor:pointer;transition:transform .15s ease,border-color .2s ease,background .2s ease;animation:bhChipIn .32s ease both}',
    '.bh-chip:hover{background:rgba(233,196,106,.12);border-color:rgba(233,196,106,.45);transform:translateX(-2px)}',
    '.bh-chip:active{transform:scale(.99)}',
    '#bhTopicsFinal{display:none!important}',

    /* --- 1) مراحل البحث بالاسم --- */
    '.bh-stage-wrap{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin:2px 0 10px;animation:bhFadeRow .3s ease both}',
    '.bh-stage{display:inline-flex;align-items:center;gap:5px;padding:5px 10px;border-radius:999px;font-size:11px;font-weight:700;border:1px solid rgba(255,255,255,.1);color:#8f8aa3;background:rgba(255,255,255,.03);transition:color .3s ease,background .3s ease,border-color .3s ease,box-shadow .3s ease}',
    '.bh-stage .bh-st-ico{font-size:11px;line-height:1}',
    '.bh-stage.done{color:#6ee7b7;border-color:rgba(16,185,129,.4);background:rgba(16,185,129,.1)}',
    '.bh-stage.now{color:#fff;border-color:rgba(233,196,106,.65);background:linear-gradient(135deg,rgba(124,58,237,.6),rgba(76,29,149,.6));animation:bhStagePulse 1.9s ease-in-out infinite}',
    '.bh-typing{display:inline-flex;align-items:center;gap:5px;margin-inline-start:auto;font-size:11px;font-weight:800;color:#c4b5fd}',
    '.bh-typing i{width:4px;height:4px;border-radius:50%;background:#c4b5fd;display:inline-block;animation:bhDot 1.15s infinite ease-in-out}',
    '.bh-typing i:nth-child(2){animation-delay:.15s}',
    '.bh-typing i:nth-child(3){animation-delay:.3s}',
    '@media (max-width:640px){.bh-typing{flex:1 0 100%;margin-inline-start:0}}',

    /* --- 2) كارت البحث الجاهز --- */
    '.bh-ready{margin:0 0 16px;padding:14px 16px;border-radius:20px;animation:bhCardIn .45s cubic-bezier(.2,.8,.2,1) both}',
    '.bh-ready-top{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px}',
    '.bh-ready-sub{font-size:10.5px;color:#8b8698;font-weight:700}',
    '.bh-ready-title{font-size:17px;font-weight:900;line-height:1.5;color:#f4f1fa;margin-bottom:10px;word-break:break-word}',
    '.bh-ready-meta{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px}',
    '.bh-ready-item{display:inline-flex;align-items:center;gap:5px;padding:4px 10px;border-radius:999px;font-size:11px;font-weight:700;color:#cfc9dd;background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.09)}',
    '.bh-ready-item b{color:#e9c46a;font-weight:900}',
    '.bh-ready-actions{display:flex;gap:8px;flex-wrap:wrap}',
    '.bh-ready-btn{flex:1 1 140px;display:inline-flex;align-items:center;justify-content:center;gap:6px;padding:11px 14px;border-radius:14px;font-size:13px;font-weight:800;cursor:pointer;transition:transform .14s ease,filter .2s ease,border-color .2s ease}',
    '.bh-ready-btn:active{transform:scale(.98)}',
    '.bh-ready-btn.bh-pdf{background:linear-gradient(135deg,#b91c1c,#7f1d1d);border:1px solid rgba(248,113,113,.5);color:#fff}',
    '.bh-ready-btn.bh-word{background:linear-gradient(135deg,#1d4ed8,#1e3a8a);border:1px solid rgba(96,165,250,.5);color:#fff}',
    '.bh-ready-btn:hover{filter:brightness(1.08)}'
  ].join('');

  function injectCSS() {
    if (byId('bh-stage-ui-style')) return;
    var st = DOC.createElement('style');
    st.id = 'bh-stage-ui-style';
    st.textContent = CSS;
    (DOC.head || DOC.documentElement).appendChild(st);
  }

  /* ============================================================
     3) الموضوعات الرسمية من الوزارة
     للتوسعة: ضيف مفتاح مادة جديد هنا بنفس الاسم اللي في قايمة المواد،
     والقايمة بتظهر لوحدها لما المستخدم يختار المادة دي.
     ============================================================ */
  var OFFICIAL_TOPICS = {
    'اللغة العربية': [
      'التحول الرقمي والهوية',
      'الذكاء الاصطناعي واللغة',
      'العامية والفصحى في الإعلانات',
      'الأدب وصورة المجتمع المصري',
      'القراءة الناقدة',
      'الخطأ اللغوي والفكر العلمي',
      'البلاغة والخطاب الإعلامي التفاعلي',
      'الحوار والتناظر والتسامح',
      'صورة الوطن في الشعر والنثر',
      'رحلة البطل في الرواية'
    ],
    'البرمجة / علوم الحاسب': [
      'قانون مور وطاقة الخوادم',
      'الحوسبة الطرفية والمدن الذكية',
      'التسلسل الهرمي لتقنيات الذكاء الاصطناعي (AI, ML, DL, GenAI)',
      'المراجعة البشرية وأخطاء الذكاء الاصطناعي',
      'تنوع البيانات والتحيز في الذكاء الاصطناعي التوليدي',
      'آليات التشفير والمصادقة وتأمين الاتصال عبر الإنترنت (HTTPS/TLS)',
      'الصلاحيات الأقل وحماية الملفات المدرسية',
      'عزل الجهاز المصاب وانتشار الفيروس في شبكة المدرسة',
      'الهيكلية ثلاثية الطبقات وآليات الاتصال في تطبيقات الويب',
      'تصميم تجربة المستخدم (UI/UX)'
    ]
  };

  function normSubject(s) {
    return String(s == null ? '' : s)
      .replace(/[\u0640\u064B-\u0652]/g, '')
      .replace(/[أإآٱ]/g, 'ا').replace(/ى/g, 'ي').replace(/ة/g, 'ه')
      .replace(/[\/\\،,.\-]/g, ' ')
      .replace(/\s+/g, '').trim();
  }

  function topicsFor(subject) {
    var want = normSubject(subject);
    if (!want) return [];
    var keys = Object.keys(OFFICIAL_TOPICS);
    var i;
    for (i = 0; i < keys.length; i++) {
      if (normSubject(keys[i]) === want) return OFFICIAL_TOPICS[keys[i]].slice();
    }
    // مطابقة مرنة: «البرمجة» أو «علوم الحاسب» لوحدهم يقربوا للمادة الكاملة
    for (i = 0; i < keys.length; i++) {
      var k = normSubject(keys[i]);
      if (k.indexOf(want) !== -1 || want.indexOf(k) !== -1) return OFFICIAL_TOPICS[keys[i]].slice();
    }
    return [];
  }

  function fallbackTopics(subject) {
    try {
      var map = window.__BH_TOPICS__ || {};
      var list = map[subject];
      if (Array.isArray(list)) return list.slice();
    } catch (e) {}
    return [];
  }

  /* أول عنوان بس ظاهر، والباقي ورا «شوف كل المواضيع» — البلوك ياخد مساحة أقل */
  var QUICK_SHOW = 1;
  var quickOpen = false;
  var quickSubject = null;

  function hideQuick(host) {
    if (host) host.style.display = 'none';
  }

  function buildQuick(host, list, total) {
    var shown = quickOpen ? list : list.slice(0, QUICK_SHOW);
    var chips = shown.map(function (t, i) {
      return '<button type="button" class="bh-chip" data-bh-topic="' + esc(t) + '" style="animation-delay:' + (i * 45) + 'ms">' + esc(t) + '</button>';
    }).join('');
    var toggle = '';
    if (list.length > QUICK_SHOW) {
      toggle = '<button type="button" class="bh-quick-more" data-bh-more="1">المواضيع الاسترشادية (' +
        total + ') ' + (quickOpen ? '▴' : '▾') + '</button>';
    }
    host.innerHTML = '<div class="bh-quick-list">' + chips + '</div>' + toggle;
  }

  /* عناصر المواضيع القديمة (details «10 موضوعات استرشادية» ولوحة bhTopicsFinal)
     بتتشال عشان يفضل عنصر واحد بس بيعمل نفس الوظيفة. بترجع تاني لو مفيش قايمة عندنا. */
  function setLegacyTopicsHidden(hidden) {
    try {
      var listEl = byId('topicsList');
      var details = listEl && listEl.closest ? listEl.closest('details') : null;
      if (details) details.style.display = hidden ? 'none' : '';
    } catch (e) {}
  }

  function currentSubject() {
    var e = byId('rSubject'), v = e && e.value ? String(e.value).trim() : '', b = byId('mrwl-subj-btn');
    if (v) return v;
    if (b && String(b.textContent).trim()) return String(b.textContent).trim();
    var o = e ? e.querySelector('option') : null;
    return o && o.value ? o.value : '';
  }

  function renderQuick() {
    var titleEl = byId('rTitle');
    if (!titleEl) return;
    var subject = currentSubject();
    if (subject !== quickSubject) { quickSubject = subject; quickOpen = false; }

    var list = topicsFor(subject);
    if (!list.length) list = fallbackTopics(subject);
    if (!list.length) list = OFFICIAL_TOPICS['اللغة العربية'].slice();

    var host = byId('bhQuickStart');
    if (!list.length) { hideQuick(host); setLegacyTopicsHidden(true); return; }

    if (!host) {
      host = DOC.createElement('div');
      host.id = 'bhQuickStart';
      host.className = 'bh-quick';
      host.setAttribute('dir', 'rtl');
      if (titleEl.parentNode) titleEl.parentNode.insertBefore(host, titleEl.nextSibling);
      else return;
      host.addEventListener('click', onQuickClick);
    }

    if (String(titleEl.value || '').trim() !== '') { hideQuick(host); setLegacyTopicsHidden(true); return; }

    host.style.display = 'block';
    setLegacyTopicsHidden(true);
    buildQuick(host, list, list.length);
  }

  function onQuickClick(ev) {
    var el = ev.target;
    while (el && el !== this && !el.getAttribute) el = el.parentNode;
    if (!el || el === this) return;

    if (el.getAttribute('data-bh-more')) {
      quickOpen = !quickOpen;
      renderQuick();
      return;
    }
    var topic = el.getAttribute('data-bh-topic');
    if (!topic) return;
    var titleEl = byId('rTitle');
    if (!titleEl) return;
    titleEl.value = topic;
    try { titleEl.dispatchEvent(new Event('input', { bubbles: true })); } catch (e) {}
    try { titleEl.dispatchEvent(new Event('change', { bubbles: true })); } catch (e) {}
    say('تم اختيار العنوان ✓', 'ok', 1600);
    renderQuick();
  }

  /* ============================================================
     1) مراحل البحث بالاسم + مؤشر «بيكتب دلوقتي»
     ============================================================ */
  var STAGES = [
    { label: 'بيدور على المصادر', icon: '🔎' },
    { label: 'بيكتب المقدمة', icon: '✍️' },
    { label: 'بيراجع المراجع', icon: '🔗' },
    { label: 'بيجهز الـPDF', icon: '📄' }
  ];

  /* رسايل المحرك الحقيقية ← المرحلة. الأولى اللي تطابق هي اللي تتحسب. */
  var LOG_RULES = [
    { re: /التحقق من المصادر|إعادة صياغة|مراجعة المراجع/, stage: 2 },
    { re: /جلب مراجع|الهيكل العام|بدء الاتصال/, stage: 0 },
    { re: /اكتملت المهمة|تم استلام النتيجة|حفظها/, stage: 3 },
    { re: /كتابة البحث|المقدمة|الخلاصة|التطبيق العملي|توسيع|اكتمل:/, stage: 1 }
  ];

  function lastMessage(logs) {
    for (var i = logs.length - 1; i >= 0; i--) {
      if (logs[i] && logs[i].message) return String(logs[i].message);
    }
    return '';
  }

  function stageIndex(task, logs) {
    if (!task) return -1;
    if (task.status === 'completed') return STAGES.length;
    var msg = lastMessage(logs || []);
    for (var r = 0; r < LOG_RULES.length; r++) {
      if (LOG_RULES[r].re.test(msg)) return LOG_RULES[r].stage;
    }
    var pct = Number(task.progress || 0);
    if (pct < 20) return 0;
    if (pct < 80) return 1;
    if (pct < 95) return 2;
    return 3;
  }

  function stageHost() {
    var host = byId('bhStages');
    if (host) return host;
    var step = byId('rStep');
    if (!step || !step.parentNode) return null;
    host = DOC.createElement('div');
    host.id = 'bhStages';
    host.className = 'bh-stage-wrap';
    host.setAttribute('dir', 'rtl');
    step.parentNode.insertBefore(host, step);
    return host;
  }

  function typingText(task) {
    if (task.status === 'interrupted') {
      var retryAt = null;
      try { retryAt = JSON.parse(task.checkpoint_data || '{}').retry_at; } catch (e) { retryAt = null; }
      if (retryAt) return '⏸️ مستني الحصة ترجع';
    }
    if (task.status === 'stopping') return '⏹️ بيوقف';
    return '✍️ بيكتب دلوقتي';
  }

  function renderStages(task, logs) {
    var host = stageHost();
    if (!host) return;
    var cur = stageIndex(task, logs);
    var active = ['created', 'running', 'stopping', 'interrupted'].indexOf(task.status) !== -1;

    var html = STAGES.map(function (s, i) {
      var cls = 'bh-stage';
      var mark = s.icon;
      if (i < cur) { cls += ' done'; mark = '✓'; }
      else if (i === cur) { cls += ' now'; }
      return '<span class="' + cls + '"><span class="bh-st-ico">' + mark + '</span>' + esc(s.label) + '</span>';
    }).join('');

    if (active) {
      html += '<span class="bh-typing">' + esc(typingText(task)) + '<i></i><i></i><i></i></span>';
    }
    if (host.innerHTML !== html) host.innerHTML = html;
  }

  /* ============================================================
     2) كارت البحث الجاهز
     ============================================================ */
  function statsOf(d) {
    var st = (d && d.ministry_compliance && d.ministry_compliance.stats) || {};
    var students = Number(st.student_count || 0);
    if (!students) {
      students = (d && d.individual_research && d.individual_research.length) || 0;
    }
    if (!students) students = (d && d.team && d.team.length) || 0;
    return {
      students: students,
      pages: Number(st.estimated_pages || 0),
      words: Number(st.total_words || 0)
    };
  }

  function readyCardHTML(d, taskId) {
    var st = statsOf(d);
    var meta = [];
    if (d.subject) meta.push('<span class="bh-ready-item">📚 <b>' + esc(d.subject) + '</b></span>');
    meta.push('<span class="bh-ready-item">👥 <b>' + esc(st.students) + '</b> طلاب</span>');
    meta.push('<span class="bh-ready-item">📄 <b>' + esc(st.pages) + '</b> صفحة</span>');
    if (st.words) meta.push('<span class="bh-ready-item">📝 <b>' + esc(st.words) + '</b> كلمة</span>');

    return '<div class="bh-ready-top"><span class="badge b-done">✓ البحث جاهز</span>' +
      '<span class="bh-ready-sub">ملخص سريع</span></div>' +
      '<div class="bh-ready-title">' + esc(d.title || 'مشروع بحث') + '</div>' +
      '<div class="bh-ready-meta">' + meta.join('') + '</div>' +
      '<div class="bh-ready-actions">' +
      '<button type="button" class="bh-ready-btn bh-pdf" data-bh-dl="pdf">⬇ تحميل PDF</button>' +
      '<button type="button" class="bh-ready-btn bh-word" data-bh-dl="word">⬇ تحميل Word</button>' +
      '</div>';
  }

  function wireReadyCard(card, taskId) {
    card.addEventListener('click', function (ev) {
      var el = ev.target;
      while (el && el !== card && !el.getAttribute) el = el.parentNode;
      if (!el || el === card) return;
      var kind = el.getAttribute('data-bh-dl');
      if (!kind) return;
      if (kind === 'pdf') {
        if (taskId && callGlobal('dlPDFFromTask', taskId)) return;
        callGlobal('downloadPDFSmart');
      } else {
        if (taskId && callGlobal('dlDocxFromTask', taskId)) return;
        callGlobal('downloadWordSmart');
      }
    });
  }

  function renderReadyMain(d) {
    var wrap = byId('rWrap');
    if (!wrap || !d) return;
    var card = byId('bhReadyCard');
    if (!card) {
      card = DOC.createElement('div');
      card.id = 'bhReadyCard';
      card.className = 'bh-ready glass';
      card.setAttribute('dir', 'rtl');
      wrap.insertBefore(card, wrap.firstChild);
      wireReadyCard(card, null);
    }
    card.innerHTML = readyCardHTML(d);
  }

  function renderReadyHistory(d, taskId) {
    var detail = byId('hDetail');
    if (!detail || !d) return;
    var card = byId('bhReadyCardHist');
    if (!card) {
      card = DOC.createElement('div');
      card.id = 'bhReadyCardHist';
      card.className = 'bh-ready glass';
      card.setAttribute('dir', 'rtl');
      var anchor = byId('hActs');
      if (anchor && anchor.parentNode === detail) detail.insertBefore(card, anchor);
      else detail.appendChild(card);
      wireReadyCard(card, taskId);
    }
    card.innerHTML = readyCardHTML(d, taskId);
  }

  /* ============================================================
     الربط مع دوال الواجهة القائمة (من غير تعديل ملفاتها)
     ============================================================ */
  function hookUpdateResearchUI() {
    if (typeof window.updateResearchUI !== 'function' || window.updateResearchUI.__bhStage) return false;
    var orig = window.updateResearchUI;
    window.updateResearchUI = function (task, logs) {
      var out = orig.apply(this, arguments);
      try { if (task) renderStages(task, logs || []); } catch (e) {}
      return out;
    };
    window.updateResearchUI.__bhStage = true;
    return true;
  }

  function hookRenderResearch() {
    if (typeof window.renderResearch !== 'function' || window.renderResearch.__bhReady) return false;
    var orig = window.renderResearch;
    window.renderResearch = function (d) {
      var out = orig.apply(this, arguments);
      try { renderReadyMain(d); } catch (e) {}
      return out;
    };
    window.renderResearch.__bhReady = true;
    return true;
  }

  function hookViewTask() {
    if (typeof window.viewTask !== 'function' || window.viewTask.__bhReady) return false;
    var orig = window.viewTask;
    window.viewTask = function (id) {
      // rData في app.js معرّفة بـ let، فمش على window — بنقرا الناتج من الـAPI بنفسنا
      try {
        var old = byId('bhReadyCardHist');
        if (old && old.parentNode) old.parentNode.removeChild(old);
      } catch (e) {}
      var out = orig.apply(this, arguments);
      try {
        Promise.resolve(out).then(function () {
          var detail = byId('hDetail');
          if (!detail || detail.classList.contains('hidden')) return;
          fetch('/api/tasks/' + encodeURIComponent(id)).then(function (r) { return r.json(); }).then(function (d) {
            var t = d && d.task;
            if (!t || t.status !== 'completed' || !t.checkpoint_data) return;
            var res = null;
            try { res = JSON.parse(t.checkpoint_data).result; } catch (e) { return; }
            if (res && res.individual_research) renderReadyHistory(res, id);
          }).catch(function () {});
        }).catch(function () {});
      } catch (e) {}
      return out;
    };
    window.viewTask.__bhReady = true;
    return true;
  }

  var tries = 0;
  function init() {
    injectCSS();
    var titleEl = byId('rTitle');
    var subjectEl = byId('rSubject');

    if (titleEl && !titleEl.__bhQuick) {
      titleEl.__bhQuick = true;
      titleEl.addEventListener('input', function () { renderQuick(); });
      titleEl.addEventListener('change', function () { renderQuick(); });
    }
    if (subjectEl && !subjectEl.__bhSubject) {
      subjectEl.__bhSubject = true;
      subjectEl.addEventListener('change', function () { renderQuick(); });
    }
    renderQuick();

    var ok = hookUpdateResearchUI() && hookRenderResearch() && hookViewTask();
    if (!ok && tries < 40) { tries++; setTimeout(init, 300); }
  }

  if (DOC.readyState === 'loading') DOC.addEventListener('DOMContentLoaded', init);
  else init();
})();





