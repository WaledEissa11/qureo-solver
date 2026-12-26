"""pdf_builder.py — text-based Arabic RTL PDF via fpdf2 + fallback + sanitization."""
import re
from pathlib import Path
import code_guard
import arabic_reshaper
from bidi.algorithm import get_display
from fpdf import FPDF

BASE = Path(__file__).parent

# ── لغة المستند ──────────────────────────────────────────────
# واجهة الموقع عربية دايمًا؛ ده بيخصّ المستند نفسه بس.
_EN = False
try:
    from subject_names import subj_en as _subj_en
except Exception:  # الملف ناقص؟ منكسرش التصدير
    def _subj_en(s):
        return s


def _subj(s):
    """اسم المادة بالشكل اللي يليق بلغة المستند."""
    return _subj_en(s) if _EN else s

_AR_RE = re.compile(r"[\u0600-\u06FF]")


def _t(ar, en):
    """نص المستند حسب لغته."""
    return en if _EN else ar


def _dir():
    """اتجاه المحاذاة حسب لغة المستند."""
    return "L" if _EN else "R"

# المحارف المسموح بها: ASCII + Latin-1 + كل نطاقات العربية + علامات الترقيم والرموز الشائعة
_ALLOWED_RE = re.compile(
    r"[^\u0000-\u007F\u00A0-\u00FF"
    r"\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF"
    r"\u2000-\u206F\u2190-\u21FF\u2200-\u22FF\u25A0-\u25FF]"
)


def _sanitize(text):
    """إزالة أي محارف غير مدعومة (تايلاندي، CJK، إيموجي، إلخ)."""
    return _ALLOWED_RE.sub("", str(text or ""))


FONT_PATTERNS = (
    "Cairo-Regular.ttf",
    "DroidNaskh-Regular.ttf",
    "NotoNaskhArabic-Regular.ttf",
    "NotoSansArabic-Regular.ttf",
    "*Arabic*.ttf",
    "*Naskh*.ttf",
)

FONT_DIRS = (
    Path("/system/fonts"),                      # أندرويد / Termux
    Path("/usr/share/fonts"),                   # لينكس
    Path("/usr/local/share/fonts"),
    Path.home() / ".fonts",
    Path.home() / ".local" / "share" / "fonts",
)


def _font_candidates():
    # Amiri أولاً: خط عربي كامل فيه الأقواس وعلامات الترقيم واللاتيني.
    # خطوط Noto العربية ناقصة منها ( ) و / — عشان كده الاقتباسات كانت
    # بتطلع "(بوجلال .2006)" والروابط مشوهة.
    cands = [
        BASE / "fonts" / "Amiri-Regular.ttf",
        BASE / "fonts" / "Cairo-Regular.ttf",
    ]
    for d in FONT_DIRS:
        try:
            if not d.exists():
                continue
            for pat in FONT_PATTERNS:
                cands.extend(sorted(d.glob(pat)))
                cands.extend(sorted(d.rglob(pat)))
        except Exception:
            continue
    return cands


LATIN_PATTERNS = (
    "Roboto-Regular.ttf",
    "NotoSans-Regular.ttf",
    "DroidSans.ttf",
    "DejaVuSans.ttf",
    "LiberationSans-Regular.ttf",
)


def _latin_candidates():
    cands = []
    for d in FONT_DIRS:
        try:
            if not d.exists():
                continue
            for pat in LATIN_PATTERNS:
                cands.extend(sorted(d.glob(pat)))
                cands.extend(sorted(d.rglob(pat)))
        except Exception:
            continue
    return cands


_PCT_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")


def _shape(text):
    clean = _sanitize(text)
    if _EN and not _AR_RE.search(clean):
        # إنجليزي خالص: مفيش تشكيل ولا bidi (bidi بيقلب ترقيمه ومسافاته)
        return clean
    # bidi بيطلع "%60" بدل "60%"، فبنقدّم الـ % منطقيًا عشان تطلع صح.
    if "%" in clean:
        clean = _PCT_RE.sub(lambda m: "%" + m.group(1), clean)
    try:
        reshaped = arabic_reshaper.reshape(clean)
        return get_display(reshaped)
    except Exception:
        return clean


