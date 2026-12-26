/* BahthLab — واجهة الاستخدام: التابات، استوديو البحث، السجل، الإحصائيات، الإعدادات.
   كل الدوال هنا عامة (global) لأن أزرار الـHTML بتناديها بـonclick. */

const $=id=>document.getElementById(id);
const esc=s=>String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const SM={created:['b-mute','جديد'],running:['b-run','قيد التنفيذ'],stopping:['b-warn','جاري الإيقاف'],stopped:['b-warn','متوقف'],completed:['b-done','مكتمل'],failed:['b-fail','فشل'],interrupted:['b-warn','منقطع']};
let BYNAME=String(window.__BY||'').trim();window.__setBY=function(n){BYNAME=String(n||'').trim();window.__BY=BYNAME;};const badge=(s,by)=>{const m=SM[s]||['b-mute',s||'—'];const who=String(by||'').trim();return '<span class="badge '+m[0]+'">'+m[1]+'</span>'+(who?' <span style="font-size:10px;color:#94a3b8;font-weight:600">by: '+esc(who)+'</span>':'');};
const isActive=s=>['created','running','stopping','interrupted'].includes(s);
const relTime=iso=>{if(!iso)return '';const d=new Date(iso),df=Math.floor((Date.now()-d)/1000);if(df<60)return 'الآن';if(df<3600)return 'منذ '+Math.floor(df/60)+' د';if(df<86400)return 'منذ '+Math.floor(df/3600)+' س';return 'منذ '+Math.floor(df/86400)+' ي';};
function toast(msg,type='info',ms=3500){const box=$('toasts');if(!box)return;const el=document.createElement('div');el.className='toast '+type;el.textContent=msg;box.appendChild(el);setTimeout(()=>{el.style.opacity='0';setTimeout(()=>el.remove(),300);},ms);}
let mode='express',lang='العربية',pollIv=null,activeId=null,rData=null,hTasks=[];
function setTab(t){['research','history','stats','settings'].forEach(k=>{$('v-'+k).classList.toggle('hidden',k!==t);document.querySelectorAll('[data-tab="'+k+'"]').forEach(b=>b.classList.toggle('on',k===t));});if(t==='history')loadHistory();if(t==='stats')loadStats();if(t==='settings')loadSettings();window.scrollTo(0,0);}
function setMode(m){mode=m;$('m-express').classList.toggle('on',m==='express');$('m-guided').classList.toggle('on',m==='guided');}
function autoLangForSubject(v){try{if(String(v||"").indexOf("الإنجليزية")<0)return;var b=[].slice.call(document.querySelectorAll(".langbtn")).filter(function(x){return /English/.test(x.textContent);})[0];if(b)setLang("English",b);}catch(e){}}
function setLang(l,b){lang=l;document.querySelectorAll('.langbtn').forEach(x=>x.classList.remove('on'));b.classList.add('on');}
function updateTeamCount(){const names=$('rTeam').value.split(/[,\n،;]+/).map(s=>s.trim()).filter(Boolean);const el=$('teamCount');el.innerHTML='<span dir="ltr">'+names.length+'</span> من 4-5 طلاب';el.className='text-sm font-bold '+((names.length>=4&&names.length<=5)?'text-green-400':names.length>5?'text-red-400':'text-amber-400');}
$('rTeam').addEventListener('input',updateTeamCount);
let _topicsAll=[];let _topicsOpen=false;
function _renderTopics(){const box=$('topicsList');if(!box)return;const list=_topicsAll;if(!list.length){box.innerHTML='<div class="text-xs text-gray-300 py-2" role="status">لا توجد موضوعات مقترحة لهذه المادة حاليًا. يمكنك كتابة عنوان البحث بنفسك.</div>';return;}const shown=_topicsOpen?list:list.slice(0,4);box.innerHTML=shown.map(t=>'<button type="button" onclick="pickTopic(this)" data-topic="'+esc(t)+'" class="block w-full min-h-11 text-right text-sm text-gray-200 hover:text-white hover:bg-white/10 rounded-lg px-3 py-2.5 border border-white/10">'+esc(t)+'</button>').join('');if(list.length>4){box.innerHTML+='<button type="button" onclick="toggleTopics()" class="w-full min-h-11 text-center text-sm font-bold text-purple-200 hover:text-white py-2.5 rounded-lg hover:bg-white/10">'+(_topicsOpen?'عرض أقل ▴':'عرض '+list.length+' موضوعًا ▾')+'</button>';}}
function toggleTopics(){_topicsOpen=!_topicsOpen;_renderTopics();}
async function loadTopics(){try{const r=await fetch('/api/research/topics?subject='+encodeURIComponent($('rSubject').value));const d=await r.json();_topicsAll=d.topics||[];_topicsOpen=false;_renderTopics();}catch(e){$('topicsList').innerHTML='<div class="text-[11px] text-red-300 py-1">تعذر تحميل الموضوعات — حدّث الصفحة</div>';}}
function pickTopic(b){$('rTitle').value=b.dataset.topic;toast('تم اختيار الموضوع','ok',1500);}
let pollErrors=0;
function showError(msg){const b=$('rErrBox');if(!b)return;$('rErrText').textContent=msg||'حصل خطأ غير متوقع';b.classList.remove('hidden');}
function hideError(){const b=$('rErrBox');if(b)b.classList.add('hidden');}
function retryResearch(){hideError();pollErrors=0;startResearch();}
function validateForm(){const title=$('rTitle').value.trim();if(!title)return{msg:'اكتب عنوان البحث',focus:'rTitle'};if(title.length>300)return{msg:'عنوان البحث طويل جدًا — الحد 300 حرف',focus:'rTitle'};const names=$('rTeam').value.split(/[,\n،;]+/).map(s=>s.trim()).filter(Boolean);if(names.length<1)return{msg:'أدخل اسم واحد على الأقل',focus:'rTeam'};if(names.length>5)return{msg:'الحد الأقصى 5 طلاب في الفريق؛ لم يتم حذف أي اسم',focus:'rTeam'};for(const n of names){if(n.length>60)return{msg:'اسم طويل جدًا — الحد 60 حرف للاسم الواحد',focus:'rTeam'};if(!/\p{L}/u.test(n))return{msg:'اسم غير صالح: «'+n+'» — لازم يحتوي على حروف',focus:'rTeam'};}const seen={};for(const n of names){const k=n.replace(/\s+/g,' ').toLowerCase();seen[k]=(seen[k]||0)+1;}for(const n of names){if(seen[n.replace(/\s+/g,' ').toLowerCase()]>1)return{msg:'في اسم متكرر في الفريق: «'+n+'»',focus:'rTeam'};}if($('rSub').value.length>2000)return{msg:'الأسئلة الفرعية طويلة جدًا — الحد 2000 حرف',focus:'rSub'};return null;}
function setGenBusy(b){const btn=$('genBtn');btn.disabled=!!b;btn.innerHTML=b?'<span class="spinner"></span> جاري التوليد...':'⚡ توليد المشروع الآن';}
function updateResearchUI(task,logs){const pct=Math.max(0,Math.min(100,Number(task.progress||0)));$('rBar').style.width=pct+'%';$('rPct').textContent=pct+'%';const m=SM[task.status]||['b-mute',task.status];$('rStatusBadge').className='badge '+m[0];$('rStatusBadge').textContent=m[1];const last=logs.length?logs[logs.length-1].message:'';$('rStep').textContent=last||'...';const box=$('rLogs');box.innerHTML=logs.slice(-60).map(l=>{const t=l.created_at?new Date(l.created_at).toLocaleTimeString('en-GB',{hour12:false}):'';return '<div class="logline"><span style="color:#64748b">['+t+']</span> '+esc(l.message)+'</div>';}).join('')||'<div class="logline text-gray-600">&gt; ...</div>';box.scrollTop=box.scrollHeight;$('rStopBtn').classList.toggle('hidden',!isActive(task.status));const _canRes=!!activeId&&(task.status==='interrupted'||task.status==='stopped');if($('rResumeBtn'))$('rResumeBtn').classList.toggle('hidden',!_canRes);if(_canRes&&task.error&&$('rStep'))$('rStep').textContent=task.error;}
function startPollResearch(id){activeId=id;if(pollIv)clearInterval(pollIv);pollIv=setInterval(async()=>{if(!pollIv)return;try{const r=await fetch('/api/tasks/'+id);if(r.status===404){clearInterval(pollIv);pollIv=null;setGenBusy(false);toast('المهمة غير موجودة','err');return;}const d=await r.json();if(!pollIv)return;const task=d.task,logs=d.logs||[];pollErrors=0;updateResearchUI(task,logs);if(task.status==='completed'){clearInterval(pollIv);pollIv=null;setGenBusy(false);activeId=null;try{const res=JSON.parse(task.checkpoint_data).result;activeId=id;renderResearch(res);}catch(e){toast('تعذر قراءة الناتج','err');}try{localStorage.removeItem('active_task');}catch(e){}toast('تم توليد المشروع بنجاح ✓','ok');}else if(task.status==='failed'){clearInterval(pollIv);pollIv=null;setGenBusy(false);activeId=null;showError('فشل التوليد: '+(task.error||'خطأ'));toast('فشل التوليد: '+(task.error||'خطأ'),'err',5000);}else if(task.status==='stopped'||task.status==='interrupted'){let waiting=false;try{const cp=JSON.parse(task.checkpoint_data||'{}');waiting=(task.status==='interrupted')&&!!cp.retry_at;}catch(e){waiting=false;}if(waiting){if($('rStep'))$('rStep').textContent='الحصة المجانية خلصت — البحث محفوظ وهيكمّل لوحده…';}else{clearInterval(pollIv);pollIv=null;setGenBusy(false);activeId=id;if(task.status==='interrupted'&&$('rStep')){$('rStep').innerHTML='المهمة متوقفة. <button onclick=\'resumeTaskMain("'+id+'") \' style="background:#16a34a;color:#fff;padding:4px 12px;border-radius:8px;border:0;cursor:pointer;font-weight:700;margin-right:6px">▶ استئناف</button>';toast('المهمة متوقفة — اضغط استئناف للمتابعة','info',4000);}else{toast('تم إيقاف المهمة','info');if($('rStep'))$('rStep').textContent='تم إيقاف المهمة.';}}}}catch(e){pollErrors++;if(pollErrors>=2)$('rStep').textContent='انقطع الاتصال بالسيرفر — بحاول تلقائيًا…';}},1500);}
function resetResearchIdle(msg){
  try{setGenBusy(false);}catch(e){}
  const b=$('rStatusBadge');if(b){b.className='badge b-mute';b.textContent='جاهز';}
  const sb=$('rStopBtn');if(sb)sb.classList.add('hidden');
  const lg=$('rLogs');if(lg)lg.innerHTML='<div class="logline text-red-300">&gt; تعذر بدء التوليد.</div>';
  if(msg)showError(msg);
}
async function startResearch(){const bad=validateForm();if(bad){toast(bad.msg,'err');if(bad.focus&&$(bad.focus))$(bad.focus).focus();return;}const title=$('rTitle').value.trim();const teamRaw=$('rTeam').value.trim();const names=teamRaw.split(/[,\n،;]+/).map(s=>s.trim()).filter(Boolean);
if(names.length>5){toast('الحد الأقصى 5 طلاب في الفريق؛ لم يتم حذف أي اسم','err');if($('rTeam'))$('rTeam').focus();return;}if(names.length<4&&!confirm('المواصفات المعلنة للوزارة بتقول الفريق من 4 إلى 5 طلاب.\nانت اخترت '+names.length+' طالب.\nتحب تكمل زي ما هو؟')){return;}hideError();pollErrors=0;saveDraft();setGenBusy(true);$('rWrap').classList.add('hidden');$('rLogs').innerHTML='<div class="logline text-gray-600">&gt; إرسال البيانات...</div>';$('rBar').style.width='0%';$('rPct').textContent='0%';$('rStatusBadge').className='badge b-run';$('rStatusBadge').textContent='قيد التنفيذ';$('rStopBtn').classList.remove('hidden');try{const r=await fetch('/api/research',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({title,sub_questions:$('rSub').value.trim(),subject:$('rSubject').value,output_language:lang,team:teamRaw,mode,practical_data:($('rPractical')?$('rPractical').value.trim():''),by:(window.__BY||'')})});const d=await r.json().catch(()=>({}));if(!r.ok||!d.success){const em=d.error||('تعذر بدء المهمة'+(r.ok?'':' — كود '+r.status));resetResearchIdle(em);toast(em,'err');return;}localStorage.setItem('active_task',JSON.stringify({id:d.task_id,ts:Date.now()}));startPollResearch(d.task_id);}catch(e){resetResearchIdle('تعذر الاتصال بالسيرفر — جرّب تاني');toast('تعذر الاتصال بالسيرفر','err');}}
async function resumeTaskMain(id){try{const r=await fetch('/api/tasks/'+id+'/resume',{method:'POST'});const d=await r.json().catch(()=>({}));if(!r.ok){toast(d.message||'تعذر الاستئناف','err',4000);return;}toast('تم استئناف المهمة','ok',2000);setGenBusy(true);startPollResearch(id);}catch(e){toast('تعذر الاستئناف','err');}}
async function resumeResearch(){if(!activeId)return;await resumeTaskMain(activeId);}
async function resumeTask(id){try{const r=await fetch('/api/tasks/'+id+'/resume',{method:'POST'});const d=await r.json().catch(()=>({}));if(!r.ok){toast(d.message||'تعذر الاستئناف','err',4000);return;}toast('تم استئناف المهمة','ok',2000);if(typeof loadHistory==='function')loadHistory();viewTask(id);}catch(e){toast('تعذر الاستئناف','err');}}
async function stopResearch(){if(!activeId)return;try{await fetch('/api/tasks/'+activeId+'/stop',{method:'POST'});toast('تم إرسال طلب الإيقاف','info',2000);}catch(e){toast('تعذر الإيقاف','err');}}
function renderPaper(d){const pages=[];const cover=d.cover||{};const team=(cover.team||[]).map(x=>'<div>• '+esc(x)+'</div>').join('');
pages.push('<div class="a4" style="text-align:center;padding-top:40px"><div style="color:#0f5257;font-weight:800;font-size:15px">'+esc(cover.ministry||'وزارة التربية والتعليم والتعليم الفني')+'</div><div style="color:#475569;font-size:13px;margin-top:4px">'+esc(cover.directorate||'')+'</div><div style="color:#334155;font-size:13.5px;margin-top:6px">'+esc(cover.grade||'الصف الثاني الثانوي - نظام البكالوريا')+'</div><div style="color:#64748b;font-size:12.5px">العام الدراسي: '+esc(cover.academic_year||'2026 / 2027')+'</div><div style="margin:32px auto;max-width:520px;padding:24px;border:2px solid #0f5257;border-radius:14px;background:#f8fafc"><div style="color:#0f5257;font-weight:700;font-size:13.5px;margin-bottom:8px">مادة: '+esc(d.subject||'')+'</div><h1 style="font-size:24px;font-weight:900;line-height:1.5;color:#0f172a">'+esc(d.title||'')+'</h1></div><div style="font-weight:800;color:#0f5257;font-size:14px;margin-bottom:8px">فريق البحث</div><div style="font-size:13.5px;line-height:1.95;color:#1e293b;display:inline-block;text-align:right">'+team+'</div>'+(cover.supervisor?'<div style="margin-top:30px;font-size:12.5px;color:#64748b">'+esc(cover.supervisor)+'</div>':'')+'</div>');
pages.push('<div class="a4"><h2>فهرس البحث</h2><ol style="padding-right:22px;line-height:2.1;font-size:14px">'+(d.index||[]).map(i=>'<li>'+esc(i)+'</li>').join('')+'</ol></div>');
pages.push('<div class="a4"><h2>المقدمة المشتركة</h2><p>'+esc(d.introduction||'').replace(/\n/g,'<br>')+'</p></div>');
(d.individual_research||[]).forEach((s,i)=>{const pts=(s.key_points&&s.key_points.length)?'<div style="background:#f8fafc;border:1px solid #cbd5e1;border-radius:8px;padding:10px 12px;margin-top:10px"><b style="color:#0f5257;font-size:13.5px">أهم النقاط:</b><ul style="list-style:disc;padding-right:20px;margin-top:6px;font-size:13.5px;line-height:1.8">'+s.key_points.map(k=>'<li>'+esc(k)+'</li>').join('')+'</ul></div>':'';pages.push('<div class="a4"><div style="font-size:12px;color:#64748b;display:flex;justify-content:space-between;border-bottom:1px dashed #cbd5e1;padding-bottom:6px;margin-bottom:12px"><span>مشروع بكالوريا — '+esc(d.subject||'')+'</span><span>بحث فردي '+(i+1)+' من '+(d.individual_research||[]).length+'</span></div><h2>'+(i+1)+'. '+esc(s.heading||s.question||'')+'</h2><div style="background:#f0fdfa;border-right:4px solid #0f5257;padding:8px 12px;margin:8px 0 12px;font-size:13px;border-radius:6px"><b>الطالب:</b> '+esc(s.student_name||'')+'<br><b>السؤال الفرعي:</b> '+esc(s.question||'')+(s.role?'<br><b>الدور:</b> '+esc(s.role):'')+(s.executed_part?'<br><b>الجزء المنفذ:</b> '+esc(s.executed_part):'')+'</div>'+(s.paragraphs||[]).map(p=>'<p>'+esc(p).replace(/\n/g,'<br>')+'</p>').join('')+pts+'<div style="font-size:11.5px;color:#64748b;margin-top:8px">عدد كلمات البحث الفردي: '+esc(s.word_count||0)+'</div></div>');});
if(d.practical_application){pages.push('<div class="a4"><h2>التطبيق العملي</h2><p>'+esc(d.practical_application).replace(/\n/g,'<br>')+'</p></div>');}
    pages.push('<div class="a4"><h2>الخلاصة والنتائج والتوصيات</h2><p>'+esc(d.conclusion||'').replace(/\n/g,'<br>')+'</p></div>');
const rf=d.reference_flags||[];const rv=rf.filter(f=>f==='verified').length;const rn=rf.length-rv;const refNote=rf.length?('<div style="background:#f8fafc;border:1px solid #cbd5e1;border-radius:8px;padding:8px 12px;margin-bottom:10px;font-size:12.5px;color:#475569">مراجع اتفتحت واتطابق عنوانها: '+rv+' • محتاجة مراجعة: '+rn+'</div>'):'';
pages.push('<div class="a4"><h2>المراجع والمصادر</h2>'+refNote+'<ol style="padding-right:22px;font-size:13.5px;line-height:2">'+(d.references||[]).map((r,ri)=>'<li>'+esc(r)+(rf[ri]==='needs_check'?' <span style="color:#b45309;font-size:12px">(محتاج مراجعة)</span>':'')+'</li>').join('')+'</ol><div style="margin-top:18px;padding:12px 14px;background:#fffbeb;border:1px solid #f59e0b;border-radius:10px;font-size:12.5px;line-height:1.8"><b style="color:#b45309">إقرار استخدام أدوات الذكاء الاصطناعي:</b><br>'+esc(d.ai_disclosure||'')+'</div></div>');
return pages.join('');}
function renderResearch(d){rData=d;$('rWrap').classList.remove('hidden');const mc=d.ministry_compliance||{ok:false,stats:{}};const st=mc.stats||{};const chips=[];chips.push('<span class="badge '+(st.total_words>=3000&&st.total_words<=5000?'b-done':'b-warn')+'">📝 '+(st.total_words||0)+' كلمة</span>');chips.push('<span class="badge '+(st.estimated_pages>=15&&st.estimated_pages<=16?'b-done':'b-warn')+'">📄 '+(st.estimated_pages||0)+' صفحة</span>');chips.push('<span class="badge '+(st.student_count>=2&&st.student_count<=6?'b-done':'b-warn')+'">👥 '+(st.student_count||0)+' طلاب</span>');chips.push('<span class="badge '+(st.references>=3?'b-done':'b-warn')+'">📚 '+(st.references||0)+' مراجع</span>');const rc=d.reference_check;if(rc&&rc.mode==='checked'){chips.push('<span class="badge '+(rc.content_verified>=3?'b-done':'b-warn')+'">🔗 '+(rc.content_verified||0)+' مرجع متحقق آليًا');}const sc=d.spec_check;if(sc){chips.push('<span class="badge '+(sc.failed===0?'b-done':'b-warn')+'">📋 المواصفات: '+(sc.passed||0)+'/'+((sc.passed||0)+(sc.failed||0))+' بند</span>');}chips.push('<span class="badge '+(mc.ok?'b-done':'b-warn')+'">'+(mc.ok?'✓ اجتاز الفحوصات الآلية المحددة':'⚠ يحتاج مراجعة')+'</span>');if(st.practical_words!==undefined){chips.push('<span class="badge '+(st.practical_words>=150?'b-done':'b-warn')+'">🎯 تطبيق: '+(st.practical_words||0)+' كلمة</span>');}$('complianceBox').innerHTML=chips.join('');$('rMeta').textContent=(d.warnings&&d.warnings.length)?('⚠ '+d.warnings.join(' • ')):'لا توجد تحذيرات';$('printArea').innerHTML=renderPaper(d);$('rWrap').scrollIntoView({behavior:'smooth'});}
function _saveBlob(blob,name){const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=name;a.rel='noopener';a.style.display='none';document.body.appendChild(a);a.click();setTimeout(function(){try{a.remove();}catch(e){}URL.revokeObjectURL(url);},20000);}
function _fetchWithTimeout(url,ms){const c=new AbortController();const t=setTimeout(function(){c.abort();},ms||90000);return fetch(url,{signal:c.signal}).finally(function(){clearTimeout(t);});}

