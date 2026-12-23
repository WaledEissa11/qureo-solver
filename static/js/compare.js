(function(){
  function esc(s){return String(s||'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
  function btn(){
    var rw=document.getElementById('rWrap');
    var hasResult=!!(rw && !rw.classList.contains('hidden'));
    var existing=document.getElementById('btnCompare');
    if(!hasResult){if(existing)existing.style.display='none';return;}
    if(existing){existing.style.display='';return;}
    var b=document.createElement('button');
    b.id='btnCompare';b.textContent='📊 مقارنة النسخ';
    b.style.cssText='position:fixed;bottom:86px;right:12px;z-index:99999;padding:6px 12px;border-radius:12px;border:1px solid #0ea5e9;background:#082f49;color:#7dd3fc;font-size:13px;font-weight:700;cursor:pointer';
    b.onclick=open;document.body.appendChild(b);
  }
  async function open(){
    var ov=document.getElementById('cmpOv');
    if(!ov){
      ov=document.createElement('div');ov.id='cmpOv';
      ov.style.cssText='position:fixed;inset:0;background:rgba(0,0,0,.75);z-index:999999;display:flex;align-items:center;justify-content:center;padding:12px';
      ov.innerHTML='<div style="max-width:700px;width:100%;max-height:85vh;overflow:auto;background:#0b1220;border:1px solid #334155;border-radius:14px;padding:14px;color:#e2e8f0"><div style="display:flex;justify-content:space-between;margin-bottom:8px"><b>📊 مقارنة النسخ</b><button id="cmpClose" style="background:none;border:0;color:#94a3b8;font-size:20px;cursor:pointer">✕</button></div><div id="cmpBody">جاري التحميل…</div></div>';
      document.body.appendChild(ov);
      document.getElementById('cmpClose').onclick=()=>ov.remove();
      ov.onclick=e=>{if(e.target===ov)ov.remove();};
    }
    var body=document.getElementById('cmpBody');body.innerHTML='جاري التحميل…';
    try{
      var ids=[];
      try{
        // مصدر واحد للدفعة الحالية: features.js بيسجّل ids اللي رجعت من
        // /api/research (نفس اللي بتغذّي شاشة البحث)، وactiveId هو المهمة
        // المعروضة دلوقتي على الشاشة.
        if(window.__bhBatchIds&&window.__bhBatchIds.length)ids=window.__bhBatchIds.slice();
        else if(typeof activeId!=='undefined'&&activeId)ids=[activeId];
      }catch(e){ids=[];}
      if(!Array.isArray(ids)||!ids.length){
        var tr=await fetch('/api/tasks');var td=await tr.json();
        ids=(td.tasks||[]).filter(t=>t.status==='completed').slice(0,5).map(t=>t.id);
      }
      if(!ids.length){body.innerHTML='<div style="color:#fbbf24">مفيش نسخ مكتملة</div>';return;}
      var sr=await fetch('/api/variants/score?ids='+encodeURIComponent(ids.join(',')));
      var sd=await sr.json();var vs=sd.variants||[];
      var h='<div style="display:grid;gap:8px">';
      vs.forEach((v,i)=>{
        var ok=v.status==='completed'&&typeof v.score==='number';
        var best=v.best?' <span style="color:#fbbf24">⭐ الأفضل</span>':'';
        h+='<div style="border:1px solid '+(v.best?'#fbbf24':'#334155')+';border-radius:10px;padding:10px;background:#0f172a">';
        h+='<div style="font-weight:700">نسخة '+(i+1)+best+(ok?' — '+v.score+'/100 ('+v.grade+')':'')+'</div>';
        if(ok){
          h+='<div style="font-size:12px;color:#94a3b8">'+(v.word_count||0)+' كلمة | '+esc(v.title||'')+'</div>';
          if(v.reasons&&v.reasons.length)h+='<div style="font-size:11px;color:#fca5a5">'+v.reasons.map(esc).join(' • ')+'</div>';
          h+='<div style="margin-top:8px;display:flex;gap:6px;flex-wrap:wrap">';
          h+='<button data-use="'+v.task_id+'" style="padding:4px 10px;border-radius:8px;border:1px solid #22c55e;background:#052e16;color:#86efac;font-size:12px;cursor:pointer">استخدم هذه النسخة</button>';
          h+='<button data-minp="'+v.task_id+'" style="padding:4px 10px;border-radius:8px;border:1px solid #f59e0b;background:#1c1917;color:#fcd34d;font-size:12px;cursor:pointer">PDF قالب الوزارة</button>';
          h+='<button data-docx="'+v.task_id+'" style="padding:4px 10px;border-radius:8px;border:1px solid #a855f7;background:#1e1035;color:#e9d5ff;font-size:12px;cursor:pointer">Word</button></div>';
        }else{h+='<div style="color:#f87171;font-size:12px">'+esc(v.error||v.status)+'</div>';}
        h+='</div>';
      });
      h+='</div>';body.innerHTML=h;
      body.querySelectorAll('[data-use]').forEach(b=>{
        b.onclick=async()=>{
          try{
            var id=b.getAttribute('data-use');
            var r=await fetch('/api/tasks/'+id);var d=await r.json();
            var res=JSON.parse(d.task.checkpoint_data).result;
            try{rData=res;activeId=id;}catch(e){}
            if(typeof renderResearch==='function')renderResearch(res);
            ov.remove();
          }catch(e){alert('تعذر عرض النسخة');}
        };
      });
      body.querySelectorAll('[data-minp]').forEach(b=>{b.onclick=()=>window.open('/api/tasks/'+b.getAttribute('data-minp')+'/pdf?template=ministry','_blank');});
      body.querySelectorAll('[data-docx]').forEach(b=>{b.onclick=()=>window.open('/api/tasks/'+b.getAttribute('data-docx')+'/docx','_blank');});
    }catch(e){body.innerHTML='<div style="color:#f87171">خطأ: '+esc(e.message)+'</div>';}
  }
  function init(){btn();setInterval(btn,1500);}
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);else init();
})();
