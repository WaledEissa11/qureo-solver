"""ministry_pdf.py — قالب PDF بنموذج وزارة التربية والتعليم.
يعتمد على fpdf2 + arabic_reshaper + bidi (نفس ما يستخدمه pdf_builder).
مستقل عن pdf_builder لتفادي التعارضات.
"""
import math
import re
import sys
from pathlib import Path
import code_guard
import arabic_reshaper
from bidi.algorithm import get_display
from fpdf import FPDF

from config import BASE_DIR

# ── تناسق الخطوط ──────────────────────────────────────────────────
# حجم واحد للنص في كل صفحات التقرير. قبل كده كان 12 في الأبحاث الفردية
# و11 في المراجع، فالصفحات كانت بتطلع بأحجام مختلفة.
BODY_SIZE = 13          # نص المتن (كان 12)
LINE_H = 8.0            # ارتفاع السطر بالمليمتر — لازم يكبر مع الحجم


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


# ── اللغة ──────────────────────────────────────────────────────────
# لما البحث يكون إنجليزي، القالب كله بيتقلب: عناوين إنجليزي ومحاذاة شمال
# ومن غير تشكيل عربي (اللي كان بيلخبط علامات الترقيم في النص اللاتيني).
_EN = False


_SUBJ_EN = {
    "اللغة العربية": "Arabic Language",
    "اللغة الإنجليزية": "English Language",
    "التاريخ": "History",
    "البرمجة / علوم الحاسب": "Computer Science",
    "الرياضيات": "Mathematics",
    "الفيزياء": "Physics",
    "الكيمياء": "Chemistry",
    "الأحياء": "Biology",
    "العلوم المتكاملة": "Integrated Science",
    "الاقتصاد": "Economics",
    "المحاسبة": "Accounting",
    "إدارة الأعمال": "Business Administration",
    "علم النفس": "Psychology",
    "علم الاجتماع": "Sociology",
    "الفلسفة": "Philosophy",
}


def _txt(ar, en):
    """نص القالب حسب لغة البحث."""
    return en if _EN else ar


def _al():
    """محاذاة الخلية حسب لغة البحث."""
    return "L" if _EN else "R"


def _ar(text):
    """شكل النص العربي للرندر في fpdf2."""
    if _EN:
        # في الوضع الإنجليزي: اللاتيني يخرج زي ما هو (bidi بيقلب ترقيمه)،
        # لكن أي نص فيه عربي لازم يتشكل ويتقلب عشان ما يطلعش معكوس.
        _raw = "" if text is None else str(text)
        if not _AR_RE.search(_raw):
            return _raw
        return get_display(arabic_reshaper.reshape(_raw))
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


def _wrap_code_by_chars(pdf, line, max_w):
    """كود أطول من السطر: بنلفّه بالحرف من غير تشكيل ولا bidi."""
    if pdf.get_string_width(line) <= max_w:
        return [line]
    out, chunk = [], ""
    for ch in line:
        cand = chunk + ch
        if pdf.get_string_width(cand) > max_w and chunk:
            out.append(chunk)
            chunk = ch
        else:
            chunk = cand
    if chunk:
        out.append(chunk)
    return out


def _para_lines(pdf, text, max_w):
    """سطور فقرة واحدة بعد اللف (بتتجاهل السطور الفاضية).

    سطور الكود بتلف بالحرف ومن غير تشكيل: الكود مش جملة عربية.
    """
    out = []
    for para in code_guard.break_inline_code(_normalize_text(str(text))).split("\n"):
        if not para.strip():
            continue
        if code_guard.is_fence(para):
            continue  # علامة البلوك مش نص يتطبع
        if code_guard.is_code_line(para):
            # المسافة البادئة جزء من الكود، فمبنشيلهاش.
            out.extend(_wrap_code_by_chars(pdf, para.rstrip(), max_w))
            continue
        out.extend(_wrap_lines_by_width(pdf, para.strip(), max_w))
    return out


