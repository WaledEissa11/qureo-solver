"""verify_sources.py — بيتحقق من أي قايمة مصادر جاية من برّه.

الفكرة: أي حد (أو أي موديل) يقدر يقترح مصادر. بس الاقتراح مش دليل. الملف ده
بياخد ملف TSV ويمرّر كل سطر على Crossref، ويطلع قايمتين: المتحقق منه والمرفوض
مع السبب.

الصيغة (TAB بين كل خانة):
المادة | المؤلف | السنة | العنوان | الناشر أو المجلة | DOI أو ISBN أو الرابط

الاستخدام:
    python3 verify_sources.py list.tsv -o verified.tsv
"""
from __future__ import annotations

import argparse
import csv
import difflib
import re
import sys
import urllib.request

import sources as src

COLS = ["subject", "author", "year", "title", "publisher", "identifier"]
DEFAULT_SUBJECT = ""

# كلمات بتظهر في سطر العناوين بس — بنشيله بدل ما نحسبه مصدر
_HEADER_WORDS = {"المادة", "subject", "المؤلف", "author", "السنة", "year",
                 "العنوان", "title", "المجلة", "الناشر", "publisher", "DOI"}


def _norm_title(t):
    t = src._norm(t or "").lower()
    t = re.sub(r"[^\w\s\u0600-\u06FF]", " ", t)
    return " ".join(t.split())


def _similar(a, b):
    """تشابه العناوين. لو العنوان اللي جاي جزء من اللي في القاعدة، ده تطابق
    كامل — الباحثين بيختصروا العناوين الطويلة، والتشابه الحرفي بيقل بسبب ده."""
    na, nb = _norm_title(a), _norm_title(b)
    if not na or not nb:
        return 0.0
    if na in nb or nb in na:
        return 1.0
    return difflib.SequenceMatcher(None, na, nb).ratio()


def _doi_of(ident):
    m = re.search(r"10\.\d{4,9}/[^\s\"<>]+", ident or "")
    return m.group(0).rstrip(".,;") if m else None


def _isbn_of(ident):
    d = re.sub(r"[^0-9Xx]", "", ident or "")
    return d if len(d) in (10, 13) else None


def check_by_doi(doi):
    """Crossref works/{doi} — أسرع وأدق طريق."""
    url = f"https://api.crossref.org/works/{doi}?mailto={src.MAILTO}"
    try:
        data = src._get_json(url, host="crossref")
    except src.SourceError as e:
        if "404" in str(e):
            return None, "DOI مش موجود في Crossref — المصدر مش متحقق"
        return None, f"Crossref رفض: {e}"
    except Exception as e:
        return None, f"خطأ شبكة: {e}"
    msg = data.get("message") or {}
    if not msg:
        return None, "DOI مش موجود في Crossref"
    title = ((msg.get("title") or [""])[0] or "").strip()
    original = ((msg.get("original-title") or [""])[0] or "").strip()
    year = ((msg.get("issued", {}).get("date-parts") or [[None]])[0] or [None])[0]
    return {"title": title, "original_title": original,
            "year": str(year or ""), "doi": msg.get("DOI") or doi}, None


def check_by_title(row):
    """مفيش DOI — بندوّر بالعنوان في Crossref وبنقيس التشابه."""
    q = row["title"].strip()
    if not q:
        return None, "مفيش عنوان ولا DOI — مش قابل للتحقق"
    try:
        items = src._crossref(q, rows=10)
    except src.SourceError as e:
        return None, f"Crossref رفض: {e}"
    best, best_score = None, 0.0
    for it in items:
        t = ((it.get("title") or [""])[0] or "").strip()
        if not t:
            continue
        s = _similar(t, q)
        if s > best_score:
            best, best_score = it, s
    if not best:
        return None, "مفيش نتيجة قريبة في Crossref"
    if best_score < 0.72:
        return None, f"أقرب عنوان مشابه بنسبة {best_score:.0%} بس — مش متحقق"
    return {"title": ((best.get("title") or [""])[0] or "").strip(),
            "year": str(((best.get("issued", {}).get("date-parts") or [[None]])[0] or [None])[0] or ""),
            "doi": best.get("DOI") or ""}, None


