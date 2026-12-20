(function () {
  'use strict';
  if (window.__bhTransitionsLoaded) return;
  window.__bhTransitionsLoaded = true;
  var CSS = [
    '@keyframes tFadeUp{from{opacity:0;transform:translateY(26px)}to{opacity:1;transform:translateY(0)}}',
    '@keyframes tFadeIn{from{opacity:0}to{opacity:1}}',
    '@keyframes tPop{0%{opacity:0;transform:scale(.65)}60%{opacity:1;transform:scale(1.06)}100%{opacity:1;transform:scale(1)}}',
    '@keyframes tSlideIn{from{opacity:0;transform:translateX(-22px)}to{opacity:1;transform:translateX(0)}}',
    '@keyframes tWipe{from{clip-path:inset(0 0 0 100%)}to{clip-path:inset(0 0 0 0)}}',
    'div[id^="v-"]:not(.hidden),section[id^="v-"]:not(.hidden){animation:tFadeUp .5s cubic-bezier(.22,.85,.32,1) both}',
    '.glass{transition:transform .34s cubic-bezier(.2,.8,.2,1),box-shadow .4s ease,border-color .3s ease}',
    '.glass:hover{transform:translateY(-4px);box-shadow:0 16px 42px -12px rgba(232,184,75,.28),inset 0 0 0 1px rgba(232,184,75,.18)}',
    '.glass.t-enter{animation:tFadeUp .6s cubic-bezier(.22,.85,.32,1) both}',
    'button,.btn,.tabbtn,.langbtn{transition:transform .13s ease,box-shadow .28s ease,background-color .22s ease,border-color .22s ease,color .22s ease}',
    'button:not(:disabled):hover,.btn:not(:disabled):hover,.tabbtn:hover,.langbtn:hover{box-shadow:0 0 0 2px rgba(125,211,252,.3),0 8px 22px -4px rgba(125,211,252,.38)}',
    'button:not(:disabled):active,.btn:not(:disabled):active,.tabbtn:active,.langbtn:active{transform:scale(.94)}',
    'input,textarea,select{transition:box-shadow .28s ease,border-color .28s ease}',
    'input:focus,textarea:focus,select:focus{box-shadow:0 0 0 2px rgba(125,211,252,.45),0 0 22px -4px rgba(125,211,252,.32);border-color:rgba(125,211,252,.6)!important}',
    '#rBar{transition:width .7s cubic-bezier(.35,.9,.15,1)}',
    '.badge{animation:tPop .38s cubic-bezier(.34,1.56,.64,1) both}',
    '#toasts .toast,.toast{animation:tSlideIn .34s cubic-bezier(.22,.85,.32,1) both;transition:opacity .3s ease,transform .3s ease}',
    '#libOverlay,#cmpOv{animation:tFadeIn .26s ease both}',
    '#libOverlay>div,#cmpOv>div{animation:tFadeUp .38s cubic-bezier(.22,.85,.32,1) both}',
    '#rLogs .logline,#hLogs .logline{animation:tFadeUp .38s ease both}',
    '#rLogs .logline.t-type,#hLogs .logline.t-type{animation:tWipe .7s steps(30,end) both}',
    '#variantsPanel{animation:tFadeUp .48s cubic-bezier(.22,.85,.32,1) both}',
    'table tr{transition:background-color .22s ease}',
    'table tr:hover{background-color:rgba(232,184,75,.06)}',
    'body.t-loaded{animation:tFadeIn .45s ease both}'
  ].join('\n');

  function injectCSS() {
    if (document.getElementById('bhTransitionsStyle')) return;
    var st = document.createElement('style');
    st.id = 'bhTransitionsStyle';
    st.textContent = CSS;
    document.head.appendChild(st);
  }

  function staggerCards() {
    var cards = document.querySelectorAll('.glass');
    for (var i = 0; i < cards.length; i++) {
      (function (card, k) {
        if (card.dataset.tStaggered === '1') return;
        card.dataset.tStaggered = '1';
        card.style.animationDelay = (k * 60) + 'ms';
        card.classList.add('t-enter');
        setTimeout(function () { card.classList.remove('t-enter'); card.style.animationDelay = ''; }, 750 + k * 60);
      })(cards[i], i);
    }
  }

  function watchLogs(box) {
    if (!box || box.__tWatch) return;
    box.__tWatch = true;
    var prevCount = box.children.length;
    var mo = new MutationObserver(function () {
      var kids = box.children, n = kids.length;
      if (n > prevCount) {
        for (var i = prevCount; i < n; i++) {
          var el = kids[i];
          if (!el || el.nodeType !== 1) continue;
          el.classList.add('t-type');
          setTimeout(function (e) { return function () { e.classList.remove('t-type'); }; }(el), 850);
        }
      }
      prevCount = n;
    });
    mo.observe(box, { childList: true });
  }

  function hookSetTab() {
    if (typeof window.setTab !== 'function' || window.setTab.__tHooked) return;
    var orig = window.setTab;
    window.setTab = function (tab) {
      var r = orig.apply(this, arguments);
      setTimeout(function () {
        var cands = ['v-' + tab, tab, 'tab-' + tab, 'view-' + tab];
        for (var i = 0; i < cands.length; i++) {
          var el = document.getElementById(cands[i]);
          if (el && !el.classList.contains('hidden')) {
            el.style.animation = 'none'; void el.offsetWidth; el.style.animation = '';
            break;
          }
        }
        staggerCards();
      }, 30);
      return r;
    };
    window.setTab.__tHooked = true;
  }

  function init() {
    injectCSS();
    document.body.classList.add('t-loaded');
    staggerCards();
    if (typeof window.setTab === 'function') hookSetTab();
    else { setTimeout(hookSetTab, 400); setTimeout(hookSetTab, 1200); }
    ['rLogs', 'hLogs'].forEach(function (id) {
      var el = document.getElementById(id);
      if (el) watchLogs(el);
    });
  }

  function retrigger() {
    staggerCards();
    if (typeof window.__bhTypeAll === 'function') window.__bhTypeAll();
    var nodes = document.querySelectorAll('div[id^="v-"]:not(.hidden),section[id^="v-"]:not(.hidden)');
    for (var i = 0; i < nodes.length; i++) {
      var el = nodes[i];
      el.style.animation = 'none';
      void el.offsetWidth;
      el.style.animation = '';
    }
  }
  window.__bhRetrigger = retrigger;

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
