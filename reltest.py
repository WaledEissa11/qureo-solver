import sources, urllib.parse

# title boilerplate in Arabic academic writing: carries no topic, matches everything
BOILER = {"دور","أثر","اثر","دراسة","دراسه","تحليل","مقارنة","تقييم","واقع","ملامح","مظاهر",
          "إشكالية","اشكالية","تطوير","توظيف","نحو","حول","بين","خلال","ضوء","منظور"}

def content_kw(text):
    return {w for w in sources._keywords(text) if w not in BOILER}

def score(title, topic, subject=""):
    tk = content_kw(topic)
    if not tk: return 0.0, 0
    hit = content_kw(title) & (tk | content_kw(subject))
    hit &= tk  # subject words alone don't count toward coverage
    return len(hit)/len(tk), len(hit)

def probe(topic, subject="", rows=12, queries=None):
    print("="*78); print(f"TOPIC: {topic}  | SUBJ: {subject}")
    seen=set()
    for q in (queries or [topic]):
        for it in sources._openalex(q, rows=rows):
            t=(it.get("title") or "").strip()
            if not t or t in seen: continue
            seen.add(t)
            cov,hit = score(t, topic, subject)
            flag = "KEEP" if (hit>=2 and cov>=0.45) else "drop"
            print(f"  {flag} cov={cov:.2f} hit={hit} rel={it.get('relevance_score',0):>6.1f}  {t[:75]}")

probe("دور مصر في دعم حركات التحرر العربي", "التاريخ")
probe("صورة الوطن في الشعر والنثر", "اللغة العربية")
probe("التحول الرقمي والهوية", "اللغة العربية")
probe("أثر استخدام الوسائط المتعددة على تحصيل الطلاب", "علم النفس")
probe("الذكاء الاصطناعي وتطبيقاته في التعليم", "الحاسب الآلي")
