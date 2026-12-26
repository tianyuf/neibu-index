#!/usr/bin/env python3
"""Quick quality summary of the parsed catalog before publishing."""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', default=str(ROOT / 'public/data/catalog.json'))
    ap.add_argument('--parsed', default=str(ROOT / 'work/parsed_records.json'))
    args = ap.parse_args()
    data = json.loads(Path(args.data).read_text())
    records = data['records']
    parsed = json.loads(Path(args.parsed).read_text())

    print(f"records: {len(records):,}")
    by_page = Counter(r['page'] for r in records)
    print(f"pages with records: {len(by_page)} / 875; min {min(by_page.values())} max {max(by_page.values())} avg {len(records)/max(len(by_page),1):.1f}")
    print('sections:', Counter(r['section'] for r in records))
    print('years:', sum(1 for r in records if r['year']), 'missing year:', sum(1 for r in records if not r['year']))
    print('missing publisher:', sum(1 for r in records if not r['publisher']),
          'missing date:', sum(1 for r in records if not r['date']),
          'missing price:', sum(1 for r in records if not r['price']))
    print('review:', sum(1 for r in records if r['review']))
    print('records by root:')
    cats = {c['id']: c for c in data['categories']}
    root_of = {}
    for c in data['categories']:
        cur = c
        while cur['parentId'] is not None:
            cur = cats[cur['parentId']]
        root_of[c['id']] = cur['name']
    rc = Counter(root_of.get(r['categoryId'], '?') for r in records)
    for name, n in rc.most_common():
        print(f'  {n:>5}  {name}')

    odd = []
    for r in records:
        t = r['title']
        if (len(t) <= 2 or re.fullmatch(r'[\d.\s元\-—]+', t)
                or not re.search(r'[\u3400-\u9fffA-Za-z]', t)
                or re.search(r'^\d+(?:\.\d+)?元', t)):
            odd.append(r)
    print(f'odd/short titles: {len(odd)}')
    for r in odd[:30]:
        print(f"  p.{r['page']} #{r['id']} {r['title']!r}")

    empty_heading_roots = []
    roots = [c for c in data['categories'] if c['parentId'] is None]
    for root in roots:
        if root['count'] == 0:
            empty_heading_roots.append(root['name'])
    if empty_heading_roots:
        print('roots with zero records:', empty_heading_roots)


if __name__ == '__main__':
    main()