function _fallbackCopy(txt){var ta=document.createElement('textarea');ta.value=txt;ta.style.position='fixed';ta.style.opacity='0';document.body.appendChild(ta);ta.select();try{document.execCommand('copy');toast('اتنسخ ✓','ok',1800);}catch(e){toast('تعذر النسخ','err');}ta.remove();}
function copyResearch(){if(!rData)return toast('لا يوجد مشروع','err');var d=rData,p=[];
if(d.title)p.push(d.title);if(d.subject)p.push('المادة: '+d.subject);
var _team=(d.cover&&d.cover.team)||d.team||[];if(_team.length)p.push('فريق البحث: '+_team.join('، '));
if(d.introduction)p.push('\nالمقدمة المشتركة\n'+d.introduction);
(d.individual_research||[]).forEach(function(s,i){var body=[];if(s.student_name)body.push('الطالب: '+s.student_name);if(s.question)body.push('السؤال الفرعي: '+s.question);var paras=(s.paragraphs&&s.paragraphs.length)?s.paragraphs:(s.content?[s.content]:[]);paras.forEach(function(x){if(x&&String(x).trim())body.push(String(x));});var kps=s.key_points||[];if(kps.length){body.push('النقاط الأساسية:');kps.forEach(function(k){body.push('• '+String(k));});}p.push('\n'+(s.heading||('المحور '+(i+1)))+'\n'+body.join('\n'));});
if(d.practical_application)p.push('\nالتطبيق العملي\n'+d.practical_application);
if(d.conclusion)p.push('\nالخلاصة والنتائج والتوصيات\n'+d.conclusion);
if((d.references||[]).length)p.push('\nالمراجع\n'+d.references.map(function(r,i){return (i+1)+'. '+r;}).join('\n'));
var txt=p.join('\n');
if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(txt).then(function(){toast('اتنسخ ✓ — الصقه في Word','ok',2000);}).catch(function(){_fallbackCopy(txt);});}
else _fallbackCopy(txt);}
function _pdfName(){return 'مشروع_بحث_'+((rData&&rData.subject||'بكالوريا').replace(/\s+/g,'_'))+'.pdf';}
var GATE_BLOCKED_MSG='الملف لسه بيتجهز، جرّب تاني بعد شوية.';
/* 'ok' | 'blocked' | 'failed' — البوابة لما تمنع الورقة مش فشل شبكة،
   فالفرق بينهم هو اللي بيمنع الـfallback من إنه يسلّم ورقة ممنوعة. */
