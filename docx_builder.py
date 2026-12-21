"""docx_builder.py — bilingual-aware OOXML export with correct LTR English and RTL Arabic."""
import io
import zipfile


def _esc(s):
    return (str(s or "")
            .replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;").replace("'", "&apos;"))


def _is_english(data):
    value = str(data.get("language") or (data.get("cover") or {}).get("language") or "").strip().lower()
    return value in ("english", "en", "en-us", "en-gb")


def _para_single(text, size=24, bold=False, color=None, align=None, english=False):
    run_props = []
    para_props = []
    if english:
        run_props.append('<w:lang w:val="en-US"/>')
        para_props.append('<w:bidi w:val="0"/>')
        align = align or "left"
    else:
        run_props.extend(['<w:rtl/>', '<w:lang w:bidi="ar-EG"/>'])
        para_props.append('<w:bidi/>')
    if bold:
        run_props.append('<w:b/><w:bCs/>')
    if color:
        run_props.append(f'<w:color w:val="{color}"/>')
    run_props.append(f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>')
    if align:
        para_props.append(f'<w:jc w:val="{align}"/>')
    return ('<w:p><w:pPr>' + ''.join(para_props) + '</w:pPr><w:r><w:rPr>'
            + ''.join(run_props) + '</w:rPr><w:t xml:space="preserve">'
            + _esc(text) + '</w:t></w:r></w:p>')


def _para(text, english=False, **kw):
    return ''.join(_para_single(line, english=english, **kw)
                   for line in str(text or '').split('\n'))


def _page_break():
    return '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'


def build_docx_bytes(data):
    en = _is_english(data)
    labels = ({
        "academic_year": "Academic Year", "subject": "Subject", "team": "Research Team",
        "index": "Table of Contents", "introduction": "Introduction",
        "individual": "Individual Research", "question": "Research Question",
        "role": "Role", "executed": "Assigned Contribution", "key_points": "Key Points",
        "practical": "Practical Application", "conclusion": "Conclusion, Findings and Recommendations",
        "references": "References", "ai": "AI Use Disclosure", "review": "Needs review",
        "verified": "Verified source links", "of": "of",
    } if en else {
        "academic_year": "العام الدراسي", "subject": "مادة", "team": "فريق البحث",
        "index": "فهرس البحث", "introduction": "المقدمة المشتركة",
        "individual": "البحث الفردي", "question": "السؤال الفرعي", "role": "الدور",
        "executed": "الجزء المنفذ", "key_points": "أهم النقاط", "practical": "التطبيق العملي",
        "conclusion": "الخلاصة والنتائج والتوصيات", "references": "المراجع والمصادر",
        "ai": "إقرار استخدام أدوات الذكاء الاصطناعي", "review": "محتاج مراجعة",
        "verified": "روابط المصادر اللي اتفتحت آليًا", "of": "من",
    })
    p = lambda value, **kw: _para(value, english=en, **kw)
    paras = []
    cover = data.get("cover") or {}
    ministry = cover.get("ministry") or ("Ministry of Education and Technical Education" if en else "")
    paras += [
        p(ministry, size=32, bold=True, color="0F5257", align="center"),
        p(cover.get("grade", ""), size=26, color="475569", align="center"),
        p(f"{labels['academic_year']}: {cover.get('academic_year', '')}", size=22, color="64748B", align="center"),
        p("", size=20),
        p(f"{labels['subject']}: {data.get('subject', '')}", size=26, bold=True, color="0F5257", align="center"),
        p(data.get("title", ""), size=44, bold=True, color="0F172A", align="center"),
        p("", size=20), p(labels["team"], size=28, bold=True, color="0F5257", align="center"),
    ]
    for name in cover.get("team") or []:
        paras.append(p(str(name), size=24, align="center"))
    paras += [_page_break(), p(labels["index"], size=32, bold=True, color="0F5257")]
    for i, item in enumerate(data.get("index") or [], 1):
        paras.append(p(f"{i}. {item}", size=24))
    paras += [_page_break(), p(labels["introduction"], size=32, bold=True, color="0F5257"),
              p(data.get("introduction", ""), size=24), _page_break()]
    for i, sec in enumerate(data.get("individual_research") or [], 1):
        paras.append(p(f"{labels['individual']} {i} — {sec.get('student_name', '')}",
                       size=26, bold=True, color="0F5257"))
        for key, label in (("question", labels["question"]), ("role", labels["role"]),
                           ("executed_part", labels["executed"])):
            if sec.get(key):
                paras.append(p(f"{label}: {sec[key]}", size=22, color="475569"))
        if sec.get("heading"):
            paras.append(p(sec["heading"], size=28, bold=True))
        for paragraph in sec.get("paragraphs") or []:
            paras.append(p(paragraph, size=24))
        if sec.get("key_points"):
            paras.append(p(labels["key_points"], size=24, bold=True, color="0F5257"))
            for point in sec["key_points"]:
                paras.append(p(f"• {point}", size=22))
        paras.append(_page_break())
    if str(data.get("practical_application") or "").strip():
        paras += [p(labels["practical"], size=32, bold=True, color="0F5257"),
                  p(data["practical_application"], size=24), _page_break()]
    paras += [p(labels["conclusion"], size=32, bold=True, color="0F5257"),
              p(data.get("conclusion", ""), size=24), _page_break(),
              p(labels["references"], size=32, bold=True, color="0F5257")]
    flags = data.get("reference_flags") or []
    if flags:
        verified = sum(flag == "verified" for flag in flags)
        status = (f"{labels['verified']}: {verified} {labels['of']} {len(flags)}" if en else
                  f"{labels['verified']}: {verified} {labels['of']} {len(flags)} — الباقي افتحه بنفسك قبل التسليم")
        paras.append(p(status, size=20, color="64748B"))
    for i, ref in enumerate(data.get("references") or [], 1):
        mark = f" ({labels['review']})" if flags and i - 1 < len(flags) and flags[i - 1] == "needs_check" else ""
        paras.append(p(f"{i}. {ref}{mark}", size=22))
    if data.get("ai_disclosure"):
        paras += [p(labels["ai"], size=24, bold=True, color="B45309"),
                  p(data["ai_disclosure"], size=22)]
    body = "".join(paras)
    document_xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:body>' + body + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1417" w:right="1417" w:bottom="1417" w:left="1417" w:header="720" w:footer="720" w:gutter="0"/>'
        '</w:sectPr></w:body></w:document>')
    content_types = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '</Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        '</Relationships>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('[Content_Types].xml', content_types)
        archive.writestr('_rels/.rels', rels)
        archive.writestr('word/document.xml', document_xml)
    return buf.getvalue()
