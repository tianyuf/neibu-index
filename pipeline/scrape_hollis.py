#!/usr/bin/env python3
"""Pre-scrape Harvard HOLLIS holdings for catalog records.

Uses the same public Primo VE endpoints as hollis.harvard.edu (Library Catalog
scope only). One record = one title query; holdings are fetched only for
candidates whose title actually matches the book. Results are appended to a
resumable JSONL cache.

This is a polite, bounded enrichment job, not a crawler. Keep concurrency low.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import difflib
import html
import json
import re
import threading
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

import requests

try:
    from opencc import OpenCC
    _T2S = OpenCC('t2s')
    def to_simplified(s: str) -> str:
        return _T2S.convert(s)
except Exception:  # pragma: no cover - fallback if OpenCC is unavailable
    def to_simplified(s: str) -> str:
        return s

ROOT = Path(__file__).resolve().parent.parent
UA = ('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
BASE = 'https://hollis.harvard.edu/primaws/rest/pub'
JWT_URL = (BASE + '/institution/01HVD_INST/guestJwt?isGuest=true&lang=en'
           '&targetUrl=https%253A%252F%252Fhollis.harvard.edu%252Fdiscovery%252Fsearch'
           '%253Fvid%253D01HVD_INST%253AHVD2&viewId=01HVD_INST:HVD2')


def strip_title(title: str) -> str:
    """Remove 《》 and bracketed qualifiers from a title."""
    t = re.sub(r'[（(【\[].*?[）)】\]]', ' ', title)
    t = t.replace('《', '').replace('》', '')
    t = re.sub(r'\s+', ' ', t).strip(' ，,。；;：:')
    return t or title.strip()


def query_title(title: str) -> str:
    """A compact title for a HOLLIS title search."""
    t = title.strip()
    # Some transcribed titles swallowed the trailing responsibility statement:
    # 列宁文稿（第一卷）列宁著 → keep 列宁文稿（第一卷） before stripping.
    m = re.match(
        r'^(.+?[）)])\s*[\u4e00-\u9fff·]{2,18}'
        r'(?:编著|主编|等译|等编|著|译|编|整理|注释)$',
        t,
    )
    if m:
        t = m.group(1)
    return strip_title(t)


def title_keys(record: dict) -> list[str]:
    keys = []
    for raw in (query_title(record['title']), strip_title(record['title']), record['title']):
        k = norm(raw)
        if k and k not in keys:
            keys.append(k)
    return keys


def norm(s: str) -> str:
    s = to_simplified(html.unescape(s or ''))
    s = re.sub(r'\$\$[A-Za-z0-9]+', '', s)  # Primo $$Q display fragments
    s = s.lower()
    return re.sub(r'[^0-9a-z\u3400-\u9fff]+', '', s)


def clean(s: str) -> str:
    s = html.unescape(s or '')
    # Primo display values can carry a $$Q… search fragment after the display
    # text (e.g. "Marx, Karl$$QMarx, Karl"). Keep only the display part.
    s = s.split('$$Q')[0]
    return ' '.join(s.split())


class HollisClient:
    def __init__(self, timeout: float = 30.0):
        self.timeout = timeout
        self.jwt: str | None = None
        self.lock = threading.Lock()
        self.local = threading.local()

    def _session(self) -> requests.Session:
        sess = getattr(self.local, 'session', None)
        if sess is None:
            sess = requests.Session()
            sess.headers.update({'User-Agent': UA, 'Accept': 'application/json'})
            self.local.session = sess
        return sess

    def _request(self, url: str, data: bytes | None = None, method: str | None = None,
                 auth_retry: bool = True) -> bytes:
        sess = self._session()
        headers = {}
        if self.jwt:
            headers['Authorization'] = f'Bearer {self.jwt}'
        if data is not None:
            headers['Content-Type'] = 'application/json;charset=UTF-8'
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                resp = sess.request(method or 'GET', url, data=data, headers=headers, timeout=self.timeout)
                if resp.status_code in (401, 403) and auth_retry:
                    self.ensure_jwt(force=True)
                    return self._request(url, data=data, method=method, auth_retry=False)
                if resp.status_code == 429 or resp.status_code >= 500:
                    raise requests.HTTPError(f'HTTP {resp.status_code}', response=resp)
                resp.raise_for_status()
                return resp.content
            except requests.RequestException as exc:
                last_exc = exc
                if attempt < 2:
                    time.sleep(1.5 * (attempt + 1))
        raise last_exc if last_exc else RuntimeError('HOLLIS request failed')

    def ensure_jwt(self, force: bool = False) -> None:
        with self.lock:
            if self.jwt and not force:
                return
            self.jwt = None
            resp = requests.get(JWT_URL, headers={'User-Agent': UA, 'Accept': 'application/json'}, timeout=self.timeout)
            resp.raise_for_status()
            token = resp.text.strip().strip('"')
            if not token or token.count('.') != 2:
                raise RuntimeError(f'unexpected guest JWT response: {token[:80]!r}')
            self.jwt = token

    def _params(self, query: str, limit: int) -> list[tuple[str, str]]:
        return [
            ('acTriggered', 'false'), ('blendFacetsSeparately', 'false'),
            ('citationTrailFilterByAvailability', 'false'), ('disableCache', 'false'),
            ('getMore', '0'), ('inst', '01HVD_INST'), ('isCDSearch', 'false'), ('lang', 'en'),
            ('limit', str(limit)), ('newspapersActive', 'false'), ('newspapersSearch', 'false'),
            ('offset', '0'), ('otbRanking', 'false'), ('pcAvailability', 'true'),
            ('q', f'title,contains,{query}'), ('qExclude', ''), ('qInclude', ''),
            ('rapido', 'false'), ('refEntryActive', 'false'), ('rtaLinks', 'true'),
            ('scope', 'MyInstitution'), ('searchInFulltextUserSelection', 'true'),
            ('sort', 'rank'), ('tab', 'LibraryCatalog'), ('vid', '01HVD_INST:HVD2'),
        ]

    def search(self, query: str, limit: int = 10) -> list[dict]:
        self.ensure_jwt()
        params = self._params(query, limit) + [('skipDelivery', 'Y')]
        url = BASE + '/pnxs?' + urllib.parse.urlencode(params)
        raw = self._request(url)
        return json.loads(raw.decode('utf-8')).get('docs', [])

    def delivery(self, query: str, record_ids: list[str], limit: int = 10) -> list[dict]:
        if not record_ids:
            return []
        self.ensure_jwt()
        params = self._params(query, limit) + [('skipDelivery', 'Y'), ('lang', 'en')]
        url = BASE + '/delivery?' + urllib.parse.urlencode(params)
        body = json.dumps(record_ids).encode('utf-8')
        raw = self._request(url, data=body, method='POST')
        return json.loads(raw.decode('utf-8'))


def doc_display(doc: dict) -> dict:
    return (doc.get('pnx') or {}).get('display') or {}


def doc_record_id(doc: dict) -> str:
    ctrl = (doc.get('pnx') or {}).get('control') or {}
    rid = ctrl.get('recordid') or []
    if rid:
        return rid[0]
    mms = doc_display(doc).get('mms') or []
    return f'alma{mms[0]}' if mms else ''


def doc_title_values(doc: dict) -> list[str]:
    disp = doc_display(doc)
    values: list[str] = []
    for key in ('title', 'vertitle', 'addtitle'):
        for value in disp.get(key) or []:
            value = clean(value)
            if value:
                values.append(value)
    return values


def title_match(candidate_title: str, record: dict) -> tuple[float, bool]:
    """Return (similarity 0..1, strong containment)."""
    ct = norm(candidate_title)
    if not ct:
        return 0.0, False
    best = 0.0
    strong = False
    for key in title_keys(record):
        if not key:
            continue
        if key == ct:
            return 1.0, True
        if len(key) >= 4 and (key in ct or ct in key):
            shorter = min(len(key), len(ct))
            longer = max(len(key), len(ct))
            ratio = shorter / longer
            if ratio >= 0.72:
                best = max(best, 0.9 + 0.09 * ratio)
                strong = True
        best = max(best, difflib.SequenceMatcher(None, key, ct).ratio())
    return best, strong


CN_NUM = {'零': 0, '〇': 0, '一': 1, '二': 2, '两': 2, '三': 3, '四': 4, '五': 5,
          '六': 6, '七': 7, '八': 8, '九': 9, '十': 10}


def _cn_number(text: str) -> int | None:
    if text.isdigit():
        return int(text)
    if text in CN_NUM:
        return CN_NUM[text]
    if '十' in text:
        left, _, right = text.partition('十')
        tens = CN_NUM.get(left, 1) if left else 1
        ones = CN_NUM.get(right, 0) if right else 0
        return tens * 10 + ones
    if len(text) == 1 and text in CN_NUM:
        return CN_NUM[text]
    return None


def volume_numbers(text: str) -> set[int]:
    """Numbers attached to 第…卷/册/分册/编/辑 markers."""
    s = to_simplified(text)
    out: set[int] = set()
    for m in re.finditer(r'第([零〇一二两三四五六七八九十百0-9、，,]+)(?:分册|卷|册|编|辑|篇|部)', s):
        for part in re.split(r'[、，,]', m.group(1)):
            n = _cn_number(part.strip())
            if n is not None:
                out.add(n)
    return out


def candidate_score(doc: dict, record: dict) -> float | None:
    disp = doc_display(doc)
    titles = doc_title_values(doc)
    title_score, strong = 0.0, False
    for t in titles:
        s, st = title_match(t, record)
        title_score = max(title_score, s)
        strong = strong or st
    if title_score <= 0:
        return None
    core = norm(query_title(record['title']))
    # Short/generic titles need corroborating year or publisher evidence.
    if len(core) < 5:
        if not strong and title_score < 0.94:
            return None
    elif title_score < 0.90:
        return None

    year_score = 0.0
    year_diff: int | None = None
    ours = record.get('year')
    theirs_raw = (disp.get('creationdate') or [''])[0]
    m = re.search(r'\d{4}', str(theirs_raw))
    if ours and m:
        year_diff = abs(int(m.group(0)) - int(ours))
        if year_diff > 2:
            # A different edition a few years away is not evidence that the
            # library holds this edition.
            return None
        year_score = 1.0 if year_diff == 0 else 0.55
    pub_ours = norm(record.get('publisher') or '')
    pub_theirs = norm(' '.join(disp.get('publisher') or []))
    pub_score = 1.0 if pub_ours and pub_ours in pub_theirs else 0.0

    rec_vols = volume_numbers(record['title'])
    cand_vols = volume_numbers(' '.join(titles))
    if rec_vols and cand_vols and not (rec_vols & cand_vols):
        return None
    if rec_vols and not cand_vols and year_diff not in (None, 0):
        # The record names a volume but the candidate does not, and the year
        # differs: 第二卷 (1978) must not inherit 第一卷 (1977).
        return None

    # For a short title, require at least one corroborating signal.
    if len(core) < 5 and not (year_score > 0 or pub_score > 0):
        return None
    # A slightly similar title with neither a matching year nor publisher is
    # too weak to call a holding; require near-identical wording in that case
    # (e.g. catalogue records that only give 19--? as the date).
    if year_score == 0 and pub_score == 0 and not strong and title_score < 0.95:
        return None
    # Near-identical wording still needs the year to agree.
    if not strong and title_score < 0.95 and year_score == 0:
        return None
    return title_score * 3 + year_score * 1.6 + pub_score


def permanent_url(doc: dict) -> str:
    disp = doc_display(doc)
    lds03 = ' '.join(disp.get('lds03') or [])
    m = re.search(r'https://id\.lib\.harvard\.edu/alma/\d+/catalog', lds03)
    if m:
        return m.group(0)
    mms = (disp.get('mms') or [''])[0]
    return f'https://id.lib.harvard.edu/alma/{mms}/catalog' if mms else ''


def extract_holdings(doc: dict) -> list[dict]:
    dl = doc.get('delivery') or {}
    items = list(dl.get('holding') or [])
    best = dl.get('bestlocation')
    if not items and isinstance(best, dict):
        items = [best]
    out: list[dict] = []
    seen: set[tuple] = set()
    for h in items:
        if not isinstance(h, dict):
            continue
        item = {
            'library': clean(h.get('mainLocation') or h.get('libraryCode') or ''),
            'location': clean(h.get('subLocation') or ''),
            'callNumber': clean(h.get('callNumber') or ''),
            'status': clean(h.get('availabilityStatus') or ''),
        }
        key = tuple(item[k] for k in ('library', 'location', 'callNumber', 'status'))
        if key in seen or not (item['library'] or item['callNumber']):
            continue
        seen.add(key)
        out.append(item)
    return out


def match_to_output(doc: dict) -> dict:
    disp = doc_display(doc)
    delivery = doc.get('delivery') or {}
    chinese = next((clean(v) for k in ('vertitle', 'title', 'addtitle') for v in (disp.get(k) or []) if re.search(r'[\u3400-\u9fff]', v or '')), '')
    title = clean(' '.join(disp.get('title') or []))
    creators = [clean(x) for x in (disp.get('creator') or []) + (disp.get('contributor') or [])]
    holdings = extract_holdings(doc)
    source = ' ; '.join(clean(x) for x in (disp.get('source') or []) if clean(x))
    categories = [clean(str(x)) for x in (delivery.get('deliveryCategory') or []) if clean(str(x))]
    availability = [clean(str(x)) for x in (delivery.get('availability') or []) if clean(str(x))]
    # ReCAP Shared Collection records have no ordinary Harvard item holdings.
    # They expose only "check access options" to Harvard affiliates; the item
    # may belong to a ReCAP partner (Columbia, Princeton, NYPL) rather than a
    # Harvard library.
    recap = ('HVD_RECAP' in source or any(c.startswith('EXTERNAL') for c in categories)) and not holdings
    return {
        'hollisId': doc_record_id(doc),
        'title': title,
        'chineseTitle': chinese,
        'creator': ' ; '.join(dict.fromkeys(c for c in creators if c))[:240],
        'publisher': ' / '.join(clean(x) for x in (disp.get('publisher') or []) if clean(x))[:240],
        'year': clean(str((disp.get('creationdate') or [''])[0])),
        'url': permanent_url(doc),
        'source': source,
        'recap': recap,
        'deliveryCategory': ' ; '.join(categories),
        'availability': ' ; '.join(availability),
        'holdings': holdings,
    }


def scrape_record(client: HollisClient, record: dict) -> dict:
    query = query_title(record['title'])
    checked = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    out = {
        'id': record['id'], 'query': query, 'checkedAt': checked,
        'status': 'not_found', 'matches': [],
    }
    if not norm(query):
        return out
    docs = client.search(query, limit=6)
    scored = []
    for doc in docs:
        score = candidate_score(doc, record)
        if score is not None:
            scored.append((score, doc))
    if not scored:
        return out
    scored.sort(key=lambda x: -x[0])
    top = [doc for _, doc in scored[:3]]
    ids = [doc_record_id(doc) for doc in top if doc_record_id(doc)]
    by_id: dict[str, dict] = {}
    if ids:
        try:
            for d in client.delivery(query, ids, limit=len(ids)):
                rid = doc_record_id(d)
                if rid:
                    by_id[rid] = d
        except Exception:
            by_id = {}
    matches = []
    for doc in top:
        rid = doc_record_id(doc)
        merged = by_id.get(rid, doc)
        matches.append(match_to_output(merged))
    # Only keep candidates that actually have holdings or are clearly the book.
    out['matches'] = matches
    if any(m['holdings'] for m in matches):
        out['status'] = 'held'
    elif any(m.get('recap') for m in matches):
        out['status'] = 'recap'
    else:
        out['status'] = 'listed'
    return out


def load_cache(path: Path) -> dict[int, dict]:
    cache: dict[int, dict] = {}
    if path.exists():
        for line in path.read_text(encoding='utf-8').splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
                cache[int(row['id'])] = row
            except Exception:
                continue
    return cache


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--catalog', default=str(ROOT / 'public/data/catalog.json'))
    ap.add_argument('--out', default=str(ROOT / 'work/hollis_cache.jsonl'))
    ap.add_argument('--ids', default='', help='comma separated record ids')
    ap.add_argument('--start', type=int, default=1)
    ap.add_argument('--end', type=int, default=0)
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--sample-every', type=int, default=0, help='only ids 1, 1+N, 1+2N …')
    ap.add_argument('--workers', type=int, default=1)
    ap.add_argument('--delay', type=float, default=0.4, help='seconds between requests per worker')
    ap.add_argument('--force', action='store_true')
    args = ap.parse_args()

    catalog = json.loads(Path(args.catalog).read_text())
    records = catalog['records']
    cache_path = Path(args.out)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache = load_cache(cache_path)

    if args.ids:
        wanted = [int(x) for x in args.ids.split(',') if x.strip()]
        by_id = {r['id']: r for r in records}
        todo = [by_id[i] for i in wanted if i in by_id]
    else:
        end = args.end or len(records)
        todo = [r for r in records if args.start <= r['id'] <= end]
        if args.sample_every:
            first = todo[0]['id'] if todo else 1
            todo = [r for r in todo if (r['id'] - first) % args.sample_every == 0]
        if args.limit:
            todo = todo[:args.limit]
    if not args.force:
        todo = [r for r in todo if r['id'] not in cache]
    print(f'{len(todo)} records to scrape ({len(cache)} already cached)', flush=True)
    if not todo:
        return

    client = HollisClient()
    client.ensure_jwt()
    write_lock = threading.Lock()
    done = 0
    held = 0
    errors = 0
    started = time.time()

    def work(record: dict) -> dict:
        time.sleep(args.delay)
        try:
            return scrape_record(client, record)
        except Exception as exc:
            return {
                'id': record['id'], 'query': query_title(record['title']),
                'checkedAt': datetime.now(timezone.utc).strftime('%Y-%m-%d'),
                'status': 'error', 'error': str(exc)[:200], 'matches': [],
            }

    with cache_path.open('a', encoding='utf-8') as fh, concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        for result in pool.map(work, todo):
            with write_lock:
                fh.write(json.dumps(result, ensure_ascii=False) + '\n')
                fh.flush()
            done += 1
            if result['status'] == 'held':
                held += 1
            if result['status'] == 'error':
                errors += 1
            if done % 50 == 0 or done == len(todo):
                elapsed = time.time() - started
                rate = done / elapsed if elapsed else 0
                remaining = (len(todo) - done) / rate if rate else 0
                print(f'{done}/{len(todo)}  held={held}  errors={errors}  {elapsed:.0f}s  '
                      f'{rate:.2f}/s  eta={remaining / 60:.1f}m', flush=True)


if __name__ == '__main__':
    main()
