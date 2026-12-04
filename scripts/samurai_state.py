#!/usr/bin/env python3
"""選手・モーター・場の「直近の成績」を、日を追って足し引きしながら持つ（侍v2の材料）。

  st = State(); for 日 in 日付順: st.expire(日); 特徴 = st.boat(...); st.add_day(その日の hist)
定義は build_stats.py の c1y / kimt にそろえる（欠場は数えない、STは0より大きいものだけ）。
"""
import gzip
import json
from collections import deque, defaultdict
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HIST = ROOT / 'data' / 'hist'
POINT = {1: 10, 2: 8, 3: 6, 4: 4, 5: 2, 6: 1}


def d8(s):
    return date(int(s[:4]), int(s[4:6]), int(s[6:]))


def ymd(d):
    return d.strftime('%Y%m%d')


def hist_files(since, until):
    """[since, until) の日の hist（日付順）"""
    d = since
    while d < until:
        p = HIST / d.strftime('%Y') / f'{ymd(d)}.json.gz'
        if p.exists():
            yield ymd(d), json.load(gzip.open(p, 'rt', encoding='utf-8'))
        d += timedelta(days=1)


def kim_hit(c, mine, wc, kim):
    if c == 1:
        return (mine and kim == '逃げ', not mine and kim == '差し', not mine and kim == 'まくり', not mine and kim == 'まくり差し')
    return (wc == 1 and kim == '逃げ', mine and kim == '差し', mine and kim == 'まくり', mine and kim == 'まくり差し')


def _rc():
    return [[0] * 10 for _ in range(6)]


def _rn():
    return [0, 0, 0.0, 0, 0]


def _two():
    return [0, 0]


def _vc():
    return [[0] * 4 for _ in range(6)]


class State:
    def __init__(self):
        # 選手×コース: [n, w1, w2, w3, ST合計, ST件数, 決まり手4]（直近365日）
        self.rc = defaultdict(_rc)
        # 選手: [点数合計, 件数, ST合計, ST件数, F回数]（直近182日）
        self.rn = defaultdict(_rn)
        # 選手×場: [点数合計, 件数]（直近365日）
        self.rl = defaultdict(_two)
        # モーター（場, 番号）: [件数, 2連対]（直近180日）
        self.mo = defaultdict(_two)
        # 場×コース: [n, w1, w2, w3]（直近365日）
        self.vc = defaultdict(_vc)
        self.q365 = deque()
        self.q182 = deque()
        self.q180 = deque()

    # ---- 期限切れを引く
    def expire(self, day):
        lo365, lo182, lo180 = ymd(d8(day) - timedelta(days=365)), ymd(d8(day) - timedelta(days=182)), ymd(d8(day) - timedelta(days=180))
        while self.q365 and self.q365[0][0] < lo365:
            _, no, jcd, c, v, pts = self.q365.popleft()
            a = self.rc[no][c - 1]
            for i, x in enumerate(v):
                a[i] -= x
            vv = self.vc[jcd][c - 1]
            for i in range(4):
                vv[i] -= v[i]
            if pts is not None:
                l = self.rl[(no, jcd)]
                l[0] -= pts
                l[1] -= 1
        while self.q182 and self.q182[0][0] < lo182:
            _, no, v = self.q182.popleft()
            a = self.rn[no]
            for i, x in enumerate(v):
                a[i] -= x
        while self.q180 and self.q180[0][0] < lo180:
            _, key, v = self.q180.popleft()
            a = self.mo[key]
            a[0] -= v[0]
            a[1] -= v[1]

    # ---- 1日分を足す
    def add_day(self, day, data):
        for v in data['venues']:
            jcd = v['jcd']
            for r in v['races']:
                wc = next((e[2] for e in r['e'] if e[4] == 1), None)
                kim = r.get('kim')
                for e in r['e']:
                    no, lane, c, st, pos = e[0], e[1], e[2], e[3], e[4]
                    mno = e[5] if len(e) > 5 else None
                    if isinstance(pos, str) and pos.startswith('K'):
                        continue
                    ip = pos if isinstance(pos, int) else None
                    stok = st is not None and st > 0
                    pts = POINT.get(ip, 0)
                    if c:
                        h = kim_hit(c, ip == 1, wc, kim)
                        vals = [1, ip == 1, ip == 2, ip == 3, st if stok else 0.0, 1 if stok else 0] + [1 if x else 0 for x in h]
                        a = self.rc[no][c - 1]
                        for i, x in enumerate(vals):
                            a[i] += x
                        vv = self.vc[jcd][c - 1]
                        for i in range(4):
                            vv[i] += vals[i]
                        l = self.rl[(no, jcd)]
                        l[0] += pts
                        l[1] += 1
                        self.q365.append((day, no, jcd, c, vals, pts))
                    isf = isinstance(pos, str) and pos.startswith('F')
                    nv = [pts, 1, st if stok else 0.0, 1 if stok else 0, 1 if isf else 0]
                    a = self.rn[no]
                    for i, x in enumerate(nv):
                        a[i] += x
                    self.q182.append((day, no, nv))
                    if mno:
                        mv = [1, 1 if ip in (1, 2) else 0]
                        m = self.mo[(jcd, mno)]
                        m[0] += mv[0]
                        m[1] += mv[1]
                        self.q180.append((day, (jcd, mno), mv))

    # ---- 材料を取り出す
    def course_stats(self, no, c):
        a = self.rc[no][c - 1] if no in self.rc else [0] * 10
        n = a[0]
        return {'n': n, 'w1': a[1], 'w2': a[2], 'w3': a[3],
                'st': a[4] / a[5] if a[5] else None, 'stn': a[5],
                'kim': [n] + [a[6 + i] / n * 100 if n else 0.0 for i in range(4)]}

    def nat(self, no):
        a = self.rn.get(no)
        return a[0] / a[1] if a and a[1] >= 10 else None

    def avg_st(self, no):
        a = self.rn.get(no)
        return a[2] / a[3] if a and a[3] else None

    def fl(self, no):
        a = self.rn.get(no)
        return bool(a and a[4] > 0)

    def local(self, no, jcd):
        a = self.rl.get((no, jcd))
        return a[0] / a[1] if a and a[1] >= 6 else None

    def motor(self, jcd, mno):
        a = self.mo.get((jcd, mno))
        return a[1] / a[0] * 100 if a and a[0] >= 10 else None

    def venue(self, jcd):
        vv = self.vc.get(jcd)
        if not vv or vv[0][0] < 300:
            return {}
        out = {}
        for k, i in (('p1', 1), ('p2', 2), ('p3', 3)):
            out[k] = [max(x[i] / x[0], 0.005) if x[0] else 0.01 for x in vv]
        return out
