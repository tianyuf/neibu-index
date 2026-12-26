#!/usr/bin/env python3
"""Turn PaddleOCR-VL column transcriptions into catalog records.

The transcription is line/paragraph oriented and faithful to the printed
page. This script only adds structure: it removes running headers and page
numbers, recognises category headings, groups lines into one record per book,
and extracts imprint fields. Any line it cannot assign is kept in `raw` so no
transcribed text is silently discarded.
"""
from __future__ import annotations

import argparse
import difflib
import functools
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

CJK = r'\u3400-\u9fff'
PUNCT_RE = re.compile(rf'[^\w{CJK}]+')
YEAR_RE = re.compile(r'(?:19[4-9]\d|198\d)')
PRICE_RE = re.compile(r'(?:定价\s*)?(\d+(?:\.\d+)?)\s*元')
EXTENT_RE = re.compile(r'(\d[\d,]*(?:\.\d+)?)\s*(千字|万字|页|面|幅|张|册|卷)')
FORMAT_RE = re.compile(r'((?:大|小|横)?\s*(?:8|16|24|32|40|48|50|64|100|128)\s*开|A[45]|B5)')
BIND_RE = re.compile(r'(精装|平装|塑套装|软精装|线装|盒装|套装|活页|影印本|影印|布脊|布面)')
EDITION_RE = re.compile(r'(第\s*\d+\s*版|第\s*[一二三四五六七八九十]+\s*版|修订本|增订本|重印本|影印本|新\s*\d+\s*版)')
ROLE_END_RE = re.compile(r'(?:编|著|译|编译|编写|编辑|主编|合编|整理|注释|译注|校订|校注|校|修订|译印|翻印|选印|编印|印行|口述|执笔|撰|绘|摄影|选注|编注|编校|等译|等编|等编著|组编|编委会编)$')
PUBLISHER_CUE_RE = re.compile(
    r'(?:出版社|书店|印书馆|书局|出版公司|出版部|印刷厂|印刷所|委员会|学会|协会|研究所|研究院|大学|学院|党校|报社|杂志社|日报社|公司|中心|供应站|出版局|文化局|教育局|卫生局|科学技术情报所|人民出版社|政治部|宣传部|组织部|办公厅|办公室|编委会|编写组|编辑部|编辑组)'
)
PLACES = [
    '乌鲁木齐', '呼和浩特', '哈尔滨', '石家庄', '秦皇岛', '张家口', '秦皇岛',
    '北京', '上海', '天津', '重庆', '太原', '沈阳', '长春', '南京', '杭州', '合肥', '福州',
    '厦门', '南昌', '济南', '青岛', '郑州', '武汉', '长沙', '广州', '南宁', '海口', '成都',
    '贵阳', '昆明', '拉萨', '西安', '兰州', '西宁', '银川', '延吉', '保定', '大连', '鞍山',
    '抚顺', '吉林', '齐齐哈尔', '牡丹江', '佳木斯', '徐州', '苏州', '无锡', '常州', '南通',
    '连云港', '扬州', '镇江', '宁波', '温州', '嘉兴', '湖州', '绍兴', '金华', '芜湖', '蚌埠',
    '安庆', '泉州', '漳州', '景德镇', '九江', '烟台', '潍坊', '淄博', '开封', '洛阳', '新乡',
    '安阳', '宜昌', '襄阳', '株洲', '湘潭', '衡阳', '汕头', '佛山', '湛江', '桂林', '柳州',
    '绵阳', '自贡', '遵义', '曲靖', '咸阳', '宝鸡', '延安', '天水', '香港', '台北', '澳门',
]
PLACES_SORTED = sorted(PLACES, key=len, reverse=True)
PLACE_RE = re.compile('|'.join(re.escape(p) for p in PLACES_SORTED))
PUB_SUFFIX = (r'(?:出版社|书店|印书馆|书局|出版公司|出版部|印刷厂|印刷所|委员会|编委会|学会|协会|'
              r'研究所|研究院|大学|学院|党校|报社|杂志社|日报社|公司|中心|供应站|政治部|宣传部|组织部|'
              r'办公厅|办公室|编写组|编辑组|编辑部|部|厅|局)')
PLACE_PUB_RE = re.compile(
    rf'(?P<place>{PLACE_RE.pattern})(?P<pub>[{CJK}A-Za-z·]{{1,25}}?{PUB_SUFFIX})(?=[（(]?(?:19[4-9]\d|198\d))'
)
PUB_DATE_RE = re.compile(
    rf'(?P<pub>[{CJK}A-Za-z·]{{2,25}}?{PUB_SUFFIX})(?=[（(]?(?:19[4-9]\d|198\d))'
)
ROOT_NAMES = [
    '马克思主义、列宁主义、毛泽东思想', '哲学', '社会科学总论', '政治、法律', '军事', '经济',
    '文化、科学、教育、体育', '语言、文字', '文学', '艺术', '历史、地理', '自然科学总论',
    '数理科学和化学', '天文学、地球科学', '生物科学', '医药、卫生', '农业科学', '工业技术',
    '交通运输', '航空、航天', '环境科学', '综合性图书', '少数民族文字图书目录', '盲文书籍目录',
]
ROOT_KEYS = {PUNCT_RE.sub('', r): r for r in ROOT_NAMES}


