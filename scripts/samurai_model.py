#!/usr/bin/env python3
"""ガチイク侍（v2）の特徴量と予測。学習（samurai_train.py）・収支（samurai.py）・画面（js/ai.js）で同じ定義を使う。

選手の数字は「そのレースの日の前日までの直近1年」（build_stats.py の c1y / kimt と同じ定義）。
  コースごと: 出走数 n, 1着 w1, 2着 w2, 3着 w3, ST合計/件数, 決まり手の当たり[4]
    1コース: 逃げ / 差され / 捲られ / 捲られ差
    2〜6コース: 逃し(1コースに逃げられた) / 差し / 捲り / 捲り差し
場の数字は直近1年の、その場のコース別の1・2・3着率（場のクセ）。

1着: 各艇の強さ z = Σ 重み×特徴 のソフトマックス
2着: 1着の艇を除いた5艇で、2着用の重みのソフトマックス（1着艇のコースとの組み合わせの起こりやすさを含む）
3着: 1・2着を除いた4艇で、3着用の重みのソフトマックス
"""
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODEL = ROOT / 'data' / 'samurai_model.json'

# 全国のコース別の平均（場の数字が無いとき）
PRI1 = [0.55, 0.14, 0.12, 0.10, 0.06, 0.03]
PRI2 = [0.18, 0.25, 0.20, 0.17, 0.12, 0.08]
PRI3 = [0.09, 0.19, 0.20, 0.20, 0.18, 0.14]
# 決まり手（2〜6コースの 差し/捲り/捲り差し、1コースの 差され/捲られ/捲られ差）の全国の目安（%）
KPRI_ATT = {2: [14, 6, 1], 3: [3, 9, 6], 4: [4, 7, 3], 5: [1, 3, 4], 6: [1, 1, 2]}
KPRI_IN = [14, 10, 7]
ST_PRI = [0.15, 0.15, 0.15, 0.15, 0.16, 0.17]

F1 = ['venue', 'skill', 'nat', 'motor', 'ex', 'st', 'slit', 'att', 'threat', 'fl', 'loc', 'nbmk', 'nat_in', 'ex_out', 'r2']
F2 = ['vpos', 'skill', 'nat', 'motor', 'ex', 'st', 'cond', 'fl', 'r1']
F3 = F2


def shrink(x, n, prior, k):
    return (x * n + prior * k) / (n + k)


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else 0.0


def boat_view(b):
    """1艇ぶんの材料を、計算しやすい形にする。
    b: {c, nat, local, motor, ex, fl, cs: {n, w1, w2, w3, st, kim[4]}}
      cs はそのコースの直近1年（kim は回数ではなく％、st は平均）"""
    return b


def features(boats, venue):
    """boats: 6艇（コースの重複なし）。venue: {'p1':[6], 'p2':[6], 'p3':[6]}（場のコース別の1・2・3着率）
    返り値: (X1, X2, X3) それぞれ 6艇 × 特徴量"""
    p1 = venue.get('p1') or PRI1
    p2 = venue.get('p2') or PRI2
    p3 = venue.get('p3') or PRI3
    m = {k: mean([b.get(k) for b in boats]) for k in ('nat', 'motor', 'ex')}
    has_ex = all(b.get('ex') for b in boats)
    byc = {b['c']: b for b in boats}

    def cst(b):
        s = b['cs']
        return shrink(s['st'] if s['st'] else ST_PRI[b['c'] - 1], s['stn'], ST_PRI[b['c'] - 1], 10)

    msts = mean([cst(b) for b in boats])
    inn = byc.get(1)
    lose = None
    if inn:
        s = inn['cs']
        lose = [shrink(s['kim'][i + 2], s['n'], KPRI_IN[i], 20) / 100 for i in range(3)]
    X1, X2, X3 = [], [], []
    for b in boats:
        c, s = b['c'], b['cs']
        n = s['n']
        r1 = shrink(s['w1'] / n if n else p1[c - 1], n, p1[c - 1], 15)
        r2 = shrink(s['w2'] / n if n else p2[c - 1], n, p2[c - 1], 15)
        r3 = shrink(s['w3'] / n if n else p3[c - 1], n, p3[c - 1], 15)
        my = cst(b)
        # スリット：内の艇（1コースなら2コース）より早いか
        nb = byc.get(c - 1 if c > 1 else 2)
        slit = (cst(nb) - my) * 10 if nb else 0.0
        # 攻めのかみ合わせ：この艇の決まり手 × 1コースの負け方
        att = threat = nbmk = 0.0
        if c >= 2 and lose:
            a = [shrink(s['kim'][i + 2], n, KPRI_ATT[c][i], 20) / 100 for i in range(3)]
            base = sum(KPRI_ATT[c][i] / 100 * KPRI_IN[i] / 100 for i in range(3))
            att = math.log((sum(a[i] * lose[i] for i in range(3)) + 1e-4) / (base + 1e-4))
        if c == 1:
            tot = base = 0.0
            for o in boats:
                if o['c'] < 2:
                    continue
                so = o['cs']
                a = [shrink(so['kim'][i + 2], so['n'], KPRI_ATT[o['c']][i], 20) / 100 for i in range(3)]
                tot += sum(a)
                base += sum(KPRI_ATT[o['c']][i] / 100 for i in range(3))
            threat = math.log((tot + 1e-3) / (base + 1e-3))
        if c >= 3 and nb:
            # 内の艇が捲りに行く選手なら、その外の捲り差しが届きやすい
            sn = nb['cs']
            mk = shrink(sn['kim'][3], sn['n'], KPRI_ATT[c - 1][1], 20) / 100
            ms = shrink(s['kim'][4], n, KPRI_ATT[c][2], 20) / 100
            nbmk = math.log((mk * ms + 1e-4) / (KPRI_ATT[c - 1][1] / 100 * KPRI_ATT[c][2] / 100 + 1e-4))
        nat = (b['nat'] - m['nat']) if b.get('nat') is not None else 0.0
        mot = (b['motor'] - m['motor']) / 10 if b.get('motor') is not None else 0.0
        ex = (m['ex'] - b['ex']) * 10 if has_ex else 0.0
        st = (msts - my) * 10
        fl = 1.0 if b.get('fl') else 0.0
        loc = ((b.get('local') or b.get('nat') or 0) - (b.get('nat') or 0)) if b.get('local') else 0.0
        # 1コースは勝率（腕）がより効く、4〜6コースは展示タイム（伸び）がより効く
        nat_in = nat if c == 1 else 0.0
        ex_out = ex if c >= 4 else 0.0
        r12 = math.log(shrink((s['w1'] + s['w2']) / n if n else p1[c - 1] + p2[c - 1], n, p1[c - 1] + p2[c - 1], 15) / (p1[c - 1] + p2[c - 1]))
        X1.append([math.log(p1[c - 1]), math.log(r1 / p1[c - 1]), nat, mot, ex, st, slit, att, threat, fl, loc, nbmk, nat_in, ex_out, r12])
        X2.append([math.log(p2[c - 1]), math.log(r2 / p2[c - 1]), nat, mot, ex, st, 0.0, fl, math.log(r1 / p1[c - 1])])
        X3.append([math.log(p3[c - 1]), math.log(r3 / p3[c - 1]), nat, mot, ex, st, 0.0, fl, math.log(r1 / p1[c - 1])])
    return X1, X2, X3


