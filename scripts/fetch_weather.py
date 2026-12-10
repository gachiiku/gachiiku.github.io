#!/usr/bin/env python3
"""レースごとの水面気象（天候・風向・風速・波高）を公式の競走成績（K ファイル）から貯める。

侍の予想で「風と波でイン逃げ・まくりがどう変わるか」を学ぶための材料。
出力: data/wx/YYYY.json  {日付: {場コード: {レース番号: [天候, 風向(風が吹いてくる方角), 風速m, 波高cm]}}}

  python3 scripts/fetch_weather.py                  # 保存済みの翌日〜昨日
  python3 scripts/fetch_weather.py --since 20230101 # 指定日〜昨日で、まだ無い日を全部
"""
import json
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_history import download_k  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
WX = ROOT / 'data' / 'wx'
RACE = re.compile(r'^\s+(\d{1,2})R\s.*?H\d{3,4}m\s+(\S+)\s+風\s+(\S+)\s+(\d+)m\s+波\s+(\d+)cm')


def parse(txt):
    out, jcd = {}, None
    for line in txt.splitlines():
        m = re.match(r'^(\d\d)KBGN', line)
        if m:
            jcd = m.group(1).lstrip('0')
            continue
        m = RACE.match(line.replace('　', ' '))
        if m and jcd:
            r, w, d, s, wv = m.groups()
            out.setdefault(jcd, {}).setdefault(r, [w, d, int(s), int(wv)])
    return out


def load(year):
    p = WX / f'{year}.json'
    try:
        return json.loads(p.read_text(encoding='utf-8'))
    except Exception:
        return {}


def save(year, d):
    WX.mkdir(parents=True, exist_ok=True)
    (WX / f'{year}.json').write_text(json.dumps(dict(sorted(d.items())), ensure_ascii=False, separators=(',', ':')), encoding='utf-8')


def one(d):
    with tempfile.TemporaryDirectory() as t:
        try:
            txt = download_k(d, t)
        except Exception as e:
            print(f'  {d} 取得失敗 {e}', flush=True)
            return d, None
    return d, parse(txt) if txt else {}


def main():
    a = sys.argv[1:]
    yday = (datetime.utcnow() + timedelta(hours=9)).date() - timedelta(days=1)
    if '--since' in a:
        s = a[a.index('--since') + 1]
        since = date(int(s[:4]), int(s[4:6]), int(s[6:]))
    else:
        have = [k for y in (yday.year - 1, yday.year) for k in load(y)]
        last = max(have) if have else '20230101'
        since = date(int(last[:4]), int(last[4:6]), int(last[6:])) + timedelta(days=1)
    years = {}
    todo = []
    d = since
    while d <= yday:
        y = years.setdefault(d.year, load(d.year))
        if d.strftime('%Y%m%d') not in y:
            todo.append(d)
        d += timedelta(days=1)
    print(f'水面気象: {len(todo)}日分を取得', flush=True)
    n = 0
    with ThreadPoolExecutor(4) as ex:
        for d, out in ex.map(one, todo):
            if out is None:
                continue
            years[d.year][d.strftime('%Y%m%d')] = out
            n += 1
            if n % 50 == 0:
                for y, v in years.items():
                    save(y, v)
                print(f'  {d} まで {n}日', flush=True)
    for y, v in years.items():
        save(y, v)
    print(f'水面気象: {n}日分を保存', flush=True)


if __name__ == '__main__':
    main()