def norm_key(text: str) -> str:
    return PUNCT_RE.sub('', text)


def clean_line(raw: str) -> str:
    line = raw.strip().replace('\u3000', ' ')
    line = re.sub(r'[ \t]+', ' ', line)
    # Paddle sometimes leaves spaces between CJK glyphs in a heading.
    line = re.sub(rf'(?<=[{CJK}])\s+(?=[{CJK}])', '', line)
    line = re.sub(r'\s+([，。、；：？！）】》〕])', r'\1', line)
    line = re.sub(r'([（【《〔])\s+', r'\1', line)
    return line.strip()


@dataclass
class Category:
    id: int
    name: str
    parent_id: int | None
    depth: int
    toc_page: int | None
    order: int


def load_categories() -> list[Category]:
    raw = json.loads((ROOT / 'work/categories.json').read_text())
    return [Category(c['id'], c['name'], c['parentId'], c['depth'], c['tocPage'], c['order']) for c in raw]


class CategoryMatcher:
    def __init__(self, categories: list[Category]):
        self.categories = categories
        self.by_id = {c.id: c for c in categories}
        self.by_key: dict[str, list[Category]] = {}
        self.by_len_first: dict[tuple[int, str], list[Category]] = {}
        for c in categories:
            key = norm_key(c.name)
            self.by_key.setdefault(key, []).append(c)
            self.by_len_first.setdefault((len(key), key[0] if key else ''), []).append(c)
        self.root_ids = {c.id for c in categories if c.parent_id is None}
        self.roots_by_key = {norm_key(c.name): c for c in categories if c.parent_id is None}

    def root_of(self, cat_id: int | None) -> int | None:
        cur = self.by_id.get(cat_id) if cat_id is not None else None
        while cur and cur.parent_id is not None:
            cur = self.by_id.get(cur.parent_id)
        return cur.id if cur else None

    def candidates(self, line: str) -> list[Category]:
        key = norm_key(line)
        if not key:
            return []
        exact = self.by_key.get(key)
        if exact:
            return exact
        if len(key) < 4 or len(key) > 30:
            return []
        # A line ending in a responsibility verb is an author/translator
        # statement, not a heading, unless it matched a heading exactly.
        if ROLE_END_RE.search(line):
            return []
        pool = []
        for l in (len(key), len(key) - 1, len(key) + 1):
            pool.extend(self.by_len_first.get((l, key[0]), []))
        scored = []
        for c in pool:
            ckey = norm_key(c.name)
            ratio = difflib.SequenceMatcher(None, key, ckey).ratio()
            if ratio >= 0.90:
                scored.append((ratio, c))
        scored.sort(key=lambda x: -x[0])
        return [c for _, c in scored[:4]]

    @functools.lru_cache(maxsize=8192)
    def _header_fragment_cached(self, key: str) -> bool:
        if not key or len(key) < 2 or len(key) > 18:
            return False
        if key in self.by_key or key in self.roots_by_key:
            return False
        root_keys = list(self.roots_by_key)
        for root in root_keys:
            # Prefix/suffix/inside fragment of a root heading.
            if len(key) >= 3 and key in root:
                return True
            for start in range(len(root)):
                part = root[start:]
                if len(part) < 2:
                    break
                if difflib.SequenceMatcher(None, key, part).ratio() >= 0.78:
                    return True
            for end in range(1, len(root)):
                part = root[:end]
                if len(part) >= 3 and difflib.SequenceMatcher(None, key, part).ratio() >= 0.8:
                    return True
        return False

    def is_header_fragment(self, line: str, current_id: int | None) -> bool:
        """Whether a top-of-crop line is a slice of a running header."""
        return self._header_fragment_cached(norm_key(line))

    def match(self, line: str, printed_page: int, current_id: int | None,
              first_in_crop: bool = False) -> tuple[Category | None, bool]:
        """Return (category, is_running_header)."""
        key = norm_key(line)
        if not key:
            return None, False
        # Running headers are the root title or the book title, often sliced by
        # the column crop. If a root appears at the very top of a crop while we
        # are already inside that root, treat it as a header.
        root_hit = self.roots_by_key.get(key)
        if first_in_crop and root_hit is not None:
            if self.root_of(current_id) == root_hit.id:
                return None, True
            return root_hit, False
        if first_in_crop and self.is_header_fragment(line, current_id):
            return None, True
        cands = self.candidates(line)
        if not cands:
            return None, False
        # Headings never contain digits, prices or bracketed notes.
        if len(line) > 34 or re.search(r'\d', key):
            return None, False
        current = self.by_id.get(current_id) if current_id is not None else None
        current_order = current.order if current else -1

        def score(c: Category) -> tuple:
            after = 0 if c.order >= current_order else 1
            if c.toc_page is not None:
                dist = abs(c.toc_page - printed_page)
                if c.toc_page >= printed_page - 1:
                    dist = min(dist, c.toc_page - printed_page + 0.2)
            else:
                dist = 6.0
            exact = 0 if norm_key(c.name) == key else 1
            return (after, dist, exact, abs(c.order - current_order) * 0.001)

        chosen = min(cands, key=score)
        # If the closest candidate is far from this page, it may just be a book
        # title that happens to look like a heading.
        if chosen.toc_page is not None and abs(chosen.toc_page - printed_page) > 6:
            # allow if it is the next matching heading in sequence and close
            return None, False
        return chosen, False


