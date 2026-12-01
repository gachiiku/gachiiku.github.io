#!/usr/bin/env python3
"""節間の得点率と、準優勝戦に乗れるかの目安を作る（data/series.json）。

元データ
  ・前日まで: data/hist/YYYY/YYYYMMDD.json.gz（公式の競走成績。全着順あり）
      無い日は data/archive/YYYYMMDD.json の result.full（結果ページから取った全着順）
  ・今日: data/today.json の result.full

ルール（多くの場で使われている標準の点数。場や大会で違うことがあるので「目安」）
  1着10 2着8 3着6 4着4 5着2 6着1、失格・転覆などは0点。欠場は回数に入れない。
  フライング・出遅れは賞典除外（準優に乗れない）。
  準優勝戦は最終日の前日、予選はそれより前の日の全レース。準優は3個レース＝18人。

  python3 scripts/series.py   # data/today.json から作る
"""
import gzip
import json
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'data' / 'series.json'
PTS = {1: 10, 2: 8, 3: 6, 4: 4, 5: 2, 6: 1}
SEATS = 18


def ymd(d):
    return d.strftime('%Y%m%d')


def period(v, today):
    """'11/27-12/2' → (初日, 最終日)"""
    try:
        a, b = v['period'].split('-')
        (am, ad), (bm, bd) = [map(int, x.split('/')) for x in (a, b)]
    except Exception:
        return None
    y = today.year
    start = date(y - (1 if am > today.month + 6 else 0), am, ad)
    end = date(start.year + (1 if bm < am else 0), bm, bd)
    return start, end


def code(x):
    """着順の表記をそろえる: 1〜6 / 'F' 'L' 'K' 'S'(失格・転覆など)"""
    if isinstance(x, int):
        return x
    s = str(x).strip().translate(str.maketrans('０１２３４５６ＦＬＫＳ', '0123456FLKS'))
    if s.isdigit():
        return int(s)
    if s[:1] in ('F', 'L', 'K'):
        return s[0]
    if s[:1] == '欠':
        return 'K'
    return 'S'


def hist_day(d, jcd):
    p = ROOT / 'data' / 'hist' / d.strftime('%Y') / f'{ymd(d)}.json.gz'
    try:
        data = json.load(gzip.open(p))
    except Exception:
        return None
    for v in data.get('venues', []):
        if v.get('jcd') == jcd:
            return [[(e[0], code(e[4])) for e in r['e']] for r in v['races']]
    return None


def archive_day(d, jcd):
    try:
        data = json.loads((ROOT / 'data' / 'archive' / f'{ymd(d)}.json').read_text(encoding='utf-8'))
    except Exception:
        return None
    for v in data.get('venues', []):
        if v['id'] == jcd:
            return races_full(v)
    return None


def races_full(v, need_all=True):
    out = []
    for r in v.get('races', []):
        full = (r.get('result') or {}).get('full')
        if not full:
            if (r.get('result') or {}).get('canceled'):
                continue
            if need_all:
                return None
            continue
        lane_no = {b['lane']: b['no'] for b in r['boats']}
        out.append([(lane_no[int(k)], code(c)) for k, c in full.items() if int(k) in lane_no])
    return out


