"""docx_builder.py — مولّد .docx (OOXML) بدون مكتبات خارجية، مع دعم RTL عربي."""
import code_guard
import io
import zipfile

# ── لغة المستند (واجهة الموقع عربية دايمًا؛ ده للمستند بس) ──
_EN = False


def _t(ar, en):
    return en if _EN else ar


try:
    from subject_names import subj_en as _subj_en
except Exception:  # الملف ناقص؟ منكسرش التصدير
    def _subj_en(s):
        return s


def _subj(s):
    """اسم المادة بالشكل اللي يليق بلغة المستند."""
    return _subj_en(s) if _EN else s


def _esc(s):
    return (str(s or '')
            .replace('&', '&amp;')
            .replace('<', '&lt;')
            .replace('>', '&gt;')
            .replace('"', '&quot;')
            .replace("'", '&apos;'))


def _para_single(text, size=24, bold=False, color=None, align=None):
    if code_guard.is_fence(text):
        return ''  # علامة البلوك مش نص يتطبع
    if code_guard.is_code_line(text):
        # سطر كود: LTR وبخط ثابت، من غير bidi — عشان ترتيب الحروف والرموز
        # يفضل زي ما هو في مستند عربي.
        run_props = ['<w:lang w:val="en-US"/>',
                     '<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas" w:cs="Consolas"/>']
        if bold:
            run_props.append('<w:b/><w:bCs/>')
        if color:
            run_props.append(f'<w:color w:val="{color}"/>')
        run_props.append(f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>')
        return (
            '<w:p>'
            + '<w:pPr>' + '<w:jc w:val="left"/>' + '</w:pPr>'
            + '<w:r>'
            + '<w:rPr>' + ''.join(run_props) + '</w:rPr>'
            + '<w:t xml:space="preserve">' + _esc(text) + '</w:t>'
            + '</w:r>'
            + '</w:p>'
        )
    if _EN:
        run_props = ['<w:lang w:val="en-US"/>']
    else:
        run_props = ['<w:rtl/>', '<w:lang w:bidi="ar-EG"/>']
    if bold:
        run_props.append('<w:b/><w:bCs/>')
    if color:
        run_props.append(f'<w:color w:val="{color}"/>')
    run_props.append(f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>')

    para_props = [] if _EN else ['<w:bidi/>']
    if align:
        para_props.append(f'<w:jc w:val="{align}"/>')

    return (
        '<w:p>'
        + '<w:pPr>' + ''.join(para_props) + '</w:pPr>'
        + '<w:r>'
        + '<w:rPr>' + ''.join(run_props) + '</w:rPr>'
        + '<w:t xml:space="preserve">' + _esc(text) + '</w:t>'
        + '</w:r>'
        + '</w:p>'
    )


def _para(text, **kw):
    lines = code_guard.break_inline_code(str(text or '')).split('\n')
    if not lines:
        lines = ['']
    return ''.join(_para_single(l, **kw) for l in lines)


def _page_break():
    return '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'


def build_docx_bytes(data):
    global _EN
    _EN = str((data or {}).get("language") or "").strip().lower().startswith("en")
    paras = []

    cover = data.get("cover") or {}
    paras.append(_para(cover.get("ministry", ""), size=32, bold=True, color="0F5257", align="center"))
    paras.append(_para(cover.get("grade", ""), size=26, color="475569", align="center"))
    paras.append(_para(_t(f"العام الدراسي: {cover.get('academic_year', '')}", f"Academic Year: {cover.get('academic_year', '')}"), size=22, color="64748B", align="center"))
    paras.append(_para("", size=20))
    paras.append(_para(_t(f"مادة: {data.get('subject', '')}", f"Subject: {_subj(data.get('subject', ''))}"), size=26, bold=True, color="0F5257", align="center"))
    paras.append(_para(data.get("title", ""), size=44, bold=True, color="0F172A", align="center"))
    paras.append(_para("", size=20))
    paras.append(_para(_t("فريق البحث:", "Research Team:"), size=28, bold=True, color="0F5257", align="center"))
    for name in cover.get("team") or []:
        paras.append(_para(f"• {name}", size=24, align="center"))
    paras.append(_page_break())

    paras.append(_para(_t("فهرس البحث", "Table of Contents"), size=32, bold=True, color="0F5257"))
    for i, item in enumerate(data.get("index") or [], 1):
        paras.append(_para(f"{i}. {item}", size=24))
    paras.append(_page_break())

    paras.append(_para(_t("المقدمة المشتركة", "Introduction"), size=32, bold=True, color="0F5257"))
    paras.append(_para(data.get("introduction", ""), size=24))
    paras.append(_page_break())

    for i, sec in enumerate(data.get("individual_research") or [], 1):
        paras.append(_para(
            _t(f"البحث الفردي {i} — ", f"Individual Research {i} — ") + str(sec.get('student_name', '')),
            size=26, bold=True, color="0F5257"))
        paras.append(_para(_t(f"السؤال الفرعي: {sec.get('question', '')}", f"Research question: {sec.get('question', '')}"), size=22, color="475569"))
        if sec.get("role"):
            paras.append(_para(_t(f"الدور: {sec.get('role', '')}", f"Role: {sec.get('role', '')}"), size=22, color="475569"))
        if sec.get("executed_part"):
            paras.append(_para(_t(f"الجزء المنفذ: {sec.get('executed_part', '')}", f"Part executed: {sec.get('executed_part', '')}"), size=22, color="475569"))
        paras.append(_para(sec.get("heading", ""), size=28, bold=True))
        for p in sec.get("paragraphs") or []:
            paras.append(_para(p, size=24))
        kp = sec.get("key_points") or []
        if kp:
            paras.append(_para(_t("أهم النقاط:", "Key Points:"), size=24, bold=True, color="0F5257"))
            for k in kp:
                paras.append(_para(f"• {k}", size=22))
        paras.append(_page_break())

    practical = data.get("practical_application") or ""
    if practical.strip():
        paras.append(_para(_t("التطبيق العملي", "Practical Application"), size=32, bold=True, color="0F5257"))
        paras.append(_para(practical, size=24))
        paras.append(_page_break())

    paras.append(_para(_t("الخلاصة والنتائج والتوصيات", "Conclusion and Recommendations"), size=32, bold=True, color="0F5257"))
    paras.append(_para(data.get("conclusion", ""), size=24))
    paras.append(_page_break())

    paras.append(_para(_t("المراجع والمصادر", "References"), size=32, bold=True, color="0F5257"))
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
        paras.append(_para(_t(_note_ar, _note_en), size=20, color="64748B"))
    for i, ref in enumerate(data.get("references") or [], 1):
        _mark = _t("  (محتاج مراجعة)", "  (needs review)") if (_flags and i - 1 < len(_flags) and _flags[i - 1] == "needs_check") else ""
        paras.append(_para(f"{i}. {ref}{_mark}", size=22))
    paras.append(_para("", size=20))
    paras.append(_para(_t("إقرار استخدام أدوات الذكاء الاصطناعي:", "AI Use Disclosure:"), size=24, bold=True, color="B45309"))
    paras.append(_para(data.get("ai_disclosure", ""), size=22))

    body = "".join(paras)
    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:body>'
        + body +
        '<w:sectPr>'
        '<w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1417" w:right="1417" w:bottom="1417" w:left="1417" w:header="720" w:footer="720" w:gutter="0"/>'
        '</w:sectPr>'
        '</w:body></w:document>'
    )

    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '</Types>'
    )

    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="word/document.xml"/>'
        '</Relationships>'
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', content_types)
        z.writestr('_rels/.rels', rels)
        z.writestr('word/document.xml', document_xml)
    return buf.getvalue()