def _draw_flow(pdf, items, line_h, gap=3.0):
    """يكتب نص القسم موزّع بالتساوي على الصفحات.

    المشكلة الأصلية: قسم طوله صفحة وربع كان بيطلع صفحة كاملة وسطرين بس في
    اللي بعدها. هنا لو القسم محتاج أكتر من صفحة، بنقسمه بالتساوي على عدد
    الصفحات، فالصفحة الأخيرة بتطلع نص مليانة مش سطرين.

    items: [(نوع، نص)] والنوع واحد من p (فقرة) أو h (عنوان فرعي) أو b (نقطة).
    """
    fam, sty, sz = pdf.font_family, pdf.font_style, pdf.font_size_pt
    max_w = pdf.w - pdf.l_margin - pdf.r_margin
    bottom = pdf.h - pdf.b_margin
    avail_first = bottom - pdf.get_y()

    blocks = []
    for n, (kind, text) in enumerate(items):
        pdf.set_ar(sz, bold=(kind == "h"))
        ls = _para_lines(pdf, text, max_w)
        last = n == len(items) - 1
        for j, ln in enumerate(ls):
            after = 0.0
            if j == len(ls) - 1 and not last:
                after = 4.0 if kind == "h" else (1.0 if kind == "b" else gap)
            blocks.append((ln, kind, after))
    pdf.set_ar(sz)

    total = sum(line_h + g for _, _, g in blocks)
    if total <= avail_first or not blocks:
        per = max(total, line_h)
    else:
        k = 1
        per = total
        while k < 40:
            k += 1
            per = total / k
            if per <= avail_first - line_h:
                break

    used = 0.0
    for text, kind, after in blocks:
        step = line_h + after
        if used > 0 and used + step > per + 0.01:
            pdf.add_page()
            pdf.set_font(fam, sty, sz)
            used = 0.0
        if kind == "h":
            pdf.set_ar(sz, bold=True)
            pdf.set_text_color(15, 82, 87)
        else:
            pdf.set_ar(sz)
            pdf.set_text_color(0, 0, 0)
        pdf.set_x(pdf.l_margin)
        if code_guard.is_code_line(text):
            pdf.cell(max_w, line_h, text, align="L")
        else:
            pdf.cell(max_w, line_h, _ar(text), align=_al())
        pdf.ln(line_h + after)
        used += step
    pdf.set_text_color(0, 0, 0)


def _draw_para(pdf, text, line_h=8):
    _fam, _sty, _sz = pdf.font_family, pdf.font_style, pdf.font_size_pt
    s = _normalize_text(text)
    max_w = pdf.w - pdf.l_margin - pdf.r_margin
    for para in s.split("\n"):
        para = para.strip()
        if not para:
            if pdf.get_y() + 4 > pdf.h - pdf.b_margin:
                pdf.add_page(); pdf.set_font(_fam, _sty, _sz)
            pdf.ln(4); continue
        lines = _wrap_lines_by_width(pdf, para, max_w)
        for i, line in enumerate(lines):
            # آخر سطرين بيمشوا مع بعض: لو فاضل مكان لسطر واحد بس، السطر
            # الأخير بيتنقل هو واللي قبله لصفحة جديدة بدل ما يتقفل لوحده
            # في صفحة كلها كلمتين.
            need = line_h * 2 if len(lines) - i >= 2 else line_h
            if pdf.get_y() + need > pdf.h - pdf.b_margin:
                pdf.add_page(); pdf.set_font(_fam, _sty, _sz)
            pdf.set_x(pdf.l_margin)
            if code_guard.is_code_line(line):
                pdf.cell(max_w, line_h, line, align="L")
            else:
                pdf.cell(max_w, line_h, _ar(line), align=_al())
            pdf.ln(line_h)