async function _serverPDF(tid){try{const r=await _fetchWithTimeout('/api/tasks/'+tid+'/pdf',90000);if(r.status===503)return 'blocked';if(!r.ok)return 'failed';const b=await r.blob();if(b.size<800)return 'failed';_saveBlob(b,_pdfName());return 'ok';}catch(e){return 'failed';}}
async function dlPDF(){if(!rData)return toast('لا يوجد مشروع','err');var st=activeId?await _serverPDF(activeId):'failed';if(st==='ok'){toast('تم تجهيز PDF ✓','ok',2000);return;}if(st==='blocked'){toast(GATE_BLOCKED_MSG,'info',4000);return;}toast('جاري تجهيز PDF...','info',2000);html2pdf().set({margin:6,filename:_pdfName(),html2canvas:{scale:2,useCORS:true},jsPDF:{unit:'mm',format:'a4',orientation:'portrait'}}).from($('printArea')).save();}
async function dlDocx(){if(!activeId)return toast('لا يوجد مشروع','err');try{toast('جاري تجهيز Word...','info',1500);const r=await _fetchWithTimeout('/api/tasks/'+activeId+'/docx',90000);if(r.status===503){toast(GATE_BLOCKED_MSG,'info',4000);return;}if(!r.ok){toast('تعذر تحميل Word','err');return;}const blob=await r.blob();_saveBlob(blob,'مشروع_بحث_'+((rData&&rData.subject)||'بكالوريا')+'.docx');}catch(e){toast('تعذر التحميل','err');}}
/* أزرار لوحة التحميل في الـHTML بتنادي الأسماء دي */
function downloadPDFSmart(){ dlPDF(); }
function downloadWordSmart(){ dlDocx(); }

