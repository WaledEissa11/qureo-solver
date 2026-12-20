"""ministry_pdf.py — قالب PDF بنموذج وزارة التربية والتعليم.
يعتمد على fpdf2 + arabic_reshaper + bidi (نفس ما يستخدمه pdf_builder).
مستقل عن pdf_builder لتفادي التعارضات.
"""
import math
import re
import sys
from pathlib import Path
import arabic_reshaper
from bidi.algorithm import get_display
from fpdf import FPDF

from config import BASE_DIR


# مرشحات خطوط عربية — أول ملف موجود يتستخدم
_FONT_CANDIDATES = [
    "/system/fonts/NotoNaskhArabic-Regular.ttf",
    "/system/fonts/NotoSansArabic-Regular.ttf",
    "/system/fonts/DroidSansArabic.ttf",
    "/data/data/com.termux/files/usr/share/fonts/NotoNaskhArabic-Regular.ttf",
    "/data/data/com.termux/files/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
    str(Path(BASE_DIR) / "fonts/Amiri-Regular.ttf"),
    str(Path(BASE_DIR) / "static/fonts/Amiri-Regular.ttf"),
    str(Path.home() / ".fonts/Cairo-Regular.ttf"),
    str(Path.home() / ".fonts/Amiri-Regular.ttf"),
]


# خطوط لاتينية احتياطية — NotoNaskhArabic مفيهوش حروف لاتينية ولا أرقام،
# فكل رقم وكل DOI وكل اسم إنجليزي كان بيطلع فاضي في الـPDF.
_LATIN_CANDIDATES = [
    "/system/fonts/Roboto-Regular.ttf",
    "/system/fonts/RobotoCondensed-Regular.ttf",
    "/system/fonts/NotoSans-Regular.ttf",
    "/system/fonts/DroidSans.ttf",
    "/system/fonts/DroidSansFallback.ttf",
    "/system/fonts/NotoSerif-Regular.ttf",
    "/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans.ttf",
    "/data/data/com.termux/files/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/data/data/com.termux/files/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    str(Path(BASE_DIR) / "fonts/DejaVuSans.ttf"),
    str(Path(BASE_DIR) / "static/fonts/DejaVuSans.ttf"),
]


def _find_latin_font():
    """أول خط فيه حروف لاتينية وأرقام. بيرجع None لو مفيش — مش بيرمي."""
    for f in _LATIN_CANDIDATES:
        try:
            if f and Path(f).exists() and Path(f).stat().st_size > 20000:
                return f
        except OSError:
            continue
    return None


def _find_font():
    # 1) حاول تقرأ من pdf_builder (لو فيه اسم ثابت)
    try:
        import pdf_builder as _pb
        for name in ("ARABIC_FONT", "FONT_PATH", "FONT_FILE", "FONT_NAME",
                     "ARABIC_FONT_PATH", "FONT"):
            val = getattr(_pb, name, None)
            if isinstance(val, str) and Path(val).exists():
                return val
    except Exception:
        pass
    # 2) ابحث في القائمة
    for f in _FONT_CANDIDATES:
        if f and Path(f).exists():
            return f
    raise RuntimeError(
        "مافيش خط عربي موجود — ثبّت خط (مثلاً: pkg install fontconfig "
        "أو انسخ NotoNaskhArabic-Regular.ttf إلى ./fonts/)")


def _find_bold_font(regular_path=None):
    """خط عربي عريض. بيرجع None لو مفيش — الوضع العادي بديل مقبول."""
    cands = []
    if regular_path:
        try:
            rp = Path(regular_path)
            cands.append(str(rp.with_name(rp.name.replace("Regular", "Bold"))))
        except Exception:
            pass
    cands += [
        str(Path(BASE_DIR) / "fonts/Amiri-Bold.ttf"),
        str(Path(BASE_DIR) / "static/fonts/Amiri-Bold.ttf"),
        "/system/fonts/NotoNaskhArabic-Bold.ttf",
        "/system/fonts/NotoSansArabic-Bold.ttf",
        "/data/data/com.termux/files/usr/share/fonts/NotoNaskhArabic-Bold.ttf",
        str(Path.home() / ".fonts/Amiri-Bold.ttf"),
    ]
    for f in cands:
        try:
            if f and Path(f).exists() and Path(f).stat().st_size > 20000:
                return f
        except OSError:
            continue
    return None


