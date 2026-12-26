# -*- coding: utf-8 -*-
"""code_guard.py — حماية الكود من تنظيف النصوص.

خطوات التنظيف في المشروع (حذف الإنجليزي الدخيل، تحويل المعادلات، فلترة
الجمل، فحص الإحالات) مكتوبة للنص العربي. لما تعدّي على سطر كود بايثون
بتمسح أسماء الدوال والمتغيرات وتسيب الرموز لوحدها، والكود يطلع خرابة.

القواعد هنا: بنعرف سطر الكود (بلوك مسوّر بـ``` أو سطر شكله كود)، وبنخلي
أي تحويل نصي يشتغل على النص العادي بس.
"""
import re

FENCE = "```"

# سطور فيها حروف عربي دي نص، مش كود.
_ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
_LATIN_RE = re.compile(r"[A-Za-z]")

# كلمات بايثون اللي بتبدأ بيها السطور.
_CODE_START = re.compile(
    r"^\s*(?:def|class|import|from|return|for|while|if|elif|else|print|lambda|"
    r"try|except|finally|with|pass|break|continue|assert|raise|yield|global|"
    r"nonlocal|del|#|@)\b")
# إسناد أو نداء دالة أو فهرسة: علامات السطر الكودي.
# الأسماء محدودة الطول: بلا حد، البحث على سطر لاتيني طويل بيرجع لورا
# لكل طول ممكن وبيبقى تربيعي (20 ألف حرف = ثواني).
_ASSIGN = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,60}\s*(?:[-+*/%]|//|\*\*)?=[^=]")
_CALL = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,60}\s*\(")
_INDEX = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,60}\[[^\]]{0,200}\]")
# سطر رموز بحت (قوس مقفول، شرطة، إلخ) جوه بلوك كود.
_SYMBOLS_ONLY = re.compile(r"^[\s()\[\]{}<>=+\-*/%:;,.#'\"|&^~!]+$")


def is_code_line(line):
    """هل السطر ده كود بايثون (أو سطر رموز جوه كود) مش نص عربي؟"""
    s = str(line or "").strip()
    if not s:
        return False
    if s.startswith(FENCE):
        return True
    if _ARABIC_RE.search(s):
        return False
    if not _LATIN_RE.search(s):
        # مفيش حروف لاتيني خالص: كود بس لو رموز برمجة واضحة
        return bool(_SYMBOLS_ONLY.match(s)) and bool(re.search(r"[(){}\[\]=<>]", s))
    if _CODE_START.match(s):
        return True
    if _ASSIGN.search(s) or _CALL.search(s) or _INDEX.search(s):
        return True
    # سطر جوّه دالة: بينتهي بنقطتين ومفيهوش نقطة نهاية جملة
    return s.endswith(":") and not s.endswith(".") and bool(re.search(r"[A-Za-z_]\w*", s))


def is_fence(line):
    """سطر فنس (```python أو ```) — علامة تنسيق، مش محتوى يتطبع."""
    return str(line or "").strip().startswith(FENCE)


_AR_CHAR = re.compile(r"[\u0600-\u06FF]")


def split_trailing_code(line):
    """سطر فيه جملة عربية وبعدها كود على نفس السطر.

    بيرجّع (النص العربي، الكود) أو (السطر زي ما هو، ""). الشكل ده هو اللي
    ضيّع الكود قبل كده: السطر كله كان بيتعامل كنص عربي، فحارس الإنجليزي
    مسح أسماء الدوال وbidi قلب الرموز.
    """
    s = str(line or "")
    last = None
    for m in _AR_CHAR.finditer(s):
        last = m.end()
    if not last:
        return s, ""
    tail = s[last:].strip()
    if not tail or not _LATIN_RE.search(tail):
        return s, ""
    prose = s[:last].rstrip()
    # النقطتين/الشرطة اللي بعد الجملة بتاعة النص، مش الكود
    while tail[:1] in (":", "-", "–", "—", "،", "="):
        if tail[:1] == ":":
            prose += ":"
        tail = tail[1:].lstrip()
    if not tail:
        return prose, ""
    # «كود» يعني جملة برمجية (تعريف/حلقة/نداء/إسناد)، مش معادلة رياضية:
    # «المقارنات = n(n-1)/2» دي معادلة، ومكانهاش سطر لوحده.
    if _CODE_START.match(tail) or (_ASSIGN.search(tail) and _CALL.search(tail)):
        return prose, tail
    return s, ""


# نداء دالة جوه جملة عربية: print("hi")، len(items)، str.strip().
# الاسم لازم يكون حرفين على الأقل عشان «n(n-1)/2» تفضل معادلة مش كود.
_INLINE_CALL_START = re.compile(r"(?<![A-Za-z0-9_.])([A-Za-z_][A-Za-z0-9_.]{1,80}\s*\()")
_MAX_CALL = 400  # أطول نداء معقول؛ أطول من كده مش كود، وبنحتفظ بالسطر زي ما هو


def split_inline_call(line):
    """جملة عربية وفي نصها نداء دالة: بيرجّع [نص، كود، نص] أو [السطر].

    الشكل ده كان بيعدّي على bidi كأنه جملة عربية، فـ«print("hi")» بتطلع
    («hi»("print — الكود بيتقلب والأقواس تروح مكان غلط.

    القوس المقفول بيتلاقى بالبحث المباشر مش بـregex متداخل: الـregex اللي
    كان فيه {1,80} جوه {0,400} كان بياخد ثواني على سطر طويل من حروف لاتينية.
    """
    s = str(line or "")
    if not _ARABIC_RE.search(s):
        return [s]
    m = _INLINE_CALL_START.search(s)
    if not m:
        return [s]
    close = s.find(")", m.end())
    if close == -1 or close - m.end() > _MAX_CALL or "(" in s[m.end():close]:
        return [s]
    before = s[:m.start(1)].rstrip(" ،-–—")
    call = s[m.start(1):close + 1].strip()
    after = s[close + 1:].lstrip(" :،-–—")
    parts = []
    if before.strip():
        parts.append(before)
    parts.append(call)
    if after.strip():
        parts.append(after)
    return parts


def break_inline_code(text):
    """بيحوّل «جملة عربية: def f(x):» لسطرين: الجملة، وبعدها الكود."""
    if not isinstance(text, str) or not text:
        return text
    out = []
    for _flag, line in lines(text):
        prose, code = split_trailing_code(line)
        if code:
            if prose.strip():
                out.append(prose)
            out.append(code)
        else:
            out.extend(split_inline_call(line))
    return "\n".join(out)


def lines(text):
    """[(is_code, line), ...] — الكود بين الفنسات كود حتى لو شكله نص."""
    out = []
    in_fence = False
    for line in str(text or "").split("\n"):
        if line.strip().startswith(FENCE):
            in_fence = not in_fence
            out.append((True, line))
            continue
        out.append((True if in_fence else is_code_line(line), line))
    return out


def has_code(text):
    return any(flag for flag, _line in lines(text))


def map_prose(text, fn):
    """بيشغّل fn على النص العادي بس، والكود بيعدّي زي ما هو.

    الكود ممكن يكون سطر كامل، أو جزء في آخر سطر عربي؛ الجزء ده بيتفصل
    ويتحفظ زي ما هو.
    """
    if not isinstance(text, str) or not text:
        return text
    out = []
    for flag, line in lines(text):
        if flag:
            out.append(line)
            continue
        prose, code = split_trailing_code(line)
        if not code:
            out.append(fn(line))
            continue
        if prose.strip():
            out.append(fn(prose))
        out.append(code)
    return "\n".join(out)
