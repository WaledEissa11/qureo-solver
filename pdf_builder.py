"""pdf_builder.py — text-based Arabic RTL PDF via fpdf2 + fallback + sanitization."""
import re
from pathlib import Path
import arabic_reshaper
from bidi.algorithm import get_display
from fpdf import FPDF

BASE = Path(__file__).parent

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


def _is_english(data):
    value = str(data.get("language") or (data.get("cover") or {}).get("language") or "").strip().lower()
    return value in ("english", "en", "en-us", "en-gb")


def _build_english_pdf(data):
    """Render English documents as true left-to-right text without Arabic shaping."""
    font_path = _pick_latin_font() or _pick_font()
    pdf = _PDF(format="A4")
    pdf.set_margins(18, 17, 18)
    pdf.set_auto_page_break(True, margin=18)
    pdf.add_font("DocFont", "", str(font_path))
    pdf.add_page()

    def line(text, size=11, bold=False, align="L", color=(25, 35, 50), gap=3):
        text = _sanitize(text)
        if not text.strip():
            pdf.ln(gap)
            return
        pdf.set_font("DocFont", size=size)
        pdf.set_text_color(*color)
        pdf.multi_cell(0, 6.5 if size < 16 else 8, text, align=align)
        if gap:
            pdf.ln(gap)

    cover = data.get("cover") or {}
    line(cover.get("ministry") or "Ministry of Education and Technical Education",
         15, align="C", color=(15, 82, 87), gap=8)
    line(cover.get("grade", ""), 12, align="C")
    line("Academic Year: " + str(cover.get("academic_year", "")), 11, align="C", gap=12)
    line("Subject: " + str(data.get("subject", "")), 13, align="C", color=(15, 82, 87))
    line(data.get("title", ""), 21, align="C", color=(15, 23, 42), gap=12)
    line("Research Team", 13, align="C", color=(15, 82, 87))
    for name in cover.get("team") or []:
        line(str(name), 12, align="C", gap=1)
    pdf.add_page()
    line("Table of Contents", 17, color=(15, 82, 87), gap=6)
    for index, item in enumerate(data.get("index") or [], 1):
        line(f"{index}. {item}")
    pdf.add_page()
    line("Introduction", 17, color=(15, 82, 87))
    line(data.get("introduction", ""), 11)
    for index, section in enumerate(data.get("individual_research") or [], 1):
        pdf.add_page()
        line(f"Individual Research {index} — {section.get('student_name', '')}",
             15, color=(15, 82, 87))
        for key, label in (("question", "Research Question"), ("role", "Role"),
                           ("executed_part", "Assigned Contribution")):
            if section.get(key):
                line(f"{label}: {section[key]}", 10, color=(71, 85, 105))
        if section.get("heading"):
            line(section["heading"], 13, color=(15, 82, 87))
        for paragraph in section.get("paragraphs") or []:
            line(paragraph, 11)
        if section.get("key_points"):
            line("Key Points", 12, color=(15, 82, 87))
            for point in section["key_points"]:
                line("• " + str(point), 10)
    if str(data.get("practical_application") or "").strip():
        pdf.add_page()
        line("Practical Application", 17, color=(15, 82, 87))
        line(data["practical_application"])
    pdf.add_page()
    line("Conclusion, Findings and Recommendations", 17, color=(15, 82, 87))
    line(data.get("conclusion", ""))
    pdf.add_page()
    line("References", 17, color=(15, 82, 87))
    flags = data.get("reference_flags") or []
    if flags:
        verified = sum(flag == "verified" for flag in flags)
        line(f"Verified source links: {verified} of {len(flags)}", 9,
             color=(100, 116, 139))
    for index, ref in enumerate(data.get("references") or [], 1):
        mark = " (Needs review)" if flags and index - 1 < len(flags) and flags[index - 1] == "needs_check" else ""
        line(f"{index}. {ref}{mark}", 10)
    if data.get("ai_disclosure"):
        line("AI Use Disclosure", 13, color=(180, 83, 9))
        line(data["ai_disclosure"], 10)
    return bytes(pdf.output())