def softmax(z):
    mx = max(z)
    e = [math.exp(v - mx) for v in z]
    t = sum(e)
    return [v / t for v in e]


def load_model():
    return json.loads(MODEL.read_text(encoding='utf-8'))


def predict(boats, venue, model):
    """返り値: (1着の確率[6], 3連単 [(艇番3つ, 確率)] 確率の高い順)"""
    X1, X2, X3 = features(boats, venue)
    w1, w2, w3 = model['w1'], model['w2'], model['w3']
    cp2, cp3 = model['cp2'], model['cp3']
    z1 = [sum(a * b for a, b in zip(w1, x)) for x in X1]
    p = softmax(z1)
    cs = [b['c'] for b in boats]
    lanes = [b['lane'] for b in boats]
    tri = []
    for i in range(6):
        rest = [j for j in range(6) if j != i]
        z2 = []
        for j in rest:
            x = list(X2[j])
            x[F2.index('cond')] = math.log(cp2[cs[i] - 1][cs[j] - 1])
            z2.append(sum(a * b for a, b in zip(w2, x)))
        q = softmax(z2)
        for jj, j in enumerate(rest):
            rest2 = [k for k in rest if k != j]
            z3 = []
            for k in rest2:
                x = list(X3[k])
                x[F3.index('cond')] = math.log(cp3[f'{cs[i]}{cs[j]}'][cs[k] - 1])
                z3.append(sum(a * b for a, b in zip(w3, x)))
            r = softmax(z3)
            for kk, k in enumerate(rest2):
                tri.append(((lanes[i], lanes[j], lanes[k]), p[i] * q[jj] * r[kk]))
    tri.sort(key=lambda t: -t[1])
    return p, tri


# ---------------------------------------------------------------- レース後の答え合わせ（補正）
POINT = {1: 10, 2: 8, 3: 6, 4: 4, 5: 2, 6: 1}


def pos_probs(lanes, tri):
    """3連単の確率から、各艇の 1着・2着・3着 の確率"""
    P = {l: [0.0, 0.0, 0.0] for l in lanes}
    for k, p in tri:
        for i in range(3):
            P[k[i]][i] += p
    return P


def expected_points(P):
    """着順の確率から期待される点数（4着以下は残りを平均 7/3 点とみる）"""
    return {l: v[0] * 10 + v[1] * 8 + v[2] * 6 + (1 - sum(v)) * (7 / 3) for l, v in P.items()}


def adj_feats(adj, b):
    """補正の特徴: モーターと選手の「侍の見込みより何点上（下）で走っているか」（件数が少ないと0に寄せる）"""
    m = adj.get('m', {}).get(b.get('mkey') or '', [0.0, 0])
    r = adj.get('r', {}).get(str(b.get('no')), [0.0, 0])
    return [m[0] / (m[1] + 10), r[0] / (r[1] + 15)]
