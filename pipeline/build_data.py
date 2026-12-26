#!/usr/bin/env python3
"""Assemble the static catalog JSON consumed by the search interface."""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit_repair  # noqa: E402
import parse_catalog  # noqa: E402

# Common authors whose name + role was sometimes appended to the title by the
# transcription/parser (e.g. 列宁文稿（第八卷）列宁著).
KNOWN_AUTHORS = sorted({
    '马克思', '恩格斯', '列宁', '斯大林', '毛泽东', '周恩来', '刘少奇', '朱德', '邓小平',
    '陈云', '鲁迅', '孙中山', '李大钊', '瞿秋白', '郭沫若', '艾思奇', '杨献珍', '任继愈',
    '冯定', '范文澜', '翦伯赞', '吕振羽', '侯外庐', '胡绳', '胡乔木', '华罗庚', '蔡元培',
    '王亚南', '傅统先', '冯友兰', '杨荣国', '许之桢', '王荫庭', '陈顾远', '朱曾汶',
    '徐孟瑞', '李何林', '李华生', '韩向阳', '徐万桩', '姜华林', '吴杜左', '殷钟麒',
    '成于众', '徐金秀',
}, key=len, reverse=True)
ROLE_TAIL = r'(?:编著|主编|等译|等编|执笔|著|译|编)'
JUNK_FRAGMENTS = {
    '目', '·', '上', '书', '名', '索', '引', '【', '《', '（', '〔', '中共', '世界', '中华',
    '中国', '北京', '上海', '天津', '重庆', '河北', '山西', '安徽', '山东', '青海', '湖南',
    '湖北', '广东', '广西', '四川', '贵州', '云南', '陕西', '甘肃', '宁夏', '新疆', '西藏',
    '内蒙古', '太原', '西宁', '兰州', '西安', '成都', '昆明', '贵阳', '南宁', '广州',
    '武汉', '长沙', '集）',
}


SERIES_NOTE_RE = re.compile(r'中国文化史丛书')
SERIES_PRICE_LINE_RE = re.compile(r'^(?:平装|精装|全套|定价|压膜|装\s*\d)|^\d+(?:\.\d+)?元')


def is_series_note_only(raw: str) -> bool:
    """True if every meaningful line belongs to a 中国文化史丛书 series note."""
    lines = [l.strip() for l in (raw or '').splitlines() if l.strip()]
    for line in lines:
        if SERIES_NOTE_RE.search(line):
            continue
        if SERIES_PRICE_LINE_RE.match(line) and '元' in line:
            continue
        if re.match(r'^【', line):
            continue
        return False
    return True


def strip_series_note(raw: str) -> str:
    """Remove 中国文化史丛书 price/series-note lines from a raw transcription."""
    out: list[str] = []
    for line in (raw or '').splitlines():
        s = line.strip()
        if not s:
            continue
        if SERIES_NOTE_RE.search(s):
            continue
        if SERIES_PRICE_LINE_RE.match(s) and '元' in s and ('平装' in s or '精装' in s or '定价' in s):
            continue
        if re.match(r'^【', s) and ('影印' in s or '商务印书馆' in s or '译出' in s):
            continue
        out.append(s)
    return '\n'.join(out)


PUB_RECOVER_RE = re.compile(
    r'([\u4e00-\u9fffA-Za-z·]{2,22}(?:编刊社|出版组|出版科|发行处|发行所|政报|编辑组|'
    r'编委会|编辑委员会|研究所|研究院|学会|协会|大学|学院|党校|书店|出版社|印书馆|书局|'
    r'出版公司|公司|中心|图书馆|档案馆|博物馆|纪念馆|政治部|宣传部|组织部|办公室|编译局|'
    r'编译组|翻译组|编写组|编辑部|管理局|总局|总社|日报社|杂志社|印刷厂|印刷所|文化局|'
    r'教育局|卫生局|团委))(?=[（(]?(?:19[4-9]\d|198\d))'
)