def normalize_pipe_row(line: str) -> str:
    """Turn a Markdown table row from the layout model into a plain line.

    Some map/poster sections are recognised as tables. The separator row and
    column header are dropped; data cells are joined so the normal record
    parser can read them.
    """
    if line.count('|') < 2:
        return line
    stripped = line.strip()
    if not (stripped.startswith('|') or stripped.endswith('|')):
        return line
    cells = [c.strip() for c in stripped.strip('|').split('|')]
    if not any(cells):
        return ''
    if all((not c) or re.fullmatch(r':?-{2,}:?|—+', c) for c in cells):
        return ''
    joined = ' '.join(c for c in cells if c)
    if '书名' in joined and any(k in joined for k in ('编著', '著者', '责任', '出版')) and not YEAR_RE.search(joined):
        return ''
    return joined


def is_noise(line: str, printed_page: int) -> bool:
    if not line:
        return True
    if '全国内部发行图书总目' in line:
        return True
    if re.fullmatch(r'[·•.．\-—\s\d]*\d[·•.．\-—\s\d]*', line) and len(line) <= 8:
        return True
    if re.fullmatch(r'[^\w\u3400-\u9fff]+', line) and len(line) <= 8:
        return True
    if line in {str(printed_page), f'·{printed_page}·', f'.{printed_page}.'}:
        return True
    return False


@dataclass
class RecordDraft:
    page: int
    printed_page: int
    column: int
    category_id: int | None
    lines: list[str] = field(default_factory=list)
    title_lines: list[str] = field(default_factory=list)
    resp_lines: list[str] = field(default_factory=list)
    imprint_lines: list[str] = field(default_factory=list)
    note_lines: list[str] = field(default_factory=list)
    has_imprint: bool = False
    note_open: bool = False

    def add_note(self, line: str) -> None:
        self.note_lines.append(line)
        # Track brackets so wrapped notes stay together.
        opens = sum(line.count(ch) for ch in '（(【〔[')
        closes = sum(line.count(ch) for ch in '）)】〕]')
        self.note_open = opens > closes or (self.note_open and closes < 1)

    def full_text(self) -> str:
        return '\n'.join(self.lines)


def has_imprint_cue(line: str) -> bool:
    if not line:
        return False
    has_year = bool(YEAR_RE.search(line))
    cues = bool(PUBLISHER_CUE_RE.search(line) or PRICE_RE.search(line) or EXTENT_RE.search(line)
                or FORMAT_RE.search(line) or BIND_RE.search(line) or EDITION_RE.search(line))
    if has_year and cues:
        return True
    # A publication date alone is not enough: book titles often contain dates
    # such as （1961年7月3—7日）. Require a publisher/price/extent/format cue.
    # A bare imprint with a city or publisher but no date.
    if (PUBLISHER_CUE_RE.search(line) and len(line) <= 38
            and not ROLE_END_RE.search(line) and not re.search(r'[元开]$', line) is None):
        return bool(re.match(rf'^(?:{PLACE_RE.pattern})?[{CJK}A-Za-z·]{{2,25}}{PUB_SUFFIX}', line))
    if PUBLISHER_CUE_RE.search(line) and len(line) <= 38 and not ROLE_END_RE.search(line):
        if re.match(rf'^(?:{PLACE_RE.pattern})?[{CJK}A-Za-z·]{{2,25}}{PUB_SUFFIX}', line):
            return True
    return False


def is_continuation(line: str) -> bool:
    if not line or len(line) > 42:
        return False
    # Mostly numbers/units/price/binding/format/edition language.
    stripped = PRICE_RE.sub('', line)
    stripped = EXTENT_RE.sub('', stripped)
    stripped = FORMAT_RE.sub('', stripped)
    stripped = BIND_RE.sub('', stripped)
    stripped = EDITION_RE.sub('', stripped)
    stripped = re.sub(r'[\s\d.．,，元册页开本第版装订印次定价:：()（）\-—]', '', stripped)
    return len(stripped) <= 3


