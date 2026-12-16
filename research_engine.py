"""research_engine.py — Ministry-compliant generator + practical application."""
import os, json, re, time, requests
from dotenv import load_dotenv
from validators import validate_research, count_total_words
from style_guard import find_ai_patterns, offending_sentences, apply_rewrites, summarise
from text_fix import fix_paper_lists
from ai_providers import QuotaExhausted
from source_check import check_references, apa_shape_issues, dedupe
import research_spec
from config import BASE_DIR
from database import get_all_settings

# الفريق: الرقم المعلن جايّ من research_spec نفسه، ومفيش قص صامت لأي عدد
# التطبيق بيسمح بيه. الحد الصلب 6 = نفس الحد اللي الفورم بيرفض فوقه.
TEAM_MIN = research_spec.TEAM_MIN
TEAM_MAX = research_spec.TEAM_MAX
MAX_TEAM_HARD_CAP = 6


def team_size_warning(team):
    """سطر واحد بيتكتب في البحث لما الفريق يبقى بره المدى المعلن."""
    n = len(team or [])
    if n < TEAM_MIN:
        return (f"عدد أفراد الفريق {n} — المواصفات المعلنة بتقول {TEAM_MIN}-{TEAM_MAX}، "
                "والتقييم فردي لكل طالب.")
    if n > TEAM_MAX:
        return (f"عدد أفراد الفريق {n} — المواصفات المعلنة بتقول {TEAM_MIN}-{TEAM_MAX} كحد أقصى.")
    return ""


def _spec_context():
    """Rules data the validator needs: the ten suggested topics per subject and
    the user's editable defaults for the unpublished formatting items."""
    import json as _json
    from pathlib import Path as _P
    ctx = {"topics": {}}
    try:
        ctx["topics"] = _json.loads((_P(BASE_DIR) / "topics.json").read_text(encoding="utf-8"))
    except Exception:
        ctx["topics"] = {}
    try:
        for key, value in (get_all_settings() or {}).items():
            # check_sources مش من بنود السبيك، بس المحرك بيقراه من هنا —
            # قبل كده الإعداد كان بيتحفظ وميتقراش (الإطفاء ما كانش بيعمل حاجة).
            if key.startswith("spec_") or key == "check_sources":
                ctx[key] = value
    except Exception:
        pass
    return ctx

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

    def _checkpoint(self, checkpoint_cb, state, stage):
        """بيحفظ آخر قسم خلص — البحث بيكمّل من هنا لما الحصة ترجع."""
        state["stage"] = stage
        if not checkpoint_cb:
            return
        try:
            checkpoint_cb(state)
        except RuntimeError:
            raise  # إيقاف من الواجهة لازم يطلع فوق
        except Exception:
            pass

    def generate_project(self, data, progress_cb=None, checkpoint_cb=None, resume=None):
        """يولّد البحث. resume = حالة محفوظة من محاولة سابقة، بيكمّل منها."""
        state = dict(resume or {})
        try:
            return self._generate_project(data, progress_cb, checkpoint_cb, state)
        except QuotaExhausted as exc:
            # الحالة بتروح مع الاستثناء عشان تتحفظ والبحث يكمّل بعدين
            exc.state = state
            raise

    def _generate_project(self, data, progress_cb, checkpoint_cb, state):
        def emit(step, total, msg):
            if progress_cb:
                try:
                    progress_cb(step, total, msg)
                except RuntimeError:
                    raise  # stop request from the UI
                except Exception:
                    pass

        if state.get("title"):
            # استكمال: كل المعطيات جايّة من الحالة المحفوظة مش من الفورم
            title = state["title"]
            subject = state.get("subject", "اللغة العربية")
            lang = state.get("language", "العربية")
            mode = state.get("mode", "express")
            color = state.get("theme_color", "أخضر زيتي / ذهبي")
            team = list(state.get("team") or [])
            qs = list(state.get("questions") or [])
            warnings = list(state.get("warnings") or [])
        else:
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
            if len(team) > MAX_TEAM_HARD_CAP:
                team = team[:MAX_TEAM_HARD_CAP]

            warnings = []
            team_note = team_size_warning(team)
            if team_note:
                warnings.append(team_note)

            qs = [q.strip() for q in (data.get("sub_questions") or "").splitlines() if q.strip()]
            while len(qs) < len(team):
                qs.append(f"محور فرعي {len(qs)+1}: دراسة تحليلية حول {title}")
            qs = qs[:len(team)]
            state.update({"title": title, "subject": subject, "language": lang,
                          "mode": mode, "theme_color": color, "team": team,
                          "questions": qs, "warnings": warnings})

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

