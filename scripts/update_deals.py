#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""每日自动更新 AI 福利数据。

抓取投肯智能聚合源（含官方领取链接与核实日期）-> 与精选数据 curated.json
去重合并 -> 写出 deals.json 供网页加载。仅用 Python 标准库。
源站不可达或解析异常时保留旧数据，不做破坏性写入。
"""
import json
import re
import html
import time
import datetime
import urllib.request
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
TZ = datetime.timezone(datetime.timedelta(hours=8))
NOW = datetime.datetime.now(TZ)
TODAY = NOW.strftime('%Y-%m-%d')

SOURCES = ['https://www.toukenai.com/free-tokens', 'https://toukenai.com/free-tokens']
UA = {
    'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36',
    'Accept-Language': 'zh-CN,zh;q=0.9',
}

# 聚合源平台名 -> 本站精选条目 id（用于去重）
ALIASES = {
    '火山方舟': ['volc', 'volccoding', 'volcnew'],
    '阿里云百炼': ['bailian', 'aliyunstu', 'bailiancoding'],
    '腾讯云混元': ['hunyuan'],
    '腾讯云混元生': ['hunyuan3d'],
    '腾讯云开发': ['wxcloud'],
    '百度千帆': ['qianfan', 'qianfancoding'],
    '月之暗面': ['kimi'],
    '讯飞星火': ['spark'],
    '智谱 AI': ['zhipu', 'zcode', 'glmcoding', 'glmannual'],
    '智谱': ['zhipu', 'autoclaw', 'glmcoding', 'glmannual'],
    '华为云': ['huawei'],
    '硅基流动': ['siliconflow'],
    '魔搭社区': ['modelscope'],
    'Cloudflare': ['cloudflare'],
    'MonkeyCode': ['monkeycode'],
    '海绵音乐': ['haimian'],
    'MobileClaw': ['mobileclaw'],
    'Qoder': ['qoder'],
    'TRAE': ['trae'],
    'LiveKit': ['livekit'],
    'ElevenLabs': ['elevenlabs'],
    '电信星辰': ['teleai'],
    '豆包': ['doubao'],
    '千问办公': ['tongyi'],
    'Telnyx': ['telnyx'],
    'Zed': ['zed'],
    'fal': ['fal'],
    'MiniCPM': ['modelbest'],
    '哔哩哔哩': ['biliindex'],
    '七牛云': ['qiniu'],
    'AutoClaw': ['autoclaw'],
    'ERNIE': ['openrouter'],
    '国家超算互联网': ['scnet'],
    '超算互联网': ['scnet'],
    '天翼云': ['ctyun'],
    '讯飞星辰': ['xfmaas'],
}

CODE_KW = ['code', '编程', 'ide', 'zcode', 'trae', 'qoder', 'claw', 'copilot', 'cli',
           '码道', 'monkeycode', 'devin', 'zed', 'opencode', '灵码', 'cursor']
CREATE_KW = ['音乐', 'music', '生图', '视频', '3d', '语音', 'elevenlabs', 'fal', 'rime',
             '海绵', 'ace', 'tts', '转写', '混元生', '图像', 'image', 'whisper', 'ekhos']
OFFICE_KW = ['办公', '豆包', 'wps', 'notion']
CN_PROV = ['智谱', '月之暗面', '硅基', '讯飞', '电信', '移动', '华为', '腾讯', '阿里', '百度',
           '京东', '美团', '豆包', '千问', '魔搭', '长亭', '面壁', '七牛', '哔哩', '小红书',
           '小米', '云知声', '商汤', '蚂蚁', '海绵', '秒悟', 'meoo', 'phanthy', '书生', '火山', 'edgeone']
GLOBAL_PROV = ['cloudflare', 'elevenlabs', 'rime', 'livekit', 'telnyx', 'zed', 'fal', 'rev ai',
               'hanzo', 'vmodel', 'nace', 'ekhos', 'devin', 'opencode', 'agnes', 'ace music', 'somark']
ICONS = {'code': '💻', 'create': '🎨', 'office': '📊', 'cloud': '☁️', 'api': '🧠'}

# 估值基准：Token ¥1/百万（保守参考价），美元汇率 7.2，积分默认 ¥0.01/积分
POINT_RATE = {'qoder': 0.03, 'meoo': 0.0004, '秒悟': 0.0004, '魔搭': 0.01, 'elevenlabs': 0.0012}
USD = 7.2


def valuate(c):
    amt = re.sub(',', '', c['amount'])
    unit = c['unit'].lower()
    prov = c['provider'].lower()
    num = re.search(r'(\d+(?:\.\d+)?)', amt)
    n = float(num.group(1)) if num else 0.0
    tk = 0.0
    cny = 0.0
    if '亿' in amt:
        tk = n * 1000
    elif '万' in amt:
        tk = n * 0.01
    if 'token' in unit:
        if tk == 0 and n >= 1000:
            tk = n / 1000000
        cny = tk * 1.0
    elif '美元' in amt or '美元' in unit:
        cny = n * USD
    elif '元' in amt or '元' in unit:
        cny = n
    elif '积分' in unit or '魔粒' in unit or 'credits' in unit:
        rate = next((v for k, v in POINT_RATE.items() if k in prov), 0.01)
        cny = n * rate
    elif '次' in unit:
        cny = n * 0.01
    elif '首' in unit:
        cny = n * 0.2
    elif '小时' in unit:
        cny = n * 3
    elif '段' in unit:
        cny = n * 2
    if c['cat_src'] == 'daily':
        return 0.0, round(cny, 2), round(tk, 2)
    return round(cny, 2), 0.0, round(tk, 2)


def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read().decode('utf-8', 'ignore')


def get_source():
    for url in SOURCES:
        for i in range(3):
            try:
                h = fetch(url)
                if 'ft-card' in h:
                    return h
            except Exception as e:
                print('fetch fail:', url, 'try', i, e)
                time.sleep(5)
    return None


def clean(s):
    return html.unescape(re.sub(r'<[^>]+>', '', s)).strip()


def parse(h):
    m = re.search(r'<!-- FT_CARDS_START -->(.*?)<!-- FT_CARDS_END -->', h, re.S)
    block = m.group(1) if m else h
    cards = []
    for am in re.finditer(r'<article class="ft-card"([^>]*)>(.*?)</article>', block, re.S):
        attrs, body = am.group(1), am.group(2)

        def attr(k):
            mm = re.search(k + r'="([^"]*)"', attrs)
            return mm.group(1) if mm else ''

        prov = re.search(r'<span class="ft-provider">(.*?)</span>', body, re.S)
        amt = re.search(r'<span class="ft-amount">(.*?)</span>', body, re.S)
        title = re.search(r'<h2>(.*?)</h2>', body, re.S)
        go = re.search(r'<a class="ft-go" href="([^"]+)"', body)
        ver = re.search(r'<span class="ft-verified">(\d{4}-\d{2}-\d{2})', body)
        if not (prov and amt and title and go):
            continue
        em = re.search(r'(.*?)<em>(.*?)</em>', amt.group(1), re.S)
        amount = clean(em.group(1)) if em else clean(amt.group(1))
        unit = clean(em.group(2)) if em else ''
        models = re.search(r'<p class="ft-models">(.*?)</p>', body, re.S)
        det = re.search(r'<details class="ft-detail">.*?<p>(.*?)</p>', body, re.S)
        cards.append({
            'tkid': attr('data-id'),
            'cat_src': attr('data-cat'),
            'cny': int(float(attr('data-cny') or 0)),
            'provider': clean(prov.group(1)),
            'amount': amount,
            'unit': unit,
            'title': clean(title.group(1)),
            'models': clean(models.group(1)) if models else '',
            'tags': [clean(t) for t in re.findall(r'<li>(.*?)</li>', body, re.S)],
            'detail': clean(det.group(1)) if det else '',
            'verified': ver.group(1) if ver else '',
            'url': go.group(1),
        })
    return cards


def parse_deadline(tags):
    for t in tags:
        m = re.search(r'[到至]\s*(\d{1,2})月(\d{1,2})日', t)
        if m:
            mo, da = int(m.group(1)), int(m.group(2))
            try:
                d = datetime.date(NOW.year, mo, da)
            except ValueError:
                continue
            if (d - NOW.date()).days < -30:
                d = datetime.date(NOW.year + 1, mo, da)
            return d.isoformat()
    return ''


def norm(s):
    return re.sub(r'\s+', '', s)


def num_variants(amount, title):
    """提取金额数字并生成等价写法（1万=10000、200万=2000000、$5 等）。"""
    out = set()
    for text in (re.sub(',', '', amount), re.sub(',', '', title)):
        for m in re.finditer(r'(\d+(?:\.\d+)?)(亿|万|元|美元|段|首|次|天|个)?', text):
            n, suf = m.group(1), m.group(2) or ''
            out.add(n + suf)
            out.add(n)
            out.add('$' + n)
            out.add(n + '元')
            out.add(n + '美元')
            if '.' in n:
                out.add(n.rstrip('0').rstrip('.'))
            try:
                v = float(n)
                if suf == '万':
                    out.add(str(int(v * 10000)))
                elif suf == '亿':
                    out.add(str(int(v * 100000000)))
                elif not suf and v >= 10000 and v % 10000 == 0:
                    out.add(str(int(v // 10000)) + '万')
            except ValueError:
                pass
    return {x for x in out if len(x) >= 2 or x.startswith('$')}


def alias_ids(provider):
    ids = []
    for key, vals in ALIASES.items():
        if key in provider:
            ids.extend(vals)
    return ids


def covered(c, curated):
    ids = alias_ids(c['provider'])
    if not ids:
        return False
    variants = num_variants(c['amount'], c['title'])
    for cu in curated:
        if cu['id'] not in ids:
            continue
        text = norm(cu['name'] + cu['comp'] + cu['desc'] + cu['amount'] + cu['unit'] + ''.join(cu.get('tags', [])))
        if c['amount'] in ('免费', '限时免费') and 'free' in cu.get('types', []):
            return True
        if any(v in text for v in variants):
            return True
    return False


def kw_hit(k, text):
    if k.isascii() and len(k) <= 5:
        return re.search(r'(?<![a-z])' + re.escape(k) + r'(?![a-z])', text) is not None
    return k in text


def guess_cat(c):
    text = (c['provider'] + ' ' + c['title']).lower()
    if any(kw_hit(k, text) for k in CODE_KW):
        return 'code'
    if any(kw_hit(k, text) for k in CREATE_KW):
        return 'create'
    if any(kw_hit(k, text) for k in OFFICE_KW):
        return 'office'
    if any(k in c['provider'] for k in ['云', '方舟', '百炼', '千帆', '魔搭']):
        return 'cloud'
    return 'api'


def guess_region(c):
    prov = c['provider'].lower()
    if any(k in prov for k in CN_PROV):
        return 'cn'
    if any(k in prov for k in GLOBAL_PROV):
        return 'global'
    dom = re.sub(r'^https?://', '', c['url']).split('/')[0]
    if dom.endswith(('.ai', '.io', '.dev')):
        return 'global'
    return 'cn'


def to_deal(c, added):
    cat = guess_cat(c)
    types = [{'daily': 'daily', 'monthly': 'monthly', 'once': 'once'}.get(c['cat_src'], 'once')]
    txt = c['title'] + ''.join(c['tags']) + c['detail']
    if any(k in txt for k in ('永久免费', '限时免费', '限免', '免费调用')):
        types.append('free')
    if '学生' in txt:
        types.append('student')
    price_txt = c['amount'] + c['unit'] + c['title']
    if re.search(r'[元¥￥]|\d\s*折', price_txt) and re.search(r'首购|首月|首单|特惠|秒杀|折扣|\d\s*折', price_txt):
        types.append('deal')
    desc = c['title'] + '。' + (c['detail'] or c['models'] or '；'.join(c['tags'][:2]))
    tags = [t for t in c['tags'] if len(t) <= 14][:4]
    if c['verified']:
        tags.append('✔ ' + c['verified'][5:] + ' 核实')
    cny, dcny, tk = valuate(c)
    return {
        'id': 'tk-' + c['tkid'],
        'name': c['provider'],
        'comp': '自动收录 · 投肯智能',
        'icon': ICONS[cat],
        'cat': cat,
        'region': guess_region(c),
        'types': types,
        'amount': c['amount'],
        'unit': c['unit'],
        'desc': desc,
        'tags': tags,
        'deadline': parse_deadline(c['tags']),
        'url': c['url'],
        'hot': False,
        'value': c['cny'] if c['cny'] > 0 else 30,
        'cny': cny,
        'dcny': dcny,
        'tokens': tk,
        'added': added,
        'src': 'auto',
    }


def main():
    curated = json.loads((ROOT / 'curated.json').read_text('utf-8'))
    old = {}
    dj = ROOT / 'deals.json'
    if dj.exists():
        try:
            for d in json.loads(dj.read_text('utf-8')).get('deals', []):
                if d.get('src') == 'auto':
                    old[d['id']] = d
        except Exception as e:
            print('old deals.json unreadable:', e)
    h = get_source()
    if not h:
        print('source unreachable, keep old data')
        return 0
    cards = parse(h)
    if len(cards) < 10:
        print('parse too few cards:', len(cards), '- keep old data')
        return 0
    autos = []
    for c in cards:
        if covered(c, curated):
            continue
        dl = parse_deadline(c['tags'])
        if dl and dl < TODAY:
            continue
        did = 'tk-' + c['tkid']
        added = old[did]['added'] if did in old else TODAY
        autos.append(to_deal(c, added))
    deals = curated + autos
    out = {
        'updated': NOW.strftime('%Y-%m-%d %H:%M'),
        'date': TODAY,
        'curated': len(curated),
        'auto': len(autos),
        'deals': deals,
    }
    dj.write_text(json.dumps(out, ensure_ascii=False, indent=1), 'utf-8')
    print('OK curated=%d auto=%d total=%d' % (len(curated), len(autos), len(deals)))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())