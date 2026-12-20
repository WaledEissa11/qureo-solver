/* BahthLab — لمسات حركة للواجهة فقط.
   ملف مستقل تمامًا: لا يلمس الباك-إند ولا الـPDF ولا الـWord. */
(function () {
  'use strict';
  if (window.__bhUiPolish) return;
  window.__bhUiPolish = true;

  /* reduced-motion check removed */

  var CSS = [
    '@keyframes bhWipeRtl{from{clip-path:inset(0 0 0 100%)}to{clip-path:inset(0 0 0 0)}}',
    '@keyframes bhWipeLtr{from{clip-path:inset(0 100% 0 0)}to{clip-path:inset(0 0 0 0)}}',
    '@keyframes bhUp{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:translateY(0)}}',
    '@keyframes bhIn{from{opacity:0}to{opacity:1}}',
    '@keyframes bhToast{from{transform:translateX(-14px)}to{transform:translateX(0)}}',
    '.bh-wipe{animation:bhWipeRtl var(--bh-d,1s) steps(var(--bh-n,30),end) both}',
    '.bh-wipe-ltr{animation-name:bhWipeLtr}',
    '.bh-in{animation:bhUp .55s cubic-bezier(.2,.8,.2,1) both}',
    '#rWrap.bh-appear,#hDetail.bh-appear{animation:bhUp .4s ease-out both}',
    '#complianceBox .badge{animation:bhIn .3s ease-out both}',
    '#toasts .toast{animation:bhToast .28s ease-out;transition:opacity .25s ease}',
    '#rBar{transition:width .5s ease-out}',
    '.btn,.tabbtn,.langbtn{transition:transform .12s ease,box-shadow .2s ease}',
    '.btn:not(:disabled):active,.tabbtn:active,.langbtn:active{transform:scale(.97)}',
    
  ].join('');

  function injectCSS() {
    if (document.getElementById('bh-ui-polish-style')) return;
    var st = document.createElement('style');
    st.id = 'bh-ui-polish-style';
    st.textContent = CSS;
    (document.head || document.documentElement).appendChild(st);
  }

  /* reduced-motion gate removed — animations always on */

  var AR = /[\u0600-\u06FF]/;

  function reveal(el) {
    if (!el || el.nodeType !== 1 || el.dataset.bhDone === '1') return;
    el.dataset.bhDone = '1';
    var text = (el.textContent || '').trim();
    if (text.length < 4) return;
    var n = Math.max(16, Math.min(70, text.length));
    var dur = Math.min(1.1, 0.35 + text.length * 0.012);
    el.style.setProperty('--bh-n', String(n));
    el.style.setProperty('--bh-d', dur.toFixed(2) + 's');
    if (!AR.test(text)) el.classList.add('bh-wipe-ltr');
    el.classList.add('bh-wipe');
    setTimeout(function () {
      el.classList.remove('bh-wipe', 'bh-wipe-ltr');
    }, dur * 1000 + 80);
  }

  function watchLogs(box) {
    if (!box || box.__bhWatch) return;
    box.__bhWatch = true;
    var count = box.children.length;
    new MutationObserver(function () {
      var kids = box.children, n = kids.length;
      if (n > count) {
        for (var i = Math.max(0, count); i < n; i++) reveal(kids[i]);
      }
      count = n;
    }).observe(box, { childList: true });
  }

  function onShow(el) {
    if (!el || el.__bhShow) return;
    el.__bhShow = true;
    var shown = !el.classList.contains('hidden');
    new MutationObserver(function () {
      var now = !el.classList.contains('hidden');
      if (now && !shown) {
        el.classList.remove('bh-appear');
        void el.offsetWidth;
        el.classList.add('bh-appear');
      }
      shown = now;
    }).observe(el, { attributes: true, attributeFilter: ['class'] });
  }

  /* دخول الكروت من تحت لفوق — واضح ومحسوس */
  function entrance() {
    var box = document.getElementById('v-research');
    if (!box) return;
    var els = box.querySelectorAll('.glass');
    for (var i = 0; i < els.length; i++) {
      (function (el, k) {
        el.classList.remove('bh-in');
        void el.offsetWidth;
        el.style.animationDelay = (k * 70) + 'ms';
        el.classList.add('bh-in');
        setTimeout(function () {
          el.classList.remove('bh-in');
          el.style.animationDelay = '';
        }, 700 + k * 70);
      })(els[i], i);
    }
  }

  function init() {
    injectCSS();
    entrance();
    var vr = document.getElementById('v-research');
    if (vr) {
      var shown = !vr.classList.contains('hidden');
      new MutationObserver(function () {
        var now = !vr.classList.contains('hidden');
        if (now && !shown) entrance();
        shown = now;
      }).observe(vr, { attributes: true, attributeFilter: ['class'] });
    }
    ['rLogs', 'hLogs'].forEach(function (id) {
      watchLogs(document.getElementById(id));
    });
    onShow(document.getElementById('rWrap'));
    onShow(document.getElementById('hDetail'));
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