# نسبة مئوية: bidi بيحط الـ % قبل الرقم. الـ LRM بيخلي "60%" تطلع صح.
_PCT_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")
_LRM = "\u200e"
_AR_RE = re.compile(r"[\u0600-\u06FF]")


def _ar(text):
    """شكل النص العربي للرندر في fpdf2."""
    if text is None:
        return ""
    raw = str(text)
    if "%" in raw:
        # bidi بيطلع "%60" بدل "60%"، فبنقدّم الـ % منطقيًا عشان تطلع صح.
        raw = _PCT_RE.sub(lambda m: "%" + m.group(1), raw)
    try:
        return get_display(arabic_reshaper.reshape(raw))
    except Exception:
        return raw


def _normalize_text(text):
    import re
    s = str(text or "")
    s = re.sub(r"(?<!\\)\\n", "\n", s)
    s = re.sub(r"(?<!\\)\\t", " ", s)
    return s.replace("\r", "")


def _wrap_lines_by_width(pdf, logical_text, max_w):
    words = logical_text.split()
    if not words:
        return []
    lines, cur = [], []
    for w in words:
        if pdf.get_string_width(_ar(w)) > max_w:
            if cur:
                lines.append(" ".join(cur)); cur = []
            chunk = ""
            for ch in w:
                cand = chunk + ch
                if pdf.get_string_width(_ar(cand)) > max_w and chunk:
                    lines.append(chunk); chunk = ch
                else:
                    chunk = cand
            if chunk:
                cur = [chunk]
            continue
        cand = (" ".join(cur) + " " + w) if cur else w
        if cur and pdf.get_string_width(_ar(cand)) > max_w:
            lines.append(" ".join(cur)); cur = [w]
        else:
            cur.append(w)
    if cur:
        lines.append(" ".join(cur))
    return lines


def _draw_para(pdf, text, line_h=7):
    _fam, _sty, _sz = pdf.font_family, pdf.font_style, pdf.font_size_pt
    s = _normalize_text(text)
    max_w = pdf.w - pdf.l_margin - pdf.r_margin
    for para in s.split("\n"):
        para = para.strip()
        if not para:
            if pdf.get_y() + 4 > pdf.h - pdf.b_margin:
                pdf.add_page(); pdf.set_font(_fam, _sty, _sz)
            pdf.ln(4); continue
        for line in _wrap_lines_by_width(pdf, para, max_w):
            if pdf.get_y() + line_h > pdf.h - pdf.b_margin:
                pdf.add_page(); pdf.set_font(_fam, _sty, _sz)
            pdf.set_x(pdf.l_margin)
            pdf.cell(max_w, line_h, _ar(line), align="R")
            pdf.ln(line_h)


