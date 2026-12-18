"""ministry_pdf.py — قالب PDF بنموذج وزارة التربية والتعليم.
يعتمد على fpdf2 + arabic_reshaper + bidi (نفس ما يستخدمه pdf_builder).
مستقل عن pdf_builder لتفادي التعارضات.
"""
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


def _ar(text):
    """شكل النص العربي للرندر في fpdf2."""
    if text is None:
        return ""
    try:
        return get_display(arabic_reshaper.reshape(str(text)))
    except Exception:
        return str(text)


class _MinistryPDF(FPDF):
    def __init__(self, font_path):
        super().__init__(orientation="P", unit="mm", format="A4")
        self._font_path = font_path
        self.add_font("Ar", "", font_path)
        self.set_auto_page_break(auto=True, margin=18)
        self._has_cover = False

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
    for para in str(body or "").split("\n"):
        para = para.strip()
        if not para:
            pdf.ln(4)
            continue
        pdf.multi_cell(0, 7, _ar(para))
        pdf.ln(2)


def _individual(pdf, sec, idx):
    pdf.add_page()
    pdf.set_font("Ar", size=16)
    pdf.set_text_color(15, 82, 87)
    pdf.cell(0, 10, _ar(f"البحث الفردي #{idx}"), align="R")
    pdf.ln(9)
    pdf.set_font("Ar", size=13)
    pdf.set_text_color(20, 20, 90)
    pdf.cell(0, 8, _ar("الطالب: ") + _ar(sec.get("student_name") or ""), align="R")
    pdf.ln(7)
    pdf.cell(0, 8, _ar("السؤال الفرعي: ") + _ar(sec.get("question") or ""), align="R")
    pdf.ln(10)
    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Ar", size=12)
    for para in sec.get("paragraphs") or []:
        pdf.multi_cell(0, 7, _ar(para))
        pdf.ln(3)
    kp = sec.get("key_points") or []
    if kp:
        pdf.ln(3)
        pdf.set_font("Ar", size=12)
        pdf.set_text_color(15, 82, 87)
        pdf.cell(0, 8, _ar("أهم النقاط:"), align="R")
        pdf.ln(8)
        pdf.set_text_color(0, 0, 0)
        for p in kp:
            pdf.multi_cell(0, 7, _ar("• " + str(p)))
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
        pdf.multi_cell(0, 7, _ar(f"{i}. {r}"))
        pdf.ln(2)


def build_ministry_pdf_bytes(result):
    """يبني PDF بنموذج الوزارة ويرجّع bytes."""
    font = _find_font()
    pdf = _MinistryPDF(font)

    # 1) غلاف
    _cover(pdf, result)

    # 2) فهرس
    pdf.add_page()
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
    for i, it in enumerate(idx_items, 1):
        pdf.cell(0, 8, _ar(f"{i}. {it}"), align="R")
        pdf.ln(8)

    # 3) المقدمة
    _section(pdf, "المقدمة المشتركة", result.get("introduction") or "")

    # 4) الأبحاث الفردية
    for i, sec in enumerate(result.get("individual_research") or [], 1):
        _individual(pdf, sec, i)

    # 5) التطبيق العملي
    _section(pdf, "التطبيق العملي", result.get("practical_application") or "")

    # 6) الخلاصة
    _section(pdf, "الخلاصة والنتائج والتوصيات", result.get("conclusion") or "")

    # 7) المراجع
    _references(pdf, result.get("references") or [])

    # 8) إقرار الذكاء الاصطناعي
    _section(pdf, "إقرار استخدام الذكاء الاصطناعي",
             result.get("ai_disclosure")
             or "تم استخدام أدوات الذكاء الاصطناعي للمساعدة في البحث والتنظيم وفق "
                "ضوابط وزارة التربية والتعليم، مع فهم الطلاب الكامل ومراجعتهم "
                "وعدم النقل الحرفي.")

    return pdf.output(dest="S").encode("latin-1") \
        if isinstance(pdf.output(dest="S"), str) \
        else bytes(pdf.output(dest="S"))
