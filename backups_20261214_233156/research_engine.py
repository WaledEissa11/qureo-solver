"""research_engine.py — محرك توليد مشروع البكالوريا (متوافق مع ضوابط الوزارة).
- توليد تدريجي (Master → Individual per student → Validate → Retry)
- التحقق البرمجي من عدد الكلمات والمراجع وهيكل الطلاب
- إعادة توليد تلقائية للجزء الناقص (مرة واحدة لكل جزء)
"""
import json
import os
import re
import time

import requests
from dotenv import load_dotenv

from config import (
    GEMINI_MODEL, GEMINI_TIMEOUT, MIN_TOTAL_WORDS, MAX_TOTAL_WORDS,
    MIN_STUDENT_WORDS, MIN_REFERENCES, MIN_STUDENTS, MAX_STUDENTS,
)
from validators import validate_research, count_total_words, estimate_pages

load_dotenv()


class ResearchEngine:
    def __init__(self):
        self.api_key = os.getenv("GEMINI_API_KEY")
        self.model = os.getenv("GEMINI_MODEL", GEMINI_MODEL)
        self.timeout = int(os.getenv("GEMINI_TIMEOUT", GEMINI_TIMEOUT))
        self.base_url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent?key={self.api_key}"
        )
        self.max_retries = 3

    # ---------- helpers ----------
    def _clean(self, text):
        text = (text or "").strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*", "", text)
            text = re.sub(r"\s*```$", "", text)
        s, e = text.find("{"), text.rfind("}")
        if s != -1 and e > s:
            text = text[s:e + 1]
        return text

    def _words(self, text):
        return len([w for w in re.split(r"\s+", str(text or "")) if w.strip()])

    def _call(self, prompt, max_tokens=4096, required_keys=None):
        headers = {"Content-Type": "application/json"}
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "response_mime_type": "application/json",
                "maxOutputTokens": max_tokens,
            },
        }
        last_err = None
        for attempt in range(1, self.max_retries + 1):
            try:
                r = requests.post(
                    self.base_url, headers=headers, json=payload,
                    timeout=self.timeout,
                )
                if r.status_code == 404:
                    raise RuntimeError(
                        f"Model '{self.model}' not found (404). "
                        "Set GEMINI_MODEL in .env."
                    )
                if r.status_code == 429 or r.status_code >= 500:
                    time.sleep(2 ** attempt)
                    last_err = f"HTTP {r.status_code}"
                    continue
                r.raise_for_status()
                data = r.json()
                txt = data["candidates"][0]["content"]["parts"][0]["text"]
                parsed = json.loads(self._clean(txt))
                if required_keys:
                    missing = [k for k in required_keys if k not in parsed]
                    if missing:
                        raise ValueError(f"Missing keys: {missing}")
                return parsed
            except RuntimeError:
                raise
            except Exception as e:
                last_err = str(e)
                if attempt < self.max_retries:
                    time.sleep(1 + attempt)
        raise RuntimeError(f"Gemini failed after {self.max_retries} attempts: {last_err}")

    # ---------- main ----------
    def generate_project(self, data, progress_cb=None):
        def emit(step, total, msg, pct=None):
            if progress_cb:
                try:
                    progress_cb(step, total, msg, pct)
                except Exception:
                    pass

        title = (data.get("title") or "").strip()
        if not title:
            return {"error": "عنوان البحث مطلوب", "status": "failed"}
        subject = data.get("subject", "اللغة العربية")
        lang = data.get("output_language", "العربية")
        mode = data.get("mode", "express")
        team_raw = (data.get("team") or "").strip()
        team = [n.strip() for n in re.split(r"[,\n،;]+", team_raw) if n.strip()]
        if not team:
            return {"error": "أدخل أسماء الفريق (طالبان إلى 5 طلاب)", "status": "failed"}
        if len(team) > MAX_STUDENTS:
            team = team[:MAX_STUDENTS]

        qs = [q.strip() for q in (data.get("sub_questions") or "").splitlines() if q.strip()]
        while len(qs) < len(team):
            qs.append(f"محور فرعي {len(qs)+1}: دراسة تحليلية وتطبيقية حول {title}")
        qs = qs[:len(team)]

        warnings = []
        if len(team) < MIN_STUDENTS:
            warnings.append(
                "الفريق أقل من طالبين — هيكل الوزارة (15-16 صفحة) قد لا يتحقق إلا بحالة استثنائية."
            )

        total_steps = 1 + len(team) + 1
        cur = 0
        emit(cur, total_steps, "بدء إعداد الهيكل العام (غلاف + فهرس + مقدمة + خلاصة + مراجع)...", 5)

        # ---------- Phase 1: master ----------
        master_prompt = self._master_prompt(title, subject, lang, mode, team, qs)
        master = self._call(
            master_prompt, 4096,
            ["cover", "introduction", "conclusion", "references", "ai_disclosure"],
        )
        cur += 1
        emit(cur, total_steps, "تم الهيكل العام. بدء كتابة الأبحاث الفردية...", 10)

        # ---------- Phase 2: individual ----------
        indiv = []
        for i, (student, q) in enumerate(zip(team, qs), 1):
            emit(cur, total_steps, f"({i}/{len(team)}) كتابة البحث الفردي: {student} ...", None)
            sec = self._generate_individual(title, subject, lang, student, q, i)
            indiv.append(sec)
            cur += 1
            emit(
                cur, total_steps,
                f"({i}/{len(team)}) اكتمل: {student} ({sec.get('word_count', 0)} كلمة)",
                None,
            )
            time.sleep(1)

        master["individual_research"] = indiv

        # ---------- Phase 3: validate + retry ----------
        emit(cur, total_steps, "جاري التحقق من مطابقة ضوابط الوزارة...", 85)
        ok, issues, stats = validate_research(master)

        # Retry: expand if total words < min
        retries = 0
        while not ok and retries < 1:
            retries += 1
            emit(cur, total_steps, f"إعادة محاولة تلقائية (#{retries}) لسد النقص...", 88)
            for idx, sec in enumerate(indiv):
                sw = stats["per_student"][idx] if idx < len(stats["per_student"]) else 0
                if sw < MIN_STUDENT_WORDS:
                    expand_q = (
                        f"أعد كتابة البحث الفردي للطالب {team[idx]} حول: {qs[idx]} "
                        f"بحيث يبلغ 550-650 كلمة فعلية (3 فقرات، كل فقرة 200 كلمة) "
                        f"+ 4 نقاط أساسية. سابقًا كان {sw} كلمة فقط."
                    )
                    sec2 = self._generate_individual(
                        title, subject, lang, team[idx], expand_q, idx + 1, force_min=550
                    )
                    indiv[idx] = sec2
            master["individual_research"] = indiv

            # إضافة مراجع إن كانت قليلة
            if len(master.get("references") or []) < MIN_REFERENCES:
                extra = self._call(self._references_prompt(title, subject, MIN_REFERENCES + 2), 1200, ["references"])
                master["references"] = (master.get("references") or []) + (extra.get("references") or [])
                master["references"] = master["references"][:8]

            ok, issues, stats = validate_research(master)

        master["word_count_estimate"] = count_total_words(master)
        master["per_student_word_counts"] = [s.get("word_count", 0) for s in indiv]
        master["estimated_pages"] = estimate_pages(master["word_count_estimate"])
        master["ministry_compliance"] = {
            "ok": ok,
            "issues": issues,
            "stats": stats,
        }
        master["warnings"] = warnings + (issues if not ok else [])

        cur = total_steps
        emit(
            total_steps, total_steps,
            f"اكتمل التوليد — {master['word_count_estimate']} كلمة "
            f"≈ {master['estimated_pages']} صفحة" + ("" if ok else " ⚠"),
            100,
        )
        return master

    # ---------- prompts ----------
    def _master_prompt(self, title, subject, lang, mode, team, qs):
        return f"""أنت مصمم مشروعات بحثية معتمد لنظام البكالوريا المصرية (الصف الثاني الثانوي 2026/2027).
المعطيات:
- العنوان: {title}
- المادة: {subject}
- اللغة: {lang}
- النمط: {mode} (express = مركز، guided = تفصيلي)
- أعضاء الفريق ({len(team)}): {json.dumps(team, ensure_ascii=False)}
- الأسئلة الفرعية: {json.dumps(qs, ensure_ascii=False)}

ضوابط الوزارة الإلزامية:
1. حجم البحث الكامل 3000-5000 كلمة (15-16 صفحة A4).
2. الهيكل: غلاف + فهرس + مقدمة مشتركة + أبحاث فردية للطلاب + خلاصة مشتركة + مراجع (صفحتان) + إقرار ذكاء اصطناعي.
3. توثيق المراجع توثيقًا كاملًا (المؤلف/الجهة، العنوان، الناشر، السنة).
4. إقرار صريح بأن أدوات الذكاء الاصطناعي استُخدمت للمساعدة والتنظيم فقط وفق ضوابط الوزارة (دون نقل مباشر).
5. عرض تقديمي 6-8 شرائح.

أرجع JSON صالح فقط بهذا الشكل:
{{
  "title": "{title}",
  "subject": "{subject}",
  "language": "{lang}",
  "theme_color": "أخضر زيتي / ذهبي",
  "ai_disclosure": "إقرار صريح باستخدام أدوات الذكاء الاصطناعي للمساعدة في البحث والتنظيم وفق ضوابط وزارة التربية والتعليم، مع فهم الطلاب الكامل للمحتوى ومراجعته والتحقق من المصادر وعدم النقل المباشر.",
  "cover": {{
    "ministry": "وزارة التربية والتعليم والتعليم الفني",
    "directorate": "الإدارة التعليمية والمدرسة الثانوية",
    "grade": "الصف الثاني الثانوي - نظام البكالوريا",
    "academic_year": "2026 / 2027",
    "subject": "{subject}",
    "title": "{title}",
    "team": {json.dumps(team, ensure_ascii=False)},
    "supervisor": "تحت إشراف معلم المادة",
    "delivery_date": "29 مارس 2027"
  }},
  "index": ["الغلاف","الفهرس","المقدمة المشتركة","الأبحاث الفردية للطلاب","الخلاصة والنتائج والتوصيات","المراجع والمصادر وإقرار الذكاء الاصطناعي"],
  "introduction": "مقدمة مشتركة شاملة (280-350 كلمة) توضح أهمية الموضوع وأهداف البحث وخطة توزيع الأبحاث الفردية...",
  "conclusion": "خلاصة مشتركة (280-350 كلمة) تشمل النتائج والتوصيات...",
  "references": [
    "المرجع 1: المؤلف/الجهة، العنوان، الناشر، السنة.",
    "المرجع 2: ...",
    "المرجع 3: ...",
    "المرجع 4: ..."
  ],
  "slides": [
    {{"slide_title":"شريحة 1: العنوان والفريق","bullets":["نقطة","نقطة","نقطة"]}},
    {{"slide_title":"شريحة 2: المقدمة والأهداف","bullets":["نقطة","نقطة","نقطة"]}},
    {{"slide_title":"شريحة 3: منهجية الأبحاث الفردية","bullets":["نقطة","نقطة","نقطة"]}},
    {{"slide_title":"شريحة 4: أهم النتائج","bullets":["نقطة","نقطة","نقطة"]}},
    {{"slide_title":"شريحة 5: التوصيات والمراجع","bullets":["نقطة","نقطة","نقطة"]}}
  ]
}}"""

    def _references_prompt(self, title, subject, count):
        return f"""اقترح {count} مرجعًا أكاديميًا موثقًا حول: {title} (مادة {subject}).
كل مرجع في سطر: المؤلف/الجهة، العنوان، الناشر، السنة.
أرجع JSON فقط: {{"references":["مرجع 1...","مرجع 2...","مرجع 3..."]}}"""

    def _generate_individual(self, title, subject, lang, student, question, idx, force_min=None):
        min_w = force_min or MIN_STUDENT_WORDS
        prompt = f"""اكتب البحث الفردي للطالب رقم {idx} في مشروع البكالوريا المصرية.
المشروع: {title} | المادة: {subject} | اللغة: {lang}
الطالب: {student} | سؤاله الفرعي: {question}

المطلوب: بحث فردي لا يقل عن {min_w} كلمة فعلية، مقسم إلى 3 فقرات (كل فقرة 180-220 كلمة) + 4 نقاط أساسية.
أرجع JSON فقط:
{{
  "student_name": "{student}",
  "question": "{question}",
  "heading": "عنوان البحث الفردي",
  "paragraphs": ["فقرة أولى طويلة...", "فقرة ثانية تحليلية...", "فقرة ثالثة استنتاجية..."],
  "key_points": ["نقطة 1", "نقطة 2", "نقطة 3", "نقطة 4"]
}}"""
        sec = self._call(prompt, 3500, ["student_name", "paragraphs", "key_points"])
        sw = sum(self._words(p) for p in (sec.get("paragraphs") or []))
        sw += sum(self._words(k) for k in (sec.get("key_points") or []))
        sec["word_count"] = sw
        if sw < min_w:
            prompt2 = prompt + (
                f"\nالمحاولة السابقة أعطت {sw} كلمة فقط. وسّع الفقرات لـ {min_w}+ كلمة فعلية."
            )
            sec = self._call(prompt2, 3500, ["student_name", "paragraphs", "key_points"])
            sw = sum(self._words(p) for p in (sec.get("paragraphs") or []))
            sw += sum(self._words(k) for k in (sec.get("key_points") or []))
            sec["word_count"] = sw
        return sec
