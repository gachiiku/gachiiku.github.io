#!/usr/bin/env python3
"""ガチイク侍の収支（1レース5000円）を記録する → data/samurai/YYYYMMDD.json

侍の予想は js/ai.js の predict と同じ計算（ここで Python に写したもの）。
  強さ = log(コース別1着率) + 0.3×全国勝率の差 + 0.1×モーター2連率の差/10 + 0.6×展示タイムの差×10 + 0.6×平均STの差×10
  1着の確率 = ソフトマックス、3連単 = ハーヴィル式
コース別1着率は、そのレースの日の前日までの直近1年（data/hist）。コースは展示のコース（展示前なら枠番）。

買い方（1レース5000円・100円単位）
  確率の高い順に、1点の確率が MIN_P（5%）以上の組を買う（最大 MAX_PTS＝8点）。
  過去1564レース（11/22〜12/1）で試した7通りの買い方で、回収率が一番高かった（82.8%）。
  5000円を確率に比例して配り、100円単位に丸める（各組最低100円）。
  欠場した艇を含む組は返還。レース中止は買わない。

一度記録したレース（結果が出たもの）は作り直さない（あとで選手データが変わっても、その日の買い目は変えない）。

  python3 scripts/samurai.py            # data/today.json の日
  python3 scripts/samurai.py 20261130   # data/archive の日（作り直す）
  python3 scripts/samurai.py --bt 20261122 20261130   # 買い方の試算
"""
import gzip
import json
import math
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HIST = ROOT / 'data' / 'hist'
OUT = ROOT / 'data' / 'samurai'
BUDGET = 5000
UNIT = 100
MIN_P = 0.05
MAX_PTS = 8
PRI = [55, 14, 12, 10, 6, 3]
W = {'nat': 0.3, 'mot': 0.1, 'ex': 0.6, 'st': 0.6}


def d8(s):
    return date(int(s[:4]), int(s[4:6]), int(s[6:]))


def ymd(d):
    return d.strftime('%Y%m%d')


# ---------------------------------------------------------------- コース別1着率
def load_hist(since, until):
    """[since, until) の日の出走 → {日付: [(登番, コース, 着順)]}"""
    out = {}
    d = since
    while d < until:
        p = HIST / d.strftime('%Y') / f'{ymd(d)}.json.gz'
        if p.exists():
            day = json.load(gzip.open(p, 'rt', encoding='utf-8'))
            out[ymd(d)] = [(e[0], e[2], e[4]) for v in day['venues'] for r in v['races'] for e in r['e'] if e[2]]
        d += timedelta(days=1)
    return out


def c1y_for(hist, day):
    """day の前日までの直近1年: {登番: [[n, 1着数] × 6コース]}"""
    lo = ymd(d8(day) - timedelta(days=365))
    t = defaultdict(lambda: [[0, 0] for _ in range(6)])
    for dt, rows in hist.items():
        if lo <= dt < day:
            for no, c, pos in rows:
                if isinstance(pos, str) and pos.startswith('K'):
                    continue
                a = t[no][c - 1]
                a[0] += 1
                if pos == 1:
                    a[1] += 1
    return t


