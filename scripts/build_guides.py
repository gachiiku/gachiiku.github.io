#!/usr/bin/env python3
"""読み物（guide/*.html）を作る。本文はここに書く（GACHIIKUのオリジナル記事）。

  python3 scripts/build_guides.py   # guide/ に書き出す（リポジトリに入れる）
"""
import html
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = 'https://gachiikuboat.com/'
CSS_V = '20261207b'

ARTICLES = [
    {
        'slug': 'data',
        'title': '出走表データの見方：勝率・コース・モーター・展示・STをどう読むか',
        'lead': '出走表には数字がたくさん並びますが、全部を同じ重さで見る必要はありません。GACHIIKUが約19万レースを分析してわかった「効く数字」と「見るときの注意点」を、優先順にまとめました。',
        'body': [
            ('1. まず「コース」を見る', [
                'ボートレースは6艇が1周600mの水面を3周して着順を競いますが、結果を一番左右するのはスタートしたときの位置、つまり「進入コース」です。全国平均で1コースの1着率は約55%、2コースは約13%、6コースは約2%しかありません。どんなに強い選手でも、6コースから勝つのは簡単ではありません。',
                'ただし、この有利不利は場によって大きく変わります。インが強い場では1コースの1着率が60%を超え、インが弱い場では45%前後まで下がります。GACHIIKUの「場の傾向」ページでは、24場それぞれのコース別成績を毎日集計しています。予想の最初の一歩は「この場で、この1号艇はどれくらい信頼できるか」を知ることです。',
            ]),
            ('2. 次に「その選手が、そのコースでどうか」', [
                '全国勝率は選手の総合力を表しますが、コースによって得意・不得意があります。1コースで逃げ率80%を超える選手もいれば、勝率は高いのにインで差されやすい選手もいます。GACHIIKUの出走表では、各選手の直近1年のコース別成績と「勝ち筋・負け筋」（どの決まり手で勝ち、どの決まり手で負けているか）を並べて比べられます。',
                '出走数が少ないコースの数字は大きくぶれます。10走未満のコースは「少」と表示しているので、参考程度に見てください。',
            ]),
            ('3. モーターは「2連率」より「最近の出来」', [
                'モーター2連率はよく見られる数字ですが、モーターは乗る選手によって成績が変わるため、数字が高くても「上手な選手が続けて乗っただけ」ということがあります。GACHIIKUのAI予想では、モーター2連率よりも「侍の見込みより何点上で走っているか」（答え合わせの補正）の方が予想に効くことがわかりました。モーター評価の欄では、伸び足・出足・行き足を5段階で、根拠と一緒に表示しています。',
            ]),
            ('4. 展示タイムは「場」と「コース」で効き方が違う', [
                '展示タイムはレース直前の周回展示で測った、直線の速さの目安です。1位の艇の1着率は場によって20%台から30%台まで差があります。外のコース（4〜6コース）では、展示タイムの良さがまくりの伸びにつながりやすく、GACHIIKUのAIでも外コースの展示タイムには追加の重みが付いています。',
            ]),
            ('5. STは「平均」と「隣との差」', [
                'スタートタイミング（ST）は0に近いほど速いスタートです。大事なのは平均の速さだけでなく、隣の艇より速いかどうか。内の艇より速く飛び出せば、まくりのチャンスが生まれます。逆に1コースの艇が2コースより0.05秒以上遅れると、イン逃げは一気に苦しくなります。GACHIIKUの反省会でも「1コースのSTが遅れた」はイン負けの代表的な原因です。',
                'F（フライング）を持っている選手は、次のFで重い罰則があるため、スタートを控えめにしがちです。出走表の「F / L」欄は必ず確認しましょう。',
            ]),
            ('まとめ', [
                '見る順番は「場のコース傾向 → 選手のコース別の得意・不得意 → モーターの最近の出来 → 展示 → ST」。数字はあくまで確率を上げるための材料で、当たりを約束するものではありません。GACHIIKUでは、これらを組み合わせたAI予想「ガチイク侍」の考え方も公開しています。',
            ]),
        ],
    },
    {
        'slug': 'kimarite',
        'title': '決まり手と「負け筋」で読むレース展開',
        'lead': '逃げ・差し・まくり・まくり差し。決まり手は結果の記録ですが、選手ごとに集めると「その選手の癖」が見えてきます。GACHIIKUが重視している「負け筋」の考え方を解説します。',
        'body': [
            ('決まり手の基本', [
                '逃げ：1コースの艇が先頭で1マークを回り、そのまま勝つ形。全国の1着の半分以上がこれです。',
                '差し：主に2コースの艇が、1コースの艇の内側を小回りして抜け出す形。1コースの艇がターンで外に膨らんだときに決まります。',
                'まくり：スタートで内の艇より前に出て、内の艇の外側を一気に回って先頭に立つ形。3・4コースからが多く、スタートの速さが鍵です。',
                'まくり差し：内の艇がまくりに行った後ろを、さらにその内側に差し込む形。3・4コースからの高配当の主役です。',
            ]),
            ('「勝ち筋」より「負け筋」', [
                'GACHIIKUが特に大事にしているのが、1号艇の「負け方」です。同じ逃げ率60%の選手でも、負けるときに「差され」が多い選手と「捲られ」が多い選手では、狙うべき相手が変わります。',
                '差されが多い1号艇なら、2コースに差しの上手な選手がいるかを見ます。捲られが多い1号艇なら、3・4コースにスタートが速くまくりの多い選手がいるかを見ます。この「1コースの負け方 × 外の艇の勝ち方」のかみ合わせは、AI予想「ガチイク侍」でも重要な材料のひとつです。',
            ]),
            ('かみ合わせの例', [
                '1号艇：直近1年の1コースで、捲られ率25%（全選手の平均は約16%）。3号艇：3コースでまくり率12%（平均約5%）。このような組み合わせでは、3号艇のまくりから入る舟券の期待値が上がります。実際にGACHIIKUの反省会では「癖どおり：1コースの1号艇は捲られ率○%の選手」という振り返りが毎日いくつも出ています。',
                '反対に、差されにくく捲られにくい1号艇は、外の艇がどれだけ攻めても崩れにくいので、1号艇の頭から相手を絞る買い方が合います。',
            ]),
            ('数字を見るときの注意', [
                '決まり手の割合は出走数が少ないと大きくぶれます。10走程度の数字は「傾向のヒント」くらいに考え、30走以上あれば信頼度が上がります。GACHIIKUの出走表では、％の下に「回数/出走数」を必ず表示しているので、サンプルの大きさも一緒に確認してください。',
            ]),
        ],
    },
    {
        'slug': 'shinnyu',
        'title': '進入・前づけ・3カド（3角）の見方',
        'lead': '出走表は枠番順でも、実際のレースは「進入コース」で決まります。スタート展示で並びが変わったとき、何を見ればいいのかをまとめました。',
        'body': [
            ('枠なりと進入変化', [
                '多くのレースでは1号艇が1コース、2号艇が2コース…と枠番どおりに入る「枠なり」になります。しかし、内のコースを取りに行く選手がいると並びが変わります。これを前づけといい、たとえば5号艇が3コースに入ると、もともとの3・4号艇は外へずれます。',
                'GACHIIKUでは、スタート展示で枠番の順番を崩した艇を自動で見分け、「前づけ」「外へ」「進入変化」を区別して表示しています。新人選手が自分から6コースに出た場合は前づけではなく「進入変化」として扱います。',
            ]),
            ('前づけがあると何が変わるか', [
                '前づけした艇は助走距離が短くなりがちで、スタートが難しくなります。一方、外にずれた艇はダッシュ（助走をつけたスタート）になることがあり、思わぬ伸びを見せることもあります。前づけ選手のいるレースは、枠番どおりのデータが当てはまりにくいので、GACHIIKUでは「進入順」に並べ替えて、実際のコースの成績で比べられるようにしています。',
            ]),
            ('3カド（3角）とは', [
                '通常は1〜3コースが助走の短い「スロー」、4〜6コースが助走の長い「ダッシュ」になりますが、3コースの艇があえて後ろに引いてダッシュを選ぶことがあります。これが「3カド」（GACHIIKUの表示では3角）です。スローが1・2コースの2艇だけになるため、3コースからのまくりが決まりやすくなります。',
                '3カドは公式のデータには出ないため、GACHIIKUではスタート展示の映像を見て判定し、出走表と通知でお知らせしています。なお、前づけがあって艇が4コースより後ろに押し出された結果としてダッシュになった場合は、3カドとは呼びません。',
            ]),
            ('展示と本番は違うことも', [
                'スタート展示の並びは本番の目安ですが、本番で変わることもあります。特に前づけ選手がいるレースは、本番の進入を見てから判断したいところです。',
            ]),
        ],
    },
    {
        'slug': 'samurai',
        'title': 'AI予想「ガチイク侍」の仕組みと、レース後の反省会',
        'lead': 'ガチイク侍は、出走表のデータから各艇の1着・2着・3着の確率を出すGACHIIKUのAI予想です。予想して終わりではなく、レース後に答え合わせをして次の予想に活かします。その仕組みを公開します。',
        'body': [
            ('何を見ているか', [
                '侍が使う材料は、場のコース別の傾向、選手のコース別成績と平均ST、決まり手の癖（1コースの負け方と、攻める艇の勝ち方のかみ合わせ）、勝率と当地勝率、モーター、展示タイム、そして答え合わせの補正です。これらにどれくらいの重みをかけるかは、2023年から2026年6月までの約19万レースの結果から学習しました。',
                '1着だけでなく、2着・3着もそれぞれ別の計算で出しているのが特徴です。たとえば「1号艇が逃げたときに2着に来やすいのは何コースか」は、1着とは別の傾向があるためです。',
            ]),
            ('どれくらい当たるのか', [
                '学習に使っていない2026年7月〜12月の約2.4万レースで確かめたところ、3連単の確率が高い順に10点を選んだときに的中が含まれる割合は52.3%でした（以前の侍は46.7%）。ただし、配当の安い本命サイドが多くなるため、全レースを機械的に買うと回収率は100%を下回ります。GACHIIKUではこの事実も隠さず、「侍の収支」ページで毎日の成績をそのまま公開しています。',
            ]),
            ('反省会：答え合わせで学ぶ', [
                'レースが終わると、侍は「どの艇がどの決まり手で勝ったか」「1コースのSTは遅れなかったか」「選手の癖どおりだったか」を振り返ります。さらに、各艇が侍の見込みより何点上（または下）の着順で走ったかを、モーターごと・選手ごとに貯めていきます。',
                'たとえば、あるモーターが何レースも続けて見込みより上の着順で走っていれば、「このモーターは数字以上に出ている」と判断して、次のレースの予想に上乗せします。この補正は、モーター2連率よりも予想の精度を上げることが検証でわかっています。',
            ]),
            ('オッズ勝負', [
                '侍の確率と、オッズ（売れ方）から読める確率を混ぜて「期待値」を計算し、期待値が1.2以上の組だけを買う「オッズ勝負」も記録しています。期待値の高い組が無いレースは見送ります。公式のオッズは当日分しか見られないため、2026年12月から毎日データを貯めて検証を続けています。',
            ]),
            ('大切なこと', [
                'AI予想は確率を示すもので、当たりを約束するものではありません。舟券の購入は20歳になってから、無理のない範囲で、ご自身の判断で楽しんでください。',
            ]),
        ],
    },
    {
        'slug': 'money',
        'title': '舟券の期待値とオッズ：長く楽しむための考え方',
        'lead': '「よく当たる買い方」と「儲かる買い方」は違います。オッズと期待値の関係を知っておくと、舟券との付き合い方が変わります。',
        'body': [
            ('払戻率は約75%', [
                'ボートレースの舟券は、売上の一部が控除され、残りが的中した人に分配されます。3連単の場合、払戻に回るのはおよそ75%です。つまり、何も考えずに全部の組を買うと、平均して100円が75円になって返ってくる計算です。',
                'GACHIIKUのAI予想「ガチイク侍」で全レースを5,000円ずつ買う記録を公開していますが、的中率が上がっても回収率は80〜90%台にとどまる日が多いのはこのためです。当たりやすい組は多くの人が買うので、配当が下がります。',
            ]),
            ('期待値とは', [
                '期待値は「その組が来る確率 × オッズ」です。確率10%の組のオッズが12倍なら、期待値は1.2。100円を何度も買えば、平均して120円返ってくる見込みです。逆に確率30%の組でもオッズが2.5倍なら期待値は0.75で、当たりやすくても長く続けると損をします。',
                '大事なのは、自分の見立ての確率が、世の中（オッズ）の見立てとどこでずれているかです。GACHIIKUのオッズ勝負では、侍の確率とオッズの確率を混ぜ、期待値1.2以上の組だけを買い、無ければ見送ります。',
            ]),
            ('見送るのも戦略', [
                '全レースを買う必要はありません。期待値が足りないレースを見送ることは、立派な戦略です。また、オッズは締切直前まで動き、締切後に確定するため、締切前の見立てと実際の配当はずれることがあります。',
            ]),
            ('無理のない範囲で', [
                '舟券は20歳になってから。使う金額は、なくなっても生活に影響のない範囲に決めておきましょう。負けを取り返そうとして金額を増やすのは避けてください。のめり込みが心配なときは、ボートレース振興会などが案内している相談窓口を利用することもできます。',
            ]),
        ],
    },
]


