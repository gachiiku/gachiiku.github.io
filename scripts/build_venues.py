#!/usr/bin/env python3
"""24場の分析ページ（v/<場番号>.html）を、直近1年の競走成績（data/hist）から作る。

  ・コース別の1着率・2連対率（全国平均との差と、24場の中の順位）
  ・1着の決まり手の内訳（逃げ・差し・まくり・まくり差し…）
  ・レースの時間帯（前半・中盤・後半）ごとのイン逃げ率
  ・展示タイム1位の艇の1着率
  ・コース別の平均ST
  ・当地で成績のいい選手
  ・風（追い風・向かい風×強さ）と波の高さ別のイン逃げ率（data/wx）
  ・潮の満ち引き別のイン逃げ率（海水・汽水の場、data/tide_stats.json）
  ・ガチイク侍のこの場での成績（data/samurai）
  ・今日の開催（data/today.json を読んで表示）、よくある質問（構造化データつき）
  ・GACHIIKUの見立て（データから組み立てる解説文）

  python3 scripts/build_venues.py _site
"""
import gzip
import html
import json
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HIST = ROOT / 'data' / 'hist'
BASE = 'https://gachiikuboat.com/'
VEN = {1: '桐生', 2: '戸田', 3: '江戸川', 4: '平和島', 5: '多摩川', 6: '浜名湖', 7: '蒲郡', 8: '常滑', 9: '津', 10: '三国',
       11: 'びわこ', 12: '住之江', 13: '尼崎', 14: '鳴門', 15: '丸亀', 16: '児島', 17: '宮島', 18: '徳山', 19: '下関',
       20: '若松', 21: '芦屋', 22: '福岡', 23: '唐津', 24: '大村'}
KIM = ['逃げ', '差し', 'まくり', 'まくり差し', '抜き', '恵まれ']
POINT = {1: 10, 2: 8, 3: 6, 4: 4, 5: 2, 6: 1}
# コース図の上での北の向き（公式の is-direction から。場ごとに固定）。風向（どこから吹くか）を追い風・向かい風に直すのに使う
NORTH = {1: 292.5, 2: 337.5, 3: 67.5, 4: 90.0, 5: 180.0, 6: 270.0, 7: 225.0, 8: 180.0, 9: 157.5, 10: 292.5, 11: 270.0, 12: 270.0,
         13: 202.5, 14: 315.0, 15: 135.0, 16: 270.0, 17: 225.0, 18: 135.0, 19: 225.0, 20: 202.5, 21: 0.0, 22: 22.5, 23: 247.5, 24: 45.0}
D8 = {'北': 0, '北東': 45, '東': 90, '南東': 135, '南': 180, '南西': 225, '西': 270, '北西': 315}
WIND_KEYS = ['無風', '追い風 1〜3m', '追い風 4m以上', '向かい風 1〜3m', '向かい風 4m以上', '横風 1〜3m', '横風 4m以上']
WAVE_KEYS = ['〜3cm', '4〜7cm', '8cm以上']
TIDE_WORD = ['干潮ごろ・下げ潮', '干潮ごろ・上げ潮', '中くらい・下げ潮', '中くらい・上げ潮', '満潮ごろ・下げ潮', '満潮ごろ・上げ潮']


def wind_key(jcd, wx):
    """[天候, 風向, 風速, 波高] → 風の区分"""
    if not wx or wx[2] is None:
        return None
    if wx[2] == 0 or wx[1] not in D8:
        return '無風'
    ts = (NORTH[jcd] + D8[wx[1]] + 180) % 360   # コース図の上で風が吹いていく向き
    r = (ts - 90) % 360
    df = min(r, 360 - r)
    rel = '追い風' if df <= 45 else '向かい風' if df >= 135 else '横風'
    return f'{rel} {"1〜3m" if wx[2] <= 3 else "4m以上"}'


