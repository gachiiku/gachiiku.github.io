#!/usr/bin/env python3
"""侍の「見立てメモ」：予想家の見立て（Xの投稿）とリプレイ実測の数字を、選手ごとの短いタグにする。

  python3 scripts/samurai_notes.py      # data/xnotes/ から data/racer_notes.json を作り直す

入力（どちらも公開しない手元のデータ。data/xnotes/ は .gitignore）
  data/xnotes/knowledge.json   xnotes_import.py で照合・保存した予想家の投稿
  data/xnotes/replay.json      リプレイ実測の数字（2コース握り・3コース外マイ など）
出力（公開する。原文・予想家の名前・URLは入れず、言い換えたタグと件数だけ）
  data/racer_notes.json  {"updated": 日付, "racers": {登番: [{"t": タグ, "s": "+|-|・", "k": 種類, "c": コース|null,
                                                       "src": "x|replay", "n": 件数, "m": 人数, "from": 最初の日, "to": 最後の日}]}}

種類（k）と効く期間
  style（攻め方・イン戦・スタート）… 180日
  ashi （足色・仕上がり）          … 投稿から6日（同じ節のうちだけ）
  turn （旋回）                    … 180日
  replay（リプレイ実測）           … 実測の期間のあいだ＋90日

侍の確率にはまだ入れない（件数が少なく、効き目を確かめられないため）。
レースごとの記録（samurai/日付.json の "nt"）に残し、たまったら「タグが付いた艇は侍の見込みより走ったか」を検証する。
"""
import json
import re
import unicodedata
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
XN = ROOT / 'data' / 'xnotes'
OUT = ROOT / 'data' / 'racer_notes.json'
LIFE = {'style': 180, 'turn': 180, 'ashi': 6}

# (正規表現, タグ, 向き, 種類, コースの条件)  上から順に見て、当てはまったものを全部付ける（同じ種類で重なるものは最初だけ）
RULES = [
    (r'スタート不安|スタ展.{0,4}遅れ|Sが遅', 'スタートに不安', '-', 'style', None),
    (r'ピンパー', 'スタートが極端（決まれば速い）', '+', 'style', None),
    (r'スタート(は)?信頼|St力|スタート力|好スタート|スタート早', 'スタートが速い', '+', 'style', None),
    (r'(イン|1コース|１コース).{0,8}(不安|信頼度(は)?低|外し|流れ|被弾)|逃げ率.{0,10}(低|高くない|不安定)', 'イン戦に不安', '-', 'style', 1),
    (r'(イン|1コース).{0,8}(安定|強)|当地勝率9', 'イン戦が安定', '+', 'style', 1),
    (r'差しは.{0,4}(上手くない|苦手)', '差しは得意でない', '-', 'style', None),
    (r'信頼度の低さ|信頼度(は)?低', 'このコースは信頼度が低い', '-', 'style', 'own'),
    (r'捲り差し|まくり差し', 'まくり差しが武器', '+', 'style', None),
    (r'ツケマイ|絞り捲り|絞りまくり|絞り狙い|角捲り|角一撃|直捲り|捲り実績', 'まくりが武器', '+', 'style', None),
    (r'差し切り|差し抜け|差し残し|握り差し|根っこ差し', '差しが武器', '+', 'style', None),
    (r'良いターン|握って回れ|ターンまわりもしっかり', 'ターンが上手い', '+', 'turn', None),
    (r'ターン.{0,3}流れ|ターン外し|寄りが.{0,4}出', 'ターンが流れやすい', '-', 'turn', None),
    (r'直線足.{0,8}(怪し|弱)|伸びが甘', '直線の足が弱い', '-', 'ashi', None),
    (r'出足.{0,8}(良|高|トップ)', '出足が良い', '+', 'ashi', None),
    (r'行き足.{0,4}良|スリット後押し', '行き足が良い', '+', 'ashi', None),
    (r'伸び.{0,4}(良|付い)|伸びる', '伸びが良い', '+', 'ashi', None),
    (r'ターンまわり系|ターンのかかり|押しが|回り足', 'ターン回りの足が良い', '+', 'ashi', None),
    (r'仕上が.{0,6}(良|上位|抜群)|上位に仕上げ|舟足上位|節１評価|節1評価|中堅上位', '仕上がりが良い', '+', 'ashi', None),
]


def nz(s):
    return unicodedata.normalize('NFKC', s or '')