def is_note_start(line: str) -> bool:
    return bool(re.match(r'^(?:【|〔|［|\[|（本书|\(本书|（据|\(据|（原|\(原|（此|\(此|本书|原书|据)', line))


def normalize_date_text(date: str) -> str:
    return date.replace('．', '.').replace(',', '.').replace('，', '.')


def parse_imprint(lines: list[str]) -> dict:
    joined = ' '.join(lines)
    joined = joined.replace('\n', ' ')
    # Join words that Paddle happened to space apart, while retaining spaces
    # between a date and the extent that follows it.
    joined = re.sub(rf'(?<=[{CJK}·])\s+(?=[{CJK}·])', '', joined)
    joined = re.sub(rf'(?<=[{CJK}·])\s+(?=(?:19[4-9]\d|198\d))', '', joined)
    joined = joined.replace('干字', '千字').replace('于字', '千字')
    info = {'place': '', 'publisher': '', 'date': '', 'year': None, 'extent': '', 'format': '', 'binding': '', 'price': '', 'notes': ''}

    price_m = PRICE_RE.search(joined)
    if price_m:
        info['price'] = f"{price_m.group(1)}元"

    # Prefer a place+publisher immediately before the year.
    pm = PLACE_PUB_RE.search(joined)
    if pm:
        info['place'] = pm.group('place')
        info['publisher'] = pm.group('pub')
    else:
        # Try any known publisher before the year, then strip a leading place.
        best = None
        for m in PUB_DATE_RE.finditer(joined):
            if best is None or len(m.group('pub')) > len(best.group('pub')):
                best = m
        if best:
            pub = best.group('pub')
            for place in PLACES_SORTED:
                if pub.startswith(place):
                    rest = pub[len(place):]
                    # 北京出版社 is a publisher name, not 北京 + 出版社.
                    if not re.fullmatch(PUB_SUFFIX, rest):
                        info['place'] = place
                        pub = rest
                    break
            info['publisher'] = pub
    if not info['publisher']:
        # Publisher without a following date, e.g. at the start of the line.
        m = re.match(rf'^(?P<place>{PLACE_RE.pattern})?(?P<pub>[{CJK}A-Za-z·]{{2,25}}{PUB_SUFFIX})', joined)
        if m:
            info['place'] = m.group('place') or ''
            info['publisher'] = m.group('pub')

    # Determine the publication date. The year is the first 1949–1988 year
    # that is followed by plausible date/extent/price context.
    date_text = ''
    year = None
    date_end = 0
    for ym in YEAR_RE.finditer(joined):
        y = int(ym.group())
        if y < 1949 or y > 1988:
            continue
        tail = joined[ym.end():ym.end() + 8]
        # skip a year that is clearly part of a multi-year title range only if
        # another year follows in imprint-like context
        if re.match(r'^\s*[—\-~至]\s*(?:19[4-9]\d|198\d)', tail):
            # ranges like 1966-1968: the first year is still the imprint year
            pass
        year = y
        end = ym.end()
        m = re.match(r'^[.,，．]\s*(\d{1,2})(?!\d*[千页开])', joined[end:])
        if m:
            month = int(m.group(1))
            if 1 <= month <= 12:
                date_text = f'{y}.{month}'
                end += m.end()
        elif re.match(r'^[.,，．](\d{1,2})', joined[end:]):
            # month immediately followed by extent digits, e.g. 1974.751千字
            m2 = re.match(r'^[.,，．](\d+)', joined[end:])
            digits = m2.group(1)
            if len(digits) >= 2:
                two = int(digits[:2])
                one = int(digits[0])
                if 10 <= two <= 12 and len(digits) >= 3:
                    month = two
                elif 1 <= one <= 9:
                    month = one
                elif 1 <= two <= 12:
                    month = two
                else:
                    month = None
                if month:
                    date_text = f'{y}.{month}'
                    end += 1 + len(str(month))
        if not date_text:
            if re.match(r'^\s*年', joined[end:]):
                date_text = str(y)
            else:
                date_text = str(y)
        date_end = end
        break
    info['date'] = date_text
    info['year'] = year

    # Look for the extent after the date first, so digits belonging to a month
    # (e.g. 1974.751千字 = 1974.7, 51千字) are not swallowed by the extent.
    ex = EXTENT_RE.search(joined[date_end:]) if date_end else None
    if ex is None:
        ex = EXTENT_RE.search(joined)
    if ex:
        info['extent'] = f'{ex.group(1).replace(",", "")}{ex.group(2)}'
    fm = FORMAT_RE.search(joined)
    if fm:
        info['format'] = fm.group(1).replace(' ', '')
    bm = BIND_RE.search(joined)
    if bm:
        info['binding'] = bm.group(1).replace('影印本', '影印')
    return info


