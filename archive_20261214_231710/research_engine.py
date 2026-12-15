import os, json, re, time, requests
from dotenv import load_dotenv

load_dotenv()

class ResearchEngine:
    MIN_STUDENT_WORDS = 400
    MIN_TOTAL_WORDS = 2500

    def __init__(self):
        self.api_key = os.getenv("GEMINI_API_KEY")
        self.model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")
        self.base_url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent?key={self.api_key}"
        self.timeout = int(os.getenv("GEMINI_TIMEOUT", "90"))

    def _clean(self, text):
        text = (text or "").strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*", "", text)
            text = re.sub(r"\s*```$", "", text)
        s, e = text.find("{"), text.rfind("}")
        if s != -1 and e > s:
            text = text[s:e+1]
        return text

    def _words(self, text):
        return len([w for w in re.split(r"\s+", text or "") if w.strip()])

    def _call(self, prompt, max_tokens=4096):
        headers = {"Content-Type": "application/json"}
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"response_mime_type": "application/json", "maxOutputTokens": max_tokens}
        }
        last_err = None
        for attempt in range(3):
            try:
                r = requests.post(self.base_url, headers=headers, json=payload, timeout=self.timeout)
                if r.status_code == 429 or r.status_code >= 500:
                    time.sleep(2 ** attempt)
                    last_err = f"HTTP {r.status_code}"
                    continue
                r.raise_for_status()
                data = r.json()
                txt = data["candidates"][0]["content"]["parts"][0]["text"]
                return json.loads(self._clean(txt))
            except Exception as e:
                last_err = str(e)
                time.sleep(1)
        raise RuntimeError(last_err)

    def generate_project(self, data, progress_cb=None):
        def emit(step, total, msg):
            if progress_cb:
                try: progress_cb(step, total, msg)
                except Exception: pass

        title = (data.get("title") or "").strip()
        if not title:
            return {"error": "عنوان البحث مطلوب", "status": "failed"}

        subject = data.get("subject", "اللغة العربية")
        lang = data.get("output_language", "العربية")
        mode = data.get("mode", "express")
        color = data.get("theme_color", "أخضر زيتي / ذهبي")
        raw_team = (data.get("team") or "").strip()

        team = [n.strip() for n in re.split(r"[,\n،;]+", raw_team) if n.strip()]
        if not team:
            return {"error": "أدخل أسماء الفريق (يفضل 5 طلاب)", "status": "failed"}
        if len(team) > 5:
            team = team[:5]

        warnings = []
        if len(team) == 1:
            warnings.append("الفريق عضو واحد فقط؛ أضف أسماء باقي الفريق (5 طلاب) لمطابقة الهيكل الرسمي.")

        qs = [q.strip() for q in (data.get("sub_questions") or "").splitlines() if q.strip()]
        while len(qs) < len(team):
            qs.append(f"محور فرعي: دراسة تحليلية وتطبيقية حول {title}")
        qs = qs[:len(team)]

        total_steps = 1 + len(team) + 1
        cur = 0
        emit(cur, total_steps, "بدء إعداد الهيكل العام (غلاف + مقدمة + خلاصة + مراجع)...")

        master_prompt = f"""
أنت خبير مشروعات البكالوريا المصرية (الصف الثاني الثانوي).
أعد الجزء العام للمشروع باللغة ({lang}) وبمواصفات الوزارة.
العنوان: {title}
المادة: {subject}
النمط: {mode}
الفريق: {json.dumps(team, ensure_ascii=False)}
الأسئلة الفرعية: {json.dumps(qs, ensure_ascii=False)}

أرجع JSON صالح فقط بهذا الشكل:
{{
  "title": "{title}",
  "subject": "{subject}",
  "language": "{lang}",
  "theme_color": "{color}",
  "ai_disclosure": "تم استخدام أدوات الذكاء الاصطناعي للمساعدة والتنظيم وفق ضوابط الوزارة مع فهم الطلاب الكامل ومراجعتهم وعدم النقل الحرفي.",
  "cover": {{
    "ministry": "وزارة التربية والتعليم والتعليم الفني",
    "grade": "الصف الثاني الثانوي - نظام البكالوريا",
    "academic_year": "2026 / 2027",
    "subject": "{subject}",
    "title": "{title}",
    "team": {json.dumps(team, ensure_ascii=False)}
  }},
  "index": ["الغلاف","الفهرس","المقدمة المشتركة","الأبحاث الفردية للطلاب","الخلاصة والنتائج والتوصيات","المراجع وإقرار الذكاء الاصطناعي"],
  "introduction": "مقدمة مشتركة شاملة (280-350 كلمة)...",
  "conclusion": "خلاصة ونتائج وتوصيات مشتركة (280-350 كلمة)...",
  "references": ["مرجع 1 موثق كاملاً","مرجع 2 موثق كاملاً","مرجع 3 موثق كاملاً"],
  "slides": [
    {{"slide_title":"شريحة 1: العنوان والفريق","bullets":["نقطة","نقطة","نقطة"]}},
    {{"slide_title":"شريحة 2: المقدمة والأهداف","bullets":["نقطة","نقطة","نقطة"]}},
    {{"slide_title":"شريحة 3: أهم النتائج والتوصيات","bullets":["نقطة","نقطة","نقطة"]}}
  ]
}}
"""
        master = self._call(master_prompt, 4096)
        cur += 1
        emit(cur, total_steps, "تم إعداد الهيكل العام. بدء كتابة الأبحاث الفردية...")

        indiv = []
        for i, (student, q) in enumerate(zip(team, qs), 1):
            emit(cur, total_steps, f"({i}/{len(team)}) جاري كتابة البحث الفردي للطالب: {student} ...")
            sp = f"""
اكتب البحث الفردي للطالب رقم {i}.
المشروع: {title} | المادة: {subject} | اللغة: {lang}
الطالب: {student} | سؤاله الفرعي: {q}
المطلوب: 3 فقرات طويلة (إجمالي 450-600 كلمة فعلياً) + 4 نقاط أساسية.
أرجع JSON فقط:
{{
  "student_name": "{student}",
  "question": "{q}",
  "heading": "عنوان البحث الفردي",
  "paragraphs": ["فقرة 1 طويلة...","فقرة 2 طويلة...","فقرة 3 طويلة..."],
  "key_points": ["نقطة 1","نقطة 2","نقطة 3","نقطة 4"]
}}
"""
            sec = self._call(sp, 3500)
            txt = " ".join(sec.get("paragraphs", [])) + " " + " ".join(sec.get("key_points", []))
            wc = self._words(txt)
            if wc < self.MIN_STUDENT_WORDS:
                sec = self._call(sp + f"\nتنبيه: الطول السابق {wc} كلمة فقط، وسّع كل فقرة لتتجاوز 450 كلمة إجمالاً.", 3500)
                txt = " ".join(sec.get("paragraphs", [])) + " " + " ".join(sec.get("key_points", []))
                wc = self._words(txt)
            sec["word_count"] = wc
            indiv.append(sec)
            cur += 1
            emit(cur, total_steps, f"({i}/{len(team)}) تم البحث الفردي: {student} ({wc} كلمة)")
            time.sleep(1)

        master["individual_research"] = indiv
        total = (
            self._words(master.get("introduction", ""))
            + self._words(master.get("conclusion", ""))
            + sum(x.get("word_count", 0) for x in indiv)
            + self._words(" ".join(master.get("references", [])))
        )
        master["word_count_estimate"] = total
        master["per_student_word_counts"] = [x.get("word_count", 0) for x in indiv]
        if total < self.MIN_TOTAL_WORDS:
            warnings.append(f"إجمالي الكلمات ({total}) أقل من {self.MIN_TOTAL_WORDS}؛ جرّب النمط Guided.")
        master["warnings"] = warnings

        emit(total_steps, total_steps, f"اكتمل التوليد — إجمالي الكلمات: {total}")
        return master
