# -*- coding: utf-8 -*-
"""math_plain.py — تحويل رموز LaTeX لنص عادي مقروء قبل التصدير.

الموديل بيكتب المعادلات ساعات بـLaTeX (`$$...$$`, `\\frac{a}{b}`, `x^{2}`)،
ومفيش حاجة بتحوّلها، فبتطلع في الـPDF زي ما هي. وفوق كده فحص «الكلمات
الإنجليزية الدخيلة» (text_fix.fix_stray_english) كان بيمسح المتغيرات اللاتينية
جوه المعادلة، فيفضل `$$( ,) = $$` بأرقام بس.

الملف ده بيعمل حاجتين:
    1) plain_math: بيحوّل المعادلة لنص عادي/رموز يونيكود (× ÷ ≤ ² √ π).
    2) strip_leftovers: حارس بيشيل أي `$` أو أمر LaTeX أو `{}` فاضل.

مفيش أي تغيير في نص مفيهوش رموز رياضية: الدالة بترجّع النص زي ما هو.
"""
import re

import code_guard

# أقواس المعادلة: $$...$$ أو $...$ أو \(...\) أو \[...\]
_SPAN_RE = re.compile(
    r"\$\$(.+?)\$\$|\$(.+?)\$|\\\((.+?)\\\)|\\\[(.+?)\\\]", re.S)

# أوامر ليها رمز يونيكود مباشر.
_SYMBOLS = {
    r"\times": "×", r"\div": "÷", r"\cdot": "·", r"\pm": "±", r"\mp": "∓",
    r"\leq": "≤", r"\le": "≤", r"\geq": "≥", r"\ge": "≥",
    r"\neq": "≠", r"\ne": "≠", r"\approx": "≈", r"\equiv": "≡",
    r"\sim": "∼", r"\propto": "∝", r"\infty": "∞", r"\partial": "∂",
    r"\sum": "Σ", r"\prod": "Π", r"\int": "∫", r"\sqrt": "√",
    r"\pi": "π", r"\theta": "θ", r"\alpha": "α", r"\beta": "β",
    r"\gamma": "γ", r"\delta": "δ", r"\epsilon": "ε", r"\lambda": "λ",
    r"\mu": "μ", r"\nu": "ν", r"\rho": "ρ", r"\sigma": "σ", r"\tau": "τ",
    r"\phi": "φ", r"\omega": "ω", r"\Delta": "Δ", r"\Sigma": "Σ",
    r"\Omega": "Ω", r"\degree": "°", r"\circ": "°",
    r"\rightarrow": "→", r"\to": "→", r"\Rightarrow": "⇒", r"\implies": "⇒",
    r"\leftarrow": "←", r"\Leftarrow": "⇐", r"\leftrightarrow": "↔",
    r"\in": "∈", r"\notin": "∉", r"\subset": "⊂", r"\supset": "⊃",
    r"\cup": "∪", r"\cap": "∩", r"\forall": "∀", r"\exists": "∃",
    r"\therefore": "∴", r"\because": "∵", r"\angle": "∠", r"\perp": "⊥",
    r"\parallel": "∥", r"\cong": "≅", r"\dots": "…", r"\ldots": "…",
    r"\quad": " ", r"\qquad": " ",
}

_SUPER = {"0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴", "5": "⁵",
          "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹", "+": "⁺", "-": "⁻",
          "=": "⁼", "(": "⁽", ")": "⁾", "n": "ⁿ", "i": "ⁱ"}
_SUB = {"0": "₀", "1": "₁", "2": "₂", "3": "₃", "4": "₄", "5": "₅",
        "6": "₆", "7": "₇", "8": "₈", "9": "₉", "+": "₊", "-": "₋",
        "=": "₌", "(": "₍", ")": "₎", "a": "ₐ", "e": "ₑ", "i": "ᵢ",
        "j": "ⱼ", "n": "ₙ", "x": "ₓ"}

# اللي بيفضل من LaTeX بعد التحويل (أو أي حاجة الموديل كتبها بره الأقواس).
_LEFTOVER_RE = re.compile(r"\$|\\[A-Za-z]+|\\[^A-Za-z\s]|[{}]")


def _script(text, table, sign):
    t = str(text or "").strip()
    if t and all(c in table for c in t):
        return "".join(table[c] for c in t)
    return sign + t