def build_pdf_bytes(data):
    if _is_english(data):
        return _build_english_pdf(data)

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

    def para(text, size=12, h=7, align="R", color=(15, 23, 42), before=0, after=0):
        if before:
            pdf.ln(before)
        pdf.set_font("DocFont", size=size)
        pdf.set_text_color(*color)
        for line in str(text or "").split("\n"):
            s = line.strip()
            if not s:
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
    para("مشروع بحثي في مادة " + str(data.get("subject", "")), 12, 7.5, "C", DARK, after=12)
    label("الموضوع")
    value(data.get("title", ""), 17)
    label("فريق البحث")
    for name in c.get("team") or []:
        value(str(name), 15)
    label("الصف")
    value(c.get("grade"), 14)
    label("اسم المدرسة")
    value(c.get("school"), 14)
    label("اسم المدرس")
    value(c.get("teacher") or c.get("supervisor"), 14)
    pdf.ln(14)
    para("العام الدراسي: " + "\u202A" + str(c.get("academic_year", "")) + "\u202C", 13, 8, "C", DARK)

    pdf.add_page()
    para("فهرس البحث", 18, 10, "R", (15, 82, 87), after=4)
    for i, item in enumerate(data.get("index") or [], 1):
        para(f"{i}. {item}", 12, 7)

    pdf.add_page()
    para("المقدمة المشتركة", 18, 10, "R", (15, 82, 87), after=4)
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
            pdf.multi_cell(pdf.w - 16, 10, _shape(f"البحث الفردي {i} — {sec.get('student_name', '')}"), align="R", fill=True)
            pdf.ln(3)
        except Exception:
            para(f"البحث الفردي {i} — {sec.get('student_name', '')}", 16, 10, "R", (15, 82, 87))
        # السؤال الفرعي في صندوق
        try:
            _fam2 = getattr(pdf, "font_family", None) or "Ar"
            pdf.set_draw_color(15, 82, 87)
            pdf.set_line_width(0.4)
            pdf.set_fill_color(245, 247, 250)
            pdf.set_text_color(71, 85, 105)
            pdf.set_font(_fam2, "", 11)
            pdf.set_x(8)
            pdf.multi_cell(pdf.w - 16, 6.5, _shape("السؤال الفرعي: " + str(sec.get("question", ""))), align="R", border=1, fill=True)
            pdf.ln(3)
        except Exception:
            para("السؤال الفرعي: " + str(sec.get("question", "")), 11, 6.5, "R", (71, 85, 105))
        if sec.get("role"):
            para("الدور: " + str(sec.get("role", "")), 11, 6.5, "R", (71, 85, 105))
        if sec.get("executed_part"):
            para("الجزء المنفذ: " + str(sec.get("executed_part", "")), 11, 6.5, "R", (71, 85, 105))
        if sec.get("heading"):
            para(sec["heading"], 13.5, 8, "R", (15, 82, 87))
        for p in sec.get("paragraphs") or []:
            para(p, 13, 7.5)
        kp = sec.get("key_points") or []
        if kp:
            para("أهم النقاط:", 12.5, 7, "R", (15, 82, 87))
            for k in kp:
                para("• " + str(k), 11.5, 6.8)
        if sec.get("word_count"):
            para(f"(عدد الكلمات: {sec['word_count']})", 10, 6, "R", (100, 116, 139))

    practical = data.get("practical_application") or ""
    if practical.strip():
        pdf.add_page()
        para("التطبيق العملي", 18, 10, "R", (15, 82, 87), after=4)
        para(practical, 13, 7.5)

    pdf.add_page()
    para("الخلاصة والنتائج والتوصيات", 18, 10, "R", (15, 82, 87), after=4)
    para(data.get("conclusion", ""), 13, 7.5)

    pdf.add_page()
    para("المراجع والمصادر", 18, 10, "R", (15, 82, 87), after=4)
    _flags = data.get("reference_flags") or []
    if _flags:
        _v = sum(1 for f in _flags if f == "verified")
        para(f"روابط المصادر اللي اتفتحت آليًا: {_v} من {len(_flags)} — الباقي افتحه بنفسك قبل التسليم", 10.5, 6, "R", (100, 116, 139), after=2)
    for i, ref in enumerate(data.get("references") or [], 1):
        _mark = "  (محتاج مراجعة)" if (_flags and i - 1 < len(_flags) and _flags[i - 1] == "needs_check") else ""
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
        para("إقرار استخدام أدوات الذكاء الاصطناعي:", 12.5, 7, "R", (180, 83, 9))
        para(data["ai_disclosure"], 11.5, 6.8)

    return bytes(pdf.output())
