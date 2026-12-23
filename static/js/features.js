// features.js — BahthLab: 5 variants + auto-scoring + ministry PDF + library + SW
(function () {
  'use strict';
  if (window.__bahthlabFeaturesLoaded) return;
  window.__bahthlabFeaturesLoaded = true;

  if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () {
      try { navigator.serviceWorker.register('/sw.js').catch(function(){}); } catch (e) {}
    });
  }

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];
    });
  }
  function toast2(msg, type, ms) {
    try { if (typeof toast === 'function') { toast(msg, type || 'info', ms || 3000); return; } } catch (e) {}
    var d = document.createElement('div');
    d.textContent = msg;
    d.style.cssText = 'position:fixed;bottom:16px;left:16px;background:#111;color:#fff;padding:6px 12px;border-radius:8px;z-index:9999;font-size:13px;border:1px solid #333';
    document.body.appendChild(d);
    setTimeout(function(){ d.remove(); }, ms || 3000);
  }
  async function blobDownload(url, filename) {
    var r = await fetch(url);
    if (!r.ok) throw new Error('HTTP ' + r.status);
    var b = await r.blob();
    var a = document.createElement('a');
    a.href = URL.createObjectURL(b);
    a.download = filename || 'download';
    document.body.appendChild(a);
    a.click();
    setTimeout(function(){ try{URL.revokeObjectURL(a.href);}catch(e){} a.remove(); }, 500);
  }

  var _origFetch = window.fetch ? window.fetch.bind(window) : null;
  if (!_origFetch) return;

  // 1) مولّد اختيار عدد النسخ (1-5)
  function ensureVariantsSelector() {
    if (document.getElementById('rVariants')) return;
    var teamCountEl = document.getElementById('teamCount');
    var wrap = document.createElement('div');
    wrap.style.cssText = 'margin-top:6px;display:flex;align-items:center;gap:8px;font-size:12px;color:#cbd5e1';
    wrap.innerHTML = '<label for="rVariants" style="font-weight:700">عدد النسخ: </label>' +
      '<select id="rVariants" style="background:#0b1220;color:#e2e8f0;border:1px solid #334155;border-radius:8px;padding:4px 8px;font-size:12px">' +
      '<option value="1" selected>1 (الأسرع)</option><option value="2">2</option><option value="3">3</option><option value="4">4</option><option value="5">5 (يستهلك الحصة)</option>' +
      '</select>';
    if (teamCountEl && teamCountEl.parentNode) {
      // تحت صف "عدد الطلاب" بالكامل، مش جواه — كان بيلخبط الصف على الموبايل
      var row = teamCountEl.parentNode;
      if (row.parentNode) row.parentNode.insertBefore(wrap, row.nextSibling);
      else row.insertBefore(wrap, teamCountEl.nextSibling);
    } else {
      var t = document.getElementById('rTitle');
      if (t && t.parentNode) t.parentNode.insertBefore(wrap, t.parentNode.firstChild);
      else document.body.appendChild(wrap);
    }
  }

  // 2) اعتراض fetch لحقن variants والتقاط task_ids
  window.fetch = async function (input, init) {
    var url = (typeof input === 'string') ? input : (input && input.url) || '';
    var method = (init && init.method) || (input && input.method) || 'GET';
    try {
      if (method.toUpperCase() === 'POST' && /\/api\/research(\?|$)/.test(url) && init && typeof init.body === 'string') {
        var sel = document.getElementById('rVariants');
        var v = sel ? parseInt(sel.value, 10) : 1;
        if (!(v >= 1)) v = 1; if (v > 5) v = 5;
        try {
          var obj = JSON.parse(init.body);
          obj.variants = v;
          init = Object.assign({}, init, { body: JSON.stringify(obj) });
        } catch (e) {}
      }
    } catch (e) {}
    var resp = await _origFetch(input, init);
    try {
      if (/\/api\/research(\?|$)/.test(url) && resp && resp.ok) {
        resp.clone().json().then(function (d) {
          if (!d) return;
          // الدفعة الحالية = اللي رجعت من نفس الطلب اللي بيغذّي شاشة البحث
          if (Array.isArray(d.task_ids) && d.task_ids.length) window.__bhBatchIds = d.task_ids.slice();
          else if (d.task_id) window.__bhBatchIds = [d.task_id];
          if (Array.isArray(d.task_ids) && d.task_ids.length > 1) {
            startMultiPoll(d.task_ids);
          }
        }).catch(function(){});
      }
    } catch (e) {}
    return resp;
  };

  // 3) polling متعدد + لوحة المقارنة
  var multiTimer = null;
  function clearMultiPoll() { if (multiTimer) { clearInterval(multiTimer); multiTimer = null; } }

  function panelEl() {
    var p = document.getElementById('variantsPanel');
    if (!p) {
      p = document.createElement('div');
      p.id = 'variantsPanel';
      p.style.cssText = 'margin:12px 0;padding:12px;border:1px solid #334155;border-radius:14px;background:#0b1220;color:#e2e8f0';
      var rWrap = document.getElementById('rWrap');
      if (rWrap && rWrap.parentNode) rWrap.parentNode.insertBefore(p, rWrap);
      else document.body.appendChild(p);
    }
    return p;
  }

  function startMultiPoll(ids) {
    clearMultiPoll();
    var p = panelEl();
    p.innerHTML = '<div style="font-weight:800;margin-bottom:8px">🧪 توليد ' + ids.length + ' نسخ…</div>' +
      '<div id="variantsStatus" style="font-size:12px;color:#94a3b8">' + ids.map(function(id,i){return 'نسخة '+(i+1)+': جاري…';}).join(' | ') + '</div>';

    multiTimer = setInterval(async function () {
      try {
        var states = [];
        for (var i = 0; i < ids.length; i++) {
          var r = await _origFetch('/api/tasks/' + ids[i]);
          var d = await r.json();
          states.push(d.task ? d.task.status : 'unknown');
        }
        var stEl = document.getElementById('variantsStatus');
        if (stEl) stEl.textContent = states.map(function(s,i){return 'نسخة '+(i+1)+': '+s;}).join(' | ');
        var done = states.every(function (s) { return ['completed','failed','stopped','interrupted'].indexOf(s) >= 0; });
        if (done) {
          clearMultiPoll();
          await renderComparison(ids);
        }
      } catch (e) {}
    }, 2500);
  }

  async function renderComparison(ids) {
    var p = panelEl();
    p.innerHTML = '<div style="font-weight:800;margin-bottom:8px">📊 مقارنة النسخ</div><div style="font-size:12px;color:#94a3b8">جاري حساب التقييم…</div>';
    var resp;
    try {
      var r = await _origFetch('/api/variants/score?ids=' + encodeURIComponent(ids.join(',')));
      resp = await r.json();
    } catch (e) {
      p.innerHTML = '<div style="color:#f87171">تعذر جلب التقييم</div>';
      return;
    }
    var vs = resp.variants || [];
    var html = '<div style="font-weight:800;margin-bottom:8px">📊 مقارنة النسخ <span style="font-size:11px;color:#94a3b8">(التقييم محلي — 0 نداء AI)</span></div>';
    html += '<div style="display:grid;grid-template-columns:1fr;gap:10px">';
    vs.forEach(function (v, i) {
      var ok = v.status === 'completed' && typeof v.score === 'number';
      var badge = v.best ? ' <span style="color:#fbbf24;font-weight:800">⭐ الأفضل</span>' : '';
      html += '<div style="border:1px solid ' + (v.best ? '#fbbf24' : '#334155') + ';border-radius:10px;padding:10px;background:#0f172a">';
      html += '<div style="font-weight:700">نسخة ' + (i + 1) + badge + (ok ? ' — النقطة: ' + v.score + '/100 (' + v.grade + ')' : '') + '</div>';
      if (ok) {
        html += '<div style="font-size:12px;color:#94a3b8;margin-top:4px">' + (v.word_count || 0) + ' كلمة | ' + esc(v.title || '') + '</div>';
        if (v.reasons && v.reasons.length) {
          html += '<div style="font-size:11px;color:#fca5a5;margin-top:4px">' + v.reasons.map(esc).join(' • ') + '</div>';
        }
        html += '<div style="margin-top:8px;display:flex;gap:6px;flex-wrap:wrap">';
        html += '<button data-use="' + v.task_id + '" style="padding:4px 10px;border-radius:8px;border:1px solid #22c55e;background:#052e16;color:#86efac;font-size:12px;cursor:pointer">استخدم هذه النسخة</button>';
        html += '<button data-minp="' + v.task_id + '" style="padding:4px 10px;border-radius:8px;border:1px solid #f59e0b;background:#1c1917;color:#fcd34d;font-size:12px;cursor:pointer">PDF قالب الوزارة</button>';
        html += '<button data-docx="' + v.task_id + '" style="padding:4px 10px;border-radius:8px;border:1px solid #a855f7;background:#1e1035;color:#e9d5ff;font-size:12px;cursor:pointer">Word</button>';
        html += '</div>';
      } else {
        html += '<div style="font-size:12px;color:#f87171;margin-top:4px">' + esc(v.error || v.status || 'غير مكتملة') + '</div>';
      }
      html += '</div>';
    });
    html += '</div>';
    p.innerHTML = html;

    p.querySelectorAll('[data-use]').forEach(function (b) {
      b.onclick = async function () {
        try {
          var tid = b.getAttribute('data-use');
          var r = await _origFetch('/api/tasks/' + tid);
          var d = await r.json();
          var res = JSON.parse(d.task.checkpoint_data).result;
          try { rData = res; activeId = tid; } catch (e) {}
          if (typeof renderResearch === 'function') renderResearch(res);
          ensureMinistryBtn(tid);
          toast2('تم عرض النسخة المختارة ✓', 'ok', 2000);
        } catch (e) { toast2('تعذر عرض النسخة', 'err'); }
      };
    });
    p.querySelectorAll('[data-minp]').forEach(function (b) {
      b.onclick = async function () {
        try { await blobDownload('/api/tasks/' + b.getAttribute('data-minp') + '/pdf?template=ministry', 'research_ministry_' + b.getAttribute('data-minp') + '.pdf'); }
        catch (e) { toast2('تعذر تجهيز PDF الوزاري', 'err'); }
      };
    });
    p.querySelectorAll('[data-docx]').forEach(function (b) {
      b.onclick = async function () {
        try { await blobDownload('/api/tasks/' + b.getAttribute('data-docx') + '/docx', 'research_' + b.getAttribute('data-docx') + '.docx'); }
        catch (e) { toast2('تعذر تحميل Word', 'err'); }
      };
    });
  }

  // 4) زر PDF قالب الوزارة للنتيجة الفردية
  var ministryBtnTaskId = null;
  function ensureMinistryBtn(tid) {
    // الزرار بيخدم المهمة اللي على الشاشة — كل نداء بيقرأ activeId الحالي،
    // مش أول مهمة اتفتحت وخلاص.
    var cur = tid || (typeof activeId !== 'undefined' ? activeId : null);
    if (cur) ministryBtnTaskId = cur;
    if (document.getElementById('btnMinistryPdf')) return;
    var rWrap = document.getElementById('rWrap');
    if (!rWrap) return;
    var b = document.createElement('button');
    b.id = 'btnMinistryPdf';
    b.textContent = '📄 PDF قالب الوزارة';
    b.style.cssText = 'margin:8px 0;padding:6px 12px;border-radius:10px;border:1px solid #f59e0b;background:#1c1917;color:#fcd34d;font-size:12px;cursor:pointer';
    b.onclick = async function () {
      var id = (typeof activeId !== 'undefined' && activeId) ? activeId : ministryBtnTaskId;
      if (!id) { toast2('لا توجد مهمة محددة', 'err'); return; }
      try { await blobDownload('/api/tasks/' + id + '/pdf?template=ministry', 'research_ministry_' + id + '.pdf'); }
      catch (e) { toast2('تعذر تجهيز PDF الوزاري', 'err'); }
    };
    rWrap.insertBefore(b, rWrap.firstChild);
  }

  // كل renderResearch بيرسم بحث جديد على الشاشة، فمعرّف المهمة لازم يتزامن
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
    var rWrap = document.getElementById('rWrap');
    if (!rWrap) return;
    if (!rWrap.classList.contains('hidden')) ensureMinistryBtn();
    var obs = new MutationObserver(function () {
      if (!rWrap.classList.contains('hidden')) ensureMinistryBtn();
    });
    obs.observe(rWrap, { attributes: true, attributeFilter: ['class'] });
  }

  // 5) زر المكتبة + modal
  function ensureLibraryBtn() {
    if (document.getElementById('btnLibrary')) return;
    var b = document.createElement('button');
    b.id = 'btnLibrary';
    b.textContent = '📚 المكتبة';
    b.style.cssText = 'position:fixed;bottom:calc(78px + env(safe-area-inset-bottom));left:12px;z-index:9997;padding:10px 14px;border-radius:12px;border:1px solid #7c3aed;background:#1e1b4b;color:#ddd6fe;font-size:13px;font-weight:700;cursor:pointer';
    b.onclick = openLibraryModal;
    document.body.appendChild(b);
  }

  async function openLibraryModal() {
    var overlay = document.getElementById('libOverlay');
    if (!overlay) {
      overlay = document.createElement('div');
      overlay.id = 'libOverlay';
      overlay.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,.78);z-index:9999;display:flex;align-items:center;justify-content:center;padding:12px';
      overlay.innerHTML = '<section id="libBox" role="dialog" aria-modal="true" aria-labelledby="libTitle" tabindex="-1" style="max-width:720px;width:100%;max-height:88vh;overflow:auto;overscroll-behavior:contain;background:#0b1220;border:1px solid #475569;border-radius:18px;padding:16px;color:#e2e8f0;box-shadow:0 24px 80px rgba(0,0,0,.5)"><header style="display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:12px"><b id="libTitle" style="font-size:16px;color:#f8fafc">📚 المكتبة والمهام المكتملة</b><button id="libClose" type="button" aria-label="إغلاق نافذة المكتبة" style="width:44px;height:44px;min-width:44px;border:1px solid #475569;border-radius:12px;background:#172033;color:#f8fafc;font-size:24px;cursor:pointer">✕</button></header><div id="libBody" role="status" aria-live="polite" style="font-size:14px;color:#e2e8f0">جاري تحميل المكتبة…</div></section>';
      document.body.appendChild(overlay);
      var libTrigger = document.getElementById('btnLibrary');
      var closeLibrary = function () {
        overlay.remove();
        document.body.style.overflow = '';
        document.removeEventListener('keydown', onLibraryKeydown);
        if (libTrigger) libTrigger.focus();
      };
      var onLibraryKeydown = function (e) {
        if (e.key === 'Escape') { closeLibrary(); return; }
        if (e.key !== 'Tab') return;
        var focusable = overlay.querySelectorAll('button:not([disabled]),a[href],[tabindex]:not([tabindex="-1"])');
        if (!focusable.length) { e.preventDefault(); return; }
        var first = focusable[0], last = focusable[focusable.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      };
      document.getElementById('libClose').onclick = closeLibrary;
      overlay.addEventListener('click', function (e) { if (e.target === overlay) closeLibrary(); });
      document.addEventListener('keydown', onLibraryKeydown);
      document.body.style.overflow = 'hidden';
      document.getElementById('libClose').focus();
    }
    var body = document.getElementById('libBody');
    body.setAttribute('aria-busy', 'true');
    body.innerHTML = '<div style="display:flex;align-items:center;gap:10px;padding:18px;color:#e2e8f0" role="status"><span aria-hidden="true" style="width:18px;height:18px;border:2px solid #475569;border-top-color:#a78bfa;border-radius:50%;display:inline-block;animation:libSpin .8s linear infinite"></span>جاري تحميل المكتبة…</div>';
    try {
      var results = await Promise.all([_origFetch('/api/library'), _origFetch('/api/tasks')]);
      var lib = await results[0].json();
      var tasksData = await results[1].json();
      var html = '';
      var projs = (lib.projects || []);
      html += '<div style="font-weight:800;margin:6px 0">المكتبة الجاهزة</div>';
      if (!projs.length) {
        html += '<div style="font-size:13px;color:#cbd5e1;margin-bottom:4px">مفيش مشاريع جاهزة لسه</div>';
        html += '<div style="font-size:13px;line-height:1.7;color:#cbd5e1;margin-bottom:8px">لا توجد مشاريع جاهزة في المكتبة حاليًا. ستظهر هنا المشاريع المتاحة فور تجهيزها.</div>';
      } else {
        projs.forEach(function (pr) {
          html += '<div style="border:1px solid #334155;border-radius:10px;padding:8px;margin-bottom:6px">';
          html += '<div style="font-weight:700">' + esc(pr.subject) + ' — ' + esc(pr.topic) + '</div>';
          html += '<div style="margin-top:6px;display:flex;gap:6px;flex-wrap:wrap">';
          (pr.variants || []).forEach(function (vid, i) {
            var m = String(vid).match(/_v(\d+)$/);
            var vnum = m ? m[1] : i;
            html += '<button data-lib-view="' + pr.id + '" data-lib-v="' + vnum + '" style="min-height:44px;padding:10px 12px;border-radius:8px;border:1px solid #22c55e;background:#052e16;color:#bbf7d0;font-size:13px;cursor:pointer">عرض نسخة ' + (i + 1) + '</button>';
            html += '<button data-lib-pdf="' + pr.id + '" data-lib-v="' + vnum + '" style="min-height:44px;padding:10px 12px;border-radius:8px;border:1px solid #f59e0b;background:#1c1917;color:#fde68a;font-size:13px;cursor:pointer">PDF وزاري</button>';
            html += '<button data-lib-docx="' + pr.id + '" data-lib-v="' + vnum + '" style="min-height:44px;padding:10px 12px;border-radius:8px;border:1px solid #a855f7;background:#1e1035;color:#e9d5ff;font-size:13px;cursor:pointer">Word</button>';
          });
          html += '</div></div>';
        });
      }
      var ts = (tasksData.tasks || []).filter(function (t) { return t.status === 'completed'; }).slice(0, 10);
      html += '<div style="font-weight:800;margin:10px 0 6px">آخر المهام المكتملة</div>';
      if (!ts.length) html += '<div style="font-size:12px;color:#64748b">لا توجد</div>';
      ts.forEach(function (t) {
        html += '<div style="display:flex;gap:6px;align-items:center;border:1px solid #334155;border-radius:10px;padding:6px 8px;margin-bottom:6px">';
        html += '<div style="flex:1;font-size:12px">' + esc(t.title || t.id) + '<span style="color:#64748b"> — ' + esc(t.id) + '</span></div>';
        html += '<button data-t-use="' + t.id + '" style="padding:4px 8px;border-radius:8px;border:1px solid #22c55e;background:#052e16;color:#86efac;font-size:12px;cursor:pointer">عرض</button>';
        html += '<button data-t-pdf="' + t.id + '" style="padding:4px 8px;border-radius:8px;border:1px solid #f59e0b;background:#1c1917;color:#fcd34d;font-size:12px;cursor:pointer">PDF وزاري</button>';
        html += '</div>';
      });
      body.innerHTML = html;
      body.removeAttribute('aria-busy');

      body.querySelectorAll('[data-lib-view]').forEach(function (b) {
        b.onclick = async function () {
          try {
            var pid = b.getAttribute('data-lib-view');
            var vnum = b.getAttribute('data-lib-v');
            var r = await _origFetch('/api/library/project/' + pid + '/variant/' + vnum);
            var d = await r.json();
            try { rData = d.result; } catch (e) {}
            if (typeof renderResearch === 'function') renderResearch(d.result);
            overlay.remove();
            toast2('تم عرض نسخة المكتبة ✓', 'ok', 2000);
          } catch (e) { toast2('تعذر عرض نسخة المكتبة', 'err'); }
        };
      });
      body.querySelectorAll('[data-lib-pdf]').forEach(function (b) {
        b.onclick = async function () {
          try { await blobDownload('/api/library/project/' + b.getAttribute('data-lib-pdf') + '/variant/' + b.getAttribute('data-lib-v') + '/pdf?template=ministry', 'library_ministry.pdf'); }
          catch (e) { toast2('تعذر PDF الوزاري', 'err'); }
        };
      });
      body.querySelectorAll('[data-lib-docx]').forEach(function (b) {
        b.onclick = async function () {
          try { await blobDownload('/api/library/project/' + b.getAttribute('data-lib-docx') + '/variant/' + b.getAttribute('data-lib-v') + '/docx', 'library.docx'); }
          catch (e) { toast2('تعذر Word', 'err'); }
        };
      });
      body.querySelectorAll('[data-t-use]').forEach(function (b) {
        b.onclick = async function () {
          try {
            var tid = b.getAttribute('data-t-use');
            var r = await _origFetch('/api/tasks/' + tid);
            var d = await r.json();
            var res = JSON.parse(d.task.checkpoint_data).result;
            try { rData = res; activeId = tid; } catch (e) {}
            if (typeof renderResearch === 'function') renderResearch(res);
            ensureMinistryBtn(tid);
            overlay.remove();
          } catch (e) { toast2('تعذر العرض', 'err'); }
        };
      });
      body.querySelectorAll('[data-t-pdf]').forEach(function (b) {
        b.onclick = async function () {
          try { await blobDownload('/api/tasks/' + b.getAttribute('data-t-pdf') + '/pdf?template=ministry', 'research_ministry.pdf'); }
          catch (e) { toast2('تعذر PDF وزاري', 'err'); }
        };
      });
    } catch (e) {
      body.removeAttribute('aria-busy');
      body.innerHTML = '<div role="alert" style="color:#fecaca;background:#450a0a;border:1px solid #7f1d1d;border-radius:10px;padding:14px;font-size:13px">تعذر تحميل المكتبة الآن. تحقق من الاتصال وحاول مرة أخرى.</div>';
    }
  }

  function init() {
    ensureVariantsSelector();
    ensureLibraryBtn();
    observeResults();
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
  setInterval(function () {
    ensureVariantsSelector();
    ensureLibraryBtn();
  }, 2000);
})();
