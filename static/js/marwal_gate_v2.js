(function () {
  'use strict';
  if (window.__marwalGateV2) return;
  window.__marwalGateV2 = true;
  var KEY_USERS = 'mrwl_users_v2';
  var KEY_CURRENT = 'mrwl_current_v2';
  function getUsers() { try { return JSON.parse(localStorage.getItem(KEY_USERS) || '{}'); } catch (e) { return {}; } }
  function setUsers(u) { try { localStorage.setItem(KEY_USERS, JSON.stringify(u)); } catch (e) {} }
  function getCurrent() { try { return localStorage.getItem(KEY_CURRENT) || ''; } catch (e) { return ''; } }
  function setCurrent(n) { try { localStorage.setItem(KEY_CURRENT, n); } catch (e) {} }
  function updateBY(name) {
    window.__BY = name;
    if (typeof window.__setBY === 'function') window.__setBY(name);
  }
  var CSS = [
    '#mrwlWelcome{display:none!important}',
    '#marwal-gate{position:fixed;inset:0;z-index:2147483000;display:flex;align-items:center;justify-content:center;padding:22px 14px;overflow-y:auto;background:radial-gradient(900px 600px at 82% -8%,#2b1656,transparent 62%),radial-gradient(700px 520px at -6% 104%,#17103f,transparent 58%),#090614;font-family:"Segoe UI",Tahoma,"Noto Kufi Arabic",Arial,sans-serif;color:#f4ecff;direction:rtl;-webkit-tap-highlight-color:transparent}',
    '#marwal-gate .mg-card{position:relative;width:100%;max-width:430px;padding:24px 20px 28px;border:1px solid #3d2c78;border-radius:22px;background:rgba(19,13,38,.85);box-shadow:0 26px 70px rgba(0,0,0,.6);animation:mgCardIn .55s cubic-bezier(.2,.9,.3,1) both}',
    '@keyframes mgCardIn{from{opacity:0;transform:translateY(24px) scale(.94)}to{opacity:1;transform:none}}',
    '#marwal-gate .mg-brand{margin:4px 0 22px;text-align:center;font-size:32px;font-weight:800;letter-spacing:2px;background:linear-gradient(90deg,#f6e3a1,#e8b84b 40%,#fff3c4 55%,#d9a63a 75%);-webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent;background-size:200% 100%;animation:mgShine 3.5s linear infinite}',
    '@keyframes mgShine{0%{background-position:200% 0}100%{background-position:-200% 0}}',
    '#marwal-gate h2{margin:8px 0 12px;font-size:21px;text-align:center;line-height:1.5}',
    '#marwal-gate .mg-line{margin:0 0 20px;text-align:center;font-size:16px;color:#efe6ff;line-height:1.6}',
    '#marwal-gate .mg-tag{margin:0 0 14px;text-align:center;font-size:13.5px;line-height:1.75;color:#c9b8f5}',
    '#marwal-gate .mg-note{margin:0 0 20px;text-align:center;font-size:14px;color:#c9b8f5}',
    '#marwal-gate .mg-field{margin-bottom:14px}',
    '#marwal-gate label{display:block;margin-bottom:7px;font-size:13px;color:#c9b8f5;font-weight:600}',
    '#marwal-gate input{width:100%;padding:14px 16px;border:1px solid #4b3690;border-radius:12px;background:rgba(10,6,24,.85);color:#f4ecff;font:inherit;font-size:16px;outline:none;transition:border-color .25s,box-shadow .25s}',
    '#marwal-gate input:focus{border-color:#a855f7;box-shadow:0 0 0 3px rgba(168,85,247,.25)}',
    '#marwal-gate .mg-btn{display:block;width:100%;margin-top:8px;padding:15px 20px;border:0;border-radius:14px;background:linear-gradient(90deg,#7c3aed,#a855f7);color:#fff;font:inherit;font-size:17px;font-weight:700;cursor:pointer;box-shadow:0 10px 26px rgba(124,58,237,.45);transition:transform .15s,box-shadow .2s}',
    '#marwal-gate .mg-btn:active{transform:translateY(1px) scale(.98)}',
    '#marwal-gate .mg-btn:hover{box-shadow:0 14px 36px rgba(124,58,237,.65)}',
    '#marwal-gate .mg-err{margin:10px 0 0;padding:10px 14px;border-radius:10px;background:rgba(220,38,38,.18);border:1px solid rgba(220,38,38,.45);font-size:13px;color:#fca5a5;line-height:1.6}',
    '#marwal-gate [hidden]{display:none!important}'
  ].join('');

  // الاتنين دول كانوا بيتنادوا من غير ما يكونوا متعرّفين أصلًا، فالسكريبت كان
  // بيرمي ReferenceError عند أول سطر في init ويقف. النتيجة: العناصر القديمة
  // بتتشال (فتلمح وتختفي) ومفيش حاجة بتظهر مكانها.
  function injectCSS() {
    if (document.getElementById('marwal-gate-css')) return;
    var st = document.createElement('style');
    st.id = 'marwal-gate-css';
    st.textContent = CSS;
    (document.head || document.documentElement).appendChild(st);
  }

  function showWelcome(name) {
    var old = document.getElementById('marwal-welcome');
    if (old && old.parentNode) old.parentNode.removeChild(old);
    var w = document.createElement('div');
    w.id = 'marwal-welcome';
    w.style.cssText = 'position:fixed;inset:0;z-index:2147482999;display:flex;align-items:center;'
      + 'justify-content:center;background:#090614;color:#f4ecff;font-family:"Segoe UI",Tahoma,'
      + '"Noto Kufi Arabic",Arial,sans-serif;direction:rtl;text-align:center;padding:24px;'
      + 'transition:opacity .4s ease';
    var box = document.createElement('div');
    var hi = document.createElement('div');
    hi.textContent = 'أهلاً';
    hi.style.cssText = 'font-size:15px;color:#c9b8f5;margin-bottom:10px';
    var nm = document.createElement('div');
    nm.textContent = name || '';
    nm.style.cssText = 'font-size:30px;font-weight:800;background:linear-gradient(90deg,#f6e3a1,#e8b84b 40%,#fff3c4 55%,#d9a63a 75%);-webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent';
    box.appendChild(hi);
    box.appendChild(nm);
    w.appendChild(box);
    document.body.appendChild(w);
    setTimeout(function () {
      w.style.opacity = '0';
      setTimeout(function () {
        if (w.parentNode) w.parentNode.removeChild(w);
        // الأنيميشنز بتبدأ مع تحميل الصفحة ووقتها الشاشة دي مغطياها، فالحركة
        // بتخلص من غير ما حد يشوفها. بعد ما الشاشة تتشال بنعيد تشغيلها.
        if (typeof window.__bhRetrigger === 'function') window.__bhRetrigger();
      }, 400);
    }, 2600);
  }

  function showGate() {
    var gate = document.createElement('div');
    gate.id = 'marwal-gate';
    gate.innerHTML = '<div class="mg-card"><div class="mg-brand">MARWAL</div><section id="mg-s1"><p class="mg-tag">استوديو بحث البكالوريا: اكتب عنوان البحث وبيانات فريقك، ونولّد لك مشروع كامل جاهز للتحميل PDF و Word.</p><p class="mg-line">اضغط ستارت للدخول إلى موقعنا</p><button class="mg-btn" id="mg-start" type="button">ستارت</button></section><section id="mg-s2" hidden><h2>ادخل اسمك و كلمة مرور خاصة بك أنت</h2><p class="mg-note">هيظهروا في كل الأبحاث بتاعتك</p><div class="mg-field"><label for="mg-name">الاسم</label><input id="mg-name" type="text" autocomplete="off" /></div><div class="mg-field"><label for="mg-pass">كلمة المرور</label><input id="mg-pass" type="password" autocomplete="off" /></div><p class="mg-err" id="mg-err" hidden></p><button class="mg-btn" id="mg-save" type="button">متابعة</button></section></div>';
    document.body.appendChild(gate);

    document.getElementById('mg-start').addEventListener('click', function () {
      document.getElementById('mg-s1').hidden = true;
      document.getElementById('mg-s2').hidden = false;
      document.getElementById('mg-name').focus();
    });

    document.getElementById('mg-save').addEventListener('click', function () {
      var name = document.getElementById('mg-name').value.trim();
      var pass = document.getElementById('mg-pass').value;
      var err = document.getElementById('mg-err');
      if (!name || !pass) { err.textContent = 'اكتب الاسم وكلمة المرور'; err.hidden = false; return; }
      if (name.length < 2) { err.textContent = 'الاسم لازم يكون حرفين على الأقل'; err.hidden = false; return; }
      var users = getUsers();
      if (users[name] && users[name] !== pass) {
        err.textContent = 'هذا الاسم مسجل بالفعل. اختر اسم آخر أو استخدم كلمة المرور الصحيحة';
        err.hidden = false; return;
      }
      if (!users[name]) { users[name] = pass; setUsers(users); }
      setCurrent(name);
      updateBY(name);
      err.hidden = true;
      gate.style.opacity = '0';
      gate.style.transition = 'opacity .45s ease';
      setTimeout(function () {
        if (gate.parentNode) gate.parentNode.removeChild(gate);
        showWelcome(name);
      }, 450);
    });
  }

  function init() {
    ['mrwl-gate', 'mrwl-wm', 'marwal-gate', 'bhWel', 'mrwlWelcome'].forEach(function (id) {
      var el = document.getElementById(id);
      if (el && el.parentNode) el.parentNode.removeChild(el);
    });
    injectCSS();
    var current = getCurrent();
    if (current) {
      updateBY(current);
      setTimeout(function () { showWelcome(current); }, 350);
    } else {
      showGate();
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    setTimeout(init, 100);
  }
})();