def build(today_data):
    today = date(int(today_data['date'][:4]), int(today_data['date'][4:6]), int(today_data['date'][6:]))
    res = {'date': today_data['date'], 'venues': {}}
    for v in today_data['venues']:
        if not v.get('open') or not v.get('races'):
            continue
        pe = period(v, today)
        if not pe:
            continue
        start, end = pe
        ndays = (end - start).days + 1
        day = (today - start).days + 1
        junyu = ndays - 1  # 準優勝戦の日
        if ndays < 3 or day < 1:
            continue
        names = ' '.join(r['name'] for r in v['races'])
        if '準優進出' in names:
            continue  # 準優進出戦がある節は仕組みが違うので出さない
        jcd = v['id']
        # 前日までの予選
        tally = {}
        ok = True
        for i in range(min(day, junyu) - 1):
            d = start + timedelta(days=i)
            races = hist_day(d, jcd) or archive_day(d, jcd)
            if races is None:
                ok = False
                break
            for race in races:
                for no, c in race:
                    add(tally, no, c)
        if not ok:
            continue
        # 今日（予選の日なら、終わったレースの分を足す）
        rest = {}  # 登番 → 今日これから走る予選のレース番号
        if day < junyu:
            for r in v['races']:
                full = (r.get('result') or {}).get('full')
                if full:
                    lane_no = {b['lane']: b['no'] for b in r['boats']}
                    for k, c in full.items():
                        if int(k) in lane_no:
                            add(tally, lane_no[int(k)], code(c))
                elif not (r.get('result') or {}).get('canceled'):
                    if r.get('result'):
                        ok = False  # 結果は出たが全着順がまだ
                    for b in r['boats']:
                        rest.setdefault(b['no'], []).append(r['no'])
        if not ok or not tally:
            continue
        last = day == junyu - 1  # 予選最終日
        # 準優の日を過ぎたら、実際に準優勝戦に乗った選手で判定する
        semi = None
        if day >= junyu:
            jd = v if day == junyu else None
            if jd is None:
                try:
                    a = json.loads((ROOT / 'data' / 'archive' / f'{ymd(start + timedelta(days=junyu - 1))}.json').read_text(encoding='utf-8'))
                    jd = next((x for x in a['venues'] if x['id'] == jcd), None)
                except Exception:
                    jd = None
            if jd:
                semi = {b['no'] for r in jd.get('races', []) if '準優' in r['name'] for b in r['boats']} or None
        res['venues'][str(jcd)] = judge(tally, rest, day, junyu, last, semi)
    return res


def add(t, no, c):
    x = t.setdefault(no, {'p': 0, 'n': 0, 'out': False})
    if c == 'K':
        x['k'] = True
        return
    x['n'] += 1
    if isinstance(c, int):
        x['p'] += PTS.get(c, 0)
    elif c in ('F', 'L'):
        x['out'] = True


def judge(tally, rest, day, junyu, last, semi=None):
    """順位・当確/ボーダー/圏外・何着条件"""
    rate = lambda p, n: p / n if n else 0
    live = {no: x for no, x in tally.items() if not x['out'] and not (x.get('k') and no not in rest)}
    # 予選が全部終わる前提での最低・最高の得点率
    lo, hi, mid = {}, {}, {}
    for no, x in live.items():
        k = len(rest.get(no, []))
        lo[no] = rate(x['p'] + 1 * k, x['n'] + k)
        hi[no] = rate(x['p'] + 10 * k, x['n'] + k)
        # 残りは今の得点率くらいで走る（まだ走っていなければ5.5点）として見込む
        cur = rate(x['p'], x['n']) if x['n'] else 5.5
        mid[no] = rate(x['p'] + cur * k, x['n'] + k)
    order = sorted(live, key=lambda no: -rate(live[no]['p'], live[no]['n']))
    proj = sorted(mid.values(), reverse=True)
    border = proj[SEATS - 1] if len(proj) >= SEATS else 0
    los = sorted(lo.values(), reverse=True)
    out = {'day': day, 'junyu': junyu, 'last': last, 'done': day >= junyu,
           'border': round(border, 2), 'n': len(live), 'racers': {}}
    for no, x in tally.items():
        r = {'rate': round(rate(x['p'], x['n']), 2), 'p': x['p'], 'n': x['n']}
        if no not in live:
            r['st'] = 'out'
        else:
            r['rank'] = order.index(no) + 1
            k = len(rest.get(no, []))
            r['rest'] = rest.get(no, [])
            beat = sum(1 for o in live if o != no and hi[o] > lo[no])
            # 自分を除いた最低得点率の18番目より、最高でも下なら届かない
            others_lo = sorted((lo[o] for o in live if o != no), reverse=True)
            if day >= junyu:
                r['st'] = ('in' if no in semi else 'no') if semi else ('in' if r['rank'] <= SEATS else 'no')
            elif not last:
                r['st'] = 'border'  # 明日以降も予選があるので、当落はまだ決めない
            elif beat < SEATS:
                r['st'] = 'sure'
            elif len(others_lo) >= SEATS and hi[no] < others_lo[SEATS - 1]:
                r['st'] = 'no'
            else:
                r['st'] = 'border'
                if last and k:
                    # ボーダー見込みを超えるのに、残りで何点いるか
                    need = border * (x['n'] + k) - x['p']
                    r['need'] = round(need, 1)
        out['racers'][str(no)] = r
    return out


def main():
    data = json.loads((ROOT / 'data' / 'today.json').read_text(encoding='utf-8'))
    s = build(data)
    OUT.write_text(json.dumps(s, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(f'節間成績: {len(s["venues"])}場')


if __name__ == '__main__':
    sys.exit(main())
