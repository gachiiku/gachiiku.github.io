#!/usr/bin/env python3
"""潮の満ち引き別の、場ごとのコース別1着率（出走表の「潮」カードで使う）。
出力: data/tide_stats.json  {場コード: {"stn": 検潮所, "all": [レース数, 1〜6コースの1着数], "b": [[同じ]×潮の6通り]}}
潮の6通り: 干潮ごろ・中くらい・満潮ごろ × 下げ潮・上げ潮（samurai_tide.BUCKET_WORD の順）
"""
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import samurai_tide as T  # noqa: E402
from fetch_tide import STATION  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def main():
    until = (datetime.utcnow() + timedelta(hours=9) - timedelta(days=1)).strftime('%Y%m%d')
    t = T.build(until)
    out = {str(j): {'stn': s, 'all': t.ta[j], 'b': [t.tt[(j, b)] for b in range(6)]} for j, s in STATION.items()}
    (ROOT / 'data' / 'tide_stats.json').write_text(json.dumps({'until': until, 'venues': out}, separators=(',', ':')), encoding='utf-8')
    print('潮の満ち引き別の1着率:', until, 'まで')


if __name__ == '__main__':
    main()
