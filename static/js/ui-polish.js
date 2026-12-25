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
    /* لمعة MARWAL على كل العناوين في الموقع — مش العنوان الذهبي بس */
    '@keyframes bhShine{0%{background-position:200% 0}100%{background-position:-200% 0}}',
    /* اللمعة كانت animation لا نهائي على كل عنوان — ده كان بيخلي الموبايل
       يعيد الرسم ٦٠ مرة في الثانية طول الوقت. التدرّج الذهبي نفسه فضل زي
       ما هو، بس من غير الحركة اللانهائية. */
    /* اللمعة الذهبية دي لعناصر الواجهة بس. ورقة البحث (.a4) عناوينها
       لونها الأصلي من style.css (#0f5257)، والقاعدة العامة كانت بتخليها
       ذهبية — ده كان بيغيّر شكل البحث المطبوع. */
    'h1,h2,h3,.gold,.gold-text,#mrwl-brand,.mg-brand{background-image:linear-gradient(90deg,#f6e3a1,#e8b84b 40%,#fff3c4 55%,#d9a63a 75%)!important;background-size:100% 100%!important;-webkit-background-clip:text!important;background-clip:text!important;-webkit-text-fill-color:transparent!important}',
    '.a4 h1,.a4 h2,.a4 h3{background-image:none!important;background-clip:border-box!important;-webkit-background-clip:border-box!important;-webkit-text-fill-color:currentColor!important}',
    '@keyframes bhCaret{0%,49%{opacity:1}50%,100%{opacity:0}}',
    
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
        // السجل بيطلع عشرات السطور ورا بعض؛ clip-path متحرك على كل سطر
        // كان بيكسر السلاسة على الموبايل. fade بسيط أرخص بكتير.
        for (var i = Math.max(0, count); i < n; i++) {
          if (kids[i]) kids[i].classList.add('bh-in');
        }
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

  /* كتابة العنوان حرف حرف كأنه بيتكتب على الكيبورد */
  function typeOut(el) {
    if (!el || el.__bhTyped) return;
    for (var c = 0; c < el.childNodes.length; c++) {
      if (el.childNodes[c].nodeType === 1) return;
    }
    var full = el.textContent || '';
    if (!full.trim() || full.length > 90) return;
    el.__bhTyped = true;
    el.textContent = '';
    var caret = document.createElement('span');
    caret.textContent = '|';
    caret.style.cssText = 'opacity:.7;font-weight:400;animation:bhCaret .85s steps(1) infinite';
    el.appendChild(caret);
    var k = 0;
    var timer = setInterval(function () {
      k++;
      el.textContent = full.slice(0, k);
      el.appendChild(caret);
      if (k >= full.length) {
        clearInterval(timer);
        setTimeout(function () { if (caret.parentNode) caret.parentNode.removeChild(caret); }, 800);
      }
    }, 32);
  }

  function typeHeadings() {
    var list = document.querySelectorAll('h1,h2,h3');
    for (var i = 0; i < list.length; i++) {
      if (list[i].offsetParent === null) continue;
      typeOut(list[i]);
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
    window.__bhTypeAll = typeHeadings;
    if (!document.getElementById('marwal-welcome') && !document.getElementById('marwal-gate')) {
      setTimeout(typeHeadings, 350);
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