def recover_publisher(raw: str) -> str:
    """Recover a publisher for records where the imprint parser missed it."""
    for line in (raw or '').splitlines():
        s = line.strip()
        if not s or s.startswith('【') or re.match(r'^[（(]?(?:本书|据|原书)', s) or '本书据' in s:
            continue
        m = PUB_RECOVER_RE.search(s)
        if not m:
            continue
        pub = m.group(1)
        # Drop a leading place name when it is not part of the publisher name.
        for place in ('北京', '上海', '天津', '重庆', '哈尔滨', '长春', '沈阳', '南京', '杭州',
                      '合肥', '福州', '南昌', '济南', '郑州', '武汉', '长沙', '广州', '南宁',
                      '成都', '昆明', '西安', '兰州', '西宁', '银川', '呼和浩特', '乌鲁木齐'):
            if pub.startswith(place) and len(pub) > len(place) + 2:
                rest = pub[len(place):]
                if rest not in ('图书馆', '博物馆', '档案馆', '出版社', '书店', '印书馆', '书局'):
                    pub = rest
                break
        return pub
    return ''


def is_junk_title(title: str) -> bool:
    return bool(
        len(title) <= 1 or title in JUNK_FRAGMENTS or title[0] in '）】》〕，。；：|'
        or (title.startswith('|') and len(title) <= 4)
        or re.fullmatch(r'[\d.．元\-—\s]+', title)
        or re.match(r'^\d+(?:\.\d+)?元', title)
    )
AUTHOR_ROLE_TAIL = r'(?:编著|主编|编译|编写|执笔|著|译|编)'
SURNAMES = set(
    '王李张刘陈杨黄赵吴周徐孙马朱胡郭何高林罗郑梁谢宋唐许韩冯邓曹彭曾肖田董袁潘于蒋蔡余'
    '杜叶程苏魏吕丁任沈姚卢姜崔钟谭陆汪范金石廖贾夏韦付方白邹孟熊秦邱江尹薛闫段雷侯龙史'
    '陶黎贺顾毛郝龚邵万钱严覃武戴莫孔向汤华柳鲁齐傅奚殷卫成伍章蓝辛迟盖展屠盛童颜倪庄'
    '翟阮闵季庞樊兰梅保代斯米索拉达铁海沙哈库艾热依帕吐买木玉亚古柯源帅丘屈'
)
COMPOUND_SURNAMES = (
    '欧阳', '太史', '端木', '上官', '司马', '东方', '独孤', '南宫', '闻人', '夏侯', '诸葛',
    '尉迟', '皇甫', '濮阳', '申屠', '公孙', '慕容', '宇文', '司徒', '司空', '轩辕', '令狐',
    '呼延', '西门', '第五', '爱新觉罗',
)
ORIGIN_MARKERS = {
    '苏', '美', '英', '法', '德', '日', '俄', '南', '加', '澳', '意', '荷', '比', '匈', '捷',
    '保', '罗', '波', '瑞', '希', '印', '土', '伊', '埃', '蒙', '朝', '越', '古', '巴', '墨',
    '智', '秘', '丹', '挪', '芬', '冰', '爱', '卢', '西', '葡', '韩', '老', '柬', '缅', '泰',
    '联邦德国', '民主德国', '西德', '东德', '南斯拉夫', '捷克斯洛伐克', '奥地利', '匈牙利',
    '罗马尼亚', '保加利亚', '阿尔巴尼亚', '波兰', '瑞典', '瑞士', '丹麦', '挪威', '芬兰',
    '荷兰', '比利时', '西班牙', '葡萄牙', '印度', '日本', '苏联', '美国', '英国', '法国',
    '德国', '加拿大', '澳大利亚', '新西兰', '以色列', '埃及', '南非', '朝鲜', '韩国', '越南',
    '蒙古', '巴基斯坦', '伊朗', '伊拉克', '土耳其', '古巴', '巴西', '墨西哥', '阿根廷',
    '智利', '秘鲁', '南朝鲜', '锡兰', '缅甸', '泰国', '菲律宾', '印尼', '印度尼西亚',
    '马来西亚', '新加坡', '希腊', '意大利', '新西兰', '阿尔及利亚', '埃塞俄比亚',
}
STOP_NAMES = {
    '史料', '选编', '汇编', '文集', '著作', '资料', '问题', '研究', '报告', '年鉴', '目录',
    '索引', '手册', '词典', '辞典', '全集', '选集', '教材', '课本', '讲话', '文件', '决议',
    '法令', '法规', '条例', '规章', '规定', '办法', '意见', '通知', '总结', '历史', '地理',
    '数学', '物理', '化学', '生物', '语文', '英语', '政治',
}


def _has_surname(name: str) -> bool:
    if not name:
        return False
    if name.startswith(COMPOUND_SURNAMES) and len(name) >= 3:
        return True
    return name[0] in SURNAMES


