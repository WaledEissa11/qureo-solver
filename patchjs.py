import re
p='static/js/app.js'
j=open(p,encoding='utf-8').read()
c=[0,0,0,0]

def rep(i,a,b):
    global j
    if a in j and b not in j:
        j=j.replace(a,b,1); c[i]=1

rep(0,"function renderHistory(){",
      "function renderHistory(){var _am={};try{_am=JSON.parse(localStorage.getItem('mrwl_author_map')||'{}')||{};}catch(e){}")

rep(1,'text-gray-100 truncate">\'+',
      'text-gray-100 truncate">\'+((t.author||_am[t.id])?\' <span class="text-[10px] text-purple-300 font-code">by.\'+esc(t.author||_am[t.id])+\'</span>\':\'\')+')

if 'author:' not in j:
    j,n = re.subn(r"team:teamRaw,\s*",
        "team:teamRaw, author:(function(){try{return (JSON.parse(localStorage.getItem('mrwl_user_v1')||'{}')||{}).name||'';}catch(e){return '';}})(),",
        j,count=1)
    c[2]=n

rep(3,"localStorage.setItem('active_task',JSON.stringify({id:d.task_id,ts:Date.now()}));",
      "localStorage.setItem('active_task',JSON.stringify({id:d.task_id,ts:Date.now()}));try{var _nm='';try{_nm=(JSON.parse(localStorage.getItem('mrwl_user_v1')||'{}')||{}).name||'';}catch(e){}var _mm=JSON.parse(localStorage.getItem('mrwl_author_map')||'{}');_mm[d.task_id]=_nm;localStorage.setItem('mrwl_author_map',JSON.stringify(_mm));}catch(e){}")

open(p,'w',encoding='utf-8').write(j)
print('hist',c[0],'by',c[1],'post',c[2],'map',c[3])