def _pick_font():
    for f in _font_candidates():
        try:
            if f.exists() and f.stat().st_size > 10000:
                return f
        except Exception:
            pass
    raise RuntimeError(
        "No Arabic font found. Put Cairo-Regular.ttf in the fonts/ folder of the project, "
        "or install an Arabic font (NotoNaskhArabic / DroidNaskh)."
    )


def _pick_latin_font():
    for f in _latin_candidates():
        try:
            if f.exists() and f.stat().st_size > 10000:
                return f
        except Exception:
            pass
    return None


def _split_long_words(text, max_chars=80):
    words = _sanitize(text).split()
    out = []
    for w in words:
        if len(w) > max_chars:
            for i in range(0, len(w), max_chars):
                out.append(w[i:i + max_chars])
        else:
            out.append(w)
    return " ".join(out)


class _PDF(FPDF):
    def footer(self):
        if self.page_no() == 1:
            return
        self.set_y(-14)
        self.set_font("DocFont", size=9)
        self.set_text_color(120, 120, 120)
        self.cell(0, 8, _shape(str(self.page_no())), align="C")


def build_pdf_bytes(data):
    global _EN
    _EN = str((data or {}).get("language") or "").strip().lower().startswith("en")
    font_path = _pick_font()
    latin_path = _pick_latin_font()

    pdf = _PDF(format="A4")
    pdf.set_margins(15, 15, 15)
    pdf.set_auto_page_break(True, margin=18)
    pdf.add_font("DocFont", "", str(font_path))

    if latin_path:
        pdf.add_font("LatinFont", "", str(latin_path))
        try:
            pdf.set_fallback_fonts(["LatinFont"])
        except Exception:
            pass

    pdf.add_page()

    def para(text, size=12, h=7, align=None, color=(15, 23, 42), before=0, after=0):
        align = align or _dir()
        text = code_guard.break_inline_code(text)
        if before:
            pdf.ln(before)
        pdf.set_font("DocFont", size=size)
        pdf.set_text_color(*color)
        for line in str(text or "").split("\n"):
            s = line.strip()
            if not s:
                continue
            if code_guard.is_fence(s):
                continue  # علامة البلوك مش نص يتطبع في البحث
            if code_guard.is_code_line(s):
                # كود: شمال زي ما هو، من غير تشكيل ولا bidi — الـ bidi بيقلب
                # ترتيب الرموز والمسافات والكود يطلع خرابة. والمسافات اللي
                # في أول السطر (المسافة البادئة) بتفضل زي ما هي.
                pdf.multi_cell(w=0, h=h, txt=line.rstrip(), align="L",
                               new_x="LMARGIN", new_y="NEXT")
                continue
            safe = _split_long_words(s)
            # التقسيم لسطور بيحصل على النص المنطقي (قبل البيدي)، وبعدين كل
            # سطر بيتشكّل لوحده. لو شكّلنا الفقرة كلها الأول وبعدين سيبنا
            # fpdf2 يلفّها، السطور بتطلع بترتيب مقلوب لأن get_display بيقلب
            # النص كله قبل اللف.
            maxw = pdf.w - pdf.l_margin - pdf.r_margin
            _whole = _shape(safe)
            try:
                _fits_one_line = pdf.get_string_width(_whole) <= maxw
            except Exception:
                _fits_one_line = True
            if _fits_one_line:
                if _whole.strip():
                    pdf.multi_cell(w=0, h=h, txt=_whole, align=align,
                                   new_x="LMARGIN", new_y="NEXT")
                continue
            words = safe.split()
            lines, cur = [], ""
            for wd in words:
                trial = (cur + " " + wd).strip()
                try:
                    fits = pdf.get_string_width(_shape(trial)) <= maxw
                except Exception:
                    fits = True
                if fits or not cur:
                    cur = trial
                else:
                    lines.append(cur)
                    cur = wd
            if cur:
                lines.append(cur)
            for ln in lines:
                shaped = _shape(ln)
                if not shaped.strip():
                    continue
                pdf.multi_cell(
                    w=0, h=h, txt=shaped, align=align,
                    new_x="LMARGIN", new_y="NEXT",
                )
        if after:
            pdf.ln(after)

    c = data.get("cover") or {}
    RED, BLUE, DARK = (200, 30, 30), (25, 60, 175), (20, 20, 20)

    def label(t):
        para(t, 12, 7.5, "C", RED, before=5)

    def value(t, size=15):
        t = str(t or "").strip()
        if t:
            para(t, size, size * 0.55, "C", BLUE, after=2)
        else:
            pdf.ln(size * 0.8)

    pdf.set_draw_color(120, 120, 120)
    pdf.set_line_width(0.4)
    pdf.rect(10, 10, 190, 277)
    pdf.ln(16)
    para(_t("مشروع بحثي في مادة ", "Research Project in ") + str(_subj(data.get("subject", ""))), 12, 7.5, "C", DARK, after=12)
    label(_t("الموضوع", "Topic"))
    value(data.get("title", ""), 17)
    label(_t("فريق البحث", "Research Team"))
    for name in c.get("team") or []:
        value(str(name), 15)
    label(_t("الصف", "Grade"))
    value(c.get("grade"), 14)
    label(_t("اسم المدرسة", "School"))
    value(c.get("school"), 14)
    label(_t("اسم المدرس", "Teacher"))
    value(c.get("teacher") or c.get("supervisor"), 14)
    pdf.ln(14)
    para(_t("العام الدراسي: ", "Academic Year: ") + str(c.get("academic_year", "")), 13, 8, "C", DARK)

    pdf.add_page()
    para(_t("فهرس البحث", "Table of Contents"), 18, 10, _dir(), (15, 82, 87), after=4)
    for i, item in enumerate(data.get("index") or [], 1):
        para(f"{i}. {item}", 12, 7)

    pdf.add_page()
    para(_t("المقدمة المشتركة", "Introduction"), 18, 10, _dir(), (15, 82, 87), after=4)
    para(data.get("introduction", ""), 13, 7.5)

    for i, sec in enumerate(data.get("individual_research") or [], 1):
        pdf.add_page()
        # اسم الطالب في شريط غامق
        try:
            _fam = getattr(pdf, "font_family", None) or "Ar"
            pdf.set_fill_color(15, 82, 87)
            pdf.set_text_color(255, 255, 255)
            pdf.set_font(_fam, "", 16)
            pdf.set_x(8)
            pdf.multi_cell(pdf.w - 16, 10, _shape(_t(f"البحث الفردي {i} — ", f"Individual Research {i} — ") + str(sec.get('student_name', ''))), align=_dir(), fill=True)
            pdf.ln(3)
        except Exception:
            para(_t(f"البحث الفردي {i} — ", f"Individual Research {i} — ") + str(sec.get('student_name', '')), 16, 10, _dir(), (15, 82, 87))
        # السؤال الفرعي في صندوق
        try:
            _fam2 = getattr(pdf, "font_family", None) or "Ar"
            pdf.set_draw_color(15, 82, 87)
            pdf.set_line_width(0.4)
            pdf.set_fill_color(245, 247, 250)
            pdf.set_text_color(71, 85, 105)
            pdf.set_font(_fam2, "", 11)
            pdf.set_x(8)
            pdf.multi_cell(pdf.w - 16, 6.5, _shape(_t("السؤال الفرعي: ", "Research question: ") + str(sec.get("question", ""))), align=_dir(), border=1, fill=True)
            pdf.ln(3)
        except Exception:
            para(_t("السؤال الفرعي: ", "Research question: ") + str(sec.get("question", "")), 11, 6.5, _dir(), (71, 85, 105))
        if sec.get("role"):
            para(_t("الدور: ", "Role: ") + str(sec.get("role", "")), 11, 6.5, _dir(), (71, 85, 105))
        if sec.get("executed_part"):
            para(_t("الجزء المنفذ: ", "Part executed: ") + str(sec.get("executed_part", "")), 11, 6.5, _dir(), (71, 85, 105))
        if sec.get("heading"):
            para(sec["heading"], 13.5, 8, _dir(), (15, 82, 87))
        for p in sec.get("paragraphs") or []:
            para(p, 13, 7.5)
        kp = sec.get("key_points") or []
        if kp:
            para(_t("أهم النقاط:", "Key Points:"), 12.5, 7, _dir(), (15, 82, 87))
            for k in kp:
                para("• " + str(k), 11.5, 6.8)
        if sec.get("word_count"):
            para(_t(f"(عدد الكلمات: {sec['word_count']})", f"(Word count: {sec['word_count']})"), 10, 6, _dir(), (100, 116, 139))

    practical = data.get("practical_application") or ""
    if practical.strip():
        pdf.add_page()
        para(_t("التطبيق العملي", "Practical Application"), 18, 10, _dir(), (15, 82, 87), after=4)
        para(practical, 13, 7.5)

    pdf.add_page()
    para(_t("الخلاصة والنتائج والتوصيات", "Conclusion and Recommendations"), 18, 10, _dir(), (15, 82, 87), after=4)
    para(data.get("conclusion", ""), 13, 7.5)

    pdf.add_page()
    para(_t("المراجع والمصادر", "References"), 18, 10, _dir(), (15, 82, 87), after=4)
    _flags = data.get("reference_flags") or []
    if _flags:
        _rc = data.get("reference_check") or {}
        _v = sum(1 for f in _flags if f == "verified")
        _total = max(int(_rc.get("candidates") or 0), _v, len(_flags))
        _note_ar = (f"روابط المصادر اللي اتفتحت آليًا: {_v} من {_total} — كل مرجع اتفتح واتطابق عنوانه"
                    if _v >= _total else
                    f"روابط المصادر اللي اتفتحت آليًا: {_v} من {_total} — الباقي افتحه بنفسك قبل التسليم")
        _note_en = (f"Source links checked automatically: {_v} of {_total} — every listed reference was opened and its title matched"
                    if _v >= _total else
                    f"Source links checked automatically: {_v} of {_total} — open the rest yourself before submitting")
        para(_t(_note_ar, _note_en), 10.5, 6, _dir(), (100, 116, 139), after=2)
    for i, ref in enumerate(data.get("references") or [], 1):
        _mark = _t("  (محتاج مراجعة)", "  (needs review)") if (_flags and i - 1 < len(_flags) and _flags[i - 1] == "needs_check") else ""
        _ref_str = str(ref or "")
        _doi_url = None
        for _sep in ("https://doi.org/", "http://doi.org/", "https://", "http://"):
            _idx = _ref_str.find(_sep)
            if _idx > 0:
                _doi_url = _ref_str[_idx:].strip()
                _ref_str = _ref_str[:_idx].strip().rstrip(".")
                break
        if _doi_url:
            para(f"{i}. {_ref_str}{_mark}", 12, 7)
            para(_doi_url, 10, 6, "L", (37, 99, 235))
        else:
            para(f"{i}. {_ref_str}{_mark}", 12, 7)
    if data.get("ai_disclosure"):
        pdf.ln(8)
        para(_t("إقرار استخدام أدوات الذكاء الاصطناعي:", "AI Use Disclosure:"), 12.5, 7, _dir(), (180, 83, 9))
        para(data["ai_disclosure"], 11.5, 6.8)

    return bytes(pdf.output())