def page(a):
    e = html.escape
    body = ''.join(f'<h2>{e(h)}</h2>' + ''.join(f'<p>{e(p)}</p>' for p in ps) for h, ps in a['body'])
    others = ''.join(f'<li><a href="{x["slug"]}.html">{e(x["title"])}</a></li>' for x in ARTICLES if x is not a)
    return f'''<!doctype html>
<html lang="ja">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <meta name="theme-color" content="#12305f">
  <title>{e(a["title"])}｜GACHIIKU</title>
  <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-4046510253561094" crossorigin="anonymous"></script>
  <meta name="description" content="{e(a["lead"])}">
  <link rel="canonical" href="{BASE}guide/{a["slug"]}.html">
  <link rel="icon" href="../favicon.svg" type="image/svg+xml">
  <meta property="og:type" content="article">
  <meta property="og:title" content="{e(a["title"])}">
  <meta property="og:description" content="{e(a["lead"])}">
  <meta property="og:image" content="{BASE}ogp.png">
  <link href="https://fonts.googleapis.com/css2?family=Oswald:wght@500;600&family=Noto+Sans+JP:wght@400;500;700;900&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="../css/style.css?v={CSS_V}">
</head>
<body>
  <header class="hdr"><div class="hdr__inner">
    <a class="logo" href="../index.html" aria-label="GACHIIKU トップ"><span class="logo__mark">G</span><span class="logo__txt">GACHIIKU<small>ボートレース データ</small></span></a>
    <nav class="nav" aria-label="メイン"><a href="../index.html#venues">出走表</a><a href="../v/index.html">場の傾向</a><a href="index.html" class="is-active">読み物</a><a href="../players.html">選手</a></nav>
  </div></header>
  <main class="doc gd">
    <nav class="sp-crumb" aria-label="パンくず"><a href="../index.html">トップ</a> › <a href="index.html">読み物</a></nav>
    <h1>{e(a["title"])}</h1>
    <p class="gd-lead">{e(a["lead"])}</p>
    {body}
    <p class="gd-note">GACHIIKU編集部（データ分析・文）。数字はGACHIIKUが公式の競走成績から独自に集計したものです。舟券の購入は20歳になってから。</p>
    <section class="gd-more"><h2>ほかの読み物</h2><ul>{others}</ul></section>
  </main>
  <footer class="ftr"><div class="ftr__inner">
    <div class="logo"><span class="logo__mark">G</span><span class="logo__txt">GACHIIKU<small>ボートレース データ</small></span></div>
    <nav class="ftr__nav"><a href="../index.html">出走表</a><a href="../v/index.html">場の傾向</a><a href="index.html">読み物</a><a href="../samurai.html">侍の収支</a><a href="../players.html">選手</a><a href="../terms.html#terms">利用規約</a><a href="../terms.html#privacy">プライバシーポリシー</a><a href="../terms.html#contact">お問い合わせ</a></nav>
    <p class="ftr__note">※ GACHIIKUは非公式のファンサイトです。舟券の購入は20歳になってから。</p>
  </div></footer>
</body>
</html>
'''


