# -*- coding: utf-8 -*-
"""subject_names.py — الاسم الإنجليزي لكل مادة، مصدر واحد للغلاف والـPDF والـWord.
26 مادة، ومتوافق مع المواد الست القديمة (نفس الأسماء العربية زي ما هي).
"""
import io, os

SUBJECT_EN = {
    "اللغة العربية": "Arabic Language",
    "اللغة الإنجليزية": "English Language",
    "التاريخ": "History",
    "الجغرافيا": "Geography",
    "اللغة الفرنسية": "French Language",
    "اللغة الألمانية": "German Language",
    "البرمجة / علوم الحاسب": "Computer Science",
    "الرياضيات": "Mathematics",
    "الفيزياء": "Physics",
    "الكيمياء": "Chemistry",
    "الأحياء": "Biology",
    "العلوم المتكاملة": "Integrated Science",
    "الاقتصاد": "Economics",
    "المحاسبة": "Accounting",
    "إدارة الأعمال": "Business Administration",
    "الثقافة المالية": "Financial Literacy",
    "علم النفس": "Psychology",
    "علم الاجتماع": "Sociology",
    "الفلسفة": "Philosophy",
    "التربية الدينية": "Religious Education",
    "التربية الوطنية": "Civic Education",
    "خدمة المجتمع": "Community Service",
    "المطالعة والمكتبات": "Reading and Libraries",
    "الصحافة والإذاعة": "Journalism and Broadcasting",
    "التربية الفنية": "Art Education",
    "التربية الرياضية": "Physical Education"
}


def subj_en(name):
    """يرجّع الاسم الإنجليزي للمادة، أو الاسم زي ما هو لو مش معروفة."""
    s = str(name or "").strip()
    if not s:
        return ""
    if s in SUBJECT_EN:
        return SUBJECT_EN[s]
    for k, v in SUBJECT_EN.items():
        if k in s or s in k:
            return v
    low = s.lower()
    for k, v in SUBJECT_EN.items():
        if low == v.lower() or (low and low in v.lower()):
            return v
    return s