class _MinistryPDF(FPDF):
    def __init__(self, font_path):
        super().__init__(orientation="P", unit="mm", format="A4")
        self._font_path = font_path
        self.add_font("Ar", "", font_path)
        # خط عريض للعناوين وبيانات الطالب — لو مش موجود بنرجع للعادي
        self.bold_font = _find_bold_font(font_path)
        if self.bold_font:
            try:
                self.add_font("Ar", "B", self.bold_font)
            except Exception as exc:
                self.bold_font = None
                print(f"[ministry_pdf] الخط العريض فشل ({self.bold_font}): {exc}",
                      file=sys.stderr)
        # الخط العربي لوحده مش كفاية: NotoNaskhArabic مفيهوش أرقام ولا حروف
        # لاتينية، فكل DOI وكل نسبة وكل اسم إنجليزي كان بيطبع فاضي.
        latin_path = _find_latin_font()
        self.latin_font = latin_path
        if latin_path:
            try:
                self.add_font("Lt", "", latin_path)
                self.set_fallback_fonts(["Lt"])
            except Exception as exc:  # لازم يبان في اللوج، مش يتسكت عليه
                self.latin_font = None
                print(f"[ministry_pdf] خط لاتيني احتياطي فشل ({latin_path}): {exc}",
                      file=sys.stderr)
        else:
            print("[ministry_pdf] تحذير: مفيش خط لاتيني على الجهاز — "
                  "الأرقام والـDOI هتطلع فاضية في الـPDF", file=sys.stderr)
        self.set_auto_page_break(auto=True, margin=18)
        self._has_cover = False

    def set_ar(self, size, bold=False):
        """يظبط الخط العربي، عريض لو متاح."""
        if bold and getattr(self, "bold_font", None):
            self.set_font("Ar", "B", size)
        else:
            self.set_font("Ar", "", size)

    def footer(self):
        if self.page_no() == 1:
            return  # بدون رقم صفحة على الغلاف
        self.set_y(-14)
        self.set_font("Ar", size=9)
        self.set_text_color(120, 120, 120)
        self.cell(0, 6, _ar(f"صفحة {self.page_no()}"), align="C")
        self.set_text_color(0, 0, 0)

    def header(self):
        if self.page_no() == 1:
            return
        self.set_y(8)
        self.set_font("Ar", size=9)
        self.set_text_color(120, 120, 120)
        self.cell(0, 6, _ar("مشروع بحثي — نظام البكالوريا المصرية 2026/2027"),
                  align="C")
        self.set_y(16)
        self.set_text_color(0, 0, 0)


def _cover(pdf, result):
    """غلاف مطابق لصور المشاريع: إطار أسود مزدوج + عناوين حمراء + المدرسة والمدرس فاضيين + أسماء الطلاب تحت بعض."""
    cover = result.get("cover") or {}
    pdf.add_page()

    pdf.set_draw_color(0, 0, 0)
    pdf.set_line_width(1.0)
    pdf.rect(10, 10, 190, 277)
    pdf.set_line_width(0.3)
    pdf.rect(13, 13, 184, 271)
    pdf.set_line_width(0.2)

    pdf.set_y(36)
    pdf.set_font("Ar", size=14)
    pdf.set_text_color(0, 0, 0)
    subj = cover.get("subject") or result.get("subject") or ""
    pdf.cell(0, 9, _ar("مشروع بحثي في مادة " + str(subj)), align="C")
    pdf.ln(16)

    def label(text):
        pdf.set_font("Ar", size=13)
        pdf.set_text_color(180, 30, 30)
        pdf.cell(0, 9, _ar(text), align="C")
        pdf.ln(10)
        pdf.set_text_color(0, 0, 0)

    def value_line(text, size=15):
        pdf.set_font("Ar", size=size)
        pdf.set_text_color(0, 0, 0)
        pdf.cell(0, 10, _ar(text), align="C")
        pdf.ln(11)

    label("الموضوع")
    value_line(cover.get("title") or result.get("title") or "", 15)
    pdf.ln(6)

    label("اسم الطالب")
    team = cover.get("team") or []
    if team:
        for name in team:
            value_line(str(name).strip(), 15)
    else:
        value_line("________________", 15)
    pdf.ln(6)

    label("الصف")
    value_line(cover.get("grade") or "ثانية ثانوي بكالوريا", 14)
    pdf.ln(6)

    label("اسم المدرسة")
    value_line("________________", 14)
    pdf.ln(6)

    label("اسم المدرس")
    value_line("________________", 14)

    pdf.set_y(248)
    pdf.set_font("Ar", size=13)
    pdf.set_text_color(180, 30, 30)
    pdf.cell(0, 10, _ar("العام الدراسي:"), align="C")
    pdf.ln(11)
    value_line(cover.get("academic_year") or "2026 / 2027", 14)

