"""Deterministic formatting fixes; never rewrite ordinary prose."""
import re

_NUMBERED = re.compile(r"^(\s*)([0-9٠-٩۰-۹]+)([.)、])\s+(.+?)\s*$")


def _digit(value):
    return int(value.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")))


def fix_list_numbering(text):
    if not isinstance(text, str) or not text:
        return text, 0
    lines = text.splitlines()
    numbered = []
    for i, line in enumerate(lines):
        match = _NUMBERED.match(line)
        if match:
            numbered.append((i, match, _digit(match.group(2))))
    if len(numbered) < 2:
        return text, 0
    # A closing explanatory sentence that starts with "1." is not a list item.
    valid = []
    for pos, (idx, match, number) in enumerate(numbered):
        body = match.group(4)
        if pos and (len(body.split()) > 10 or re.search(r"[،؛]", body)):
            continue
        valid.append((idx, match, number))
    if len(valid) < 2:
        return text, 0
    values = [x[2] for x in valid]
    if values == list(range(1, len(values) + 1)):
        return text, 0
    changed = 0
    for new_no, (idx, match, old_no) in enumerate(valid, 1):
        if old_no != new_no or match.group(2) != str(new_no):
            lines[idx] = f"{match.group(1)}{new_no}{match.group(3)} {match.group(4)}"
            changed += 1
    return "\n".join(lines), changed


def fix_paper_lists(data):
    if not isinstance(data, dict):
        return 0
    changes = 0
    def fix(value):
        nonlocal changes
        if isinstance(value, str):
            updated, n = fix_list_numbering(value); changes += n
            return updated
        if isinstance(value, list):
            return [fix(v) for v in value]
        if isinstance(value, dict):
            return {k: fix(v) for k, v in value.items()}
        return value
    for key in ("introduction", "conclusion", "practical_application", "individual_research"):
        if key in data:
            data[key] = fix(data[key])
    return changes