قواعد الأسلوب (إلزامية — النص لازم يبان مكتوب بقلم طالب مجتهد، مش مولّد آلي):
- جمل متفاوتة الطول: جملة قصيرة حاسمة بين جمل أطول. ممنوع إيقاع واحد متكرر.
- حجة واحدة متصلة من أول الفقرة لآخرها، مش نقاط مرصوصة.
- ممنوع تمامًا: «في ختام هذا البحث»، «من الجدير بالذكر»، «لا يخفى على أحد»، «لا شك أن»، «تجدر الإشارة إلى أن»، «سنتناول في هذا البحث»، «في عصر التكنولوجيا»، «مما لا شك فيه»، «خلاصة القول».
- ممنوع تبدأ الفقرة بتعريف المصطلح ثم سرد خصائصه؛ ابدأ بموقف أو سؤال أو رقم.
- ممنوع تكرار الفكرة نفسها بصياغتين، وممنوع جملة تلخّص اللي قلته قبلها.
- ممنوع تعداد نقطي داخل المقدمة أو الخلاصة أو فقرات البحث الفردي — نثر متصل فقط.
- استخدم أرقامًا وأمثلة محلية (مصر) لما يناسب السياق بدل العموميات.

قواعد المراجع: 5-6 مراجع حقيقية موجودة فعلًا بصيغة APA 7، وكل مرجع لازم ينتهي بـ DOI حقيقي أو رابط يعمل.
ممنوع اختراع مرجع أو رابط. الاقتباس داخل النص بصيغة (المؤلف، السنة) ولازم يطابق قائمة المراجع.