async function dlPPT(){if(!rData)return toast('لا يوجد مشروع','err');try{const p=new PptxGenJS();p.rtlMode=true;const cover=p.addSlide();cover.background={color:'0F5257'};cover.addText(rData.title||'مشروع بحث',{x:0.5,y:1.7,w:9,h:1.3,fontSize:28,bold:true,color:'FFFFFF',align:'center'});cover.addText('المادة: '+(rData.subject||'')+' — الصف الثاني الثانوي',{x:0.5,y:3.2,w:9,h:0.8,fontSize:17,color:'E2E8F0',align:'center'});let slides=rData.slides||[];if(!slides.length){slides=[{slide_title:'أقسام المشروع',bullets:(rData.individual_research||[]).map(s=>s.heading||s.question||'').filter(Boolean).slice(0,6)}];if(rData.conclusion)slides.push({slide_title:'الخلاصة والنتائج',bullets:[String(rData.conclusion).slice(0,300)]});}slides.forEach(s=>{const sl=p.addSlide();sl.addText(s.slide_title||'',{x:0.5,y:0.35,w:9,h:0.8,fontSize:23,bold:true,color:'0F5257',align:'right'});sl.addText((s.bullets||[]).slice(0,7).map(b=>({text:String(b),options:{bullet:true,fontSize:16,color:'1F2937'}})),{x:0.7,y:1.3,w:8.6,h:4.3,align:'right',valign:'top'});});await p.writeFile({fileName:'عرض_تقديمي_'+((rData.subject||'بحث').replace(/\s+/g,'_'))+'.pptx'});}catch(e){toast('تعذر إنشاء PowerPoint','err');}}
async function loadHistory(){try{const r=await fetch('/api/tasks');const d=await r.json();hTasks=d.tasks||[];renderHistory();}catch(e){$('hList').innerHTML='<p class="text-red-300 text-sm text-center py-8">تعذر تحميل السجل</p>';}}
function renderHistory(){const arr=hTasks;if(!arr.length){$('hList').innerHTML='<div class="glass rounded-2xl p-8 text-center text-gray-500 text-sm">لا توجد مهام</div>';return;}$('hList').innerHTML=arr.map(t=>'<div onclick="viewTask(\''+t.id+'\')" class="glass rounded-2xl p-4 cursor-pointer border border-white/5 hover:border-purple-500/40 transition"><div class="flex justify-between items-center gap-2 mb-1.5 min-w-0"><div class="flex items-center gap-2 min-w-0">'+badge(t.status,t.created_by)+'<span class="font-code text-[10.5px] text-gray-500">'+esc(t.id)+'</span></div><div class="flex items-center gap-1.5"><span class="text-[11px] text-gray-500">'+relTime(t.created_at)+'</span>'+(t.status==='interrupted'||t.status==='stopped'?'<button onclick="event.stopPropagation();resumeTask(\''+t.id+'\')" class="shrink-0 text-[11px] font-bold px-2 py-1 rounded-lg bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">▶ استئناف</button>':'')+'</div></div><div class="text-[13.5px] font-bold text-gray-100 leading-6 break-words mt-1">'+(t.kind==='research'?'📄':'💻')+' '+esc(t.title||'مهمة')+'</div></div>').join('');}
function closeDetail(){$('hDetail').classList.add('hidden');if(pollIv){clearInterval(pollIv);pollIv=null;}}
async function viewTask(id){try{const r=await fetch('/api/tasks/'+id);const d=await r.json();const task=d.task,logs=d.logs||[];if(!task)return toast('المهمة غير موجودة','err');$('hDetail').classList.remove('hidden');$('hId').textContent=id;$('hBadge').innerHTML=badge(task.status,task.created_by);$('hLogs').innerHTML=logs.map(l=>'<div class="logline">'+esc(l.message)+'</div>').join('')||'<span class="text-gray-600 text-xs">لا توجد سجلات</span>';const body=$('hBody'),acts=$('hActs');body.innerHTML='';acts.innerHTML='';if(pollIv){clearInterval(pollIv);pollIv=null;}if(task.status==='completed'&&task.checkpoint_data){let result=null;try{result=JSON.parse(task.checkpoint_data).result;}catch(e){}if(result&&result.individual_research){rData=result;activeId=id;body.innerHTML='<div class="bg-white/5 rounded-2xl p-3"><div id="hPaper">'+renderPaper(result)+'</div></div>';acts.innerHTML='<button onclick="dlPDFFromTask(\''+id+'\')" class="btn btn-ghost px-3 py-2 rounded-xl text-xs font-bold text-amber-300">PDF</button><button onclick="dlDocxFromTask(\''+id+'\')" class="btn btn-ghost px-3 py-2 rounded-xl text-xs font-bold text-purple-300">Word (docx)</button><button onclick="dlPPT()" class="btn btn-ghost px-3 py-2 rounded-xl text-xs font-bold text-orange-300">PowerPoint</button>';}else if(result){body.innerHTML='<div class="bg-black/55 p-4 rounded-2xl border border-green-500/30"><div class="text-green-400 font-bold mb-2">'+esc(result.language||'')+' ('+esc(result.confidence||0)+'%)</div><pre dir="ltr" class="text-left bg-black p-3 rounded text-cyan-300 overflow-auto">'+esc(result.proposed_solution||'')+'</pre><p class="text-sm text-gray-300 mt-2">'+esc(result.explanation||'')+'</p></div>';}}else if(isActive(task.status)){body.innerHTML='<p class="text-blue-300 text-sm text-center py-4">⏳ جاري التنفيذ...</p>';pollIv=setInterval(async()=>{const pr=await fetch('/api/tasks/'+id);const pd=await pr.json();$('hLogs').innerHTML=(pd.logs||[]).map(l=>'<div class="logline">'+esc(l.message)+'</div>').join('');if(!isActive(pd.task.status)){clearInterval(pollIv);pollIv=null;viewTask(id);}},1500);}else{body.innerHTML='<p class="text-red-300 text-sm text-center py-4">'+esc(task.error||'لم تكتمل')+'</p>';if(task.status==='interrupted'||task.status==='stopped'){acts.innerHTML='<button onclick="resumeTask(\''+id+'\')" class="btn btn-ghost px-3 py-2 rounded-xl text-xs font-bold text-green-300">▶ استئناف</button>';}}$('hDetail').scrollIntoView({behavior:'smooth'});}catch(e){toast('تعذر عرض المهمة','err');}}
async function dlJSON(){if(!activeId)return toast('لا يوجد مشروع','err');try{const r=await fetch('/api/tasks/'+activeId+'/json');if(!r.ok){toast('تعذر تحميل نسخة المشروع','err');return;}const b=await r.blob();_saveBlob(b,'مشروع_بحث_'+activeId+'.json');toast('تم حفظ نسخة من المشروع ✓','ok',2000);}catch(e){toast('تعذر التحميل','err');}}
const DRAFT_KEY='bh_draft_v1';
function saveDraft(){try{localStorage.setItem(DRAFT_KEY,JSON.stringify({title:$('rTitle').value,team:$('rTeam').value,subject:$('rSubject').value,sub:$('rSub').value,practical:($('rPractical')?$('rPractical').value:''),lang:lang,mode:mode,ts:Date.now()}));}catch(e){}}
function loadDraft(){try{const raw=localStorage.getItem(DRAFT_KEY);if(!raw)return;const d=JSON.parse(raw);if(!d||!d.ts||Date.now()-Number(d.ts)>7*864e5)return;if(d.title)$('rTitle').value=d.title;if(d.team){$('rTeam').value=d.team;updateTeamCount();}if(d.sub)$('rSub').value=d.sub;if(d.practical&&$('rPractical'))$('rPractical').value=d.practical;if(d.subject){$('rSubject').value=d.subject;$('rSubject').dispatchEvent(new Event('change'));}if(d.mode)setMode(d.mode);if(d.lang){const b=[...document.querySelectorAll('.langbtn')].find(x=>x.textContent.trim()===d.lang);if(b)setLang(d.lang,b);}}catch(e){}}
async function dlPDFFromTask(tid){var st=await _serverPDF(tid);if(st==='ok'){toast('تم تجهيز PDF ✓','ok',2000);return;}if(st==='blocked'){toast(GATE_BLOCKED_MSG,'info',4000);return;}dlPDFFrom('hPaper');}
function dlPDFFrom(elId){html2pdf().set({margin:6,filename:'مشروع_بحث.pdf',html2canvas:{scale:2},jsPDF:{unit:'mm',format:'a4',orientation:'portrait'}}).from($(elId)).save();}
async function dlDocxFromTask(tid){try{const r=await fetch('/api/tasks/'+tid+'/docx');if(r.status===503){toast(GATE_BLOCKED_MSG,'info',4000);return;}if(!r.ok){toast('تعذر تحميل Word','err');return;}const blob=await r.blob();_saveBlob(blob,'مشروع_بحث_'+tid+'.docx');}catch(e){toast('تعذر التحميل','err');}}
function fmtDur(x){x=Number(x)||0;if(x<60)return Math.round(x)+' ث';var m=Math.floor(x/60);if(m<60)return m+' د';var h=Math.floor(m/60);return h+' س '+Math.round(m%60)+' د';}async function loadStats(){const grid=$('statsGrid');if(!grid)return;grid.setAttribute('aria-busy','true');grid.innerHTML='<div class="col-span-full flex items-center justify-center gap-3 rounded-2xl border border-white/10 bg-white/[.03] p-8 text-sm text-gray-200" role="status"><span class="spinner" aria-hidden="true"></span><span>جاري تحميل الإحصائيات…</span></div>';try{const r=await fetch('/api/stats',{headers:{'Accept':'application/json'},cache:'no-store'});if(!r.ok)throw new Error('HTTP '+r.status);const d=await r.json();const cards=[['إجمالي المهام',d.total,'📋'],['مكتملة',d.completed,'✅'],['فاشلة',d.failed,'❌'],['جارية',d.running,'⏳'],['متوقفة',((d.by_status&&(d.by_status.stopped||0))||0)+((d.by_status&&(d.by_status.interrupted||0))||0),'⏸️'],['نسبة النجاح',d.success_rate+'%','📈'],['إجمالي الكلمات',d.total_words,'📝'],['المادة الأكثر',d.most_used_subject||'—','📚'],['متوسط المدة',fmtDur(d.avg_duration_seconds),'⏱️']];grid.innerHTML=cards.map(c=>'<div class="stat-card rounded-2xl p-4"><div class="text-2xl mb-1">'+c[2]+'</div><div class="text-xs text-gray-300 font-code">'+c[0]+'</div><div class="text-xl font-extrabold mt-0.5">'+esc(String(c[1]))+'</div></div>').join('');}catch(e){grid.innerHTML='<div class="col-span-full rounded-2xl border border-red-500/30 bg-red-950/20 p-6 text-center text-sm text-red-200" role="alert">تعذر تحميل الإحصائيات. تحقق من الاتصال ثم اضغط تحديث.</div>';}finally{grid.removeAttribute('aria-busy');}}
let settingsLoaded=false;
function settingsSaveBtn(){return $('sSaveBtn')||document.querySelector('[onclick="saveSettings()"]');}
function setSettingsSaveEnabled(on){const b=settingsSaveBtn();if(!b)return;b.disabled=!on;b.style.opacity=on?'':'0.5';b.style.cursor=on?'pointer':'not-allowed';b.title=on?'':'الإعدادات لسه ما اتحمّلتش — الحفظ متوقف';}
function settingsErrBox(){let b=$('sErrBox');if(b)return b;const btn=settingsSaveBtn();if(!btn||!btn.parentNode)return null;b=document.createElement('div');b.id='sErrBox';b.setAttribute('role','alert');b.className='mb-3 rounded-xl border border-red-500/40 bg-red-950/30 p-3 text-sm text-red-200';btn.parentNode.insertBefore(b,btn);return b;}
function showSettingsErr(msg){const b=settingsErrBox();if(!b)return;b.textContent='';const t=document.createElement('div');t.textContent=msg;b.appendChild(t);const r=document.createElement('button');r.type='button';r.textContent='↻ إعادة المحاولة';r.className='mt-2 text-[12px] font-bold text-red-100 underline';r.onclick=function(){loadSettings();};b.appendChild(r);b.style.display='';}
function hideSettingsErr(){const b=$('sErrBox');if(b){b.textContent='';b.style.display='none';}}
async function loadSettings(){settingsLoaded=false;setSettingsSaveEnabled(false);hideSettingsErr();try{const r=await fetch('/api/settings',{headers:{'Accept':'application/json'},cache:'no-store'});if(!r.ok)throw new Error('HTTP '+r.status);const d=await r.json();$('sTeam').value=d.default_team||'';$('sSubject').value=d.default_subject||'اللغة العربية';$('sWordsMin').value=d.spec_words_min||'3000';$('sWordsMax').value=d.spec_words_max||'5000';$('sCitation').value=d.spec_citation_style||'توثيق دقيق بنظام APA 7';$('sCheckSources').checked=(d.check_sources!=='0');settingsLoaded=true;setSettingsSaveEnabled(true);}catch(e){settingsLoaded=false;setSettingsSaveEnabled(false);showSettingsErr('تعذر تحميل الإعدادات من السيرفر — زرار الحفظ متوقف لحد ما التحميل ينجح. اضغط «إعادة المحاولة» أو حدّث الصفحة.');toast('تعذر تحميل الإعدادات','err');}}
async function saveSettings(){if(!settingsLoaded){showSettingsErr('الإعدادات مش متحمّلة — الحفظ متوقف. اضغط «إعادة المحاولة» الأول.');toast('الإعدادات مش متحمّلة — الحفظ متوقف','err');return;}const payload={default_team:$('sTeam').value,default_subject:$('sSubject').value,spec_words_min:$('sWordsMin').value,spec_words_max:$('sWordsMax').value,spec_citation_style:$('sCitation').value,check_sources:$('sCheckSources').checked?'1':'0'};const empty=Object.keys(payload).filter(k=>k!=='check_sources'&&!String(payload[k]==null?'':payload[k]).trim());if(empty.length){showSettingsErr('في حقول فاضية ('+empty.join(', ')+') — الحفظ متوقف عشان ما نمسحش قيم محفوظة على السيرفر.');toast('في حقول فاضية — الحفظ متوقف','err');return;}try{const r=await fetch('/api/settings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});const d=await r.json().catch(()=>({}));if(r.ok&&d.success){hideSettingsErr();toast('تم حفظ الإعدادات ✓','ok',2000);}else{showSettingsErr(d.error||'تعذر الحفظ');toast(d.error||'تعذر الحفظ','err');}}catch(e){showSettingsErr('تعذر الحفظ — الاتصال بالسيرفر فشل');toast('تعذر الحفظ','err');}}
async function pingHealth(){try{const r=await fetch('/health');const ok=r.ok;$('connDot').className='w-2 h-2 rounded-full '+(ok?'bg-green-400':'bg-red-400');$('connText').textContent=ok?'متصل':'غير متصل';$('connText').className='text-[11px] font-bold font-code '+(ok?'text-green-300':'text-red-300');}catch(e){$('connDot').className='w-2 h-2 rounded-full bg-red-400';$('connText').textContent='غير متصل';$('connText').className='text-[11px] font-bold font-code text-red-300';}}
async function autoResume(){try{const raw=localStorage.getItem('active_task');if(!raw)return;const obj=JSON.parse(raw);if(!obj.id||Date.now()-Number(obj.ts||0)>30*60*1000){localStorage.removeItem('active_task');return;}const r=await fetch('/api/tasks/'+obj.id);if(!r.ok){localStorage.removeItem('active_task');return;}const d=await r.json();if(isActive(d.task.status)){setTab('research');setGenBusy(true);startPollResearch(obj.id);toast('استئناف متابعة مهمة جارية','info');}else{localStorage.removeItem('active_task');if(d.task.status==='completed')toast('لديك مهمة مكتملة — افتح السجل','info',5000);}}catch(e){localStorage.removeItem('active_task');}}
['rTitle','rTeam','rSub'].forEach(id=>{const el=$(id);if(el)el.addEventListener('input',saveDraft);});
if($('rSubject'))$('rSubject').addEventListener('change',saveDraft);
setTab('research');setMode('express');loadDraft();updateTeamCount();loadTopics();pingHealth();setInterval(pingHealth,15000);autoResume();

(function(){
  if (window.__bhFinalTopics) return;
  window.__bhFinalTopics = true;

  function renderPanel(){
    var sel = document.getElementById('rSubject');
    if (!sel) return;
    var subject = sel.value || 'اللغة العربية';
    var data = window.__BH_TOPICS__ || {};
    var topics = data[subject] || [];

    var panel = document.getElementById('bhTopicsFinal');
    if (!panel) {
      panel = document.createElement('div');
      panel.id = 'bhTopicsFinal';
      panel.style.cssText = 'display:block;width:100%;margin-top:10px;margin-bottom:10px;background:rgba(0,0,0,.55);border:1px solid rgba(233,196,106,.4);border-radius:14px;padding:12px;box-shadow:0 10px 30px -12px rgba(233,196,106,.3);';
      panel.innerHTML = '<div id="bhTopicsFinalTitle" style="font-size:12px;font-weight:800;color:#e9c46a;margin-bottom:8px;"></div>' +
                        '<div id="bhTopicsFinalList" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:6px;"></div>';
      var container = sel.closest('div') || sel.parentElement;
      var parent = container.parentElement;
      if (parent) parent.insertBefore(panel, container.nextSibling);
      else container.appendChild(panel);
    }

    var title = document.getElementById('bhTopicsFinalTitle');
    if (title) title.textContent = '📌 الموضوعات الاسترشادية — ' + subject;

    var list = document.getElementById('bhTopicsFinalList');
    if (!list) return;

    if (!topics.length) {
      list.innerHTML = '<div style="color:#64748b;font-size:12px;text-align:center;padding:8px;">لا توجد مواضيع لهذه المادة</div>';
      return;
    }

    list.innerHTML = topics.map(function(t){
      var safe = String(t).replace(/"/g, '&quot;');
      return '<button type="button" data-topic="' + safe + '" style="text-align:right;width:100%;min-height:44px;padding:10px 12px;border-radius:10px;background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.14);color:#f1eef8;font-size:13px;font-weight:600;cursor:pointer;">' + t + '</button>';
    }).join('');

    list.querySelectorAll('button[data-topic]').forEach(function(btn){
      btn.addEventListener('click', function(){
        var inp = document.getElementById('rTitle');
        if (inp) {
          inp.value = btn.getAttribute('data-topic');
          inp.dispatchEvent(new Event('input', {bubbles:true}));
          inp.focus();
        }
        if (typeof toast === 'function') toast('تم اختيار العنوان ✓','ok',1500);
      });
    });
  }

  function init(){
    var sel = document.getElementById('rSubject');
    if (!sel) { setTimeout(init, 200); return; }
    if (!sel.dataset.bhFinalBound) {
      sel.dataset.bhFinalBound = '1';
      sel.addEventListener('change', renderPanel);
    }
    renderPanel();
  }

  if (document.readyState === 'complete' || document.readyState === 'interactive') init();
  else document.addEventListener('DOMContentLoaded', init);
})();

/* mrwl welcome overlay */
(function(){
  function run(){
    try{
      var u={};
      try{u=JSON.parse(localStorage.getItem('mrwl_user_v2')||'{}')||{};}catch(e){}
      var nm=(u&&u.name?String(u.name):'').trim()||(window.__BY||'').trim();
      if(!nm)return;
      try{}catch(e){}
      var css='#mrwlWelcome{position:fixed;top:0;left:0;right:0;bottom:0;z-index:99999;display:flex;align-items:center;justify-content:center;background:radial-gradient(circle at 50% 38%,#1c1132 0%,#0a0812 72%);opacity:0;transition:opacity .45s ease;pointer-events:none}'
      +'#mrwlWelcome.on{opacity:1;pointer-events:auto}'
      +'#mrwlWelcome .wc{text-align:center;padding:24px;transform:translateY(18px) scale(.94);opacity:0;transition:transform .85s cubic-bezier(.2,.8,.2,1),opacity .85s ease}'
      +'#mrwlWelcome.on .wc{transform:none;opacity:1}'
      +'#mrwlWelcome .crown{display:block;width:60px;height:60px;margin:0 auto;color:#e8b84b;filter:drop-shadow(0 0 20px rgba(240,190,80,.55))}'
      +'#mrwlWelcome .hi{margin-top:12px;font-size:13px;letter-spacing:.42em;color:#c9a24a;font-weight:800;text-transform:uppercase}'
      +'#mrwlWelcome .nm{margin-top:8px;font-size:42px;font-weight:900;line-height:1.15;background:linear-gradient(100deg,#f6e3a1,#e8b84b 40%,#fff3c4 55%,#d9a63a 75%);-webkit-background-clip:text;background-clip:text;color:transparent;background-size:200% 100%;animation:mrwlShine 3.2s linear infinite}'
      +'#mrwlWelcome .ln{margin:20px auto 0;height:2px;width:0;background:linear-gradient(90deg,transparent,#e8b84b,transparent);transition:width .9s ease .25s}'
      +'#mrwlWelcome.on .ln{width:150px}'
      +'@keyframes mrwlShine{0%{background-position:200% 0}100%{background-position:-200% 0}}'
      +'@media (prefers-reduced-motion:reduce){#mrwlWelcome .nm{animation:none}#mrwlWelcome .wc{transition:none}}';
      var st=document.createElement('style');st.textContent=css;document.head.appendChild(st);
      var d=document.createElement('div');d.id='mrwlWelcome';
      d.innerHTML='<div class="wc"><svg class="crown" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"><path d="M3 8.5l4.2 3.3L12 5l4.8 6.8L21 8.5l-1.7 8.2H4.7L3 8.5z"/><path d="M6.5 19.5h11"/></svg><div class="hi">Welcome</div><div class="nm"></div><div class="ln"></div></div>';
      document.body.appendChild(d);
      d.querySelector('.nm').textContent=nm;
      setTimeout(function(){d.classList.add('on');},60);
      var gone=false;
      function bye(){if(gone)return;gone=true;d.classList.remove('on');setTimeout(function(){if(d.parentNode)d.parentNode.removeChild(d);},500);}
      setTimeout(bye,4500);
      d.addEventListener('click',bye);
    }catch(e){}
  }
  if(document.body)run();else document.addEventListener('DOMContentLoaded',run);
})();

/* أول ما ترجع للتاب، حدّث فورًا بدل ما تستنى */
document.addEventListener('visibilitychange',function(){if(document.hidden)return;try{if(activeId&&pollIv){startPollResearch(activeId);return;}var h=document.getElementById('v-history');if(h&&!h.classList.contains('hidden')&&typeof loadHistory==='function'){loadHistory();}}catch(e){}});