def check_by_url(url, title):
    """بيفتح الرابط ويتأكد إن عنوان المصدر ظاهر في الصفحة.

    الرابط اللي بيفتح مش دليل لوحده — مواقع كتير بترجّع 200 لصفحة 404.
    فبنقارن العنوان اللي في الصفحة بالعنوان اللي في السطر.
    """
    if not url.lower().startswith(("http://", "https://")):
        return None, "مش رابط صالح", ""
    try:
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (compatible; BahthLab/1.0)", "Accept": "text/html,*/*"})
        with urllib.request.urlopen(req, timeout=25) as r:
            raw = r.read(600_000)
    except Exception as e:
        return None, f"الرابط مش بيفتح ({type(e).__name__}) — محتاج فتح يدوي", ""

    html = raw.decode("utf-8", "replace")
    text = _norm_title(re.sub(r"<[^>]+>", " ", html))
    probe = _norm_title(title)[:60]
    if probe and probe in text:
        return True, "الرابط بيفتح وفيه العنوان كامل", ""

    words = [w for w in _norm_title(title).split() if len(w) > 3][:6]
    if words:
        hit = sum(1 for w in words if w in text)
        if hit / len(words) >= 0.7:
            return True, f"الرابط بيفتح وفيه {hit}/{len(words)} من كلمات العنوان", ""
    return None, "الرابط بيفتح بس العنوان مش ظاهر — محتاج فتح يدوي", ""


def verify_row(row):
    ident = (row.get("identifier") or "").strip()
    doi = _doi_of(ident)
    if doi:
        hit, err = check_by_doi(doi)
        if hit is None:
            # الـ DOI غالبًا غلط، بس المصدر نفسه ممكن يكون موجود. الموديلات
            # بتخترع DOI صح الشكل وبتكتب العنوان صح — فبندوّر بالعنوان قبل
            # ما نرفض، ونرجّع الـ DOI الصح لو لقيناه.
            by_title, terr = check_by_title(row)
            if by_title is not None:
                return True, (f"الـ DOI اللي جاي غلط، بس المصدر موجود — "
                              f"الصح: {by_title.get('doi') or 'بدون DOI'}"), by_title.get("doi") or ""
            return False, err, ""
        # بعض الأوراق العربية مسجّلة في Crossref بعنوانها الإنجليزي
        best = max(_similar(hit["title"], row.get("title") or ""),
                   _similar(hit.get("original_title") or "", row.get("title") or ""))
        if row.get("title") and best < 0.60:
            # ورقة عربية مسجلة بعنوانها الإنجليزي: العنوان مش هيتطابق أبدًا.
            # الـ DOI اللي بيفتح وبنفس سنة النشر مش مخترع — بنقبله مع تنبيه.
            if row.get("year") and hit.get("year") and row["year"].strip() == hit["year"].strip():
                return True, ("الـ DOI بيفتح وسنة النشر مطابقة، بس العنوان مسجل بلغة تانية — "
                              "راجع إنه نفس الورقة"), hit.get("doi") or doi
            return False, f"الـ DOI بيروح لعنوان تاني: {hit['title'][:60]}", ""
        return True, "DOI متحقق", hit.get("doi") or doi

    isbn = _isbn_of(ident)
    if isbn and not ident.lower().startswith("http"):
        return None, "ISBN — محتاج تحقق يدوي من مكتبة وطنية أو ناشر", ""

    if ident.lower().startswith("http"):
        return check_by_url(ident, row.get("title") or "")

    hit, err = check_by_title(row)
    if hit is None:
        return False, err, ""
    if row.get("year") and hit["year"] and row["year"].strip() != hit["year"].strip():
        return False, f"السنة مختلفة: انت كتبت {row['year']} والمسجل {hit['year']}", ""
    return True, f"متطابق بالعنوان ({_similar(hit['title'], row['title']):.0%})", hit.get("doi") or ""


def main(argv=None):
    ap = argparse.ArgumentParser(description="التحقق من قايمة مصادر خارجية")
    ap.add_argument("path", help="ملف TSV: مادة، مؤلف، سنة، عنوان، ناشر، معرّف")
    ap.add_argument("-o", "--out", default="verified.tsv", help="ملف المصادر المتحققة")
    ap.add_argument("--rejects", default="rejected.tsv", help="ملف المرفوض مع السبب")
    ap.add_argument("--limit", type=int, default=0, help="أول كام سطر بس (للتجربة)")
    ap.add_argument("--subject", default="", help="اسم المادة لو الملف مش فيه عمود مادة")
    args = ap.parse_args(argv)
    global DEFAULT_SUBJECT
    DEFAULT_SUBJECT = args.subject

    with open(args.path, encoding="utf-8-sig", newline="") as f:
        rows = []
        for line in f:
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            # TAB أو "|" — الناسخ من تليجرام أو واتساب بيحوّل الـ TAB لمسافة
            line = line.rstrip("\n")
            sep = "\t" if "\t" in line else "|"
            parts = [p.strip() for p in line.split(sep)]
            if len(parts) < 5:
                continue
            if parts[0].strip() in _HEADER_WORDS:
                continue  # سطر العناوين
            if len(parts) == 5:  # من غير عمود المادة
                parts = [DEFAULT_SUBJECT] + parts
            rows.append(dict(zip(COLS, parts[:6])))

    if args.limit:
        rows = rows[:args.limit]

    ok, bad, manual = [], [], []
    for i, row in enumerate(rows, 1):
        verdict, reason, doi = verify_row(row)
        row["reason"] = reason
        row["doi_found"] = doi
        if verdict is True:
            ok.append(row)
        elif verdict is False:
            bad.append(row)
        else:
            manual.append(row)
        if i % 10 == 0:
            print(f"  … {i}/{len(rows)}  (متحقق {len(ok)} / مرفوض {len(bad)} / يدوي {len(manual)})",
                  file=sys.stderr)

    def dump(path, items):
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter="\t")
            w.writerow(COLS + ["reason", "doi_found"])
            for r in items:
                w.writerow([r.get(c, "") for c in COLS] + [r["reason"], r["doi_found"]])

    dump(args.out, ok)
    dump(args.rejects, bad + manual)

    print(f"\nالإجمالي: {len(rows)}")
    print(f"  متحقق: {len(ok)}  →  {args.out}")
    print(f"  مرفوض: {len(bad)}  (مش موجود أو غلط)")
    print(f"  محتاج عين بشرية: {len(manual)}  (ISBN أو رابط بس)")
    print(f"  الاتنين في: {args.rejects}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