أرجع JSON صالح فقط:
{{"title":"{title}","subject":"{subject}","language":"{lang}","theme_color":"{color}","main_question":"سؤال البحث الرئيسي للفريق كله (سؤال واحد يجمع كل الأسئلة الفرعية)",
"ai_disclosure":"تم استخدام أدوات الذكاء الاصطناعي للمساعدة في البحث والتنظيم وفق ضوابط وزارة التربية والتعليم، مع فهم الطلاب الكامل ومراجعتهم وعدم النقل الحرفي.",
"cover":{{"ministry":"وزارة التربية والتعليم والتعليم الفني","directorate":"الإدارة التعليمية والمدرسة الثانوية","grade":"الصف الثاني الثانوي - نظام البكالوريا","academic_year":"2026 / 2027","subject":"{subject}","title":"{title}","team":{json.dumps(team, ensure_ascii=False)},"supervisor":"تحت إشراف معلم المادة"}},
"index":["الغلاف","الفهرس","المقدمة المشتركة","الأبحاث الفردية للطلاب","التطبيق العملي","الخلاصة والنتائج والتوصيات","المراجع وإقرار الذكاء الاصطناعي"],
"introduction":"مقدمة مشتركة شاملة (380-450 كلمة)...",
"conclusion":"خلاصة ونتائج وتوصيات مشتركة (380-450 كلمة)...",
"practical_application":"قسم التطبيق العملي (220-300 كلمة): المنهج والأداة (استبيان / مقابلة / تجربة)، خطوات التنفيذ، النتائج المتوقعة...",
"references":["مرجع 1 موثق كاملاً","مرجع 2 موثق كاملاً","مرجع 3 موثق كاملاً","مرجع 4 موثق كاملاً","مرجع 5 موثق كاملاً"],
"slides":[{{"slide_title":"شريحة 1","bullets":["نقطة","نقطة","نقطة"]}},{{"slide_title":"شريحة 2","bullets":["نقطة","نقطة","نقطة"]}},{{"slide_title":"شريحة 3","bullets":["نقطة","نقطة","نقطة"]}},{{"slide_title":"شريحة 4","bullets":["نقطة","نقطة","نقطة"]}},{{"slide_title":"شريحة 5","bullets":["نقطة","نقطة","نقطة"]}},{{"slide_title":"شريحة 6","bullets":["نقطة","نقطة","نقطة"]}}]}}"""

        master = state.get("master")
        if not master:
            master = self._call(
                master_prompt, 8192,
                ["cover", "introduction", "conclusion", "practical_application",
                 "references", "ai_disclosure", "slides"]
            )
            state["master"] = master
            cur += 1
            emit(cur, total_steps, "تم الهيكل العام + التطبيق العملي. بدء الأبحاث الفردية...")
            self._checkpoint(checkpoint_cb, state, "master")

        indiv = list(state.get("individual") or [])
        if indiv:
            cur += len(indiv)
            emit(cur, total_steps, f"استكمال من آخر قسم محفوظ: {len(indiv)} بحث فردي جاهز.")
        for i, (student, q) in enumerate(zip(team, qs), 1):
            if i <= len(indiv):
                continue
            emit(cur, total_steps, f"({i}/{len(team)}) كتابة البحث الفردي: {student}")
            sec = self._generate_individual(title, subject, lang, student, q, i)
            indiv.append(sec)
            cur += 1
            emit(cur, total_steps, f"({i}/{len(team)}) اكتمل: {student} ({sec.get('word_count', 0)} كلمة)")
            state["individual"] = indiv
            self._checkpoint(checkpoint_cb, state, f"individual:{i}")
            time.sleep(1)

        master["individual_research"] = indiv
        if not str(master.get("main_question") or "").strip():
            master["main_question"] = f"إلى أي مدى {title}؟"
        _shared = (self._words(master.get("introduction"))
                   + self._words(master.get("conclusion"))
                   + self._words(master.get("practical_application")))
        _indiv = sum(self._count_sec_words(sec) for sec in indiv)
        master["word_budget"] = {"shared": _shared, "individual": _indiv,
                                 "total": _shared + _indiv,
                                 "target": [TARGET_TOTAL_MIN, 5000]}
        _minutes = research_spec.PRESENTATION_MINUTES
        master["presentation_plan"] = {
            "total_minutes": _minutes,
            "per_student_minutes": max(1, _minutes // max(1, len(team))),
            "students": [{"name": s.get("student_name", ""), "question": s.get("question", "")}
                         for s in indiv],
        }

        attempts = MAX_EXPAND_ROUNDS if state.get("expand_done") else 0
        while attempts < MAX_EXPAND_ROUNDS:
            total_words = count_total_words(master)
            if total_words >= TARGET_TOTAL_MIN:
                break

            short_sections = [i for i, sec in enumerate(master.get("individual_research") or [])
                              if self._count_sec_words(sec) < MIN_STUDENT_WORDS]
            intro_short = self._words(master.get("introduction", "")) < 320
            concl_short = self._words(master.get("conclusion", "")) < 320
            prac_short = self._words(master.get("practical_application", "")) < MIN_PRACTICAL_WORDS
            if not (short_sections or intro_short or concl_short or prac_short):
                emit(cur, total_steps,
                     f"إجمالي الكلمات {total_words} أقل من المستهدف {TARGET_TOTAL_MIN}، "
                     "وكل قسم داخل الحد الأدنى — مفيش قسم محتاج توسيع.")
                break

            attempts += 1
            before_total = total_words
            emit(cur, total_steps, f"إجمالي الكلمات {total_words} < {TARGET_TOTAL_MIN} — توسيع تلقائي ({attempts}/{MAX_EXPAND_ROUNDS})...")

            for idx, sec in enumerate(master.get("individual_research") or []):
                sw = self._count_sec_words(sec)
                if sw < MIN_STUDENT_WORDS:
                    emit(cur, total_steps, f"توسيع البحث الفردي: {sec.get('student_name', '')} ({sw} كلمة)...")
                    try:
                        new_sec = self._expand_individual(title, subject, lang, sec)
                        if new_sec and self._count_sec_words(new_sec) > sw:
                            master["individual_research"][idx] = new_sec
                    except QuotaExhausted:
                        raise
                    except Exception:
                        pass

            if intro_short:
                emit(cur, total_steps, "توسيع المقدمة...")
                try:
                    txt = self._expand_text("المقدمة المشتركة", master.get("introduction", ""), 400)
                    if txt: master["introduction"] = txt
                except QuotaExhausted:
                    raise
                except Exception: pass

            if concl_short:
                emit(cur, total_steps, "توسيع الخلاصة...")
                try:
                    txt = self._expand_text("الخلاصة والنتائج والتوصيات", master.get("conclusion", ""), 400)
                    if txt: master["conclusion"] = txt
                except QuotaExhausted:
                    raise
                except Exception: pass

            if prac_short:
                emit(cur, total_steps, "توسيع التطبيق العملي...")
                try:
                    txt = self._expand_practical(title, subject, master.get("practical_application", ""))
                    if txt: master["practical_application"] = txt
                except QuotaExhausted:
                    raise
                except Exception: pass

            cur += 1
            if cur >= total_steps:
                cur = total_steps - 1
            if count_total_words(master) <= before_total:
                emit(cur, total_steps, "التوسيع ماضافش كلمات جديدة — وقفت محاولات التوسيع.")
                break

        if not state.get("expand_done"):
            state["expand_done"] = True
            self._checkpoint(checkpoint_cb, state, "expand")

        # ---- بوابة المصادر: أي مرجع مش بيتحقق منه بيتشال، ومفيش اختراع ----
        _check_sources = str(_spec_context().get("check_sources", "1")) != "0"
        master["references"] = dedupe(master.get("references") or [])
        if _check_sources:
            emit(cur, total_steps, "التحقق من المصادر (DOI / الروابط)...")
            check = check_references(master["references"])
        else:
            emit(cur, total_steps, "التحقق من المصادر مقفول من الإعدادات — المراجع هتتسلم زي ما هي.")
            check = {"mode": "off", "verified": [], "no_locator": [], "dropped": [],
                     "errored": [], "blocked": [], "details": [], "errors": 0}
            warnings.append("التحقق من المصادر مقفول من الإعدادات — راجع كل مرجع بنفسك قبل التسليم.")
        dropped_total = len(check["dropped"])
        # المراجع المرفوضة آليًا (403/429/5xx) بتتجمّع من كل الجولات، عشان
        # جولة إعادة توليد المراجع ما ترميهاش من غير ما حد يشوفها.
        blocked_all = list(check.get("blocked") or [])
        if check["mode"] == "checked" and _check_sources and len(check["verified"]) < 3:
            emit(cur, total_steps, f"المصادر المتحققة {len(check['verified'])} فقط — محاولة إعادة توليد المراجع...")
            try:
                fresh = self._regenerate_references(title, subject, lang)
                if fresh:
                    master["references"] = dedupe(fresh)
                    check = check_references(master["references"])
                    dropped_total += len(check["dropped"])
                    blocked_all += [b for b in (check.get("blocked") or []) if b not in blocked_all]
            except QuotaExhausted:
                raise
            except Exception as exc:
                emit(cur, total_steps, f"تعذر إعادة توليد المراجع: {str(exc)[:80]}")
        if check["mode"] == "checked":
            master["references"] = (check["verified"] + check["no_locator"]
                                    + (check.get("errored") or [])
                                    + blocked_all)
            if dropped_total:
                warnings.append(f"اتشال {dropped_total} مرجع لأن رابطه أو DOI بتاعه مش بيتحقق منه.")
            if check["no_locator"]:
                warnings.append(f"{len(check['no_locator'])} مرجع بدون رابط أو DOI — راجعه بنفسك.")
            if check.get("errored"):
                warnings.append(f"{len(check['errored'])} مرجع تعذر التحقق منه دلوقتي (مشكلة اتصال) — راجعه بنفسك.")
            if blocked_all:
                warnings.append(f"{len(blocked_all)} مرجع الموقع بتاعه بيرفض الفحص الآلي (403/429/5xx) — سيبته في القايمة وبيتهيألك تراجعه بنفسك.")
            if len(master["references"]) < 3:
                warnings.append("المراجع المتحققة أقل من 3 — ضيف مراجع موثوقة قبل التسليم.")
        elif check["mode"] == "offline":
            warnings.append("تعذر التحقق من المصادر (مفيش اتصال) — راجع المراجع بنفسك.")
        apa = apa_shape_issues(master["references"])
        if apa:
            warnings.append(f"{len(apa)} مرجع مش مكتوب بصيغة APA 7 بشكل كامل.")
        _verified_set = set(check["verified"])
        master["reference_flags"] = [
            "verified" if ref in _verified_set else "needs_check"
            for ref in master["references"]
        ]
        master["reference_check"] = {
            "mode": check["mode"],
            "verified": len(check["verified"]),
            "no_locator": len(check["no_locator"]),
            "dropped": dropped_total,
            "errored": len(check.get("errored") or []),
            "blocked": len(blocked_all),
        }

        # ---- بوابة الأسلوب: بصمات النص الآلي ----
        style_issues = find_ai_patterns(master)
        if style_issues:
            emit(cur, total_steps, f"إعادة صياغة {len(style_issues)} موضع بأسلوب بشري...")
            try:
                targets = offending_sentences(master, style_issues)
                if targets:
                    mapping = self._rewrite_ai_sentences(targets)
                    apply_rewrites(master, mapping)
                    style_issues = find_ai_patterns(master)
                    emit(cur, total_steps,
                         f"باقي {len(style_issues)} نمط أسلوبي بعد إعادة الصياغة (العدد الحقيقي بعد الفحص).")
            except QuotaExhausted:
                raise
            except Exception as exc:
                emit(cur, total_steps, f"تعذر إعادة الصياغة: {str(exc)[:80]}")
        master["style_check"] = {"remaining": len(style_issues), "kinds": summarise(style_issues)}
        if style_issues:
            warnings.append(f"فاضل {len(style_issues)} نمط أسلوبي محتاج مراجعة بشرية قبل التسليم.")

        master["word_count_estimate"] = count_total_words(master)
        master["per_student_word_counts"] = [self._count_sec_words(s) for s in master.get("individual_research") or []]
        # ---- تصليحات نصية حتمية قبل أي فحص أو تصدير ----
        # عنوان القسم لازم يبقى عنوان البحث الكامل، مش سؤال تاني كتبه الموديل
        for _sec in master.get("individual_research") or []:
            _sec["heading"] = title
        master["text_fix_changes"] = fix_paper_lists(master)

        spec_result = research_spec.check(master, ctx=_spec_context())
        master["spec_check"] = spec_result
        if spec_result["failed"]:
            failing = "، ".join(research_spec.failing_labels(spec_result))
            warnings.append(f"{spec_result['failed']} بند مواصفات مش متحقق: {failing[:140]}")
        if spec_result["manual"]:
            warnings.append(f"{spec_result['manual']} بند بيتأكد منك أو من المعلم، مش من التطبيق.")
        if spec_result["defaults"]:
            warnings.append(f"{spec_result['defaults']} بند تنسيق مفيش له مواصفات رسمية منشورة — افتراضات تقدر تعدلها من الإعدادات.")

        ok, issues, stats = validate_research(master)
        master["warnings"] = warnings + issues
        master["ministry_compliance"] = {"ok": ok, "issues": issues, "stats": stats}

        emit(total_steps, total_steps,
             f"اكتمل التوليد — {master['word_count_estimate']} كلمة | تقدير {stats.get('estimated_pages', '?')} صفحة"
             + ("" if ok else " ⚠"))
        return master

    def _rewrite_ai_sentences(self, sentences):
        prompt = f"""أنت محرر لغوي عربي. الجمل دي من بحث طلابي وباين عليها إنها مكتوبة بآلية.