def parse_notes(note_lines: list[str], imprint_lines: list[str]) -> tuple[str, str]:
    notes = ' '.join(note_lines).strip()
    return notes, ''


def split_merged_imprint(record: RecordDraft) -> None:
    """If title/responsibility was merged with the imprint, split it off."""
    if not record.title_lines and record.imprint_lines:
        return
    # If the title block already contains a year and a publisher, split it.
    candidates = record.title_lines + record.resp_lines
    new_title: list[str] = []
    new_resp: list[str] = []
    new_imprint: list[str] = []
    for idx, line in enumerate(record.lines):
        # The first imprint-looking line that also has prefix text.
        if has_imprint_cue(line) and not new_imprint:
            # Find the beginning of the imprint in this line.
            pos = None
            pm = PLACE_PUB_RE.search(line)
            if pm:
                pos = pm.start()
            else:
                # Find a publisher suffix followed by a year.
                ym = re.search(r'(?:19[4-9]\d|198\d)', line)
                if ym:
                    head = line[:ym.start()]
                    pm2 = re.search(rf'[{CJK}A-Za-z·]{{2,25}}?{PUB_SUFFIX}$', head)
                    if pm2:
                        pos = pm2.start()
                        # include a place immediately before the publisher
                        for place in PLACES_SORTED:
                            if head[:pos].endswith(place):
                                pos -= len(place)
                                break
            if pos is not None and pos > 0:
                prefix = line[:pos].strip(' ：:，,')
                suffix = line[pos:].strip()
                # Decide whether prefix is title, responsibility, or both.
                # If the prefix ends with a role word, it is responsibility;
                # otherwise treat the whole prefix as title+responsibility.
                if prefix:
                    rm = re.search(r'(?<=[）】》])\s*([^（）【】《》]{1,20}(?:著|译|编|编译|编写|整理|注释|主编|编注|译注))$', prefix)
                    if rm:
                        t = prefix[:rm.start()].strip()
                        r = rm.group(1).strip()
                        if t:
                            new_title.append(t)
                        if r:
                            new_resp.append(r)
                    elif ROLE_END_RE.search(prefix):
                        new_resp.append(prefix)
                    else:
                        new_title.append(prefix)
                new_imprint.append(suffix)
            else:
                new_imprint.append(line)
        elif new_imprint:
            new_imprint.append(line)
        else:
            # Not imprint: use the remainder of the original blocks. If a
            # previous line was already an imprint cue, handled above.
            if record.title_lines and idx < len(record.title_lines) + len(record.resp_lines):
                continue
    # Fall back to the recorded blocks when no mid-line split was found.
    if new_title or new_resp:
        record.title_lines = new_title
        record.resp_lines = new_resp
        if new_imprint:
            record.imprint_lines = new_imprint
    # Remove imprint fragments that leaked into responsibility/title lines.
    if record.imprint_lines:
        record.title_lines = [t for t in record.title_lines if not has_imprint_cue(t)]
        record.resp_lines = [r for r in record.resp_lines if not has_imprint_cue(r)]


