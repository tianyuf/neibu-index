"""Repair malformed records where title, responsibility and imprint were merged
because a column break or a duplicated OCR line confused the parser.
"""
from __future__ import annotations

import re

ROLE_LINE_RE = re.compile(
    r'(?:编著|主编|编译|编写|编辑|整理|注释|校注|译注|校订|执笔|等译|等编|等编著|翻印|选印|编印|译印|著|译|编|编辑委员会编|编委会编)$'
)
RUNNING_HEADER_RE = re.compile(r'全国内部发行图书总目|分类目录目次|书名索引')
PRICE_RE = re.compile(r'^(\d+(?:\.\d+)?)\s*元$')
FORMAT_ONLY_RE = re.compile(r'^(?:大|小)?\s*(?:8|16|24|32|40|48|50|64|100|128)\s*开(?:.*)?$')
BINDING_RE = re.compile(r'(?:精装|平装|塑套装|线装|影印本|影印|第\s*\d+\s*版|第[一二三四五六七八九十]+版)')


def _is_imprint_line(line: str, parse_has_cue) -> bool:
    if not line:
        return False
    if parse_has_cue(line):
        return True
    if PRICE_RE.match(line):
        return True
    if FORMAT_ONLY_RE.match(line) and len(line) <= 24:
        return True
    if BINDING_RE.search(line) and len(line) <= 26 and not re.search(r'[，。]', line):
        return True
    return False


def _is_resp_line(line: str) -> bool:
    if not line or len(line) > 70:
        return False
    if re.search(r'(?:19[4-9]\d|198\d)\s*[.．年]|元|千字', line):
        return False
    if ROLE_LINE_RE.search(line):
        return True
    # A country marker followed by an author statement.
    if re.match(r'^[〔【\[（(][^〕】\]）)]{1,10}[〕】\]）)]', line) and len(line) <= 60:
        if re.search(r'(?:著|译|编|编著|主编|编译|执笔)$', line):
            return True
    return False


def _brackets_balanced(text: str) -> bool:
    return (
        text.count('（') + text.count('(') + text.count('《') + text.count('〔') + text.count('【')
        <= text.count('）') + text.count(')') + text.count('》') + text.count('〕') + text.count('】')
    )


def looks_malformed(title: str, responsibility: str, raw: str) -> bool:
    lines = [x.strip() for x in (raw or '').splitlines() if x.strip()]
    if len(lines) < 2:
        return False
    if re.search(r'人民出版社|出版社|书店|印书馆|书局', title):
        return True
    if re.search(r'(?:19[4-9]\d|198\d)\s*[.．]\s*\d', title):
        return True
    if re.search(r'千字|\d+(?:\.\d+)?\s*元|(?:大|小)?\d+开\s*\d', title):
        return True
    if re.search(r'(.{10,})\1', title):
        return True
    if len(title) > 90:
        return True
    if not _brackets_balanced(title) and len(title) > 40:
        return True
    return False


def repair_title_responsibility(raw: str, has_imprint_cue) -> tuple[str, str] | None:
    lines = [x.strip() for x in (raw or '').splitlines() if x.strip()]
    lines = [l for l in lines if not RUNNING_HEADER_RE.search(l)]
    if not lines:
        return None
    # Drop page-number lines.
    lines = [l for l in lines if not re.fullmatch(r'[·•.\-\s]*\d{1,3}[·•.\-\s]*', l)]

    # Remove partial duplicate lines (OCR emitted the start of a title at the
    # foot of one column and the full title at the top of the next).
    deduped: list[str] = []
    for line in lines:
        if deduped:
            prev = deduped[-1]
            if len(prev) >= 6 and (line.startswith(prev) or prev.startswith(line)):
                if len(line) >= len(prev):
                    deduped[-1] = line
                continue
        deduped.append(line)
    lines = deduped

    # Peel imprint and note lines from the end.
    while lines:
        last = lines[-1]
        if _is_imprint_line(last, has_imprint_cue) or re.match(r'^[【〔（(]?(?:本书|据|原书)', last):
            lines.pop()
            continue
        break
    if not lines:
        return None

    title_lines: list[str] = []
    resp_lines: list[str] = []
    for line in lines:
        title_so_far = ' '.join(title_lines)
        balanced = _brackets_balanced(title_so_far) if title_lines else True
        if title_lines and _is_resp_line(line) and balanced and not resp_lines:
            resp_lines.append(line)
        elif resp_lines:
            resp_lines.append(line)
        else:
            title_lines.append(line)
    title = ' '.join(title_lines).strip(' ，,。；;：:')
    resp = ' '.join(resp_lines).strip(' ，,。；;：:')
    if not title:
        return None
    return title, resp
