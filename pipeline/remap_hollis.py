#!/usr/bin/env python3
"""Remap HOLLIS holdings after junk records were removed from the catalog.

Matches records between an older catalog snapshot and the current one by raw
transcription text, then rekeys public/data/hollis.json accordingly.
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--old-catalog', required=True)
    ap.add_argument('--new-catalog', default=str(ROOT / 'public/data/catalog.json'))
    ap.add_argument('--hollis', default=str(ROOT / 'public/data/hollis.json'))
    args = ap.parse_args()

    old = json.loads(Path(args.old_catalog).read_text())['records']
    new = json.loads(Path(args.new_catalog).read_text())['records']
    new_by_raw: dict[str, list[int]] = defaultdict(list)
    for r in new:
        new_by_raw[r['raw']].append(r['id'])

    mapping: dict[int, int] = {}
    for r in old:
        ids = new_by_raw.get(r['raw'])
        if ids:
            mapping[r['id']] = ids.pop(0)

    hollis_path = Path(args.hollis)
    data = json.loads(hollis_path.read_text())
    remapped = {}
    dropped = 0
    for key, value in data['records'].items():
        old_id = int(key)
        if old_id in mapping:
            remapped[str(mapping[old_id])] = value
        else:
            dropped += 1
    data['records'] = remapped
    counts = {}
    for value in remapped.values():
        counts[value.get('status', 'not_found')] = counts.get(value.get('status', 'not_found'), 0) + 1
    data['meta']['totalCatalogRecords'] = len(new)
    data['meta']['checked'] = len(remapped)
    data['meta']['complete'] = len(remapped) >= len(new)
    data['meta']['held'] = counts.get('held', 0)
    data['meta']['recap'] = counts.get('recap', 0)
    data['meta']['listed'] = counts.get('listed', 0)
    data['meta']['notFound'] = counts.get('not_found', 0)
    data['meta']['errors'] = counts.get('error', 0)
    hollis_path.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')))
    print(f'mapped {len(mapping)} old ids; dropped {dropped} HOLLIS entries; totalCatalogRecords={len(new)}')


if __name__ == '__main__':
    main()
