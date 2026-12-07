#!/usr/bin/env python3
"""24場の分析ページ（v/<場番号>.html）を、直近1年の競走成績（data/hist）から作る。

  ・コース別の1着率・2連対率（全国平均との差と、24場の中の順位）
  ・1着の決まり手の内訳（逃げ・差し・まくり・まくり差し…）
  ・レースの時間帯（前半・中盤・後半）ごとのイン逃げ率
  ・展示タイム1位の艇の1着率
  ・コース別の平均ST
  ・当地で成績のいい選手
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
e = lambda t: html.escape(str(t))  # noqa: E731


def collect():
    files = sorted(HIST.glob('*/*.json.gz'))
    if not files:
        return None, None
    last = files[-1].name[:8]
    lo = (date(int(last[:4]), int(last[4:6]), int(last[6:])) - timedelta(days=365)).strftime('%Y%m%d')
    V = defaultdict(lambda: {'races': 0, 'c': [[0, 0, 0, 0, 0.0, 0] for _ in range(6)], 'kim': defaultdict(int),
                             'part': [[0, 0] for _ in range(3)], 'ex1': [0, 0], 'rac': defaultdict(lambda: [0, 0, 0])})
    names = {}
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
        # ---- HTML
        rows = ''.join(f'<tr><th><span class="ln ln-{i + 1}">{i + 1}</span></th><td>{c[i][0]:,}</td><td><b>{r1[i]:.1f}%</b><small>{r1[i] - natr1[i]:+.1f}</small></td>'
                       f'<td>{r2[i]:.1f}%<small>{r2[i] - natr2[i]:+.1f}</small></td><td>{r3[i]:.1f}%</td><td>{"" if st[i] is None else f"{st[i]:.2f}"}</td></tr>' for i in range(6))
        krow = ''.join(f'<li><span>{k}</span><i style="width:{v:.1f}%"></i><b>{v:.1f}%</b></li>' for k, v in kim)
        prow = ''.join(f'<li><span>{l}</span><b>{v:.1f}%</b></li>' for l, v in zip(['前半 1〜4R', '中盤 5〜8R', '後半 9〜12R'], parts))
        trow = ''.join(f'<li><a href="../r/{no}.html">{e(racers.get(no, no))}</a><small>{v[0]}走・1着{v[2]}回・平均{p:.2f}点</small></li>' for p, no, v in top)
        title = f'{name}競艇場の傾向・コース別データ・イン逃げ率｜GACHIIKU'
        desc = f'{name}の直近1年のコース別1着率（1コース{r1[0]:.1f}%・全国{rank_in[j]}位）、決まり手の内訳、時間帯別のイン逃げ率、当地で強い選手をGACHIIKUが独自に集計・分析。'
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
</head>
<body>
  <header class="hdr"><div class="hdr__inner">
    <a class="logo" href="../index.html" aria-label="GACHIIKU トップ"><span class="logo__mark">G</span><span class="logo__txt">GACHIIKU<small>ボートレース データ</small></span></a>
    <nav class="nav" aria-label="メイン"><a href="../index.html#venues">出走表</a><a href="index.html" class="is-active">場の傾向</a><a href="../guide/index.html">読み物</a><a href="../players.html">選手</a></nav>
  </div></header>
  <main class="sp vp">
    <nav class="sp-crumb" aria-label="パンくず"><a href="../index.html">トップ</a> › <a href="index.html">場の傾向</a> › {name}</nav>
    <h1 class="sp-h1">{name}競艇場の傾向<small>直近1年 {span[0][:4]}/{int(span[0][4:6])}/{int(span[0][6:])}〜{span[1][:4]}/{int(span[1][4:6])}/{int(span[1][6:])}・{x["races"]:,}レース</small></h1>
    <section class="card sp-sec sp-ana"><h2 class="card__h">GACHIIKUの見立て：{name}はどんな場？</h2><p>{"".join(t)}</p>
      <p class="sp-ana__note">公式の競走成績をGACHIIKUが独自に集計・分析した内容です。数字は日々の結果で更新されます。</p></section>
    <section class="card sp-sec"><h2 class="card__h">コース別の成績 <small>小さい数字は全国平均との差（ポイント）</small></h2>
      <div class="rp-tbl-wrap"><table class="rp-tbl sp-tbl vp-tbl"><thead><tr><th>コース</th><th>出走</th><th>1着率</th><th>2連対率</th><th>3連対率</th><th>平均ST</th></tr></thead><tbody>{rows}</tbody></table></div></section>
    <section class="card sp-sec"><h2 class="card__h">1着の決まり手</h2><ul class="vp-bars">{krow}</ul></section>
    <section class="card sp-sec"><h2 class="card__h">時間帯別のイン逃げ率 <small>1コースの1着率</small></h2><ul class="vp-parts">{prow}</ul>
      <p class="sp-ana__note">展示タイム1位の艇の1着率：{ex1:.1f}%（{x["ex1"][0]:,}レース）</p></section>
    {f'<section class="card sp-sec"><h2 class="card__h">{name}で成績のいい選手 <small>直近1年・20走以上・1走あたりの平均点（1着10点〜6着1点）</small></h2><ul class="vp-top">{trow}</ul></section>' if trow else ''}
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