def _trailing_name(text: str) -> str | None:
    """Return a plausible 2–4 character Chinese personal name at the end."""
    if len(text) >= 5 and text[-4:-2] in COMPOUND_SURNAMES:
        return text[-4:]
    if len(text) >= 4 and text[-3] in SURNAMES and text[-2] not in SURNAMES:
        return text[-3:]
    if len(text) >= 3 and text[-2] in SURNAMES:
        return text[-2:]
    return None


def _valid_author_name(name: str) -> bool:
    return bool(
        name and name not in STOP_NAMES
        and not re.search(r'史料|资料|选编|汇编|著作|文集|研究|问题|报告|选|编|译|著|翻|章程|学会|协会|委员|宣传|组织|办公|编辑|编写|教研|出版|书店|日报|杂志|学院|大学|党校|小组|政府|政协|军委|司令|政治部|后勤部|部|组|会|室|局|处|科|系|馆|社|所|院|厂|站|队|团|委|办|厅|汇', name)
    )


BAD_PREFIX_SUFFIX = (
    '章程', '学会', '协会', '委员会', '宣传部', '组织部', '编辑部', '编写组',
    '编辑组', '研究组', '资料室', '办公室', '办公厅', '教研室', '出版社', '书店',
    '日报社', '杂志社', '研究所', '研究院', '学院', '大学', '党校', '党委', '总支',
    '支部', '小组', '国务院', '政府', '人大', '政协', '军委', '司令部', '政治部',
    '后勤部',
)


def split_attached_author(title: str, responsibility: str) -> tuple[str, str]:
    """Separate a trailing author/editor statement that was glued to a title.

    Handles:
      统筹方法话本华罗庚著          -> 统筹方法话本 / 华罗庚著
      社会心理学〔美〕...著          -> 社会心理学 / 〔美〕...著
      中国政治思想史杨幼炯著 (dup)   -> 中国政治思想史 / 杨幼炯著
    """
    t = title.strip()
    resp = responsibility.strip()
    if resp == t:
        resp = ''
    elif resp and t.endswith(resp) and len(t) > len(resp):
        t = t[:-len(resp)].strip(' ，,。；;：:')

    # 1. An origin bracket inside the title starts the responsibility.
    for m in re.finditer(r'[〔【\[（(]([^〕】\]）)]{1,10})[〕】\]）)]', t):
        origin = m.group(1).strip()
        if origin not in ORIGIN_MARKERS:
            continue
        idx = m.start()
        tail = t[idx:]
        if (idx >= 2 and len(tail) <= 48
                and re.search(rf'(?:等)?{AUTHOR_ROLE_TAIL}$', tail)
                and not re.search(r'[，。；;：:]', tail)):
            prefix = t[:idx].strip(' ，,。；;：:')
            author = tail.strip(' ，,。；;：:')
            if len(prefix) >= 2 and not re.search(rf'{AUTHOR_ROLE_TAIL}$', prefix):
                t = prefix
                resp = author if not resp else (resp if resp.startswith(author) else f'{author}；{resp}')
                break

    # 2. No bracket: look for a Chinese personal name + role at the end.
    m_role = re.search(rf'((?:等)?{AUTHOR_ROLE_TAIL})$', t)
    if m_role:
        role = m_role.group(1)
        base = t[:m_role.start()].rstrip(' ，,。；;：:')
        # Trailing 等 before 著/译: 林正吾等著.
        if base.endswith('等') and not role.startswith('等'):
            role = '等' + role
            base = base[:-1].rstrip(' ，,。；;：:')
        name = _trailing_name(base)
        if name and _valid_author_name(name):
            prefix = base[:-len(name)].rstrip(' ，,。；;：:')
            # Several authors separated by 、: 李直、许初水编著.
            extra = ''
            while prefix and prefix[-1] in '、，,；;':
                sep = prefix[-1]
                prev = _trailing_name(prefix[:-1].rstrip(' ，,。；;：:'))
                if not prev or not _valid_author_name(prev):
                    break
                extra = prev + sep + extra
                prefix = prefix[:-1].rstrip(' ，,。；;：:')[:-len(prev)].rstrip(' ，,。；;：:')
            # Strip stray trailing punctuation left over from the title.
            prefix = prefix.rstrip(' ·•・.-—、，,；;：:')
            if len(prefix) >= 2 and not prefix.endswith(BAD_PREFIX_SUFFIX):
                auth = extra + name + role
                t = prefix
                resp = auth if not resp else (resp if resp.startswith(auth) else f'{auth}；{resp}')
    # 3. A dangling middle dot at the end of the title is a split foreign name.
    if t.endswith('·'):
        t = t.rstrip(' ·')
    return t, resp