def wave_key(wx):
    if not wx or wx[3] is None:
        return None
    return WAVE_KEYS[0 if wx[3] <= 3 else 1 if wx[3] <= 7 else 2]


def load_wx():
    W = {}
    for f in sorted((ROOT / 'data' / 'wx').glob('*.json')):
        try:
            W.update(json.loads(f.read_text(encoding='utf-8')))
        except Exception:
            pass
    return W


def samurai_stats():
    """ガチイク侍のこの場での成績 {場: {...}}（data/samurai の全日）"""
    S = defaultdict(lambda: {'n': 0, 'hon': 0, 'pl': 0, 'hit': 0, 'bet': 0, 'ret': 0})
    days = []
    for f in sorted((ROOT / 'data' / 'samurai').glob('2*.json')):
        try:
            d = json.loads(f.read_text(encoding='utf-8'))
        except Exception:
            continue
        days.append(f.name[:8])
        for x in d.get('races', []):
            res = x.get('res')
            if not res or not x.get('c'):
                continue
            a = S[x['j']]
            a['n'] += 1
            a['hon'] += int(res.split('-')[0]) == x['c'][0]
            if x.get('bets'):
                spent = sum(b[1] for b in x['bets']) - (x.get('refund') or 0)
                if spent > 0:
                    a['pl'] += 1
                    a['bet'] += spent
                    a['ret'] += x.get('ret') or 0
                    a['hit'] += (x.get('ret') or 0) > 0
    return S, (days[0], days[-1]) if days else None


def tide_stats():
    try:
        return json.loads((ROOT / 'data' / 'tide_stats.json').read_text(encoding='utf-8')).get('venues', {})
    except Exception:
        return {}
e = lambda t: html.escape(str(t))  # noqa: E731


def collect():
    files = sorted(HIST.glob('*/*.json.gz'))
    if not files:
        return None, None
    last = files[-1].name[:8]
    lo = (date(int(last[:4]), int(last[4:6]), int(last[6:])) - timedelta(days=365)).strftime('%Y%m%d')
    V = defaultdict(lambda: {'races': 0, 'c': [[0, 0, 0, 0, 0.0, 0] for _ in range(6)], 'kim': defaultdict(int),
                             'part': [[0, 0] for _ in range(3)], 'ex1': [0, 0], 'rac': defaultdict(lambda: [0, 0, 0]),
                             'wd': defaultdict(lambda: [0, 0]), 'wv': defaultdict(lambda: [0, 0])})
    names = {}
    W = load_wx()
    for f in files:
        d = f.name[:8]
        if d < lo:
            continue
        day = json.load(gzip.open(f, 'rt', encoding='utf-8'))
        for v in day['venues']:
            x = V[v['jcd']]
            for r in v['races']:
                es = [e_ for e_ in r['e'] if e_[2]]
                if len(es) < 6:
                    continue
                x['races'] += 1
                win = next((e_ for e_ in es if e_[4] == 1), None)
                if win and r.get('kim'):
                    x['kim'][r['kim']] += 1
                part = 0 if r['r'] <= 4 else 1 if r['r'] <= 8 else 2
                x['part'][part][0] += 1
                x['part'][part][1] += 1 if win and win[2] == 1 else 0
                wx = W.get(d, {}).get(str(v['jcd']), {}).get(str(r['r']))
                for key, box in ((wind_key(v['jcd'], wx), x['wd']), (wave_key(wx), x['wv'])):
                    if key:
                        box[key][0] += 1
                        box[key][1] += 1 if win and win[2] == 1 else 0
                exs = [e_ for e_ in es if len(e_) > 7 and e_[7]]
                if len(exs) == 6 and win:
                    best = min(e_[7] for e_ in exs)
                    tops = [e_ for e_ in exs if e_[7] == best]
                    if len(tops) == 1:
                        x['ex1'][0] += 1
                        x['ex1'][1] += 1 if tops[0] is win else 0
                for e_ in es:
                    no, c, st, pos = e_[0], e_[2], e_[3], e_[4]
                    if isinstance(pos, str) and pos.startswith('K'):
                        continue
                    a = x['c'][c - 1]
                    a[0] += 1
                    a[1] += pos == 1
                    a[2] += pos in (1, 2)
                    a[3] += pos in (1, 2, 3)
                    if st is not None and st > 0:
                        a[4] += st
                        a[5] += 1
                    rr = x['rac'][no]
                    rr[0] += 1
                    rr[1] += POINT.get(pos, 0) if isinstance(pos, int) else 0
                    rr[2] += pos == 1
    return V, (lo, last)


