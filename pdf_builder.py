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
    cands = [BASE / "fonts" / "Cairo-Regular.ttf"]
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


def _shape(text):
    clean = _sanitize(text)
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
        self.set_y(-14)
        self.set_font("DocFont", size=9)
        self.set_text_color(120, 120, 120)
        self.cell(0, 8, _shape(str(self.page_no())), align="C")


def build_pdf_bytes(data):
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
            shaped = _shape(safe)
            if not shaped.strip():
                continue
            pdf.multi_cell(
                w=0, h=h, txt=shaped, align=align,
                new_x="LMARGIN", new_y="NEXT",
            )
        if after:
            pdf.ln(after)

    c = data.get("cover") or {}
    pdf.ln(28)
    para(c.get("ministry", ""), 15, 8, "C", (15, 82, 87))
    if c.get("directorate"):
        para(c.get("directorate", ""), 11, 7, "C", (71, 85, 105))
    para(c.get("grade", ""), 12.5, 7.5, "C", (51, 65, 85))
    para("العام الدراسي: " + str(c.get("academic_year", "")), 11, 7, "C", (100, 116, 139))
    pdf.ln(12)
    para("مادة: " + str(data.get("subject", "")), 14, 8, "C", (15, 82, 87))
    para(data.get("title", ""), 21, 12, "C", (15, 23, 42))
    pdf.ln(10)
    para("فريق البحث", 14, 8, "C", (15, 82, 87))
    for name in c.get("team") or []:
        para("• " + str(name), 12, 7, "C")
    if c.get("supervisor"):
        pdf.ln(8)
        para(c["supervisor"], 11, 7, "C", (100, 116, 139))

    pdf.add_page()
    para("فهرس البحث", 18, 10, "R", (15, 82, 87), after=4)
    for i, item in enumerate(data.get("index") or [], 1):
        para(f"{i}. {item}", 12, 7)

    pdf.add_page()
    para("المقدمة المشتركة", 18, 10, "R", (15, 82, 87), after=4)
    para(data.get("introduction", ""), 12, 7)

    for i, sec in enumerate(data.get("individual_research") or [], 1):
        pdf.add_page()
        para(f"البحث الفردي {i} — {sec.get('student_name', '')}", 16, 10, "R", (15, 82, 87))
        para("السؤال الفرعي: " + str(sec.get("question", "")), 11, 6.5, "R", (71, 85, 105))
        if sec.get("role"):
            para("الدور: " + str(sec.get("role", "")), 11, 6.5, "R", (71, 85, 105))
        if sec.get("executed_part"):
            para("الجزء المنفذ: " + str(sec.get("executed_part", "")), 11, 6.5, "R", (71, 85, 105))
        if sec.get("heading"):
            para(sec["heading"], 13.5, 8, "R", (15, 82, 87))
        for p in sec.get("paragraphs") or []:
            para(p, 12, 7)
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
        para(practical, 12, 7)

    pdf.add_page()
    para("الخلاصة والنتائج والتوصيات", 18, 10, "R", (15, 82, 87), after=4)
    para(data.get("conclusion", ""), 12, 7)

    pdf.add_page()
    para("المراجع والمصادر", 18, 10, "R", (15, 82, 87), after=4)
    _flags = data.get("reference_flags") or []
    if _flags:
        _v = sum(1 for f in _flags if f == "verified")
        para(f"المراجع المتحقق منها: {_v} • محتاجة مراجعة: {len(_flags) - _v}", 10.5, 6, "R", (100, 116, 139), after=2)
    for i, ref in enumerate(data.get("references") or [], 1):
        _mark = "  (محتاج مراجعة)" if (_flags and i - 1 < len(_flags) and _flags[i - 1] == "needs_check") else ""
        para(f"{i}. {ref}{_mark}", 12, 7)
    if data.get("ai_disclosure"):
        pdf.ln(8)
        para("إقرار استخدام أدوات الذكاء الاصطناعي:", 12.5, 7, "R", (180, 83, 9))
        para(data["ai_disclosure"], 11.5, 6.8)

    return bytes(pdf.output())
