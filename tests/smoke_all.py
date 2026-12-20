import base64,json,os,sqlite3,sys,urllib.request,urllib.error
B="http://127.0.0.1:5000";U=os.getenv("TUSER","waled");P=os.getenv("TPASS","")
ok=[];bad=[]
def t(n,f):
    try:f();ok.append(n);print("PASS  "+n)
    except Exception as e:bad.append(n);print("FAIL  "+n+"  ->  "+str(e)[:120])
def eq(a,b,m=""):
    assert a==b,(m+" got "+repr(a)+" want "+repr(b))
def get(p,auth=True,host=None):
    r=urllib.request.Request(B+p)
    if auth:r.add_header("Authorization","Basic "+base64.b64encode((U+":"+P).encode()).decode())
    if host:r.add_header("Host",host)
    return urllib.request.urlopen(r,timeout=10)
def code(p,auth=True,host=None):
    try:return get(p,auth,host).getcode()
    except urllib.error.HTTPError as e:return e.code
def body(p,auth=True,host=None):return get(p,auth,host).read().decode("utf-8","replace")

t("health 200",lambda:eq(code("/health"),200))
t("health has byline",lambda:("by:" in body("/health") or (_ for _ in ()).throw(Exception("no by:"))))
t("page 200",lambda:eq(code("/"),200))
t("page has __BY",lambda:("window.__BY=" in body("/") or (_ for _ in ()).throw(Exception("missing"))))
t("page __BY not empty",lambda:("window.__BY=\"\"" not in body("/") or (_ for _ in ()).throw(Exception("empty name"))))
t("no auth -> 401",lambda:eq(code("/",auth=False),401))
t("bad host -> 403",lambda:eq(code("/",host="evil.example.com"),403))
t("ngrok host ok",lambda:eq(code("/",host="abc.ngrok-free.dev"),200))
t("app.js 200",lambda:eq(code("/static/js/app.js"),200))
t("app.js has byline",lambda:("by: '+BYNAME+'" in body("/static/js/app.js") or (_ for _ in ()).throw(Exception("no byline"))))
t("features.js 200",lambda:eq(code("/static/js/features.js"),200))
t("404 for junk",lambda:eq(code("/nope-xyz-123"),404))
def api(p):
    c=code(p)
    if c==404:print("SKIP  "+p+" (not found)");return
    eq(c,200,p)
    json.loads(body(p))
for p in ["/api/stats","/api/tasks","/api/topics","/api/health"]:t("api "+p,lambda p=p:api(p))
def dbver():
    sys.path.insert(0,".")
    import database
    c=sqlite3.connect("data/qureo_v6.db")
    v=c.execute("PRAGMA user_version").fetchone()[0]
    eq(v,database.SCHEMA_VERSION,"db vs code")
t("db version == code",dbver)
def jinja():
    from jinja2 import Environment,FileSystemLoader
    e=Environment(loader=FileSystemLoader("templates"))
    for f in os.listdir("templates"):
        if f.endswith(".html"):e.get_template(f)
t("templates compile",jinja)
print("")
print("="*40)
print("PASSED "+str(len(ok))+"   FAILED "+str(len(bad)))
if bad:print("failed: "+", ".join(bad));sys.exit(1)
print("ALL GOOD")
