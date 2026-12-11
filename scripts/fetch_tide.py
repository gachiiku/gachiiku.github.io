#!/usr/bin/env python3
"""潮の満ち引き（気象庁の潮位表・天文潮の推算値）を、海水・汽水の場の近くの検潮所ごとに保存する。

出典: 気象庁 潮位表 https://www.data.jma.go.jp/kaiyou/db/tide/suisan/
出力: data/tide/{検潮所}/{年}.txt（気象庁の配布形式のまま。1行1日・毎時の潮位cm×24 ＋ 満潮・干潮の時刻）

  python3 scripts/fetch_tide.py            # 今年と来年（無ければ）
  python3 scripts/fetch_tide.py 2022 2026  # 指定の年
"""
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'data' / 'tide'
URL = 'https://www.data.jma.go.jp/kaiyou/data/db/tide/suisan/txt/{y}/{s}.txt'
# 場コード → 一番近い検潮所（淡水の場は入れない）
STATION = {
    3: 'TK',   # 江戸川 → 東京
    4: 'TK',   # 平和島 → 東京
    6: 'MI',   # 浜名湖 → 舞阪
    7: 'G5',   # 蒲郡 → 形原
    8: 'ZD',   # 常滑 → 鬼崎
    9: 'G3',   # 津 → 四日市港
    10: 'ZG',  # 三国 → 三国
    14: 'KM',  # 鳴門 → 小松島
    15: 'TX',  # 丸亀 → 多度津
    16: 'MM',  # 児島 → 水島
    17: 'Q8',  # 宮島 → 広島
    18: 'QA',  # 徳山 → 徳山
    19: 'CF',  # 下関 → 長府
    20: 'N1',  # 若松 → 日明
    22: 'QF',  # 福岡 → 博多
    24: 'QD',  # 大村 → 佐世保
}


def fetch(stn, y):
    p = OUT / stn / f'{y}.txt'
    if p.exists() and p.stat().st_size > 10000:
        return 'have'
    req = urllib.request.Request(URL.format(y=y, s=stn), headers={'User-Agent': 'Mozilla/5.0 (compatible; gachiiku-data/1.0)'})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read()
    except Exception as e:
        return f'失敗 {e}'
    if len(body) < 10000:
        return f'短すぎる {len(body)}'
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(body)
    return 'ok'


def main():
    a = [int(x) for x in sys.argv[1:]]
    y0, y1 = (a[0], a[-1]) if a else (date.today().year, date.today().year + 1)
    for stn in sorted(set(STATION.values())):
        for y in range(y0, y1 + 1):
            print(stn, y, fetch(stn, y), flush=True)
            time.sleep(0.5)


if __name__ == '__main__':
    main()