# ---------------------------------------------------------------- 侍の予想（js/ai.js と同じ）
def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def predict(boats, c1y):
    f = []
    for b in boats:
        c = b.get('exCourse') or b['lane']
        a = c1y.get(b['no'])
        n, w = a[c - 1] if a else (0, 0)
        r1 = w / n * 100 if n else PRI[c - 1]
        f.append({'lane': b['lane'], 'c': c, 'r1': (r1 * n + PRI[c - 1] * 15) / (n + 15),
                  'nat': b.get('nat'), 'mot': b.get('motor2'), 'ex': b.get('exTime') or None, 'st': b.get('st')})
    m = {k: mean([x[k] for x in f]) for k in ('nat', 'mot', 'ex', 'st')}
    has_ex = all(x['ex'] for x in f)
    for x in f:
        x['z'] = (math.log(max(x['r1'], 0.5))
                  + (W['nat'] * (x['nat'] - m['nat']) if x['nat'] is not None else 0)
                  + (W['mot'] * (x['mot'] - m['mot']) / 10 if x['mot'] is not None else 0)
                  + (W['ex'] * (m['ex'] - x['ex']) * 10 if has_ex else 0)
                  + (W['st'] * (m['st'] - x['st']) * 10 if x['st'] is not None else 0))
    e = [math.exp(x['z']) for x in f]
    tot = sum(e)
    for x, v in zip(f, e):
        x['p'] = v / tot
    tri = []
    for a in f:
        for b in f:
            for c in f:
                if a is b or b is c or a is c:
                    continue
                tri.append(((a['lane'], b['lane'], c['lane']), a['p'] * (b['p'] / (1 - a['p'])) * (c['p'] / (1 - a['p'] - b['p']))))
    tri.sort(key=lambda t: -t[1])
    return tri, has_ex