def index():
    e = html.escape
    items = ''.join(f'<a class="gd-card" href="{a["slug"]}.html"><b>{e(a["title"])}</b><span>{e(a["lead"])}</span></a>' for a in ARTICLES)
    return f'''<!doctype html>
<html lang="ja">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <meta name="theme-color" content="#12305f">
  <title>読み物：競艇データの見方・決まり手・進入・AI予想の仕組み｜GACHIIKU</title>
  <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-4046510253561094" crossorigin="anonymous"></script>
  <meta name="description" content="出走表データの見方、決まり手と負け筋、進入・前づけ・3カドの見方、AI予想ガチイク侍の仕組み、舟券の期待値の考え方。GACHIIKUのオリジナル解説。">
  <link rel="canonical" href="{BASE}guide/index.html">
  <link rel="icon" href="../favicon.svg" type="image/svg+xml">
  <link href="https://fonts.googleapis.com/css2?family=Oswald:wght@500;600&family=Noto+Sans+JP:wght@400;500;700;900&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="../css/style.css?v={CSS_V}">
</head>
<body>
  <header class="hdr"><div class="hdr__inner">
    <a class="logo" href="../index.html" aria-label="GACHIIKU トップ"><span class="logo__mark">G</span><span class="logo__txt">GACHIIKU<small>ボートレース データ</small></span></a>
    <nav class="nav" aria-label="メイン"><a href="../index.html#venues">出走表</a><a href="../v/index.html">場の傾向</a><a href="index.html" class="is-active">読み物</a><a href="../players.html">選手</a></nav>
  </div></header>
  <main class="doc gd">
    <nav class="sp-crumb" aria-label="パンくず"><a href="../index.html">トップ</a> › 読み物</nav>
    <h1>読み物</h1>
    <p class="gd-lead">GACHIIKUのデータをもっと使いこなすための解説です。約19万レースの分析から見えてきたことを、できるだけ具体的な数字と一緒にまとめています。</p>
    <div class="gd-list">{items}</div>
  </main>
  <footer class="ftr"><div class="ftr__inner">
    <div class="logo"><span class="logo__mark">G</span><span class="logo__txt">GACHIIKU<small>ボートレース データ</small></span></div>
    <nav class="ftr__nav"><a href="../index.html">出走表</a><a href="../v/index.html">場の傾向</a><a href="../samurai.html">侍の収支</a><a href="../players.html">選手</a><a href="../terms.html#terms">利用規約</a><a href="../terms.html#privacy">プライバシーポリシー</a><a href="../terms.html#contact">お問い合わせ</a></nav>
    <p class="ftr__note">※ GACHIIKUは非公式のファンサイトです。舟券の購入は20歳になってから。</p>
  </div></footer>
</body>
</html>
'''


def main():
    d = ROOT / 'guide'
    d.mkdir(exist_ok=True)
    for a in ARTICLES:
        (d / f'{a["slug"]}.html').write_text(page(a), encoding='utf-8')
    (d / 'index.html').write_text(index(), encoding='utf-8')
    print(f'読み物 {len(ARTICLES)}本')


if __name__ == '__main__':
    main()
