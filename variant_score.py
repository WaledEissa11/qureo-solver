"""variant_score.py — تقييم جودة محلي للنتيجة (0-100) بدون أي نداء AI."""
def _num(v, default=0):
    try:
        return int(v)
    except Exception:
        return default

def score_result(res):
    if not isinstance(res, dict) or not res:
        return {"score": 0, "grade": "—", "breakdown": {}, "reasons": ["لا توجد نتيجة"]}
    reasons = []
    breakdown = {}

    wc = _num(res.get("word_count_estimate"))
    if 3600 <= wc <= 5000:
        s_words = 30
    elif 3000 <= wc < 3600:
        s_words = int(15 + 15 * (wc - 3000) / 600.0)
    elif 2000 <= wc < 3000:
        s_words = int(5 + 10 * (wc - 2000) / 1000.0)
    elif wc > 5000:
        s_words = 20
    else:
        s_words = 5 if wc > 0 else 0
    breakdown["words"] = s_words
    if wc < 3000:
        reasons.append(f"عدد الكلمات {wc} أقل من 3000")

    refs = res.get("references") or []
    n_refs = len(refs)
    rc = res.get("reference_check") or {}
    if n_refs >= 5: s_refs = 20
    elif n_refs == 4: s_refs = 16
    elif n_refs == 3: s_refs = 12
    elif n_refs == 2: s_refs = 8
    elif n_refs == 1: s_refs = 4
    else: s_refs = 0
    if rc.get("mode") == "checked":
        s_refs = min(20, s_refs + 2)
    elif rc.get("mode") == "off":
        s_refs = max(0, s_refs - 2)
    breakdown["references"] = s_refs
    if n_refs < 3:
        reasons.append(f"عدد المراجع {n_refs} أقل من 3")

    sc = res.get("style_check") or {}
    rem = _num(sc.get("remaining"))
    if rem == 0: s_style = 15
    elif rem <= 2: s_style = 11
    elif rem <= 5: s_style = 7
    else: s_style = 3
    breakdown["style"] = s_style
    if rem > 0:
        reasons.append(f"فاضل {rem} نمط أسلوبي")

    spec = res.get("spec_check") or {}
    failed = _num(spec.get("failed"))
    s_spec = max(0, 20 - 5 * failed)
    breakdown["spec"] = s_spec
    if failed:
        reasons.append(f"{failed} بند مواصفات مش متحقق")

    warns = res.get("warnings") or []
    nw = len(warns)
    if nw == 0: s_warn = 15
    elif nw <= 2: s_warn = 12
    elif nw <= 4: s_warn = 8
    else: s_warn = 4
    breakdown["warnings"] = s_warn
    if nw >= 4:
        reasons.append(f"{nw} تحذيرات")

    total = min(100, s_words + s_refs + s_style + s_spec + s_warn)
    grade = "A" if total >= 85 else "B" if total >= 70 else "C" if total >= 55 else "D"
    return {"score": total, "grade": grade, "breakdown": breakdown, "reasons": reasons}