def parse_records(pages: list[dict], text_by_index: dict[int, str], categories: list[Category]) -> tuple[list[dict], list[dict]]:
    matcher = CategoryMatcher(categories)
    current_cat: int | None = categories[0].id if categories else None
    current_cat_id = current_cat
    current: RecordDraft | None = None
    finished: list[RecordDraft] = []
    heading_log: list[dict] = []

    def finalize(rec: RecordDraft | None) -> None:
        if rec is not None and rec.lines:
            finished.append(rec)

    for page_entry in pages:
        page_crops = page_entry['crops']
        if not page_crops:
            continue
        page_printed = page_crops[0]['printed_page']
        # A root class can begin on a page where its name only survives as the
        # running header (split across the two column crops). Start the new
        # root at its table-of-contents page so the first entries are filed
        # correctly.
        for root_cat in categories:
            if root_cat.parent_id is None and root_cat.toc_page == page_printed:
                if matcher.root_of(current_cat_id) != root_cat.id:
                    if current is not None and current.has_imprint:
                        finalize(current)
                        current = None
                    current_cat = root_cat.id
                    current_cat_id = root_cat.id
                    heading_log.append({'page': page_printed, 'column': -1, 'category': root_cat.name,
                                        'id': root_cat.id, 'line': '（章首）'})
        for col_info in page_crops:
            idx = col_info['index']
            text = text_by_index.get(idx, '')
            if not text.strip():
                continue
            raw_lines = [clean_line(normalize_pipe_row(x)) for x in text.splitlines()]
            lines = [x for x in raw_lines if x]
            for pos, line in enumerate(lines):
                printed = col_info['printed_page']
                if is_noise(line, printed):
                    continue
                first_in_crop = pos <= 2
                # A column crop can slice the book's running title, leaving a
                # fragment such as 行图书总目（1949-1986）.
                if pos <= 2 and len(line) <= 32 and (
                    '图书总目' in line or '内部发行' in line or re.search(r'1949\D+1986', line)
                    or re.fullmatch(r'\d{1,3}-\d{4}\)?', line)
                ):
                    continue
                # Category heading or running header.
                cat, is_header = matcher.match(line, printed, current_cat_id, first_in_crop=first_in_crop)
                if is_header:
                    continue
                if cat is not None:
                    # A heading closes the current record. If the current draft
                    # already has an imprint, start a fresh record for the next
                    # entry; otherwise it was an incomplete fragment and we keep
                    # it open unless it already had a title.
                    if current is not None and current.has_imprint:
                        finalize(current)
                        current = None
                    elif current is not None and current.title_lines:
                        # Heading in the middle of an unfinished record: keep
                        # the record open; this is rare (a split heading may
                        # look like a category).
                        pass
                    current_cat = cat.id
                    current_cat_id = cat.id
                    heading_log.append({'page': printed, 'column': col_info['column'], 'category': cat.name, 'id': cat.id, 'line': line})
                    continue
                if current is None:
                    current = RecordDraft(printed, printed, col_info['column'], current_cat_id)
                    current.lines.append(line)
                    current.title_lines.append(line)
                    if has_imprint_cue(line):
                        current.imprint_lines.append(line)
                        current.has_imprint = True
                    continue

                # Open multi-line note continuation.
                if current.note_open:
                    current.lines.append(line)
                    current.add_note(line)
                    continue

                if current.has_imprint:
                    if is_note_start(line):
                        current.lines.append(line)
                        current.add_note(line)
                    elif is_continuation(line):
                        current.lines.append(line)
                        current.imprint_lines.append(line)
                        if is_note_start(line):
                            current.add_note(line)
                    elif re.match(r'^【', line):
                        current.lines.append(line)
                        current.add_note(line)
                    else:
                        finalize(current)
                        current = RecordDraft(printed, printed, col_info['column'], current_cat_id)
                        current.lines.append(line)
                        current.title_lines.append(line)
                        if has_imprint_cue(line):
                            current.imprint_lines.append(line)
                            current.has_imprint = True
                    continue

                # Draft has no imprint yet.
                current.lines.append(line)
                if is_note_start(line):
                    current.add_note(line)
                elif is_continuation(line):
                    # The tail of an imprint that began at the bottom of the
                    # previous column (binding, format, price).
                    current.imprint_lines.append(line)
                    if PRICE_RE.search(line) or BIND_RE.search(line) or (FORMAT_RE.search(line) and current.title_lines):
                        current.has_imprint = True
                elif has_imprint_cue(line):
                    current.imprint_lines.append(line)
                    current.has_imprint = True
                    # If the line also had prefix title text, split it out now.
                    if re.search(r'(?:19[4-9]\d|198\d)', line) and (PLACE_PUB_RE.search(line) or PUB_DATE_RE.search(line)):
                        split_merged_imprint(current)
                else:
                    title_so_far = ' '.join(current.title_lines)
                    pending_bracket = (
                        title_so_far.count('（') + title_so_far.count('(') + title_so_far.count('《')
                        > title_so_far.count('）') + title_so_far.count(')') + title_so_far.count('》')
                    )
                    volume_continuation = bool(re.match(r'^[（(【〔]?\s*(?:附录|第[一二三四五六七八九十百\d]+(?:分册|卷|册|编|辑)|续编|下|上|中)', line))
                    starts_bracket = bool(re.match(r'^[（(【〔]', line)) and not ROLE_END_RE.search(line) and len(line) <= 32
                    if not current.resp_lines and (pending_bracket or volume_continuation or starts_bracket):
                        current.title_lines.append(line)
                    else:
                        current.resp_lines.append(line)

    finalize(current)

    # First pass: collect clean publisher names so responsibility text merged
    # into a title (e.g. 列宁论战争与和平世界知识出版社编) can be separated.
    known_publishers: set[str] = set()
    for rec in finished:
        imp = parse_imprint(rec.imprint_lines)
        if imp['publisher'] and len(imp['publisher']) >= 4:
            known_publishers.add(imp['publisher'])

    org_tail = (r'(?:出版社|书店|印书馆|书局|编写组|编写小组|编辑组|编辑部|编辑委员会|编委会|委员会|研究所|研究院|'
                r'学会|协会|大学|学院|党校|报社|杂志社|宣传部|组织部|办公厅|办公室|研究室|资料室|档案系|'
                r'编译局|编译组|翻译组|中心|党校)')
    org_start = (r'(?:中共|中国|中央|全国|中华|人民|北京|上海|天津|重庆|河北|山西|辽宁|吉林|黑龙江|江苏|浙江|'
                 r'安徽|福建|江西|山东|河南|湖北|湖南|广东|广西|海南|四川|贵州|云南|陕西|甘肃|青海|宁夏|'
                 r'新疆|西藏|内蒙古|社会科学|科学|教育|商务|高等)')
    org_re = org_start + rf'[\u4e00-\u9fff]{{1,18}}?{org_tail}'

    known_authors = ('毛泽东', '周恩来', '刘少奇', '朱德', '邓小平', '陈云', '鲁迅', '马克思',
                     '恩格斯', '列宁', '斯大林', '孙中山', '李大钊', '瞿秋白', '郭沫若', '艾思奇',
                     '华罗庚', '蔡元培', '王亚南', '傅统先', '冯友兰', '杨荣国', '许之桢', '王荫庭',
                     '陈顾远', '朱曾汶', '徐孟瑞', '李何林', '李华生', '韩向阳', '徐万桩', '姜华林',
                     '吴杜左', '殷钟麒', '成于众', '徐金秀')
    surname_chars = set('王李张刘陈杨黄赵吴周徐孙马朱胡郭何高林罗郑梁谢宋唐许韩冯邓曹彭曾肖田董袁潘'
                        '于蒋蔡余杜叶程苏魏吕丁任沈姚卢姜崔钟谭陆汪范金石廖贾夏韦付方白邹孟熊秦邱江'
                        '尹薛闫段雷侯龙史陶黎贺顾毛郝龚邵万钱严覃武戴莫孔向汤华柳鲁齐')
    sorted_publishers = sorted(known_publishers, key=len, reverse=True)

    def split_title_responsibility(title: str, resp: str) -> tuple[str, str]:
        if not title:
            return title, resp
        # Title and responsibility separated by a space: e.g.
        # 毛泽东著作选读 中国人民解放军总政治部宣传部选印
        if ' ' in title and not resp:
            left, right = title.split(' ', 1)
            if len(left) >= 2 and len(right) >= 4 and (
                PUBLISHER_CUE_RE.search(right) or re.search(r'(?:编|著|译|选印|翻印|整理|注释|主编)$', right)
            ):
                return left.strip(), right.strip()
        if not resp:
            for name in known_authors:
                m = re.match(rf'^(.*\S)\s*{re.escape(name)}(著|译|编著|执笔)$', title)
                if m and len(m.group(1).strip()) >= 2:
                    return m.group(1).strip(), f'{name}{m.group(2)}'
        role_re = r'(?:编写|编辑|主编|编译|整理|校注|注释|翻印|编印|译印|编|著|译)$'
        # A known publisher name followed by a responsibility verb. Check
        # suffixes as strings rather than compiling a regex per publisher.
        m_role = re.search(role_re, title)
        if m_role:
            base = title[:m_role.start()]
            for pub in sorted_publishers:
                if len(pub) >= 4 and base.endswith(pub) and len(base) - len(pub) >= 2:
                    return base[:-len(pub)].strip(), (pub + m_role.group(0) + (' ' + resp if resp else '')).strip()
        # A title and an organisation's name often run together in the
        # transcription. Only split when the organisation starts with a known
        # marker (中共, 中国, a province, a major publisher, ...) and ends with
        # an organisation suffix plus a responsibility verb. This keeps titles
        # such as 内蒙古大学《列宁文稿》翻译组译 intact.
        if not resp:
            m = re.match(rf'^(.{{2,}}?)({org_re})({role_re})$', title)
            if m and not m.group(1).endswith('《'):
                return m.group(1).strip(), (m.group(2) + m.group(3)).strip()
            # Title followed directly by a personal name + 著/译/执笔,
            # e.g. 马克思主义和修正主义列宁著 or 统筹法话本华罗庚著.
            # Prefer a 3-character name when it begins with a surname and the
            # 2-character alternative does not; otherwise use 2 characters.
            m_role = re.search(r'(著|译|编著|执笔)$', title)
            if m_role:
                base = title[:m_role.start()]
                name = None
                if len(base) >= 4:
                    c3 = base[-3:]
                    if c3[0] in surname_chars and c3[1] not in surname_chars and c3[0] not in '·':
                        name = c3
                if name is None and len(base) >= 3:
                    c2 = base[-2:]
                    if c2[0] in surname_chars and c2[1] not in '·':
                        name = c2
                if name:
                    prefix = base[:-len(name)].strip()
                    if len(prefix) >= 4 and not re.search(r'(?:主义|思想|理论|阶级|社会|帝国|民族)$', prefix):
                        return prefix, (name + m_role.group(1))
        else:
            # A wrapped line can contain the end of the title followed by the
            # organisation responsible for it.
            m = re.match(rf'^(.{{2,}}?)({org_re})({role_re})$', resp)
            if m and not m.group(1).endswith('》'):
                title = f'{title} {m.group(1).strip()}'.strip()
                resp = (m.group(2) + m.group(3)).strip()
        return title, resp

    records: list[dict] = []
    for i, rec in enumerate(finished, 1):
        if not rec.title_lines:
            continue
        split_merged_imprint(rec)
        title = ' '.join(rec.title_lines).strip()
        title = re.sub(r'\s+', ' ', title)
        # Normalize common punctuation spacing.
        title = title.strip(' :：')
        if not title:
            continue
        resp = ' '.join(rec.resp_lines).strip()
        resp = re.sub(r'\s+', ' ', resp)
        title, resp = split_title_responsibility(title, resp)
        # Remove leading imprint-like fragments from responsibility.
        imprint = parse_imprint(rec.imprint_lines)
        notes = ' '.join(rec.note_lines).strip()
        raw_text = rec.full_text()
        # Country markers such as 〔苏〕 are ordinary source text, not doubt
        # markers. Flag only unreadable characters or explicit model
        # disagreements.
        review = bool('□' in raw_text or re.search(r'〔[^〕]*\|[^〕]*〕', raw_text))
        # Strip uncertain brackets from display fields for searching but keep raw.
        records.append({
            'id': i,
            'title': title,
            'responsibility': resp,
            'place': imprint['place'],
            'publisher': imprint['publisher'],
            'date': imprint['date'],
            'year': imprint['year'],
            'extent': imprint['extent'],
            'format': imprint['format'],
            'binding': imprint['binding'],
            'price': imprint['price'],
            'notes': notes,
            'categoryId': rec.category_id,
            'page': rec.printed_page,
            'pdfPage': rec.pdf_page if hasattr(rec, 'pdf_page') else rec.printed_page + 18,
            'section': 'main',
            'review': review,
            'raw': rec.full_text(),
        })

    # A few sections print a series title on its own line before each entry
    # (e.g. 各国共产主义政党文丛). When such a line repeats many times and
    # the following title was swept into the responsibility field, move the
    # actual title back into place and keep the series name in the notes.
    title_counts = Counter(r['title'] for r in records)
    series_candidates = {
        t for t, n in title_counts.items()
        if n >= 3 and len(t) <= 22 and not re.search(r'\d', t)
    }
    for r in records:
        if r['title'] in series_candidates and r['responsibility']:
            actual_title, actual_resp = split_title_responsibility(r['responsibility'], '')
            if actual_title == r['responsibility']:
                # The series line was followed by the actual title, which the
                # parser had put in the responsibility field.
                actual_title, actual_resp = r['responsibility'], ''
            if actual_title:
                series = r['title']
                r['title'] = actual_title
                r['responsibility'] = actual_resp
                r['notes'] = (f'丛书：{series}。' + (r['notes'] if r['notes'] else '')).strip()
    return records, heading_log


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--manifest', default=str(ROOT / 'work/catalog_manifest.json'))
    ap.add_argument('--pages-dir', default=str(ROOT / 'work/catalog_transcript/catalog_feed/pages'))
    ap.add_argument('--out', default=str(ROOT / 'work/parsed_records.json'))
    ap.add_argument('--limit', type=int, default=0)
    args = ap.parse_args()

    manifest = json.loads(Path(args.manifest).read_text())
    crops = manifest['crops']
    by_page: dict[int, list[dict]] = {}
    for c in crops:
        by_page.setdefault(c['pdf_page'], []).append(c)
    pages = [{'pdf_page': p, 'crops': sorted(v, key=lambda x: x['index'])} for p, v in sorted(by_page.items())]
    if args.limit:
        pages = pages[:args.limit]

    text_by_index: dict[int, str] = {}
    pages_dir = Path(args.pages_dir)
    for idx in sorted({c['index'] for p in pages for c in p['crops']}):
        path = pages_dir / f'page_{idx:04d}.md'
        if path.exists():
            text_by_index[idx] = path.read_text()
    categories = load_categories()
    records, headings = parse_records(pages, text_by_index, categories)

    # Section assignment by printed page: minority begins 856, braille 875.
    for r in records:
        if r['page'] >= 875:
            r['section'] = 'braille'
        elif r['page'] >= 856:
            r['section'] = 'minority'

    out = {
        'records': records,
        'headings': headings,
    }
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(f'{len(records)} records from {len(pages)} pages')
    print('years:', Counter(r['year'] for r in records).most_common(12))
    print('missing year:', sum(1 for r in records if not r['year']), 'missing pub:', sum(1 for r in records if not r['publisher']))
    print('first records:')
    for r in records[:6]:
        print({k: r[k] for k in ('id','title','responsibility','place','publisher','date','extent','format','price','categoryId','page')})


if __name__ == '__main__':
    main()
