#!/usr/bin/env python3
"""侍の「風・波」の材料。学習（samurai_train.py）と本番（samurai.py）で同じ計算を使う。

場ごとに、風向（8方位＋無風）×風速（0-2m / 3-4m / 5m以上）と、波高（0-3cm / 4-7cm / 8cm以上）で、
コース別の1着率を前日までの全レースで数えておき、「その日の風・波のとき、そのコースの1着率が
いつもより何倍か」を特徴にする（少ない条件はいつもの率に寄せる）。

2026/7/1〜12/8 の2.46万レース（学習に使っていない）で、
  1着の対数損失 1.1841 → 1.1828、本命の組12%以上のレースの回収率 87.3% → 87.7%
"""
import json
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WXDIR = ROOT / 'data' / 'wx'
NAMES = ['wx_w', 'wx_v', 'wspd_in', 'wave_in']
K = 80  # 少ない条件をいつもの率に寄せる強さ（レース数）
DIR8 = ['北', '北東', '東', '南東', '南', '南西', '西', '北西']
DIR16 = ['北', '北北東', '北東', '東北東', '東', '東南東', '南東', '南南東', '南', '南南西', '南西', '西南西', '西', '西北西', '北西', '北北西']


def spdb(s):
    return 0 if s <= 2 else 1 if s <= 4 else 2


def waveb(w):
    return 0 if w <= 3 else 1 if w <= 7 else 2


def dir8(name, speed):
    """出走表（16方位）を競走成績（8方位）にそろえる。風速0は無風"""
    if not speed:
        return '無風'
    if name in DIR8 or name == '無風':
        return name
    if name in DIR16:
        return DIR8[(DIR16.index(name) + 1) // 2 % 8]
    return name or '無風'


def load_all():
    out = {}
    for p in sorted(WXDIR.glob('*.json')):
        try:
            out.update(json.loads(p.read_text(encoding='utf-8')))
        except Exception:
            pass
    return out


def live(v):
    """出走表の場の水面気象 → [天候, 風向8, 風速, 波高]。無ければ None"""
    w = (v or {}).get('weather') or {}
    if w.get('wind') is None or w.get('wave') is None:
        return None
    s = int(round(w['wind']))
    return [w.get('weather') or '', dir8(w.get('windDir') or '', s), s, int(round(w['wave']))]


def _z7():
    return [0] * 7


class WxTable:
    def __init__(self):
        self.tw = defaultdict(_z7)   # (場, 風向, 風速帯) → [レース数, コース別1着数×6]
        self.tv = defaultdict(_z7)   # (場, 波高帯)
        self.ta = defaultdict(_z7)   # 場の全体
        self.last = None

    def add_day(self, day, hist, wxday):
        """hist の1日分（レース後）を足す。wxday: {場: {R: [天候, 風向, 風速, 波高]}}"""
        for v in hist['venues']:
            jcd = v['jcd']
            for r in v['races']:
                es = r['e']
                if len(es) != 6 or sorted(e[2] or 0 for e in es) != [1, 2, 3, 4, 5, 6]:
                    continue
                pos = {e[1]: e[4] for e in es}
                if any(isinstance(p, str) and p.startswith('K') for p in pos.values()):
                    continue
                c = next((e[2] for e in es if e[4] == 1), None)
                if not c:
                    continue
                a = self.ta[jcd]
                a[0] += 1
                a[c] += 1
                w = (wxday or {}).get(str(jcd), {}).get(str(r['r']))
                if w:
                    t = self.tw[(jcd, w[1], spdb(w[2]))]
                    t[0] += 1
                    t[c] += 1
                    t = self.tv[(jcd, waveb(w[3]))]
                    t[0] += 1
                    t[c] += 1
        self.last = day

    def rates(self, jcd, w, c):
        """(いつもの率, 風のときの率, 波のときの率, 風の条件のレース数)"""
        a = self.ta[jcd]
        b = (a[c] + 1) / (a[0] + 6)
        if not w:
            return b, b, b, 0
        t = self.tw[(jcd, w[1], spdb(w[2]))]
        rw = (t[c] + b * K) / (t[0] + K)
        t2 = self.tv[(jcd, waveb(w[3]))]
        rv = (t2[c] + b * K) / (t2[0] + K)
        return b, rw, rv, t[0]

    def feats(self, jcd, w, c):
        if not self.ta[jcd][0] or not w:
            return [0.0, 0.0, 0.0, 0.0]
        b, rw, rv, _ = self.rates(jcd, w, c)
        return [math.log(rw / b), math.log(rv / b), w[2] / 5 if c == 1 else 0.0, w[3] / 10 if c == 1 else 0.0]


def build(until, since='20220101'):
    """until（その日を含まない）までの全レースで表を作る"""
    from datetime import date
    from samurai_state import hist_files
    wx = load_all()
    t = WxTable()
    for day, data in hist_files(date(int(since[:4]), int(since[4:6]), int(since[6:])),
                                date(int(until[:4]), int(until[4:6]), int(until[6:]))):
        t.add_day(day, data, wx.get(day))
    return t
