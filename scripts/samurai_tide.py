#!/usr/bin/env python3
"""侍の「潮の満ち引き」の材料。学習（samurai_train.py）と本番（samurai.py）で同じ計算を使う。

海水・汽水の場は、潮位（満ち・引き）で水面の流れやうねりが変わり、イン逃げのしやすさが変わる。
発走のだいたいの時刻の潮位を、気象庁の潮位表（天文潮の推算値・毎時）から出し、
  その日の干潮〜満潮のどのあたりか（低い・中くらい・高い）× 上げ潮か下げ潮か の6通りで、
場ごとのコース別1着率を前日までの全レースで数えて「いつもより何倍か」を特徴にする。

発走時刻: 本番は出走表の締切時刻。過去は、開催の時間帯（デイ・ナイター・モーニング・ミッドナイト）ごとの
場×レース番号のいつもの締切時刻（data/archive から）で近似する（ずれは多くて±15分ほど）。
"""
import json
import math
import statistics
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from fetch_tide import STATION

ROOT = Path(__file__).resolve().parent.parent
TIDE = ROOT / 'data' / 'tide'
SESS = ROOT / 'data' / 'session'
NAMES = ['tide']
K = 80
# 締切時刻の目安が無いときの、時間帯ごとの1Rの締切（分）とレース間隔
FALLBACK = {'d': (630, 29), 'n': (915, 28), 'm': (515, 30), 'mn': (1240, 26)}

_cache = {}


def station_days(stn, y):
    """{日付: [毎時の潮位cm×24]}"""
    k = (stn, y)
    if k in _cache:
        return _cache[k]
    out = {}
    p = TIDE / stn / f'{y}.txt'
    if p.exists():
        for line in p.read_text(encoding='utf-8', errors='replace').splitlines():
            if len(line) < 80:
                continue
            try:
                hs = [int(line[i * 3:i * 3 + 3]) for i in range(24)]
                yy, mm, dd = int(line[72:74]), int(line[74:76]), int(line[76:78])
            except ValueError:
                continue
            out[f'{2000 + yy:04d}{mm:02d}{dd:02d}'] = hs
    _cache[k] = out
    return out


def hourly(stn, day):
    return station_days(stn, int(day[:4])).get(day)


def level(jcd, day, minute):
    """(相対位置 0〜1, 上げ潮なら+), 潮位の無い場・日は None"""
    stn = STATION.get(int(jcd))
    if not stn or minute is None:
        return None
    hs = hourly(stn, day)
    if not hs:
        return None
    d = date(int(day[:4]), int(day[4:6]), int(day[6:]))
    nx = hourly(stn, (d + timedelta(days=1)).strftime('%Y%m%d')) or hs
    ext = hs + [nx[0], nx[1]]
    t = minute / 60
    i = min(int(t), 24)
    f = t - i
    h = ext[i] * (1 - f) + ext[i + 1] * f
    slope = ext[min(i + 1, 25)] - ext[i]
    lo, hi = min(hs), max(hs)
    rel = (h - lo) / (hi - lo) if hi > lo else 0.5
    return rel, slope


def bucket(lv):
    if not lv:
        return None
    rel, slope = lv
    return (0 if rel < 1 / 3 else 1 if rel < 2 / 3 else 2) * 2 + (1 if slope > 0 else 0)


BUCKET_WORD = ['干潮ごろ（下げ潮）', '干潮ごろ（上げ潮）', '中くらい（下げ潮）', '中くらい（上げ潮）', '満潮ごろ（下げ潮）', '満潮ごろ（上げ潮）']


def load_sessions():
    out = {}
    for p in sorted(SESS.glob('*.json')):
        try:
            out.update(json.loads(p.read_text(encoding='utf-8')))
        except Exception:
            pass
    return out


def typical_deadlines():
    """{(場, 時間帯, R): 締切（分）}  data/archive の実際の締切の中央値"""
    acc = defaultdict(list)
    for p in sorted((ROOT / 'data' / 'archive').glob('2*.json')):
        try:
            d = json.loads(p.read_text(encoding='utf-8'))
        except Exception:
            continue
        for v in d.get('venues', []):
            if not v.get('open'):
                continue
            k = 'mn' if v.get('midnight') else 'n' if v.get('night') else 'm' if v.get('morning') else 'd'
            for r in v.get('races', []):
                if r.get('deadline') is not None:
                    acc[(v['id'], k, r['no'])].append(r['deadline'])
    return {k: statistics.median(x) for k, x in acc.items()}


def est_minute(typ, jcd, kind, r):
    m = typ.get((int(jcd), kind, int(r)))
    if m is not None:
        return m
    s, step = FALLBACK.get(kind, FALLBACK['d'])
    return s + (int(r) - 1) * step


def _z7():
    return [0] * 7


class TideTable:
    def __init__(self):
        self.tt = defaultdict(_z7)   # (場, 潮の6通り) → [レース数, コース別1着数×6]
        self.ta = defaultdict(_z7)   # 場の全体（潮位のある日）

    def add_day(self, day, hist, sess, typ):
        """hist の1日分（レース後）を足す。sess: {場: 時間帯}"""
        for v in hist['venues']:
            jcd = v['jcd']
            if jcd not in STATION:
                continue
            kind = (sess or {}).get(str(jcd), 'd')
            for r in v['races']:
                es = r['e']
                if len(es) != 6 or sorted(e[2] or 0 for e in es) != [1, 2, 3, 4, 5, 6]:
                    continue
                c = next((e[2] for e in es if e[4] == 1), None)
                if not c:
                    continue
                b = bucket(level(jcd, day, est_minute(typ, jcd, kind, r['r'])))
                if b is None:
                    continue
                a = self.ta[jcd]
                a[0] += 1
                a[c] += 1
                t = self.tt[(jcd, b)]
                t[0] += 1
                t[c] += 1

    def rates(self, jcd, b, c):
        a = self.ta[jcd]
        base = (a[c] + 1) / (a[0] + 6)
        if b is None or not a[0]:
            return base, base, 0
        t = self.tt[(jcd, b)]
        return base, (t[c] + base * K) / (t[0] + K), t[0]

    def feats(self, jcd, b, c):
        if b is None or not self.ta[jcd][0]:
            return [0.0]
        base, r, _ = self.rates(jcd, b, c)
        return [math.log(r / base)]


def build(until, since='20220101'):
    from samurai_state import hist_files
    sess, typ = load_sessions(), typical_deadlines()
    t = TideTable()
    for day, data in hist_files(date(int(since[:4]), int(since[4:6]), int(since[6:])),
                                date(int(until[:4]), int(until[4:6]), int(until[6:]))):
        t.add_day(day, data, sess.get(day), typ)
    return t