def _section(pdf, title, body, new_page=True):
    if new_page:
        pdf.add_page()
    pdf.set_font("Ar", size=16)
    pdf.set_text_color(15, 82, 87)
    pdf.cell(0, 10, _ar(title), align="R")
    pdf.ln(12)
    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Ar", size=12)
    _draw_para(pdf, body, line_h=7)


def _individual(pdf, sec, idx):
    pdf.add_page()
    pdf.set_ar(16, bold=True)
    pdf.set_text_color(15, 82, 87)
    pdf.cell(0, 10, _ar(f"البحث الفردي رقم {idx}"), align="R")
    pdf.ln(12)

    # صندوق بيانات الطالب: خلفية فاتحة وإطار وخط عريض
    rows = []
    _student = str(sec.get("student_name") or "").strip()
    if _student:
        rows.append("الطالب: " + _student)
    _role = str(sec.get("role") or "").strip()
    if _role:
        rows.append(_role)
    _q = str(sec.get("question") or "").strip()
    if _q:
        rows.append("السؤال الفرعي: " + _q)
    _exec = str(sec.get("executed_part") or "").strip()
    if _exec:
        rows.append(_exec)

    if rows:
        pad, line_h = 4.0, 8.0
        x0 = pdf.l_margin
        w = pdf.w - pdf.l_margin - pdf.r_margin
        avail = w - 8
        y0 = pdf.get_y()

        # اللف بيحصل على النص المنطقي الأول وبعدين كل سطر بيتشكّل لوحده —
        # لو لفّينا بعد التشكيل، سطور الصندوق بتطلع بترتيب مقلوب.
        pdf.set_ar(13, bold=True)
        wrapped = []
        for r in rows:
            wrapped.extend(_wrap_lines_by_width(pdf, r, avail) or [r])
        box_h = len(wrapped) * line_h + pad * 2

        pdf.set_fill_color(234, 242, 243)
        pdf.set_draw_color(15, 82, 87)
        pdf.set_line_width(0.5)
        pdf.rect(x0, y0, w, box_h, style="DF")
        pdf.set_line_width(0.2)
        pdf.set_draw_color(0, 0, 0)

        pdf.set_ar(13, bold=True)
        pdf.set_text_color(20, 20, 90)
        y = y0 + pad
        for ln in wrapped:
            pdf.set_y(y)
            pdf.set_x(x0 + 4)
            pdf.cell(avail, line_h, _ar(ln), align="R")
            y += line_h
        pdf.set_y(y0 + box_h + 6)
        pdf.set_text_color(0, 0, 0)

    pdf.set_ar(12)
    for para in sec.get("paragraphs") or []:
        _draw_para(pdf, para, line_h=7)
        pdf.ln(3)
    kp = sec.get("key_points") or []
    if kp:
        pdf.ln(3)
        pdf.set_ar(12, bold=True)
        pdf.set_text_color(15, 82, 87)
        pdf.cell(0, 8, _ar("أهم النقاط:"), align="R")
        pdf.ln(8)
        pdf.set_text_color(0, 0, 0)
        pdf.set_ar(12)
        for pt in kp:
            _draw_para(pdf, "• " + str(pt), line_h=7)
            pdf.ln(1)


def _references(pdf, refs):
    pdf.add_page()
    pdf.set_font("Ar", size=16)
    pdf.set_text_color(15, 82, 87)
    pdf.cell(0, 10, _ar("المراجع والمصادر"), align="R")
    pdf.ln(12)
    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Ar", size=11)
    for i, r in enumerate(refs or [], 1):
        line = f"{i}. {r}"
        if _AR_RE.search(str(r)):
            _draw_para(pdf, line, line_h=7)
        else:
            # مرجع لاتيني بالكامل: يتكتب LTR عادي، بدون تشكيل ولا bidi.
            pdf.multi_cell(0, 7, line, align="L")
        pdf.ln(2)


