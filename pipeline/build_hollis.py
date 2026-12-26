#!/usr/bin/env python3
"""Turn the resumable HOLLIS JSONL cache into the static hollis.json file."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--cache', default=str(ROOT / 'work/hollis_cache.jsonl'))
    ap.add_argument('--overlay', action='append', default=[],
                    help='extra JSONL cache file whose newer rows override the main cache')
    ap.add_argument('--catalog', default=str(ROOT / 'public/data/catalog.json'))
    ap.add_argument('--out', default=str(ROOT / 'public/data/hollis.json'))
    args = ap.parse_args()

    catalog = json.loads(Path(args.catalog).read_text())
    cache_path = Path(args.cache)
    rows: dict[int, dict] = {}
    if cache_path.exists():
        for line in cache_path.read_text(encoding='utf-8').splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
                rows[int(row['id'])] = row
            except Exception:
                continue
    for overlay in args.overlay:
        overlay_path = Path(overlay)
        if not overlay_path.exists():
            continue
        for line in overlay_path.read_text(encoding='utf-8').splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
                rows[int(row['id'])] = row
            except Exception:
                continue

    records = {}
    statuses = Counter()
    for rid, row in sorted(rows.items()):
        status = row.get('status', 'not_found')
        statuses[status] += 1
        matches = []
        for m in (row.get('matches') or [])[:3]:
            holdings = []
            seen = set()
            for h in (m.get('holdings') or [])[:8]:
                key = (h.get('library'), h.get('location'), h.get('callNumber'), h.get('status'))
                if key in seen:
                    continue
                seen.add(key)
                holdings.append({
                    'library': h.get('library') or '',
                    'location': h.get('location') or '',
                    'callNumber': h.get('callNumber') or '',
                    'status': h.get('status') or '',
                })
            matches.append({
                'hollisId': m.get('hollisId') or '',
                'title': m.get('title') or '',
                'chineseTitle': m.get('chineseTitle') or '',
                'creator': m.get('creator') or '',
                'publisher': m.get('publisher') or '',
                'year': m.get('year') or '',
                'url': m.get('url') or '',
                'source': m.get('source') or '',
                'recap': bool(m.get('recap')),
                'deliveryCategory': m.get('deliveryCategory') or '',
                'availability': m.get('availability') or '',
                'holdingDetails': [
                    {
                        'library': d.get('library') or '',
                        'location': d.get('location') or '',
                        'callNumber': d.get('callNumber') or '',
                        'status': d.get('status') or '',
                        'availabilityStatement': d.get('availabilityStatement') or '',
                        'holdings': [str(x) for x in (d.get('holdings') or []) if str(x).strip()],
                    }
                    for d in (m.get('holdingDetails') or [])
                ],
                'holdings': holdings,
            })
        matches.sort(key=lambda m: 0 if m['holdings'] else 1)
        records[str(rid)] = {
            'status': status,
            'query': row.get('query') or '',
            'checkedAt': row.get('checkedAt') or '',
            'matches': matches,
        }
        if status == 'error':
            records[str(rid)]['error'] = row.get('error', '')

    checked = sum(1 for r in records.values() if r['status'] != 'error')
    held = sum(1 for r in records.values() if r['status'] == 'held')
    recap = sum(1 for r in records.values() if r['status'] == 'recap')
    listed = sum(1 for r in records.values() if r['status'] == 'listed')
    not_found = sum(1 for r in records.values() if r['status'] == 'not_found')
    total = len(catalog['records'])
    out = {
        'meta': {
            'source': 'Harvard HOLLIS — Library Catalog (Primo VE)',
            'scrapedAt': datetime.now(timezone.utc).strftime('%Y-%m-%d'),
            'totalCatalogRecords': total,
            'checked': checked,
            'held': held,
            'recap': recap,
            'listed': listed,
            'notFound': not_found,
            'errors': statuses.get('error', 0),
            'complete': checked >= total,
        },
        'records': records,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, ensure_ascii=False, separators=(',', ':')))
    print(f'HOLLIS: checked {checked}/{total}, held={held}, recap={recap}, listed={listed}, not_found={not_found}, errors={out["meta"]["errors"]}')
    print(f'wrote {out_path} ({out_path.stat().st_size / 1024:.1f} KB)')


if __name__ == '__main__':
    main()