# ---------------------------------------------------------------- 買い方
def allocate(tri, min_p=MIN_P, max_pts=MAX_PTS, budget=BUDGET):
    pick = [t for t in tri if t[1] >= min_p][:max_pts] or tri[:1]
    pick = pick[:budget // UNIT]
    tot = sum(p for _, p in pick)
    units = budget // UNIT
    raw = [p / tot * units for _, p in pick]
    u = [max(1, int(x)) for x in raw]
    # 余りは端数の大きい組から1口ずつ
    order = sorted(range(len(pick)), key=lambda i: -(raw[i] - int(raw[i])))
    i = 0
    while sum(u) < units:
        u[order[i % len(order)]] += 1
        i += 1
    while sum(u) > units:
        j = max(range(len(u)), key=lambda k: u[k])
        u[j] -= 1
    return [(k, n * UNIT) for (k, _), n in zip(pick, u)]


def settle(bets, res, absent):
    """払戻（的中）と返還"""
    order = tuple(res['order'][:3])
    ret = refund = 0
    for k, yen in bets:
        if absent & set(k):
            refund += yen
        elif tuple(k) == order:
            ret += yen // 100 * res['payout']
    return ret, refund


def absent_lanes(res):
    full = res.get('full') or {}
    z = str.maketrans('０１２３４５６ＫＬＦＳ', '0123456KLFS')
    return {int(k) for k, c in full.items() if str(c).translate(z).strip()[:1] in ('K', '欠')}


# ---------------------------------------------------------------- 1日分
def build_day(data, hist, prev=None):
    day = data['date']
    c1y = c1y_for(hist, day)
    done = {(x['j'], x['r']): x for x in (prev or {}).get('races', []) if x.get('res')}
    races = []
    for v in data['venues']:
        if not v.get('open'):
            continue
        for r in v.get('races', []):
            res = r.get('result')
            if not res or res.get('canceled') or len(r['boats']) < 6:
                continue
            key = (v['id'], r['no'])
            if key in done:
                races.append(done[key])
                continue
            tri, has_ex = predict(r['boats'], c1y)
            bets = allocate(tri)
            ret, refund = settle(bets, res, absent_lanes(res))
            races.append({
                'j': v['id'], 'v': v['name'], 'r': r['no'], 'dl': r.get('deadline'), 'name': r['name'],
                'bets': [['-'.join(map(str, k)), y] for k, y in bets], 'ex': has_ex,
                'res': '-'.join(map(str, res['order'][:3])), 'pay': res['payout'],
                'ret': ret, 'refund': refund,
            })
    races.sort(key=lambda x: (x['dl'] or 0, x['j']))
    total_races = sum(1 for v in data['venues'] if v.get('open') for r in v.get('races', [])
                      if not (r.get('result') or {}).get('canceled'))
    bet = sum(BUDGET - x['refund'] for x in races)
    ret = sum(x['ret'] for x in races)
    return {
        'date': day, 'budget': BUDGET, 'rule': {'minP': MIN_P, 'maxPts': MAX_PTS},
        'races': races,
        'sum': {'n': len(races), 'all': total_races, 'hit': sum(1 for x in races if x['ret']),
                'bet': bet, 'ret': ret, 'diff': ret - bet, 'roi': round(ret / bet * 100, 1) if bet else 0,
                'best': max((x['ret'] for x in races), default=0)},
    }


def write(s):
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / f'{s["date"]}.json'
    p.write_text(json.dumps(s, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    days = sorted(x.stem for x in OUT.glob('2*.json'))
    idx = []
    for d in days:
        try:
            idx.append({'date': d, **json.loads((OUT / f'{d}.json').read_text(encoding='utf-8'))['sum']})
        except Exception:
            pass
    (OUT / 'index.json').write_text(json.dumps(idx, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')


def run(data, rebuild=False):
    day = data['date']
    p = OUT / f'{day}.json'
    prev = None
    if not rebuild and p.exists():
        prev = json.loads(p.read_text(encoding='utf-8'))
    hist = load_hist(d8(day) - timedelta(days=366), d8(day))
    s = build_day(data, hist, prev)
    write(s)
    return s


def backtest(a, b):
    days = []
    d = d8(a)
    while d <= d8(b):
        days.append(ymd(d))
        d += timedelta(days=1)
    hist = load_hist(d8(a) - timedelta(days=366), d8(b))
    rules = [(0.0, 5), (0.0, 10), (0.01, 30), (0.02, 20), (0.03, 15), (0.04, 10), (0.05, 8)]
    agg = {r: [0, 0, 0, 0] for r in rules}  # 賭け, 払戻, レース, 的中
    for day in days:
        try:
            data = json.loads((ROOT / 'data' / 'archive' / f'{day}.json').read_text(encoding='utf-8'))
        except Exception:
            continue
        c1y = c1y_for(hist, day)
        for v in data['venues']:
            for r in v.get('races', []):
                res = r.get('result')
                if not res or res.get('canceled') or len(r['boats']) < 6 or not res.get('payout'):
                    continue
                tri, _ = predict(r['boats'], c1y)
                for rule in rules:
                    if rule[0] == 0.0:
                        bets = [(k, BUDGET // rule[1] // UNIT * UNIT) for k, _ in tri[:rule[1]]]
                    else:
                        bets = allocate(tri, rule[0], rule[1])
                    ret, _ = settle(bets, res, set())
                    x = agg[rule]
                    x[0] += sum(y for _, y in bets)
                    x[1] += ret
                    x[2] += 1
                    x[3] += 1 if ret else 0
    for (mp, mx), (bet, ret, n, hit) in agg.items():
        name = f'上位{mx}点 均等' if mp == 0 else f'確率{mp * 100:.0f}%以上(最大{mx}点) 確率比例'
        print(f'{name:28s} レース{n} 的中{hit / n * 100:5.1f}% 回収率{ret / bet * 100:6.1f}% 収支{ret - bet:+,}円')


def main():
    args = [x for x in sys.argv[1:] if not x.startswith('--')]
    if '--bt' in sys.argv:
        return backtest(args[0], args[1])
    if args:
        data = json.loads((ROOT / 'data' / 'archive' / f'{args[0]}.json').read_text(encoding='utf-8'))
        s = run(data, rebuild=True)
    else:
        data = json.loads((ROOT / 'data' / 'today.json').read_text(encoding='utf-8'))
        s = run(data)
    x = s['sum']
    print(f'侍の収支 {s["date"]}: {x["n"]}R 的中{x["hit"]} 投資{x["bet"]:,} 払戻{x["ret"]:,} 収支{x["diff"]:+,}円')


if __name__ == '__main__':
    sys.exit(main())