# خطوات التصغير: (حجم الخط، ارتفاع السطر). أول خطوة بتدخل في الصفحة هي اللي
# بتتستخدم، فالقسم اللي زيادة سطرين بيتضغط شوية بدل ما يعمل صفحة فاضية.
_FIT_STEPS = (
    (BODY_SIZE, LINE_H),
    (BODY_SIZE, round(LINE_H * 0.92, 2)),
    (BODY_SIZE - 1, round(LINE_H * 0.92, 2)),
    (BODY_SIZE - 1, round(LINE_H * 0.85, 2)),
    (BODY_SIZE - 2, round(LINE_H * 0.85, 2)),
    (BODY_SIZE - 2, round(LINE_H * 0.80, 2)),
)


def _measure_lines(pdf, text, max_w):
    """عدد السطور اللي النص هياخدها بالخط الحالي."""
    s = _normalize_text(text)
    n = 0
    for para in s.split("\n"):
        para = para.strip()
        if not para:
            continue
        n += len(_wrap_lines_by_width(pdf, para, max_w))
    return n


def _fit_body(pdf, paras, avail_h, max_w, extra=0.0):
    """يختار (حجم، ارتفاع سطر) يخلي الفقرات تدخل في المساحة المتاحة."""
    for size, lh in _FIT_STEPS:
        pdf.set_ar(size)
        lines = sum(_measure_lines(pdf, t, max_w) for t in paras)
        need = lines * lh + extra
        if need <= avail_h:
            return size, lh
    return _FIT_STEPS[-1]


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
        self.set_font("Ar", size=11)
        self.set_text_color(45, 45, 45)
        self.cell(0, 6, _ar(_txt(f"صفحة {self.page_no()}", f"Page {self.page_no()}")), align="C")
        self.set_text_color(0, 0, 0)

    def header(self):
        if self.page_no() == 1:
            return
        self.set_y(8)
        self.set_font("Ar", size=11)
        self.set_text_color(45, 45, 45)
        self.cell(0, 6, _ar(_txt("مشروع بحثي — نظام البكالوريا المصرية 2026/2027",
                               "Research Project — Egyptian Baccalaureate 2026/2027")),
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
    pdf.set_font("Ar", size=16)
    pdf.set_text_color(0, 0, 0)
    subj = cover.get("subject") or result.get("subject") or ""
    if _EN:
        subj = _SUBJ_EN.get(str(subj).strip(), subj)
    pdf.cell(0, 9, _ar(_txt("مشروع بحثي في مادة ", "Research Project in ") + str(subj)), align="C")
    pdf.ln(16)

    def label(text):
        pdf.set_font("Ar", size=15)
        pdf.set_text_color(150, 15, 15)
        pdf.cell(0, 9, _ar(text), align="C")
        pdf.ln(10)
        pdf.set_text_color(0, 0, 0)

    def value_line(text, size=15):
        pdf.set_font("Ar", size=size)
        pdf.set_text_color(0, 0, 0)
        pdf.cell(0, 10, _ar(text), align="C")
        pdf.ln(11)

    label(_txt("الموضوع", "Topic"))
    value_line(cover.get("title") or result.get("title") or "", 15)
    pdf.ln(6)

    label(_txt("اسم الطالب", "Student"))
    team = cover.get("team") or []
    if team:
        for name in team:
            value_line(str(name).strip(), 15)
    else:
        value_line("________________", 15)
    pdf.ln(6)

    label(_txt("الصف", "Grade"))
    value_line(cover.get("grade") or _txt("ثانية ثانوي بكالوريا", "Second Secondary — Baccalaureate"), 14)
    pdf.ln(6)

    label(_txt("اسم المدرسة", "School"))
    value_line("________________", 14)
    pdf.ln(6)

    label(_txt("اسم المدرس", "Teacher"))
    value_line("________________", 14)

    pdf.set_y(248)
    pdf.set_font("Ar", size=15)
    pdf.set_text_color(150, 15, 15)
    pdf.cell(0, 10, _ar(_txt("العام الدراسي:", "Academic Year:")), align="C")
    pdf.ln(11)
    value_line(cover.get("academic_year") or "2026 / 2027", 14)

def _section(pdf, title, body, new_page=True):
    if new_page:
        pdf.add_page()
    pdf.set_font("Ar", size=17)
    pdf.set_text_color(15, 82, 87)
    pdf.cell(0, 10, _ar(title), align=_al())
    pdf.ln(12)
    pdf.set_text_color(0, 0, 0)
    # بنقيس القسم الأول: لو زيادة بسيطة عن الصفحة، بنضغط السطور شوية عشان
    # ما يطلعش سطرين لوحدهم في صفحة كاملة.
    max_w = pdf.w - pdf.l_margin - pdf.r_margin
    avail_h = pdf.h - pdf.b_margin - pdf.get_y()
    _size, _lh = _fit_body(pdf, [str(body or "")], avail_h, max_w)
    pdf.set_font("Ar", size=_size)
    _draw_flow(pdf, [("p", str(body or ""))], _lh)


def _individual(pdf, sec, idx):
    pdf.add_page()
    pdf.set_ar(17, bold=True)
    pdf.set_text_color(15, 82, 87)
    pdf.cell(0, 10, _ar(_txt(f"البحث الفردي رقم {idx}", f"Individual Research No. {idx}")), align=_al())
    pdf.ln(12)

    # صندوق بيانات الطالب: خلفية فاتحة وإطار وخط عريض
    rows = []
    _student = str(sec.get("student_name") or "").strip()
    if _student:
        rows.append(_txt("الطالب: ", "Student: ") + _student)
    _role = str(sec.get("role") or "").strip()
    if _role:
        rows.append(_role)
    _q = str(sec.get("question") or "").strip()
    if _q:
        rows.append(_txt("السؤال الفرعي: ", "Sub-question: ") + _q)
    _exec = str(sec.get("executed_part") or "").strip()
    if _exec:
        rows.append(_exec)

    if rows:
        pad, line_h = 4.0, 9.5
        x0 = pdf.l_margin
        w = pdf.w - pdf.l_margin - pdf.r_margin
        avail = w - 8
        y0 = pdf.get_y()

        # اللف بيحصل على النص المنطقي الأول وبعدين كل سطر بيتشكّل لوحده —
        # لو لفّينا بعد التشكيل، سطور الصندوق بتطلع بترتيب مقلوب.
        pdf.set_ar(15, bold=True)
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

        pdf.set_ar(15, bold=True)
        pdf.set_text_color(20, 20, 90)
        y = y0 + pad
        for ln in wrapped:
            pdf.set_y(y)
            pdf.set_x(x0 + 4)
            pdf.cell(avail, line_h, _ar(ln), align=_al())
            y += line_h
        pdf.set_y(y0 + box_h + 6)
        pdf.set_text_color(0, 0, 0)

    paras = [str(_p) for _p in (sec.get("paragraphs") or [])]
    kp = [str(_p) for _p in (sec.get("key_points") or [])]

    # نفس فكرة القسم: نقيس الفقرات + أهم النقاط قبل ما نكتب، ونضغط لو زيادة
    # بسيطة، بدل ما سطر واحد يطلع لوحده في صفحة.
    max_w = pdf.w - pdf.l_margin - pdf.r_margin
    avail_h = pdf.h - pdf.b_margin - pdf.get_y()
    _size, _lh = BODY_SIZE, LINE_H
    for _s, _l in _FIT_STEPS:
        pdf.set_ar(_s)
        _need = sum(_measure_lines(pdf, _t, max_w) for _t in paras) * _l
        _need += max(0, len(paras) - 1) * 3
        if kp:
            pdf.set_ar(_s, bold=True)
            _need += 11  # عنوان "أهم النقاط"
            _need += sum(_measure_lines(pdf, "• " + _t, max_w) for _t in kp) * _l
            _need += len(kp) * 1
        if _need <= avail_h:
            _size, _lh = _s, _l
            break
    else:
        _size, _lh = _FIT_STEPS[-1]

    pdf.set_ar(_size)
    flow = [("p", t) for t in paras]
    if kp:
        flow.append(("h", _txt("أهم النقاط:", "Key Points:")))
        flow.extend(("b", "• " + t) for t in kp)
    _draw_flow(pdf, flow, _lh)


def _references(pdf, refs):
    pdf.add_page()
    pdf.set_font("Ar", size=17)
    pdf.set_text_color(15, 82, 87)
    pdf.cell(0, 10, _ar(_txt("المراجع والمصادر", "References")), align=_al())
    pdf.ln(12)
    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Ar", size=BODY_SIZE)
    for i, r in enumerate(refs or [], 1):
        line = f"{i}. {r}"
        if _AR_RE.search(str(r)):
            _draw_para(pdf, line, line_h=LINE_H)
        else:
            # مرجع لاتيني بالكامل: يتكتب LTR عادي، بدون تشكيل ولا bidi.
            pdf.multi_cell(0, 8, line, align="L")
        pdf.ln(2)


_INDEX_KEYS = (
    ("غلاف", "cover"),
    ("فهرس", "index"),
    ("مقدمة", "intro"),
    ("أبحاث", "individual"),
    # "البحث الفردي" مش بيطابق "أبحاث" ولا "فردية"، فكان بيطلع من غير رقم صفحة
    ("فردي", "individual"),
    ("فردية", "individual"),
    ("تطبيق", "practical"),
    ("خلاصة", "conclusion"),
    ("نتائج", "conclusion"),
    ("مراجع", "references"),
    ("ذكاء", "ai"),
    ("إقرار", "ai"),
    # النسخة الإنجليزية
    ("cover", "cover"),
    ("table of contents", "index"),
    ("contents", "index"),
    ("introduction", "intro"),
    ("individual", "individual"),
    ("practical", "practical"),
    ("conclusion", "conclusion"),
    ("references", "references"),
    ("disclosure", "ai"),
)


# بنود الفهرس اللي بتخص الأبحاث الفردية كلها (الموديل بيبعتها كبند واحد)
_IND_WORDS = ("فردي", "فردية", "أبحاث", "individual", "students")


def _is_individual_item(text):
    low = str(text or "").lower()
    return any(w in low for w in _IND_WORDS)


def _ind_item_label(idx, sec):
    """بند الفهرس لبحث طالب واحد: رقمه واسمه."""
    name = str((sec or {}).get("student_name") or "").strip()
    if _EN:
        return "Individual Research %d%s" % (idx + 1, (" — " + name) if name else "")
    return "البحث الفردي %d%s" % (idx + 1, (" — " + name) if name else "")


def _index_page_for(label, pages):
    """أول صفحة بتخص القسم اللي الفهرس بيشاور عليه."""
    text = str(label or "")
    for word, key in _INDEX_KEYS:
        if word in text:
            got = pages.get(key)
            # الأبحاث الفردية بقت ليستة صفحات (صفحة لكل طالب)، ومش بنستخدمها
            # هنا: البنود بتاعتهم بتتكتب في مكان تاني.
            return got if not isinstance(got, list) else None
    return None


def _build_ministry_pdf(font, result, pages=None):
    global _EN
    _lang = str((result or {}).get("language") or "").strip().lower()
    _EN = _lang in ("english", "en", "الإنجليزية", "انجليزي")
    """يبني الـPDF ويرجّع (pdf, marks). لو pages اتمررت، الفهرس بيتكتب بأرقام الصفحات."""
    pdf = _MinistryPDF(font)
    marks = {}

    # 1) غلاف
    _cover(pdf, result)
    marks["cover"] = 1

    # 2) فهرس
    pdf.add_page()
    marks["index"] = pdf.page_no()
    pdf.set_font("Ar", size=17)
    pdf.set_text_color(15, 82, 87)
    pdf.cell(0, 10, _ar(_txt("الفهرس", "Table of Contents")), align=_al())
    pdf.ln(12)
    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Ar", size=BODY_SIZE)
    idx_items = result.get("index") or [
        "الغلاف", "الفهرس", "المقدمة المشتركة", "الأبحاث الفردية للطلاب",
        "التطبيق العملي", "الخلاصة والنتائج والتوصيات",
        "المراجع والمصادر", "إقرار استخدام الذكاء الاصطناعي",
    ]
    # الموديل بيرجّع "المراجع وإقرار الذكاء الاصطناعي" كبند واحد، والاتنين في
    # الحقيقة صفحتين منفصلتين. من غير التقسيم ده الفهرس بيشاور على صفحة
    # المراجع بس، وصفحة الإقرار بتفضل برّه الفهرس خالص.
    _split_idx = []
    for _it in idx_items:
        _t = str(_it)
        if "مراجع" in _t and ("إقرار" in _t or "ذكاء" in _t):
            _split_idx.append("المراجع والمصادر")
            _split_idx.append("إقرار استخدام الذكاء الاصطناعي")
        else:
            _split_idx.append(_t)
    idx_items = _split_idx
    # الفهرس جاي من الموديل ومش مضمون. لازم صفحة المراجع وصفحة الإقرار يفضلوا
    # فيه، وإلا القارئ مش هيعرف إنهم موجودين أصلًا.
    if not any("مراجع" in str(_x) for _x in idx_items):
        idx_items.append("المراجع والمصادر")
    if not any(("إقرار" in str(_x) or "ذكاء" in str(_x)) for _x in idx_items):
        idx_items.append("إقرار استخدام الذكاء الاصطناعي")
    # بند واحد لكل طالب: المدرس بيدور على صفحة طالب بعينه، والبند الواحد
    # «الأبحاث الفردية للطلاب» كان بيوديه لأول طالب بس.
    _students = list(result.get("individual_research") or [])
    _ind_pages = list((pages or {}).get("individual") or [])
    if _students and not any(_is_individual_item(_x) for _x in idx_items):
        _pos = 3 if len(idx_items) >= 3 else len(idx_items)
        idx_items.insert(_pos, _txt("الأبحاث الفردية للطلاب", "Individual Research"))
    _ind_done = False
    for it in idx_items:
        if _is_individual_item(it):
            if _ind_done:
                continue
            _ind_done = True
            for _j, _sec in enumerate(_students):
                _line = _ind_item_label(_j, _sec)
                if _j < len(_ind_pages):
                    _line = f"{_line}  ....  {_ind_pages[_j]}"
                pdf.cell(0, 8, _ar(_line), align=_al())
                pdf.ln(8)
            continue
        line = str(it)
        if pages:
            page_no = _index_page_for(it, pages)
            if page_no:
                line = f"{line}  ....  {page_no}"
        pdf.cell(0, 8, _ar(line), align=_al())
        pdf.ln(8)

    # 3) المقدمة
    marks["intro"] = pdf.page_no() + 1
    _section(pdf, _txt("المقدمة المشتركة", "Introduction"), result.get("introduction") or "")

    # 4) الأبحاث الفردية — صفحة بداية كل طالب على حدة، عشان الفهرس
    marks["individual"] = []
    for i, sec in enumerate(result.get("individual_research") or [], 1):
        marks["individual"].append(pdf.page_no() + 1)
        _individual(pdf, sec, i)

    # 5) التطبيق العملي
    marks["practical"] = pdf.page_no() + 1
    _section(pdf, _txt("التطبيق العملي", "Practical Application"), result.get("practical_application") or "")

    # 6) الخلاصة
    marks["conclusion"] = pdf.page_no() + 1
    _section(pdf, _txt("الخلاصة والنتائج والتوصيات", "Conclusion and Recommendations"), result.get("conclusion") or "")

    # 7) المراجع
    marks["references"] = pdf.page_no() + 1
    _references(pdf, result.get("references") or [])

    # 8) إقرار الذكاء الاصطناعي
    marks["ai"] = pdf.page_no() + 1
    _section(pdf, _txt("إقرار استخدام الذكاء الاصطناعي", "AI Use Disclosure"),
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
