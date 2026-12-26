#!/usr/bin/env python3
"""Build an ordered category taxonomy from the transcribed table of contents.

Parts of the contents were transcribed line-for-line by Qwen (clean page
numbers) and parts by PaddleOCR-VL on column crops (names often without page
numbers). We merge the two, insert the top-level headings that the column OCR
missed, and assign every subheading to its enclosing top-level category.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QWEN_PAGES = [5, 6, 7, 9, 11, 14, 16, 18]
PADDLE_PAGES = [8, 10, 12, 13, 15, 17]

TOP_LEVEL = [
    '马克思主义、列宁主义、毛泽东思想',
    '哲学',
    '社会科学总论',
    '政治、法律',
    '军事',
    '经济',
    '文化、科学、教育、体育',
    '语言、文字',
    '文学',
    '艺术',
    '历史、地理',
    '自然科学总论',
    '数理科学和化学',
    '天文学、地球科学',
    '生物科学',
    '医药、卫生',
    '农业科学',
    '工业技术',
    '交通运输',
    '航空、航天',
    '环境科学',
    '综合性图书',
    '少数民族文字图书目录',
    '盲文书籍目录',
]


def norm(name: str) -> str:
    name = re.sub(r'[\s\u3000]+', '', name)
    return name.replace('（', '(').replace('）', ')')


def strip_header(line: str) -> str:
    line = re.sub(r'^分?\s*类\s*目\s*录\s*目\s*次', '', line)
    line = re.sub(r'^全\s*国\s*内\s*部\s*发\s*行\s*图\s*书\s*总\s*目[（(].*?[）)]', '', line)
    line = re.sub(r'全国内部发行图书总目[（(].*?[）)]$', '', line)
    line = re.sub(r'分?\s*类\s*目\s*录\s*目\s*次$', '', line)
    return line.strip()


def parse_qwen(page: int) -> list[dict]:
    text = (ROOT / f'work/transcript/neibu_index_1949-86/pages/page_{page:04d}.md').read_text()
    out: list[dict] = []
    acc = ''
    for raw in text.splitlines():
        line = strip_header(raw.strip())
        if not line:
            continue
        if '分类目录目次' in line or '全国内部发行图书总目' in line:
            continue
        line = re.sub(r'[…·.．\s]+', '', line)
        if not line:
            continue
        m = re.match(r'^(.*?)(\d{1,3})$', line)
        if m:
            name = norm(acc + m.group(1))
            acc = ''
            if name and not name.startswith('书名索引') and not re.fullmatch(r'\d+', name):
                out.append({'name': name, 'tocPage': int(m.group(2))})
        else:
            # An unnumbered line is normally wrapped text, but section roots
            # such as 盲文书籍目录 are printed without a leader or page number.
            if not acc and (line in TOP_LEVEL or len(line) <= 12 and '目录' in line):
                out.append({'name': norm(line), 'tocPage': None})
            else:
                acc += line
    return out


def parse_paddle(pages_to_indices: dict[int, list[int]], page: int) -> list[dict]:
    out: list[dict] = []
    for idx in pages_to_indices[page]:
        text = (ROOT / f'work/pilot/toc_out/toc_feed/pages/page_{idx:04d}.md').read_text()
        for raw in text.splitlines():
            line = strip_header(raw.strip())
            if not line:
                continue
            line = re.sub(r'[…·.．\s]+', '', line)
            if not line:
                continue
            m = re.match(r'^(.*?)(\d{1,3})$', line)
            name = norm(m.group(1) if m else line)
            toc_page = int(m.group(2)) if m else None
            name = name.strip('（）()')
            if not name or len(name) > 45:
                continue
            if re.fullmatch(r'[\d♀a-zA-Z.\-]+', name):
                continue
            if name.startswith('书名索引'):
                continue
            out.append({'name': name, 'tocPage': toc_page})
    return out


def main() -> None:
    manifest = json.loads((ROOT / 'work/pilot/toc_manifest.json').read_text())
    by_page: dict[int, list[int]] = {}
    for entry in manifest:
        by_page.setdefault(entry['pdf_page'], []).append(entry['index'])

    entries: list[dict] = []
    for page in range(5, 19):
        if page in QWEN_PAGES:
            entries.extend(parse_qwen(page))
        elif page in PADDLE_PAGES:
            entries.extend(parse_paddle(by_page, page))

    # A few corrections for headings that the column OCR misread.
    fixes = {'文学论论': '文学理论'}
    for entry in entries:
        entry['name'] = fixes.get(entry['name'], entry['name'])
    entries = [e for e in entries if e['name'] not in ('目次', '分类目录')]

    # Insert the two root headings omitted on the Paddle-transcribed contents
    # pages. They precede the first subheading with a page number at or after
    # the start page of that class.
    def insert_root_before(name: str, first_sub: str) -> None:
        if any(e['name'] == name for e in entries):
            return
        for i, entry in enumerate(entries):
            if entry['name'] == first_sub:
                entries.insert(i, {'name': name, 'tocPage': entry['tocPage']})
                return

    insert_root_before('文学', '文学理论')
    insert_root_before('艺术', '绘画')

    # Rebuild the sequence with explicit roots, tolerating duplicate
    # subheading names such as 历史、地理 under education.
    categories: list[dict] = []
    current_root: int | None = None
    seen_roots: set[str] = set()
    for entry in entries:
        name = entry['name']
        toc_page = entry['tocPage']
        is_root = False
        if name in TOP_LEVEL:
            if name == '历史、地理':
                # The top-level history/geography class starts at p. 376.
                is_root = toc_page is not None and toc_page >= 370
            else:
                is_root = name not in seen_roots
        if is_root:
            cat_id = len(categories) + 1
            categories.append({
                'id': cat_id, 'name': name, 'parentId': None, 'depth': 0,
                'tocPage': toc_page, 'order': len(categories),
            })
            current_root = cat_id
            seen_roots.add(name)
            continue
        if current_root is None:
            continue
        cat_id = len(categories) + 1
        categories.append({
            'id': cat_id, 'name': name, 'parentId': current_root, 'depth': 1,
            'tocPage': toc_page, 'order': len(categories),
        })

    # Any root that was never seen (unlikely) still gets a category so the
    # section can be represented.
    for root_name in TOP_LEVEL:
        if root_name not in seen_roots:
            cat_id = len(categories) + 1
            categories.append({
                'id': cat_id, 'name': root_name, 'parentId': None, 'depth': 0,
                'tocPage': None, 'order': len(categories),
            })

    # Remove duplicate adjacent subheadings with the same name in the same root.
    cleaned: list[dict] = []
    for cat in categories:
        prev = cleaned[-1] if cleaned else None
        if (prev and prev['parentId'] is not None and prev['parentId'] == cat['parentId']
                and prev['name'] == cat['name']):
            continue
        cleaned.append(cat)
    for i, cat in enumerate(cleaned, 1):
        cat['id'] = i
        cat['order'] = i - 1
    # Remap parent ids after renumbering.
    old_to_new = {old['id']: new['id'] for old, new in zip(categories, cleaned)}
    for cat in cleaned:
        if cat['parentId'] is not None:
            cat['parentId'] = old_to_new.get(cat['parentId'], cat['parentId'])

    out_path = ROOT / 'work/categories.json'
    out_path.write_text(json.dumps(cleaned, ensure_ascii=False, indent=1), encoding='utf-8')
    roots = [c for c in cleaned if c['parentId'] is None]
    print(f'{len(cleaned)} categories, {len(roots)} roots')
    for r in roots:
        kids = [c for c in cleaned if c['parentId'] == r['id']]
        print(f"  {r['id']:>3} {r['name']} ({len(kids)} sub) toc={r['tocPage']}")


if __name__ == '__main__':
    main()
