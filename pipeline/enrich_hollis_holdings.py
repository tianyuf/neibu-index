#!/usr/bin/env python3
"""Add volume statements / availability statements to held HOLLIS records.

The search delivery endpoint returns locations and call numbers, while the
per-holding Primo ILS service returns the public holding statement
("Holdings v. 1-12") and availability statement ("from:10 until:11").
Only records already marked `held` are touched.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import re
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'pipeline'))
import scrape_hollis as sh  # noqa: E402

PRIV = 'https://hollis.harvard.edu/primaws/rest/priv'


def flatten_values(value) -> list[str]:
    out: list[str] = []
    if isinstance(value, str):
        out.append(value)
    elif isinstance(value, dict):
        for v in value.values():
            out.extend(flatten_values(v))
    elif isinstance(value, (list, tuple)):
        for v in value:
            out.extend(flatten_values(v))
    return out


def extract_statements(loc: dict) -> tuple[list[str], list[str]]:
    holdings: list[str] = []
    for h in loc.get('holdings') or []:
        fields = (h or {}).get('location-fields') or {}
        for entries in fields.values():
            for entry in entries if isinstance(entries, list) else [entries]:
                raw_values = entry.get('value') if isinstance(entry, dict) else entry
                for value in flatten_values(raw_values):
                    value = ' '.join(str(value).split())
                    if value and value not in holdings:
                        holdings.append(value)
    availability = ' '.join(str(loc.get('availabilityStatement') or '').split())
    return holdings, ([availability] if availability else [])


class Enricher:
    def __init__(self, client: sh.HollisClient):
        self.client = client
        self.lock = threading.Lock()
        self.service_cache: dict[str, str | None] = {}
        self.location_cache: dict[str, list[dict]] = {}

    def get_service_id(self, mms: str) -> str | None:
        with self.lock:
            if mms in self.service_cache:
                return self.service_cache[mms]
        url = (f'{sh.BASE}/getPhysicalService/{mms}?vid=01HVD_INST:HVD2&lang=en'
               f'&recordOwner=01HVD_INST&sourceRecordId={mms}&resource_type=book'
               f'&isRapido=false&lang=en')
        try:
            data = json.loads(self.client._request(url).decode('utf-8'))
            sid = data.get('physicalServiceId')
        except Exception:
            sid = None
        with self.lock:
            self.service_cache[mms] = sid
        return sid

    def get_locations(self, mms: str) -> list[dict]:
        with self.lock:
            if mms in self.location_cache:
                return self.location_cache[mms]
        sid = self.get_service_id(mms)
        locations: list[dict] = []
        if sid:
            url = (f'{PRIV}/ILSServices/titleServices/{mms}/svcId/{sid}?lang=en'
                   f'&hideResourceSharing=false&isRapido=false&lang=en'
                   f'&record-institution=01HVD_INST')
            try:
                data = json.loads(self.client._request(url).decode('utf-8'))
                locations = ((data.get('data') or {}).get('itemInfo') or {}).get('locations') or []
            except Exception:
                locations = []
        with self.lock:
            self.location_cache[mms] = locations
        return locations


def enrich_row(enricher: Enricher, row: dict) -> dict | None:
    matches = row.get('matches') or []
    if not any(m.get('holdings') for m in matches):
        return None
    updated = False
    for m in matches:
        if not m.get('holdings') or not m.get('hollisId', '').startswith('alma'):
            continue
        mms = m['hollisId'][4:]
        locs = enricher.get_locations(mms)
        if not locs:
            continue
        details = []
        for loc in locs:
            holdings, availability = extract_statements(loc)
            if not holdings and not availability:
                continue
            library = ' '.join(str(loc.get('main-location') or '').split())
            location = ' '.join(str(loc.get('sub-location') or '').split())
            call = ' '.join(str(loc.get('call-number') or '').split())
            status = ''
            for h in m.get('holdings') or []:
                if h.get('callNumber') == call and h.get('library') == library:
                    status = h.get('status') or ''
                    break
            details.append({
                'library': library,
                'location': location,
                'callNumber': call,
                'status': status,
                'availabilityStatement': availability[0] if availability else '',
                'holdings': holdings,
            })
        if details:
            m['holdingDetails'] = details
            updated = True
    return row if updated else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--cache', default=str(ROOT / 'work/hollis_cache.jsonl'))
    ap.add_argument('--overlay', action='append', default=[])
    ap.add_argument('--out', default=str(ROOT / 'work/hollis_enriched.jsonl'))
    ap.add_argument('--ids', default='', help='comma separated record ids (for testing)')
    ap.add_argument('--workers', type=int, default=8)
    ap.add_argument('--delay', type=float, default=0.05)
    ap.add_argument('--force', action='store_true')
    args = ap.parse_args()

    rows: dict[int, dict] = {}
    for path in [args.cache] + args.overlay:
        p = Path(path)
        if not p.exists():
            continue
        for line in p.read_text(encoding='utf-8').splitlines():
            if not line.strip():
                continue
            try:
                r = json.loads(line)
                rows[int(r['id'])] = r
            except Exception:
                continue

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done: set[int] = set()
    if out_path.exists() and not args.force:
        for line in out_path.read_text(encoding='utf-8').splitlines():
            if line.strip():
                try:
                    done.add(int(json.loads(line)['id']))
                except Exception:
                    pass

    # Only rows not already enriched in this overlay; held rows from the cache.
    wanted = {int(x) for x in args.ids.split(',') if x.strip()} if args.ids else None
    todo = [r for i, r in sorted(rows.items())
            if i not in done and (wanted is None or i in wanted)
            and any(m.get('holdings') for m in (r.get('matches') or []))]
    print(f'{len(todo)} held records to enrich ({len(done)} already in overlay)', flush=True)
    if not todo:
        return

    client = sh.HollisClient()
    client.ensure_jwt()
    enricher = Enricher(client)
    write_lock = threading.Lock()
    count = 0
    written = 0
    started = time.time()

    def work(row: dict) -> tuple[int, dict | None]:
        time.sleep(args.delay)
        try:
            return int(row['id']), enrich_row(enricher, row)
        except Exception:
            return int(row['id']), None

    with out_path.open('a', encoding='utf-8') as fh, concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        for rid, result in pool.map(work, todo):
            count += 1
            if result is not None:
                with write_lock:
                    fh.write(json.dumps(result, ensure_ascii=False) + '\n')
                    fh.flush()
                written += 1
            if count % 50 == 0 or count == len(todo):
                elapsed = time.time() - started
                rate = count / elapsed if elapsed else 0
                eta = (len(todo) - count) / rate if rate else 0
                print(f'{count}/{len(todo)}  enriched={written}  {elapsed:.0f}s  '
                      f'{rate:.2f}/s  eta={eta / 60:.1f}m', flush=True)


if __name__ == '__main__':
    main()