def clean_text(value: str) -> str:
    return ' '.join((value or '').split()).strip(' ，,。；;：:')


def split_trailing_author(title: str, responsibility: str) -> tuple[str, str]:
    """Move a trailing 作者+著/编/译 out of the title into responsibility."""
    for author in KNOWN_AUTHORS:
        author_pat = r'\s*'.join(re.escape(ch) for ch in author)
        m = re.match(rf'^(?P<title>.+?)[\s\u3000]*{author_pat}\s*(?P<role>{ROLE_TAIL})$', title)
        if not m:
            continue
        clean_title = m.group('title').strip(' ，,。；;：:')
        if len(clean_title) < 2:
            continue
        tail = f'{author}{m.group("role")}'
        if responsibility:
            new_resp = responsibility if responsibility.startswith(tail) else f'{tail}；{responsibility}'
        else:
            new_resp = tail
        return clean_title, new_resp
    return title, responsibility


OPEN_BRACKETS = '（(《〈【〔['
CLOSE_BRACKETS = '）)》〉】〕]'


def _bracket_balance(text: str) -> int:
    return sum(text.count(ch) for ch in OPEN_BRACKETS) - sum(text.count(ch) for ch in CLOSE_BRACKETS)


ROLE_WORD_RE = re.compile(r'(?:编著|主编|编译|编写|编辑|整理|注释|执笔|等译|等编|翻印|选印|编印|著|译|编)$')


def rebuild_bracket_title(title: str, responsibility: str, raw: str) -> tuple[str, str]:
    """Join a title broken across lines inside an unclosed bracket."""
    if _bracket_balance(title) <= 0:
        return title, responsibility
    lines = [l.strip() for l in (raw or '').splitlines() if l.strip()]

    # Strategy A: a later line repeats the whole title with the bracket closed
    # (the first line was cut at the column break).
    for line in lines:
        if len(line) > len(title) and line.startswith(title) and _bracket_balance(line) <= 0:
            remainder = line[len(title):].strip()
            if not ROLE_WORD_RE.search(remainder) and not re.search(r'[，。；;：:]', remainder):
                if responsibility.startswith(remainder):
                    responsibility = responsibility[len(remainder):].strip(' ；;')
                return line, responsibility

    # Strategy B: accumulate the following lines until the bracket closes.
    start = None
    for i, line in enumerate(lines[:8]):
        if line.startswith(title[:10]) or title.startswith(line[:10]):
            start = i
            break
    if start is None:
        return title, responsibility
    acc = ''
    for line in lines[start:start + 6]:
        acc += line
        if acc.startswith(title) and _bracket_balance(acc) <= 0:
            break
    if acc.startswith(title) and len(acc) > len(title):
        remainder = acc[len(title):].strip()
        if responsibility.startswith(remainder):
            responsibility = responsibility[len(remainder):].strip(' ；;')
            return acc.strip(), responsibility
        if (len(remainder) <= 40 and re.search(rf'[{re.escape(CLOSE_BRACKETS)}]$', remainder)
                and not ROLE_WORD_RE.search(remainder) and not re.search(r'[，。；;：:]', remainder)):
            return acc.strip(), responsibility
    return title, responsibility


