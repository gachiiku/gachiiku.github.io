#!/usr/bin/env python3
"""開催の時間帯（デイ・ナイター・モーニング・ミッドナイト）を日ごとに保存する。
過去のレースの「だいたいの発走時刻」を出す（潮の満ち引きを合わせる）ために使う。

出典: 公式サイトの開催一覧 index?hd=YYYYMMDD
出力: data/session/YYYY.json  {日付: {場コード: "d" | "n" | "m" | "mn"}}

  python3 scripts/fetch_session.py                  # 保存済みの翌日〜今日
  python3 scripts/fetch_session.py --since 20220101 # 指定日〜今日で、まだ無い日を全部
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_today import parse_index, get as get_official  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'data' / 'session'


def kind(v):
    return 'mn' if v.get('midnight') else 'n' if v.get('night') else 'm' if v.get('morning') else 'd'


def load(y):
    try:
        return json.loads((OUT / f'{y}.json').read_text(encoding='utf-8'))
    except Exception:
        return {}


def save(y, d):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f'{y}.json').write_text(json.dumps(dict(sorted(d.items())), separators=(',', ':')), encoding='utf-8')


def one(d):
    try:
        vs = parse_index(get_official(f'index?hd={d.strftime("%Y%m%d")}'))
    except Exception as e:
        print(f'  {d} 失敗 {e}', flush=True)
        return d, None
    return d, {str(j): kind(v) for j, v in vs.items()}


def main():
    a = sys.argv[1:]
    today = (datetime.utcnow() + timedelta(hours=9)).date()
    if '--since' in a:
        s = a[a.index('--since') + 1]
        since = date(int(s[:4]), int(s[4:6]), int(s[6:]))
    else:
        have = [k for y in (today.year - 1, today.year) for k in load(y)]
        last = max(have) if have else '20220101'
        since = date(int(last[:4]), int(last[4:6]), int(last[6:])) + timedelta(days=1)
    ys, todo, d = {}, [], since
    while d <= today:
        y = ys.setdefault(d.year, load(d.year))
        if d.strftime('%Y%m%d') not in y:
            todo.append(d)
        d += timedelta(days=1)
    print(f'開催の時間帯: {len(todo)}日分', flush=True)
    n = 0
    with ThreadPoolExecutor(4) as ex:
        for d, out in ex.map(one, todo):
            if out:
                ys[d.year][d.strftime('%Y%m%d')] = out
                n += 1
                if n % 100 == 0:
                    for y, v in ys.items():
                        save(y, v)
                    print(f'  {d} まで {n}日', flush=True)
    for y, v in ys.items():
        save(y, v)
    print(f'開催の時間帯: {n}日分を保存', flush=True)


if __name__ == '__main__':
    main()