أعد صياغتها بأسلوب بشري طبيعي: جمل متفاوتة الطول، ربط حقيقي بالمعنى، بدون عبارات جاهزة.
ممنوع: «في ختام هذا البحث»، «من الجدير بالذكر»، «لا يخفى على أحد»، «لا شك أن»، «تجدر الإشارة إلى أن».
ممنوع تكرار الفكرة بصياغتين. حافظ على المعنى والمعلومات كما هي.

الجمل:
{json.dumps(sentences, ensure_ascii=False, indent=1)}

أرجع JSON فقط: {{"rewrites": [{{"old": "الجملة الأصلية بالحرف", "new": "الصياغة الجديدة"}}]}}"""
        res = self._call(prompt, 4096, ["rewrites"])
        mapping = {}
        for item in res.get("rewrites") or []:
            if isinstance(item, dict) and item.get("old") and item.get("new"):
                mapping[str(item["old"])] = str(item["new"])
        return mapping

    def _regenerate_references(self, title, subject, lang):
        prompt = f"""مشروع بحثي بعنوان ({title}) لمادة {subject} باللغة {lang}.
المراجع الحالية مش متحققة. اقترح 5 مراجع أكاديمية حقيقية موجودة فعلًا (كتب أو مقالات محكمة) بصيغة APA 7،
وكل مرجع لازم ينتهي برابط يعمل أو DOI حقيقي. ممنوع اختراع مرجع أو رابط.
أرجع JSON فقط: {{"references": ["مرجع 1", "مرجع 2", "مرجع 3", "مرجع 4", "مرجع 5"]}}"""
        res = self._call(prompt, 2048, ["references"])
        return [str(r).strip() for r in (res.get("references") or []) if str(r).strip()]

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
لازم تحدد للطالب دورًا مختلفًا عن باقي الفريق (role) والجزء اللي نفذه بنفسه (executed_part) — التقييم فردي.
قواعد الأسلوب (إلزامية — النص لازم يبان مكتوب بقلم طالب مجتهد، مش مولّد آلي):
- جمل متفاوتة الطول: جملة قصيرة حاسمة بين جمل أطول. ممنوع إيقاع واحد متكرر.
- حجة واحدة متصلة من أول الفقرة لآخرها، مش نقاط مرصوصة.
- ممنوع تمامًا: «في ختام هذا البحث»، «من الجدير بالذكر»، «لا يخفى على أحد»، «لا شك أن»، «تجدر الإشارة إلى أن»، «سنتناول في هذا البحث»، «في عصر التكنولوجيا»، «مما لا شك فيه»، «خلاصة القول».
- ممنوع تبدأ الفقرة بتعريف المصطلح ثم سرد خصائصه؛ ابدأ بموقف أو سؤال أو رقم.
- ممنوع تكرار الفكرة نفسها بصياغتين، وممنوع جملة تلخّص اللي قلته قبلها.
- ممنوع تعداد نقطي داخل المقدمة أو الخلاصة أو فقرات البحث الفردي — نثر متصل فقط.
- استخدم أرقامًا وأمثلة محلية (مصر) لما يناسب السياق بدل العموميات.

قواعد المراجع: 5-6 مراجع حقيقية موجودة فعلًا بصيغة APA 7، وكل مرجع لازم ينتهي بـ DOI حقيقي أو رابط يعمل.
ممنوع اختراع مرجع أو رابط. الاقتباس داخل النص بصيغة (المؤلف، السنة) ولازم يطابق قائمة المراجع.

أرجع JSON فقط:
{{"student_name":"{student}","question":"{question}","heading":"عنوان البحث الفردي","role":"دور الطالب في الفريق (مثال: جمع المصادر وتحليل الاستبيان)","executed_part":"الجزء اللي الطالب نفذه بنفسه بالتفصيل","paragraphs":["فقرة 1...","فقرة 2...","فقرة 3...","فقرة 4..."],"key_points":["نقطة 1","نقطة 2","نقطة 3","نقطة 4"]}}"""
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
        for keep in ("role", "executed_part"):
            if not str(new_sec.get(keep) or "").strip() and str(sec.get(keep) or "").strip():
                new_sec[keep] = sec.get(keep)
        new_sec["word_count"] = self._count_sec_words(new_sec)
        return new_sec

    def _expand_text(self, kind, current_text, target_words=400):
        prompt = f"""لدينا نص بعنوان ({kind}) في مشروع بحثي، وعدد كلماته الحالي {self._words(current_text)} كلمة.
النص الحالي:
{current_text}

المطلوب: إعادة صياغته وتوسيعه ليصبح {target_words}-450 كلمة بأسلوب أكاديمي عربي طبيعي (جمل متفاوتة الطول، حجة متصلة)، دون تغيير المعنى.
ممنوع العبارات الجاهزة: «في ختام هذا البحث»، «من الجدير بالذكر»، «لا شك أن»، «تجدر الإشارة إلى أن».
أرجع JSON فقط: {{"text": "النص الموسع الكامل..."}}"""
        res = self._call(prompt, 4096, ["text"])
        return (res.get("text") or "").strip()

    def _expand_practical(self, title, subject, current_practical):
        prompt = f"""لدينا قسم "التطبيق العملي" في مشروع بحثي بعنوان ({title}) لمادة {subject}.
النص الحالي ({self._words(current_practical)} كلمة):
{current_practical}

المطلوب: توسيعه ليصبح 220-280 كلمة نثر متصل بدون تعداد نقطي، يوضح منهج التطبيق (استبيان / مقابلة / تجربة / تحليل حالة) والعينة والأداة وخطوات التنفيذ والنتائج المتوقعة.
أرجع JSON فقط: {{"text": "النص الموسع..."}}"""
        res = self._call(prompt, 4096, ["text"])
        return (res.get("text") or "").strip()
