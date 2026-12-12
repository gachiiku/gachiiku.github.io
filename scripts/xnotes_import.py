#!/usr/bin/env python3
"""Grok などで集めた「Xの予想家の投稿メモ」（CSV）を、照合して知識データに足す。

  python3 scripts/xnotes_import.py 貼り付けたCSVのファイル

やること
  1. CSV を読む（改行が消えて1行になっていても、行末の確度「高/中/低」で区切り直す）
  2. 投稿URLを X の公式の埋め込みAPI（oEmbed・ログイン不要）で開き、原文が本当に投稿にあるか照合
     exact = 原文がそのまま投稿にある / partial = 大半が一致 / cut = 長い投稿で途中までしか取れず未確認 / no = 見つからない
  3. 苗字だけの選手名を、投稿日（±1〜2日）のその場の出走表から登録番号に紐づける
  4. data/xnotes/knowledge.json に「知識登録フォーマット」で足す（同じURL×選手×原文は入れ直さない）

予想家の発言（原文）と、読み取った内容（Grok・AIの推測）は分けて持つ。
このデータはサイトには載せない（.gitignore で除外。侍の材料として手元で使う）。
"""
import json
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'data' / 'xnotes' / 'knowledge.json'
VEN = ['桐生', '戸田', '江戸川', '平和島', '多摩川', '浜名湖', '蒲郡', '常滑', '津', '三国', 'びわこ', '住之江', '尼崎', '鳴門',
       '丸亀', '児島', '宮島', '徳山', '下関', '若松', '芦屋', '福岡', '唐津', '大村']
COLS = ['name', 'no', 'venue', 'course', 'theme', 'quote', 'read', 'author', 'date', 'url', 'conf']


def nz(s):
    s = unicodedata.normalize('NFKC', s or '').replace(' ', '').replace('　', '').replace('\n', '')
    return s.translate(str.maketrans('邉邊髙﨑濵', '辺辺高崎浜'))  # 異体字はそろえて比べる


def parse(text):
    text = text.strip()
    if '確度' in text.split('\n', 1)[0]:
        text = re.split(r'確度[^\n ]*[\n ]', text, 1)[1]
    rows = []
    for body, conf in re.findall(r'(.*?),(高|中|低)(?:\s|$)', text, re.S):
        f = [x.strip() for x in body.strip().split(',')]
        if len(f) > 10:   # 原文や読み取りの中にカンマがあったとき：前4つと後ろ4つを固定して、真ん中をつなぐ
            f = f[:5] + [','.join(f[5:len(f) - 4])] + f[len(f) - 4:]
        if len(f) == 10:
            rows.append(dict(zip(COLS, f + [conf])))
    return rows


def oembed(url, cache):
    if url in cache:
        return cache[url]
    q = 'https://publish.twitter.com/oembed?omit_script=1&url=' + urllib.parse.quote(url.replace('//x.com', '//twitter.com'))
    try:
        with urllib.request.urlopen(urllib.request.Request(q, headers={'User-Agent': 'Mozilla/5.0'}), timeout=20) as r:
            d = json.load(r)
        import html
        t = html.unescape(re.sub(r'<[^>]+>', '', d.get('html', '').split('</p>')[0]))
        cache[url] = {'ok': True, 'author': d.get('author_name', ''), 'text': t}
    except Exception as e:
        cache[url] = {'ok': False, 'err': str(e)[:80]}
    time.sleep(0.4)
    return cache[url]


def verify(quote, post):
    q, t = nz(quote).replace('、', '').replace('。', ''), nz(post).replace('、', '').replace('。', '')
    if q and q in t:
        return 'exact'
    grams = [q[k:k + 4] for k in range(0, max(1, len(q) - 3), 4)]
    part = sum(g in t for g in grams) / max(1, len(grams))
    if part >= 0.6:
        return 'partial'
    return 'cut' if '…' in post else 'no'


_arch = {}


def card(d):
    if d not in _arch:
        try:
            _arch[d] = json.loads((ROOT / 'data' / 'archive' / f'{d}.json').read_text(encoding='utf-8'))
        except Exception:
            _arch[d] = None
    return _arch[d]


def match(r, post=''):
    """苗字 → {登番: 名前}。同じ苗字が複数いたら、投稿の「〇R」でそのレースの艇に絞る"""
    m = re.search(r'(\d{1,2})R', nz(post)[:30])
    rno = int(m.group(1)) if m else None
    d0 = date.fromisoformat(r['date'][:10])
    for k in (0, -1, 1, -2):
        a = card((d0 + timedelta(days=k)).strftime('%Y%m%d'))
        if not a:
            continue
        hits = {}
        for v in a['venues']:
            if r['venue'] and v['name'] != r['venue']:
                continue
            for rc in v.get('races', []):
                for b in rc['boats']:
                    if nz(b['name']).startswith(nz(r['name'])):
                        hits[b['no']] = b['name']
        if len(hits) > 1 and rno:
            for v in a['venues']:
                if r['venue'] and v['name'] != r['venue']:
                    continue
                inrace = {b['no'] for rc in v.get('races', []) if rc['no'] == rno for b in rc['boats']}
                if inrace & set(hits):
                    hits = {k: n for k, n in hits.items() if k in inrace}
        if hits:
            return hits
    return {}


def main():
    src = Path(sys.argv[1]).read_text(encoding='utf-8')
    rows = parse(src)
    try:
        kb = json.loads(OUT.read_text(encoding='utf-8'))
    except Exception:
        kb = {'items': [], 'oembed': {}}
    kb['items'] = [x for x in kb['items'] if x['登録番号']]   # 紐づかなかったものは入れ直す
    seen = {(x['url'], x['racer_name'], x['quote']) for x in kb['items']}
    add = 0
    for r in rows:
        o = oembed(r['url'], kb['oembed'])
        post = o.get('text', '')
        if not r['venue']:
            r['venue'] = next((v for v in VEN if v in post[:20]), '')
        hits = match(r, post)
        no = int(r['no']) if r['no'].isdigit() else (list(hits)[0] if len(hits) == 1 else None)
        name = hits.get(no, r['name']) if no else r['name']
        key = (r['url'], name, r['quote'])
        if key in seen:
            continue
        seen.add(key)
        kb['items'].append({
            '対象予想家': r['author'], '対象選手': name, 'racer_name': name, '登録番号': no, '候補': {str(k): v for k, v in hits.items()} if not no else {},
            '対象競艇場': r['venue'], '対象コース': r['course'], '対象モーター': '', '分析テーマ': r['theme'],
            '予想家本人の発言': r['quote'], 'quote': r['quote'], '発言から読み取れる判断基準': r['read'],
            'AIが推測した内容': '', '予想に反映する条件': '', '情報の確度': r['conf'],
            '照合': verify(r['quote'], post) if o.get('ok') else 'URLが開けない', '投稿日': r['date'], 'url': r['url'],
            '登録日': datetime.now().strftime('%Y-%m-%d'),
        })
        add += 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(kb, ensure_ascii=False, indent=1), encoding='utf-8')
    from collections import Counter
    print(f'{len(rows)}件を読んで{add}件を追加（合計{len(kb["items"])}件）')
    print('照合:', dict(Counter(x['照合'] for x in kb['items'])))
    nm = [x['対象選手'] for x in kb['items'] if not x['登録番号']]
    if nm:
        print('登録番号に紐づかなかった選手:', '・'.join(nm))


if __name__ == '__main__':
    main()
