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
    """بيشغّل fn على النص العادي بس، وسطور الكود بتعدّي زي ما هي.

    fn بتاخد نص وترجّع نص. أسطر الكود بتتجمع مع بعض في جزء واحد عشان تفضل
    بنفس فواصلها.
    """
    if not isinstance(text, str) or not text:
        return text
    out, buf, buf_is_code = [], [], None
    for flag, line in lines(text):
        if buf_is_code is None or flag == buf_is_code:
            buf.append(line)
            buf_is_code = flag
            continue
        chunk = "\n".join(buf)
        out.append(chunk if buf_is_code else fn(chunk))
        buf, buf_is_code = [line], flag
    if buf:
        chunk = "\n".join(buf)
        out.append(chunk if buf_is_code else fn(chunk))
    return "\n".join(out)