def fix_title_from_raw(title: str, responsibility: str, raw: str) -> tuple[str, str]:
    """If the title field holds only a trailing responsibility phrase, pull the
    real title prefix out of the raw first line."""
    if not re.search(r'(?:编印|翻印|选印|编译|主编|编著|著|译|编)$', title):
        return title, responsibility
    first = (raw or '').splitlines()[0].strip() if raw else ''
    if first.endswith(title) and len(first) > len(title) + 1:
        prefix = first[:-len(title)].strip(' ，,。；;：:')
        if len(prefix) >= 2:
            new_resp = title if not responsibility else f'{title}；{responsibility}'
            return prefix, new_resp
    return title, responsibility


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--records', default=str(ROOT / 'work/parsed_records.json'))
    ap.add_argument('--categories', default=str(ROOT / 'work/categories.json'))
    ap.add_argument('--corrections', default=str(ROOT / 'pipeline/corrections.json'))
    ap.add_argument('--out', default=str(ROOT / 'public/data/catalog.json'))
    args = ap.parse_args()

    parsed = json.loads(Path(args.records).read_text())
    corrections_path = Path(args.corrections)
    corrections = json.loads(corrections_path.read_text()) if corrections_path.exists() else {}
    title_replacements = corrections.get('title_replacements', [])
    resp_replacements = corrections.get('responsibility_replacements', [])
    record_fixes = corrections.get('record_fixes', [])
    raw_categories = json.loads(Path(args.categories).read_text())
    records_in = parsed['records']

    by_id = {c['id']: c for c in raw_categories}
    children: dict[int | None, list[int]] = defaultdict(list)
    for c in raw_categories:
        children[c['parentId']].append(c['id'])

    def ancestors(cat_id: int) -> list[int]:
        result = []
        cur = by_id.get(cat_id)
        while cur:
            result.append(cur['id'])
            cur = by_id.get(cur['parentId']) if cur['parentId'] is not None else None
        return result

    records = []
    skipped = Counter()
    for rec in records_in:
        title = clean_text(rec.get('title', ''))
        responsibility = clean_text(rec.get('responsibility', ''))
        for old, new in title_replacements:
            if old in title:
                title = title.replace(old, new)
        for old, new in resp_replacements:
            if old in responsibility:
                responsibility = responsibility.replace(old, new)
        raw_text = rec.get('raw', '')
        if SERIES_NOTE_RE.search(raw_text):
            if is_series_note_only(raw_text):
                skipped['series_note'] += 1
                continue
            raw_text = strip_series_note(raw_text)
            title, responsibility = '', ''
        title, responsibility = rebuild_bracket_title(title, responsibility, raw_text)
        title, responsibility = split_trailing_author(title, responsibility)
        for _ in range(3):
            new_title, new_resp = split_attached_author(title, responsibility)
            if (new_title, new_resp) == (title, responsibility):
                break
            title, responsibility = new_title, new_resp
        title, responsibility = fix_title_from_raw(title, responsibility, raw_text)
        # A record whose pre-repair title was rejected as junk stays skipped;
        # this keeps record numbering stable for the HOLLIS index.
        pre_repair_junk = bool(title) and is_junk_title(title)
        if not title or audit_repair.looks_malformed(title, responsibility, raw_text):
            repaired = audit_repair.repair_title_responsibility(raw_text, parse_catalog.has_imprint_cue)
            if repaired:
                new_title, new_resp = repaired
                title, responsibility = split_trailing_author(new_title, new_resp)
                for _ in range(3):
                    new_title, new_resp = split_attached_author(title, responsibility)
                    if (new_title, new_resp) == (title, responsibility):
                        break
                    title, responsibility = new_title, new_resp
        if not title or len(title) > 240:
            skipped['title'] += 1
            continue
        # Reject fragments left over from a running header, a stray price or
        # an unmatched opener (these are not book titles).
        if pre_repair_junk or is_junk_title(title):
            skipped['fragment'] += 1
            continue
        if len(title) >= 3 and responsibility.startswith(title) and len(responsibility) > len(title):
            responsibility = responsibility[len(title):].lstrip(' ，,。；;：:·')
        year = rec.get('year')
        try:
            year = int(year) if year is not None else None
        except (TypeError, ValueError):
            year = None
        if year is not None and (year < 1949 or year > 1986):
            year = None
        cat_id = rec.get('categoryId')
        page_no = int(rec.get('page') or 0)
        if page_no >= 875:
            # The single Braille page has no printed class heading of its own
            # that survives the column split; file its entries under 盲文.
            braille = next((c for c in raw_categories if c['name'] == '盲文书籍'), None)
            if braille is not None:
                cat_id = braille['id']
        if cat_id not in by_id:
            cat_id = raw_categories[0]['id']
        out = {
            'id': len(records) + 1,
            'title': title,
            'responsibility': responsibility,
            'place': clean_text(rec.get('place', '')),
            'publisher': clean_text(rec.get('publisher', '')),
            'date': clean_text(rec.get('date', '')),
            'year': year,
            'extent': clean_text(rec.get('extent', '')),
            'format': clean_text(rec.get('format', '')),
            'binding': clean_text(rec.get('binding', '')),
            'price': clean_text(rec.get('price', '')),
            'notes': clean_text(rec.get('notes', '')),
            'categoryId': cat_id,
            'page': int(rec.get('page') or 0),
            'pdfPage': int(rec.get('pdfPage') or ((rec.get('page') or 0) + 18)),
            'section': rec.get('section') or 'main',
            'review': bool(rec.get('review')) or (not clean_text(rec.get('publisher', '')) and not clean_text(rec.get('date', ''))),
            'raw': rec.get('raw', ''),
        }
        if not out['publisher']:
            recovered = recover_publisher(raw_text)
            if recovered:
                out['publisher'] = recovered
        for fix in record_fixes:
            page_ok = fix.get('page') in (None, out['page'])
            title_exact = fix.get('match_title') == out['title'] if fix.get('match_title') else False
            title_contains = bool(fix.get('match_title_contains')) and fix['match_title_contains'] in out['title']
            raw_contains = bool(fix.get('match_raw_contains')) and fix['match_raw_contains'] in out['raw']
            if page_ok and (title_exact or title_contains or raw_contains):
                for key, value in (fix.get('set') or {}).items():
                    out[key] = value
        records.append(out)

    # Category counts and page ranges (aggregated into parent classes).
    direct_count = Counter(r['categoryId'] for r in records)
    own_pages: dict[int, list[int]] = defaultdict(list)
    for r in records:
        own_pages[r['categoryId']].append(r['page'])

    agg_count: dict[int, int] = {}
    agg_pages: dict[int, list[int]] = {}

    def aggregate(cat_id: int) -> None:
        count = direct_count.get(cat_id, 0)
        pages = list(own_pages.get(cat_id, []))
        for child in children.get(cat_id, []):
            aggregate(child)
            count += agg_count.get(child, 0)
            pages.extend(agg_pages.get(child, []))
        agg_count[cat_id] = count
        agg_pages[cat_id] = pages

    for root_id in children.get(None, []):
        aggregate(root_id)

    categories = []
    for c in raw_categories:
        pages = agg_pages.get(c['id'], [])
        categories.append({
            'id': c['id'],
            'name': c['name'],
            'parentId': c['parentId'],
            'depth': c['depth'],
            'count': agg_count.get(c['id'], 0),
            'directCount': direct_count.get(c['id'], 0),
            'startPage': min(pages) if pages else None,
            'endPage': max(pages) if pages else None,
        })

    places = [{'value': k, 'count': v} for k, v in Counter(r['place'] for r in records if r['place']).most_common()]
    publishers = [{'value': k, 'count': v} for k, v in Counter(r['publisher'] for r in records if r['publisher']).most_common()]
    year_counts = Counter(r['year'] for r in records if r['year'] is not None)
    years = [{'year': y, 'count': year_counts.get(y, 0)} for y in range(1949, 1987)]

    # Best-effort order: respect the original category order for facets.
    total = len(records)
    main_count = sum(1 for r in records if r['section'] == 'main')
    minority_count = sum(1 for r in records if r['section'] == 'minority')
    braille_count = sum(1 for r in records if r['section'] == 'braille')

    data = {
        'meta': {
            'title': '全国内部发行图书总目',
            'subtitle': '1949—1986',
            'total': total,
            'catalogPages': 875,
            'pdfPages': 1000,
            'generatedAt': datetime.now(timezone.utc).strftime('%Y-%m-%d'),
            'transcription': (
                '分类目录的正文由 Transcriber 调用 PaddleOCR-VL（Baidu AI Studio）逐栏转录，'
                '目录目次辅以 Qwen 3.7 Flash 的行式转录。转录文本再按原书版式切分为书目记录。'
            ),
            'referenceCount': None,
            'reviewed': False,
            'notes': [
                '检索范围包括书名、著者/编者/译者、出版地、出版社、出版年、篇幅、开本、定价与附注。',
                '正文按原书分类编排。由于版式识别偶有并栏或漏行，少数条目的字段可能不完整，条目标有「待核」时可点开原书扫描页对照。',
                '「原书 N 页」为分类目录的印刷页码；PDF 页码等于原书页码加 18。',
                '年份分布仅统计能识别出 1949—1986 年之间的出版年；无出版年或误识别的年份不计入图表。',
            ],
        },
        'categories': categories,
        'places': places,
        'publishers': publishers,
        'years': years,
        'records': records,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')))
    print(f'{total} records written ({main_count} main, {minority_count} minority, {braille_count} braille)')
    print(f'skipped: {dict(skipped)}')
    print(f'json size: {out_path.stat().st_size / 1e6:.1f} MB')
    print('top publishers:', publishers[:8])
    print('years with no records:', [y['year'] for y in years if y['count'] == 0])
    print('review flagged:', sum(1 for r in records if r['review']),
          'missing publisher:', sum(1 for r in records if not r['publisher']),
          'missing date:', sum(1 for r in records if not r['date']))


if __name__ == '__main__':
    main()