def _plain_span(span):
    """جوه معادلة: بنحوّل الأوامر والأسس والكسور لنص عادي."""
    s = str(span or "")
    # بيئات LaTeX: \begin{equation}a=b\end{equation}. من غير الشيل هنا،
    # «begin» و«end» بيتشالوا كأوامر عادية واسم البيئة بيلزق في المعادلة:
    # النص بيطلع «equation=bequation» في وسط البحث.
    s = re.sub(r"\\begin\s*\{[^{}]*\}", "", s)
    s = re.sub(r"\\end\s*\{[^{}]*\}", "", s)
    # الكسور: \frac{a}{b} → (a)/(b)، وبنكررها للكسور المتداخلة
    for _ in range(6):
        new = re.sub(r"\\[dt]?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}", r"(\1)/(\2)", s)
        if new == s:
            break
        s = new
    s = re.sub(r"\\sqrt\s*\{([^{}]*)\}", r"√(\1)", s)
    # \text{...} وشركاها: النص زي ما هو
    for _ in range(6):
        new = re.sub(r"\\(?:text|textrm|mathrm|mathbf|mathit|operatorname|mbox)"
                     r"\s*\{([^{}]*)\}", r"\1", s)
        if new == s:
            break
        s = new
    # الأسس والثوابت
    s = re.sub(r"\^\s*\{([^{}]*)\}", lambda m: _script(m.group(1), _SUPER, "^"), s)
    s = re.sub(r"_\s*\{([^{}]*)\}", lambda m: _script(m.group(1), _SUB, "_"), s)
    s = re.sub(r"\^\s*([A-Za-z0-9])", lambda m: _script(m.group(1), _SUPER, "^"), s)
    s = re.sub(r"_\s*([A-Za-z0-9])", lambda m: _script(m.group(1), _SUB, "_"), s)
    # الأوامر اللي مالهاش معنى في نص عادي
    s = re.sub(r"\\(?:left|right|big|Big|bigg|Bigg|displaystyle|limits)\b", "", s)
    s = s.replace("\\\\", "، ")
    s = re.sub(r"\\[,;:! ]", " ", s)
    for cmd, sym in sorted(_SYMBOLS.items(), key=lambda kv: -len(kv[0])):
        s = s.replace(cmd, sym)
    s = s.replace("&", " ")
    # أي أمر لاتيني فاضل: بيتشال. والرموز المهرّبة زي \% و\_ بترجع حروفها.
    s = re.sub(r"\\[A-Za-z]+", "", s)
    s = re.sub(r"\\(.)", r"\1", s)
    s = s.replace("{", "").replace("}", "").replace("$", "")
    s = re.sub(r"[ \t]{2,}", " ", s)
    s = re.sub(r"\s+([،.؛:!؟])", r"\1", s)
    return s.strip()


def plain_math(text):
    """بيرجّع (النص بعد التحويل، عدد المعادلات اللي اتحوّلت).

    نص مفيهوش رموز رياضية بيرجع زي ما هو بالحرف.
    """
    if not isinstance(text, str) or not text:
        return text, 0
    if code_guard.has_code(text):
        # الكود بيتحوّل زيه زي النص؟ لأ: الـ\ والرموز جزء من الكود.
        total = [0]

        def _prose(chunk):
            out, n = plain_math(chunk)
            total[0] += n
            return out

        return code_guard.map_prose(text, _prose), total[0]
    if not _SPAN_RE.search(text) and "\\" not in text:
        return text, 0
    changes = [0]

    def _repl(match):
        inner = next(g for g in match.groups() if g is not None)
        changes[0] += 1
        return _plain_span(inner)

    out = _SPAN_RE.sub(_repl, text)
    if "\\" in out:
        before = out
        out = _plain_span(out)
        if out != before:
            changes[0] += 1
    return out, changes[0]


def find_leftovers(text):
    """أي $ أو أمر LaTeX أو {} فاضل في النص."""
    return _LEFTOVER_RE.findall(str(text or ""))


def strip_leftovers(text):
    """(النص بعد شيل البواقي، عدد اللي اتشال)."""
    s = str(text or "")
    if not _LEFTOVER_RE.search(s):
        return s, 0
    n = len(_LEFTOVER_RE.findall(s))
    s = _LEFTOVER_RE.sub("", s)
    s = re.sub(r"[ \t]{2,}", " ", s)
    return s.strip(), n


_DOC_FIELDS = ("introduction", "conclusion", "practical_application", "main_question")
_SEC_FIELDS = ("paragraphs", "key_points", "heading")


def _walk_document(data, fn):
    """بيمشي على حقول البحث النصية وبيطبّق fn على كل نص."""
    changes = 0

    def walk(value):
        nonlocal changes
        if isinstance(value, str):
            out, n = fn(value)
            changes += n
            return out
        if isinstance(value, list):
            return [walk(v) for v in value]
        if isinstance(value, dict):
            return {k: walk(v) for k, v in value.items()}
        return value

    if not isinstance(data, dict):
        return 0
    for key in _DOC_FIELDS:
        if key in data:
            data[key] = walk(data[key])
    for sec in data.get("individual_research") or []:
        if isinstance(sec, dict):
            for key in _SEC_FIELDS:
                if key in sec:
                    sec[key] = walk(sec[key])
    return changes


def plain_math_document(data):
    """بيحوّل كل المعادلات في البحث لنص عادي. بيرجّع عدد التحويلات."""
    return _walk_document(data, plain_math)


def strip_leftovers_document(data):
    """حارس: بيشيل أي $ أو أمر LaTeX أو {} فاضل قبل التصدير."""
    return _walk_document(data, strip_leftovers)
