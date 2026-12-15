"""research_engine.py — Ministry-compliant generator + practical application."""
import os, json, re, time, requests
from dotenv import load_dotenv
from validators import validate_research, count_total_words

load_dotenv()

MIN_STUDENT_WORDS = 580
MIN_PRACTICAL_WORDS = 180
TARGET_TOTAL_MIN = 3600
MAX_EXPAND_ROUNDS = 3


class ResearchEngine:
    def __init__(self):
        from ai_providers import AIChain
        self.chain = AIChain()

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
        return len([w for w in re.split(r"\s+", str(text or "")) if w.strip()])

    def _call(self, prompt, max_tokens=8192, required_keys=None):
        return self.chain.call_json(prompt, max_tokens, required_keys)

    def generate_project(self, data, progress_cb=None):
        def emit(step, total, msg):
            if progress_cb:
                try:
                    progress_cb(step, total, msg)
                except RuntimeError:
                    raise  # stop request from the UI
                except Exception:
                    pass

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
            return {"error": "أدخل أسماء الفريق", "status": "failed"}
        if len(team) > 5:
            team = team[:5]

        warnings = []
        if len(team) < 2:
            warnings.append("الفريق أقل من 2 طلاب — هيكل الوزارة (15-16 صفحة) قد لا يتحقق.")

        qs = [q.strip() for q in (data.get("sub_questions") or "").splitlines() if q.strip()]
        while len(qs) < len(team):
            qs.append(f"محور فرعي {len(qs)+1}: دراسة تحليلية حول {title}")
        qs = qs[:len(team)]

        total_steps = 1 + len(team) + MAX_EXPAND_ROUNDS
        cur = 0
        emit(cur, total_steps, "بدء إعداد الهيكل العام...")

        master_prompt = f"""أنت مصمم مشروعات بحثية معتمد لنظام البكالوريا المصرية (الصف الثاني الثانوي 2026/2027).
المعطيات: العنوان: {title} | المادة: {subject} | اللغة: {lang} | النمط: {mode}
الفريق: {json.dumps(team, ensure_ascii=False)} | الأسئلة الفرعية: {json.dumps(qs, ensure_ascii=False)}

الضوابط الإلزامية (وزارة التربية والتعليم):
1. حجم البحث الكامل 3000-5000 كلمة (Express: 3600-4000، Guided: 4000-4800).
2. المقدمة المشتركة: 380-450 كلمة.
3. الخلاصة المشتركة: 380-450 كلمة.
4. المراجع: 5-6 مراجع موثقة بالكامل.
5. إقرار استخدام الذكاء الاصطناعي (ضابط إلزامي).
6. عرض تقديمي 6-8 شرائح.
7. التطبيق العملي (ضابط إلزامي): قسم مستقل من 220-300 كلمة يوضح الجانب التطبيقي (استبيان / مقابلة / تجربة / تحليل حالة / دراسة ميدانية) بخطوات تنفيذية ونتائج متوقعة.

أرجع JSON صالح فقط:
{{"title":"{title}","subject":"{subject}","language":"{lang}","theme_color":"{color}",
"ai_disclosure":"تم استخدام أدوات الذكاء الاصطناعي للمساعدة في البحث والتنظيم وفق ضوابط وزارة التربية والتعليم، مع فهم الطلاب الكامل ومراجعتهم وعدم النقل الحرفي.",
"cover":{{"ministry":"وزارة التربية والتعليم والتعليم الفني","directorate":"الإدارة التعليمية والمدرسة الثانوية","grade":"الصف الثاني الثانوي - نظام البكالوريا","academic_year":"2026 / 2027","subject":"{subject}","title":"{title}","team":{json.dumps(team, ensure_ascii=False)},"supervisor":"تحت إشراف معلم المادة"}},
"index":["الغلاف","الفهرس","المقدمة المشتركة","الأبحاث الفردية للطلاب","التطبيق العملي","الخلاصة والنتائج والتوصيات","المراجع وإقرار الذكاء الاصطناعي"],
"introduction":"مقدمة مشتركة شاملة (380-450 كلمة)...",
"conclusion":"خلاصة ونتائج وتوصيات مشتركة (380-450 كلمة)...",
"practical_application":"قسم التطبيق العملي (220-300 كلمة): المنهج والأداة (استبيان / مقابلة / تجربة)، خطوات التنفيذ، النتائج المتوقعة...",
"references":["مرجع 1 موثق كاملاً","مرجع 2 موثق كاملاً","مرجع 3 موثق كاملاً","مرجع 4 موثق كاملاً","مرجع 5 موثق كاملاً"],
"slides":[{{"slide_title":"شريحة 1","bullets":["نقطة","نقطة","نقطة"]}},{{"slide_title":"شريحة 2","bullets":["نقطة","نقطة","نقطة"]}},{{"slide_title":"شريحة 3","bullets":["نقطة","نقطة","نقطة"]}},{{"slide_title":"شريحة 4","bullets":["نقطة","نقطة","نقطة"]}},{{"slide_title":"شريحة 5","bullets":["نقطة","نقطة","نقطة"]}},{{"slide_title":"شريحة 6","bullets":["نقطة","نقطة","نقطة"]}}]}}"""

        master = self._call(
            master_prompt, 8192,
            ["cover", "introduction", "conclusion", "practical_application",
             "references", "ai_disclosure", "slides"]
        )
        cur += 1
        emit(cur, total_steps, "تم الهيكل العام + التطبيق العملي. بدء الأبحاث الفردية...")

        indiv = []
        for i, (student, q) in enumerate(zip(team, qs), 1):
            emit(cur, total_steps, f"({i}/{len(team)}) كتابة البحث الفردي: {student}")
            sec = self._generate_individual(title, subject, lang, student, q, i)
            indiv.append(sec)
            cur += 1
            emit(cur, total_steps, f"({i}/{len(team)}) اكتمل: {student} ({sec.get('word_count', 0)} كلمة)")
            time.sleep(1)

        master["individual_research"] = indiv

        attempts = 0
        while attempts < MAX_EXPAND_ROUNDS:
            total_words = count_total_words(master)
            if total_words >= TARGET_TOTAL_MIN:
                break
            attempts += 1
            emit(cur, total_steps, f"إجمالي الكلمات {total_words} < {TARGET_TOTAL_MIN} — توسيع تلقائي ({attempts}/{MAX_EXPAND_ROUNDS})...")

            for idx, sec in enumerate(master.get("individual_research") or []):
                sw = self._count_sec_words(sec)
                if sw < MIN_STUDENT_WORDS:
                    emit(cur, total_steps, f"توسيع البحث الفردي: {sec.get('student_name', '')} ({sw} كلمة)...")
                    try:
                        new_sec = self._expand_individual(title, subject, lang, sec)
                        if new_sec and self._count_sec_words(new_sec) > sw:
                            master["individual_research"][idx] = new_sec
                    except Exception:
                        pass

            if self._words(master.get("introduction", "")) < 320:
                emit(cur, total_steps, "توسيع المقدمة...")
                try:
                    txt = self._expand_text("المقدمة المشتركة", master.get("introduction", ""), 400)
                    if txt: master["introduction"] = txt
                except Exception: pass

            if self._words(master.get("conclusion", "")) < 320:
                emit(cur, total_steps, "توسيع الخلاصة...")
                try:
                    txt = self._expand_text("الخلاصة والنتائج والتوصيات", master.get("conclusion", ""), 400)
                    if txt: master["conclusion"] = txt
                except Exception: pass

            if self._words(master.get("practical_application", "")) < MIN_PRACTICAL_WORDS:
                emit(cur, total_steps, "توسيع التطبيق العملي...")
                try:
                    txt = self._expand_practical(title, subject, master.get("practical_application", ""))
                    if txt: master["practical_application"] = txt
                except Exception: pass

            cur += 1
            if cur >= total_steps:
                cur = total_steps - 1

        master["word_count_estimate"] = count_total_words(master)
        master["per_student_word_counts"] = [self._count_sec_words(s) for s in master.get("individual_research") or []]
        ok, issues, stats = validate_research(master)
        master["warnings"] = warnings + issues
        master["ministry_compliance"] = {"ok": ok, "issues": issues, "stats": stats}

        emit(total_steps, total_steps,
             f"اكتمل التوليد — {master['word_count_estimate']} كلمة | تقدير {stats.get('estimated_pages', '?')} صفحة"
             + ("" if ok else " ⚠"))
        return master

    def _count_sec_words(self, sec):
        w = 0
        for p in sec.get("paragraphs") or []:
            w += self._words(p)
        for k in sec.get("key_points") or []:
            w += self._words(k)
        return w

    def _generate_individual(self, title, subject, lang, student, question, idx):
        prompt = f"""اكتب البحث الفردي للطالب رقم {idx} في مشروع البكالوريا المصرية.
المشروع: {title} | المادة: {subject} | اللغة: {lang}
الطالب: {student} | سؤاله الفرعي: {question}

المطلوب: بحث فردي لا يقل عن 620 كلمة فعلياً (يفضل 650-750 كلمة) — 4 فقرات، كل فقرة 160-190 كلمة + 4-5 نقاط أساسية.
أرجع JSON فقط:
{{"student_name":"{student}","question":"{question}","heading":"عنوان البحث الفردي","paragraphs":["فقرة 1...","فقرة 2...","فقرة 3...","فقرة 4..."],"key_points":["نقطة 1","نقطة 2","نقطة 3","نقطة 4"]}}"""
        sec = self._call(prompt, 8192, ["student_name", "paragraphs", "key_points"])
        sw = self._count_sec_words(sec)
        sec["word_count"] = sw
        if sw < MIN_STUDENT_WORDS:
            prompt2 = prompt + f"\nالمحاولة السابقة أعطت {sw} كلمة فقط. وسّع الفقرات لـ 650+ كلمة إجمالاً."
            sec = self._call(prompt2, 8192, ["student_name", "paragraphs", "key_points"])
            sw = self._count_sec_words(sec)
            sec["word_count"] = sw
        return sec

    def _expand_individual(self, title, subject, lang, sec):
        student = sec.get("student_name", "")
        question = sec.get("question", "")
        existing = " ".join(sec.get("paragraphs") or []) + " " + " ".join(sec.get("key_points") or [])
        prompt = f"""لدينا بحث فردي للطالب {student} في مشروع البكالوريا ({title}) لمادة {subject} باللغة {lang}.
السؤال الفرعي: {question}
النص الحالي ({self._words(existing)} كلمة):
{existing}

المطلوب: إعادة كتابة البحث الفردي وتوسيعه ليصبح 650-750 كلمة فعلياً (4 فقرات، كل فقرة 170-200 كلمة) مع 4-5 نقاط أساسية.
أرجع JSON فقط:
{{"student_name":"{student}","question":"{question}","heading":"{sec.get('heading', 'عنوان البحث الفردي')}","paragraphs":["فقرة 1...","فقرة 2...","فقرة 3...","فقرة 4..."],"key_points":["نقطة 1","نقطة 2","نقطة 3","نقطة 4"]}}"""
        new_sec = self._call(prompt, 8192, ["student_name", "paragraphs", "key_points"])
        new_sec["word_count"] = self._count_sec_words(new_sec)
        return new_sec

    def _expand_text(self, kind, current_text, target_words=400):
        prompt = f"""لدينا نص بعنوان ({kind}) في مشروع بحثي، وعدد كلماته الحالي {self._words(current_text)} كلمة.
النص الحالي:
{current_text}

المطلوب: إعادة صياغته وتوسيعه ليصبح {target_words}-450 كلمة بأسلوب أكاديمي عربي رصين، دون تغيير المعنى.
أرجع JSON فقط: {{"text": "النص الموسع الكامل..."}}"""
        res = self._call(prompt, 4096, ["text"])
        return (res.get("text") or "").strip()

    def _expand_practical(self, title, subject, current_practical):
        prompt = f"""لدينا قسم "التطبيق العملي" في مشروع بحثي بعنوان ({title}) لمادة {subject}.
النص الحالي ({self._words(current_practical)} كلمة):
{current_practical}

المطلوب: توسيعه ليصبح 220-280 كلمة، يوضح منهج التطبيق (استبيان / مقابلة / تجربة / تحليل حالة) والعينة والأداة وخطوات التنفيذ والنتائج المتوقعة.
أرجع JSON فقط: {{"text": "النص الموسع..."}}"""
        res = self._call(prompt, 4096, ["text"])
        return (res.get("text") or "").strip()