def rate(a, b):
    return a / b * 100 if b else 0.0


def build(out, racers, css_v="1"):
    V, span = collect()
    if not V:
        return []
    nat = [[0, 0, 0] for _ in range(6)]
    for x in V.values():
        for i, a in enumerate(x['c']):
            nat[i][0] += a[0]
            nat[i][1] += a[1]
            nat[i][2] += a[2]
    natr1 = [rate(a[1], a[0]) for a in nat]
    natr2 = [rate(a[2], a[0]) for a in nat]
    in1 = {j: rate(x['c'][0][1], x['c'][0][0]) for j, x in V.items()}
    rank_in = {j: i + 1 for i, j in enumerate(sorted(in1, key=lambda j: -in1[j]))}
    out.joinpath('v').mkdir(parents=True, exist_ok=True)
    SAM, sam_span = samurai_stats()
    TID = tide_stats()
    urls = []
    cards = []
    for j in sorted(V):
        x = V[j]
        if x['races'] < 300:
            continue
        name = VEN[j]
        c = x['c']
        r1 = [rate(a[1], a[0]) for a in c]
        r2 = [rate(a[2], a[0]) for a in c]
        r3 = [rate(a[3], a[0]) for a in c]
        st = [a[4] / a[5] if a[5] else None for a in c]
        kt = sum(x['kim'].values()) or 1
        kim = [(k, rate(x['kim'].get(k, 0), kt)) for k in KIM]
        parts = [rate(p[1], p[0]) for p in x['part']]
        ex1 = rate(x['ex1'][1], x['ex1'][0])
        # 当地の上位選手（20走以上、平均点の高い順）
        top = sorted(((v[1] / v[0], no, v) for no, v in x['rac'].items() if v[0] >= 20), reverse=True)[:10]
        # ---- 見立て（文章）
        t = []
        d1 = r1[0] - natr1[0]
        t.append(f'{name}の直近1年（{x["races"]:,}レース）の1コース1着率は{r1[0]:.1f}%で、全国平均（{natr1[0]:.1f}%）より'
                 f'{abs(d1):.1f}ポイント{"高く" if d1 >= 0 else "低く"}、24場の中で{rank_in[j]}番目にインが強い場です。')
        if rank_in[j] <= 6:
            t.append('1号艇の信頼度が高く、舟券は1着固定から2・3着の相手選びで勝負するのが基本になります。')
        elif rank_in[j] >= 19:
            t.append('インが崩れやすい場なので、1号艇を頭で決め打ちせず、2〜4コースの攻めからの舟券も厚めに考えたいところです。')
        out_best = max(range(1, 6), key=lambda i: r1[i] - natr1[i])
        dd = r1[out_best] - natr1[out_best]
        if dd > 0.5:
            t.append(f'2〜6コースの中では{out_best + 1}コースが全国平均より{dd:.1f}ポイント多く勝っており（1着率{r1[out_best]:.1f}%）、この場の狙い目のコースです。')
        k2 = sorted(kim[1:], key=lambda k: -k[1])[0]
        t.append(f'逃げ以外の決まり手では「{k2[0]}」が{k2[1]:.1f}%と一番多く、')
        t.append({'差し': '2コースの差しが決まりやすい水面です。', 'まくり': 'スタートから攻めるまくりが届きやすい水面です。',
                  'まくり差し': '3・4コースからのまくり差しが入りやすい水面です。'}.get(k2[0], 'ターンの展開で着順が動きやすい水面です。'))
        if max(parts) - min(parts) >= 3:
            hi = ['前半（1〜4R）', '中盤（5〜8R）', '後半（9〜12R）'][parts.index(max(parts))]
            t.append(f'時間帯ではイン逃げ率が{hi}に高く（{max(parts):.1f}%）、レース番組や水面の変化で傾向が変わります。')
        t.append(f'展示タイム1位の艇の1着率は{ex1:.1f}%。{"展示の伸びがそのまま結果に出やすく、展示タイムは重視したい場です。" if ex1 >= 30 else "展示タイムだけでは決まりにくく、コースとスタートの比重が大きい場です。"}')
        # ---- 風・波・潮
        base1 = r1[0]
        wrows, wbest = [], None
        for k in WIND_KEYS:
            n_, w_ = x['wd'].get(k, [0, 0])
            if n_ >= 80:
                rr = rate(w_, n_)
                wrows.append((k, n_, rr))
                if k != '無風' and (wbest is None or abs(rr - base1) > abs(wbest[2] - base1)):
                    wbest = (k, n_, rr)
        vrows = [(k, x['wv'][k][0], rate(x['wv'][k][1], x['wv'][k][0])) for k in WAVE_KEYS if x['wv'].get(k, [0])[0] >= 80]
        tv = TID.get(str(j))
        trows = []
        if tv and tv['all'][0]:
            tbase = rate(tv['all'][1], tv['all'][0])
            trows = [(TIDE_WORD[b], tv['b'][b][0], rate(tv['b'][b][1], tv['b'][b][0])) for b in range(6) if tv['b'][b][0] >= 300]
        if wbest and abs(wbest[2] - base1) >= 3:
            t.append(f'風では「{wbest[0]}」のときのイン逃げ率が{wbest[2]:.1f}%と、ふだんより{abs(wbest[2] - base1):.1f}ポイント{"高く" if wbest[2] > base1 else "低く"}なります。')
        tmax = max(trows, key=lambda q: q[2]) if trows else None
        tmin = min(trows, key=lambda q: q[2]) if trows else None
        if tmax and tmax[2] - tmin[2] >= 4:
            t.append(f'潮の満ち引きでも差が出て（2022年以降）、{tmax[0]}は1コース1着率{tmax[2]:.1f}%、{tmin[0]}は{tmin[2]:.1f}%です。')
        sm = SAM.get(j)
        # ---- よくある質問
        faq = [(f'{name}競艇場はインが強いですか？',
                f'直近1年の{name}の1コース1着率は{r1[0]:.1f}%で、全国平均（{natr1[0]:.1f}%）より{abs(d1):.1f}ポイント{"高く" if d1 >= 0 else "低く"}、24場の中で{rank_in[j]}番目です。'),
               (f'{name}で1コース以外に狙い目のコースは？',
                f'2〜6コースでは{out_best + 1}コースの1着率が{r1[out_best]:.1f}%で、全国平均との差が一番大きいコースです（{dd:+.1f}ポイント）。逃げ以外の決まり手は「{k2[0]}」が{k2[1]:.1f}%で最多です。')]
        if wbest:
            faq.append((f'{name}は風の影響を受けますか？',
                        f'{name}の1コース1着率はふだん{base1:.1f}%ですが、「{wbest[0]}」のときは{wbest[2]:.1f}%（{wbest[1]:,}レース）です。' + ''.join(f'{k}は{q:.1f}%、' for k, _, q in wrows if k in ('無風', '追い風 4m以上', '向かい風 4m以上') and k != wbest[0]).rstrip('、') + '。'))
        if tmax:
            faq.append((f'{name}は潮の満ち引きで傾向が変わりますか？',
                        f'気象庁の潮位表の推算値と結果を合わせると、{name}の1コース1着率は{tmax[0]}で{tmax[2]:.1f}%、{tmin[0]}で{tmin[2]:.1f}%です（2022年以降）。'))
        faq.append((f'{name}では展示タイムは当てになりますか？',
                    f'{name}で展示タイム1位の艇の1着率は{ex1:.1f}%です（{x["ex1"][0]:,}レース）。'))
        ld = {'@context': 'https://schema.org', '@graph': [
            {'@type': 'BreadcrumbList', 'itemListElement': [
                {'@type': 'ListItem', 'position': 1, 'name': 'トップ', 'item': BASE},
                {'@type': 'ListItem', 'position': 2, 'name': '場の傾向', 'item': f'{BASE}v/index.html'},
                {'@type': 'ListItem', 'position': 3, 'name': f'{name}競艇場の傾向', 'item': f'{BASE}v/{j}.html'}]},
            {'@type': 'FAQPage', 'mainEntity': [{'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a_}} for q, a_ in faq]}]}
        ldj = json.dumps(ld, ensure_ascii=False).replace('</', '<\\/')

        def rtbl(rows_, head, b0=None):
            b0 = base1 if b0 is None else b0
            return (f'<div class="rp-tbl-wrap"><table class="rp-tbl sp-tbl vp-tbl vp-tbl--c"><thead><tr><th>{head}</th><th>レース</th><th>1コース1着率</th><th>ふだんとの差</th></tr></thead><tbody>'
                    + ''.join(f'<tr><th>{k}</th><td>{n_:,}</td><td><b>{q:.1f}%</b></td><td class="{"is-up" if q - b0 >= 2 else "is-down" if q - b0 <= -2 else ""}">{q - b0:+.1f}</td></tr>' for k, n_, q in rows_)
                    + '</tbody></table></div>')
        wsec = (f'<section class="card sp-sec"><h2 class="card__h">風と波で変わるイン逃げ率 <small>直近1年・{name}のふだんは{base1:.1f}%</small></h2>'
                + (rtbl(wrows, '風') if wrows else '') + (rtbl(vrows, '波の高さ') if vrows else '')
                + '<p class="sp-ana__note">風はスタートの向き（1マークへ向かう方向）に対して。風速・波高は公式の競走成績の記録です。</p></section>') if wrows else ''
        tsec = ''
        if trows:
            tbl = rtbl(trows, '潮', tbase)
            tsec = (f'<section class="card sp-sec"><h2 class="card__h">潮の満ち引きで変わるイン逃げ率 <small>2022年〜・{name}のふだんは{tbase:.1f}%</small></h2>{tbl}'
                    f'<p class="sp-ana__note">締切時刻の潮位を、気象庁の潮位表（推算値）の近くの検潮所から求めて分けています。出走表の「潮」カードで、そのレースの潮が見られます。</p></section>')
        ssec = ''
        if sm and sm['n'] >= 10 and sam_span:
            a0, a1 = sam_span
            ssec = (f'<section class="card sp-sec"><h2 class="card__h">ガチイク侍の{name}での成績 <small>{int(a0[4:6])}/{int(a0[6:])}〜{int(a1[4:6])}/{int(a1[6:])}</small></h2>'
                    f'<ul class="vp-parts"><li><span>予想したレース</span><b>{sm["n"]}R</b></li><li><span>本命が1着</span><b>{rate(sm["hon"], sm["n"]):.1f}%</b></li>'
                    + (f'<li><span>3連単を買ったレース</span><b>{sm["pl"]}R（的中{sm["hit"]}）</b></li><li><span>回収率</span><b>{rate(sm["ret"], sm["bet"]):.1f}%</b></li>' if sm['pl'] else '')
                    + '</ul><p class="sp-ana__note">AI予想「ガチイク侍」の買い目と結果は<a href="../samurai.html">侍の収支</a>で毎日すべて公開しています。</p></section>')
        fsec = ('<section class="card sp-sec vp-faq"><h2 class="card__h">よくある質問</h2>'
                + ''.join(f'<details><summary>{e(q)}</summary><p>{e(a_)}</p></details>' for q, a_ in faq) + '</section>')
        today = (f'<section class="card sp-sec vp-today" id="vp-today" hidden></section>'
                 f'<script>fetch("../data/today.json",{{cache:"no-store"}}).then(r=>r.json()).then(t=>{{const v=t.venues.find(x=>x.id==={j}&&x.open);if(!v)return;'
                 f'const n=v.races.find(r=>!r.result);const hm=m=>Math.floor(m/60)+":"+String(m%60).padStart(2,"0");const el=document.getElementById("vp-today");'
                 f'const d=t.date;el.innerHTML=`<h2 class="card__h">今日の{name} <small>${{+d.slice(4,6)}}/${{+d.slice(6)}}・${{v.day||""}}</small></h2><p class="vp-today__t">${{v.title}}</p>`'
                 f'+(n?`<a class="sp-cta" href="../race.html?j={j}&r=${{n.no}}">次は${{n.no}}R（締切${{hm(n.deadline)}}）の出走表を見る →</a>`:`<a class="sp-cta" href="../race.html?j={j}">今日の結果を見る →</a>`);el.hidden=false}}).catch(()=>{{}})</script>')
        # ---- HTML
        rows = ''.join(f'<tr><th><span class="ln ln-{i + 1}">{i + 1}</span></th><td>{c[i][0]:,}</td><td><b>{r1[i]:.1f}%</b><small>{r1[i] - natr1[i]:+.1f}</small></td>'
                       f'<td>{r2[i]:.1f}%<small>{r2[i] - natr2[i]:+.1f}</small></td><td>{r3[i]:.1f}%</td><td>{"" if st[i] is None else f"{st[i]:.2f}"}</td></tr>' for i in range(6))
        krow = ''.join(f'<li><span>{k}</span><i style="width:{v:.1f}%"></i><b>{v:.1f}%</b></li>' for k, v in kim)
        prow = ''.join(f'<li><span>{l}</span><b>{v:.1f}%</b></li>' for l, v in zip(['前半 1〜4R', '中盤 5〜8R', '後半 9〜12R'], parts))
        trow = ''.join(f'<li><a href="../r/{no}.html">{e(racers.get(no, no))}</a><small>{v[0]}走・1着{v[2]}回・平均{p:.2f}点</small></li>' for p, no, v in top)
        title = f'{name}競艇の傾向と予想データ（イン逃げ率・風・{"潮・" if trows else ""}強い選手）｜GACHIIKU'
        desc = (f'ボートレース{name}の予想に使えるデータ。直近1年の1コース1着率{r1[0]:.1f}%（全国{rank_in[j]}位）、決まり手、'
                f'風{"・潮の満ち引き" if trows else ""}でのイン逃げ率の変化、当地で強い選手、AI予想の成績をGACHIIKUが独自に集計。')
        url = f'{BASE}v/{j}.html'
        others = ''.join(f'<a href="{k}.html" class="{"is-on" if k == j else ""}">{VEN[k]}</a>' for k in sorted(V) if V[k]['races'] >= 300)
        page = f'''<!doctype html>
<html lang="ja">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <meta name="theme-color" content="#12305f">
  <title>{e(title)}</title>
  <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-4046510253561094" crossorigin="anonymous"></script>
  <meta name="description" content="{e(desc)}">
  <link rel="canonical" href="{url}">
  <link rel="icon" href="../favicon.svg" type="image/svg+xml">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Oswald:wght@500;600&family=Noto+Sans+JP:wght@400;500;700;900&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="../css/style.css?v={css_v}">
  <meta property="og:title" content="{e(title)}">
  <meta property="og:description" content="{e(desc)}">
  <meta property="og:url" content="{url}">
  <meta property="og:image" content="{BASE}ogp.png">
  <script type="application/ld+json">{ldj}</script>
</head>
<body>
  <header class="hdr"><div class="hdr__inner">
    <a class="logo" href="../index.html" aria-label="GACHIIKU トップ"><span class="logo__mark">G</span><span class="logo__txt">GACHIIKU<small>ボートレース データ</small></span></a>
    <nav class="nav" aria-label="メイン"><a href="../index.html#venues">出走表</a><a href="index.html" class="is-active">場の傾向</a><a href="../guide/index.html">読み物</a><a href="../players.html">選手</a></nav>
  </div></header>
  <main class="sp vp">
    <nav class="sp-crumb" aria-label="パンくず"><a href="../index.html">トップ</a> › <a href="index.html">場の傾向</a> › {name}</nav>
    <h1 class="sp-h1">{name}競艇場の傾向と予想データ<small>直近1年 {span[0][:4]}/{int(span[0][4:6])}/{int(span[0][6:])}〜{span[1][:4]}/{int(span[1][4:6])}/{int(span[1][6:])}・{x["races"]:,}レース</small></h1>
    <section class="card sp-sec sp-ana"><h2 class="card__h">GACHIIKUの見立て：{name}はどんな場？</h2><p>{"".join(t)}</p>
      <p class="sp-ana__note">公式の競走成績をGACHIIKUが独自に集計・分析した内容です。数字は日々の結果で更新されます。</p></section>
    {today}
    <section class="card sp-sec"><h2 class="card__h">コース別の成績 <small>小さい数字は全国平均との差（ポイント）</small></h2>
      <div class="rp-tbl-wrap"><table class="rp-tbl sp-tbl vp-tbl"><thead><tr><th>コース</th><th>出走</th><th>1着率</th><th>2連対率</th><th>3連対率</th><th>平均ST</th></tr></thead><tbody>{rows}</tbody></table></div></section>
    <section class="card sp-sec"><h2 class="card__h">1着の決まり手</h2><ul class="vp-bars">{krow}</ul></section>
    <section class="card sp-sec"><h2 class="card__h">時間帯別のイン逃げ率 <small>1コースの1着率</small></h2><ul class="vp-parts">{prow}</ul>
      <p class="sp-ana__note">展示タイム1位の艇の1着率：{ex1:.1f}%（{x["ex1"][0]:,}レース）</p></section>
    {wsec}
    {tsec}
    {ssec}
    {f'<section class="card sp-sec"><h2 class="card__h">{name}で成績のいい選手 <small>直近1年・20走以上・1走あたりの平均点（1着10点〜6着1点）</small></h2><ul class="vp-top">{trow}</ul></section>' if trow else ''}
    {fsec}
    <a class="sp-cta" href="../race.html?j={j}">{name}の今日の出走表を見る →</a>
    <section class="card sp-sec"><h2 class="card__h">ほかの場の傾向</h2><div class="sp-peers">{others}</div></section>
  </main>
  <footer class="ftr"><div class="ftr__inner">
    <div class="logo"><span class="logo__mark">G</span><span class="logo__txt">GACHIIKU<small>ボートレース データ</small></span></div>
    <nav class="ftr__nav"><a href="../index.html">出走表</a><a href="index.html">場の傾向</a><a href="../guide/index.html">読み物</a><a href="../players.html">選手</a><a href="../terms.html#terms">利用規約</a><a href="../terms.html#privacy">プライバシーポリシー</a><a href="../terms.html#contact">お問い合わせ</a></nav>
    <p class="ftr__note">※ GACHIIKUは非公式のファンサイトです。成績データの出典：BOAT RACE オフィシャルウェブサイト（独自に集計）。舟券の購入は20歳になってから。</p>
  </div></footer>
</body>
</html>
'''
        out.joinpath('v', f'{j}.html').write_text(page, encoding='utf-8')
        urls.append(url)
        cards.append((j, name, r1[0], rank_in[j], k2[0]))
    # 一覧
    lst = ''.join(f'<a class="vp-card" href="{j}.html"><b>{n}</b><span>イン1着率 {r:.1f}%<small>（{rk}位）</small></span><small>逃げ以外は「{k}」が多い</small></a>' for j, n, r, rk, k in sorted(cards, key=lambda c: c[3]))
    idx = f'''<!doctype html>
<html lang="ja">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <meta name="theme-color" content="#12305f">
  <title>全国24場の傾向・イン逃げ率ランキング｜GACHIIKU</title>
  <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-4046510253561094" crossorigin="anonymous"></script>
  <meta name="description" content="全国24のボートレース場の直近1年のイン逃げ率（1コース1着率）ランキングと、場ごとのコース別成績・決まり手の傾向をGACHIIKUが独自に集計。">
  <link rel="canonical" href="{BASE}v/index.html">
  <link rel="icon" href="../favicon.svg" type="image/svg+xml">
  <link href="https://fonts.googleapis.com/css2?family=Oswald:wght@500;600&family=Noto+Sans+JP:wght@400;500;700;900&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="../css/style.css?v={css_v}">
</head>
<body>
  <header class="hdr"><div class="hdr__inner">
    <a class="logo" href="../index.html" aria-label="GACHIIKU トップ"><span class="logo__mark">G</span><span class="logo__txt">GACHIIKU<small>ボートレース データ</small></span></a>
    <nav class="nav" aria-label="メイン"><a href="../index.html#venues">出走表</a><a href="index.html" class="is-active">場の傾向</a><a href="../guide/index.html">読み物</a><a href="../players.html">選手</a></nav>
  </div></header>
  <main class="sp vp">
    <nav class="sp-crumb" aria-label="パンくず"><a href="../index.html">トップ</a> › 場の傾向</nav>
    <h1 class="sp-h1">全国24場の傾向<small>直近1年・イン逃げ率（1コース1着率）の高い順</small></h1>
    <section class="card sp-sec sp-ana"><h2 class="card__h">場によって、こんなに違う</h2>
      <p>同じ1コースでも、場によって1着率は大きく変わります。全国平均は{natr1[0]:.1f}%ですが、一番インが強い場と弱い場では{max(in1.values()) - min(in1.values()):.0f}ポイント近い差があります。水面の広さ、1マークの位置、潮の満ち引きや風の吹き方が、コースの有利不利を変えるためです。予想の最初の一歩は「その場ではインがどれくらい信頼できるか」を知ること。各場のページでは、コース別の成績、決まり手、時間帯ごとの傾向、その場で成績のいい選手を、GACHIIKUが公式の競走成績から独自に集計してまとめています。</p></section>
    <div class="vp-list">{lst}</div>
  </main>
  <footer class="ftr"><div class="ftr__inner">
    <div class="logo"><span class="logo__mark">G</span><span class="logo__txt">GACHIIKU<small>ボートレース データ</small></span></div>
    <nav class="ftr__nav"><a href="../index.html">出走表</a><a href="../guide/index.html">読み物</a><a href="../players.html">選手</a><a href="../terms.html#terms">利用規約</a><a href="../terms.html#privacy">プライバシーポリシー</a><a href="../terms.html#contact">お問い合わせ</a></nav>
    <p class="ftr__note">※ GACHIIKUは非公式のファンサイトです。成績データの出典：BOAT RACE オフィシャルウェブサイト（独自に集計）。舟券の購入は20歳になってから。</p>
  </div></footer>
</body>
</html>
'''
    out.joinpath('v', 'index.html').write_text(idx, encoding='utf-8')
    return [f'{BASE}v/index.html'] + urls


if __name__ == '__main__':
    o = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / '_site'
    print(len(build(o, {})), 'ページ')
