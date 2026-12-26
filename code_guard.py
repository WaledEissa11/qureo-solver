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
_ASSIGN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\s*(?:[-+*/%]|//|\*\*)?=[^=]")
_CALL = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\s*\(")
_INDEX = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\[[^\]]*\]")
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
            out.append(line)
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