_INDEX_KEYS = (
    ("غلاف", "cover"),
    ("فهرس", "index"),
    ("مقدمة", "intro"),
    ("أبحاث", "individual"),
    ("فردية", "individual"),
    ("تطبيق", "practical"),
    ("خلاصة", "conclusion"),
    ("نتائج", "conclusion"),
    ("مراجع", "references"),
    ("ذكاء", "ai"),
    ("إقرار", "ai"),
)


def _index_page_for(label, pages):
    """أول صفحة بتخص القسم اللي الفهرس بيشاور عليه."""
    text = str(label or "")
    for word, key in _INDEX_KEYS:
        if word in text:
            return pages.get(key)
    return None


def _build_ministry_pdf(font, result, pages=None):
    """يبني الـPDF ويرجّع (pdf, marks). لو pages اتمررت، الفهرس بيتكتب بأرقام الصفحات."""
    pdf = _MinistryPDF(font)
    marks = {}

    # 1) غلاف
    _cover(pdf, result)
    marks["cover"] = 1

    # 2) فهرس
    pdf.add_page()
    marks["index"] = pdf.page_no()
    pdf.set_font("Ar", size=16)
    pdf.set_text_color(15, 82, 87)
    pdf.cell(0, 10, _ar("الفهرس"), align="R")
    pdf.ln(12)
    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Ar", size=12)
    idx_items = result.get("index") or [
        "الغلاف", "الفهرس", "المقدمة المشتركة", "الأبحاث الفردية للطلاب",
        "التطبيق العملي", "الخلاصة والنتائج والتوصيات",
        "المراجع والمصادر", "إقرار استخدام الذكاء الاصطناعي",
    ]
    for it in idx_items:
        line = str(it)
        if pages:
            page_no = _index_page_for(it, pages)
            if page_no:
                line = f"{line}  ....  {page_no}"
        pdf.cell(0, 8, _ar(line), align="R")
        pdf.ln(8)

    # 3) المقدمة
    marks["intro"] = pdf.page_no() + 1
    _section(pdf, "المقدمة المشتركة", result.get("introduction") or "")

    # 4) الأبحاث الفردية
    marks["individual"] = pdf.page_no() + 1
    for i, sec in enumerate(result.get("individual_research") or [], 1):
        _individual(pdf, sec, i)

    # 5) التطبيق العملي
    marks["practical"] = pdf.page_no() + 1
    _section(pdf, "التطبيق العملي", result.get("practical_application") or "")

    # 6) الخلاصة
    marks["conclusion"] = pdf.page_no() + 1
    _section(pdf, "الخلاصة والنتائج والتوصيات", result.get("conclusion") or "")

    # 7) المراجع
    marks["references"] = pdf.page_no() + 1
    _references(pdf, result.get("references") or [])

    # 8) إقرار الذكاء الاصطناعي
    marks["ai"] = pdf.page_no() + 1
    _section(pdf, "إقرار استخدام الذكاء الاصطناعي",
             result.get("ai_disclosure")
             or "تم استخدام أدوات الذكاء الاصطناعي كمساعد في البحث والتنظيم "
                "والصياغة وفق ضوابط وزارة التربية والتعليم. الطالب مسؤول عن مراجعة "
                "كل المحتوى والبيانات والمراجع والتأكد من صحتها قبل التسليم.")

    return pdf, marks


def build_ministry_pdf_bytes(result):
    """يبني PDF بنموذج الوزارة ويرجّع bytes — بفهرس فيه أرقام صفحات."""
    font = _find_font()
    # تمريرة أولى: نعرف أول صفحة لكل قسم
    _, pages = _build_ministry_pdf(font, result)
    # تمريرة تانية: نفس البناء بالظبط + أرقام الصفحات في الفهرس
    pdf, _ = _build_ministry_pdf(font, result, pages=pages)
    out = pdf.output(dest="S")
    return out.encode("latin-1") if isinstance(out, str) else bytes(out)