def tags_of(text, course):
    out, kinds = [], set()
    t = nz(text)
    for pat, tag, sg, kind, cc in RULES:
        if not re.search(pat, t):
            continue
        c = course if cc == 'own' else cc
        if cc == 'own' and not course:
            continue
        if (kind, sg) in kinds and kind == 'style' and tag in ('まくりが武器', '差しが武器'):
            continue   # 「まくり差し」と「まくり」の重複を避ける
        if tag == 'まくりが武器' and any(o[0] == 'まくり差しが武器' for o in out) and not re.search(r'ツケマイ|絞り|角|直捲り', t):
            continue
        if tag == '差しが武器' and any(o[0] in ('まくり差しが武器', '差しは得意でない') for o in out):
            continue
        out.append((tag, sg, kind, c))
        kinds.add((kind, sg))
    return out


def from_x():
    try:
        kb = json.loads((XN / 'knowledge.json').read_text(encoding='utf-8'))
    except Exception:
        return []
    rows = []
    for x in kb.get('items', []):
        if not x.get('登録番号') or '誤り' in (x.get('AIが推測した内容') or ''):
            continue
        if x.get('照合') == 'no':
            continue
        try:
            course = int(x.get('対象コース') or 0) or None
        except ValueError:
            course = None
        d = x['投稿日'][:10]
        for tag, sg, kind, c in tags_of(x['quote'] + ' / ' + (x.get('発言から読み取れる判断基準') or ''), course):
            rows.append({'no': int(x['登録番号']), 't': tag, 's': sg, 'k': kind, 'c': c, 'src': 'x', 'd': d, 'who': x['対象予想家'], 'url': x['url']})
    return rows


def from_replay():
    try:
        rp = json.loads((XN / 'replay.json').read_text(encoding='utf-8'))
    except Exception:
        return []
    rows = []
    for lst in rp.get('lists', []):
        for e in lst['rows']:
            if not e.get('no'):
                continue
            rows.append({'no': int(e['no']), 't': lst['tag'].format(k=e['k'], n=e['n']), 's': lst.get('sign', '・'),
                         'k': 'replay', 'c': lst['course'], 'src': 'replay', 'd': lst['to'], 'from': lst['from'], 'n0': e['n']})
    return rows


def build():
    today = date.today().isoformat()
    agg = defaultdict(dict)
    for r in from_x() + from_replay():
        key = (r['t'], r['c'])
        g = agg[r['no']].setdefault(key, {'t': r['t'], 's': r['s'], 'k': r['k'], 'c': r['c'], 'src': r['src'], 'n': 0, 'who': set(), 'urls': set(),
                                          'from': r.get('from', r['d']), 'to': r['d']})
        if r['src'] == 'x':
            g['urls'].add(r['url'])
            g['n'] = len(g['urls'])
        else:
            g['n'] = r.get('n0', 1)
        g['who'].add(r.get('who', 'replay'))
        g['from'] = min(g['from'], r.get('from', r['d']))
        g['to'] = max(g['to'], r['d'])
    out = {}
    for no, d in agg.items():
        lst = []
        for g in d.values():
            life = LIFE.get(g['k'], 270)
            until = (date.fromisoformat(g['to']) + timedelta(days=life)).isoformat()
            if until < today:
                continue
            lst.append({'t': g['t'], 's': g['s'], 'k': g['k'], 'c': g['c'], 'src': g['src'], 'n': g['n'],
                        'm': len(g['who']) if g['src'] == 'x' else None, 'from': g['from'], 'to': g['to'], 'until': until})
        if lst:
            out[str(no)] = lst
    OUT.write_text(json.dumps({'updated': today, 'racers': out}, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    return out


_cache = {}


def load():
    if 'd' not in _cache:
        try:
            _cache['d'] = json.loads(OUT.read_text(encoding='utf-8')).get('racers', {})
        except Exception:
            _cache['d'] = {}
    return _cache['d']


def for_boat(no, course, day):
    """このレース（day=YYYYMMDD）のこのコースで効くタグ → [[向き, 言葉, 出どころ]]"""
    d = f'{day[:4]}-{day[4:6]}-{day[6:]}'
    out = []
    for g in load().get(str(no), []):
        if g['c'] and g['c'] != course:
            continue
        if g['until'] < d or g['from'] > d:
            continue
        if g['src'] == 'x':
            src = f'予想家の見立て{g["m"]}人' if g['m'] and g['m'] > 1 else '予想家の見立て'
            if g['k'] == 'ashi':
                src += f'・{int(g["to"][5:7])}/{int(g["to"][8:])}'
        else:
            src = 'リプレイ実測'
        out.append([g['s'], g['t'], src])
    return out[:4]


if __name__ == '__main__':
    o = build()
    n = sum(len(v) for v in o.values())
    print(f'見立てメモ: {len(o)}人・{n}タグ')
