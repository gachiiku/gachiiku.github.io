#!/usr/bin/env python3
"""侍v2 の重みを過去のレースで学習する（手元で実行。numpy が必要）。

  python3 scripts/samurai_train.py           # 1段目 → data/samurai_model_base.json
  python3 scripts/samurai_train.py --stage2  # 2段目（答え合わせの補正つき）→ data/samurai_model.json
学習: 2023/1〜2026/6、検証: 2026/7〜（学習に使っていない期間で、旧侍と比べる）
"""
import json
import math
import sys
import time
from datetime import date
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import samurai_model as SM  # noqa: E402
from samurai_state import State, hist_files  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
START, TRAIN_END, END = date(2022, 1, 1), '20260701', date(2026, 12, 4)
WARM = '20230101'


def old_strength(boats):
    """旧侍（js/ai.js v1）の強さ。比較用"""
    PRI = [55, 14, 12, 10, 6, 3]
    f = []
    for b in boats:
        s = b['cs']
        n = s['n']
        r1 = s['w1'] / n * 100 if n else PRI[b['c'] - 1]
        f.append((math.log(max((r1 * n + PRI[b['c'] - 1] * 15) / (n + 15), 0.5)), b.get('nat'), b.get('motor'), b.get('ex'), b.get('ast')))
    m = [SM.mean([x[i] for x in f]) for i in range(1, 5)]
    has_ex = all(x[3] for x in f)
    return [x[0] + (0.3 * (x[1] - m[0]) if x[1] is not None else 0) + (0.1 * (x[2] - m[1]) / 10 if x[2] is not None else 0)
            + (0.6 * (m[2] - x[3]) * 10 if has_ex else 0) + (0.6 * (m[3] - x[4]) * 10 if x[4] is not None else 0) for x in f]


def build():
    st = State()
    rows = []
    t0 = time.time()
    for day, data in hist_files(START, END):
        st.expire(day)
        if day >= WARM:
            for v in data['venues']:
                jcd = v['jcd']
                ven = st.venue(jcd)
                for r in v['races']:
                    es = r['e']
                    if len(es) != 6 or sorted(e[2] or 0 for e in es) != [1, 2, 3, 4, 5, 6]:
                        continue
                    pos = {e[1]: e[4] for e in es}
                    if any(isinstance(p, str) and p.startswith('K') for p in pos.values()):
                        continue
                    top = sorted((p, l) for l, p in pos.items() if isinstance(p, int))
                    if len(top) < 3 or [p for p, _ in top[:3]] != [1, 2, 3]:
                        continue
                    boats = []
                    for e in sorted(es, key=lambda e: e[1]):
                        no, lane, c = e[0], e[1], e[2]
                        boats.append({'lane': lane, 'c': c, 'cs': st.course_stats(no, c), 'nat': st.nat(no),
                                      'local': st.local(no, jcd), 'motor': st.motor(jcd, e[5]) if len(e) > 5 else None,
                                      'ex': e[7] if len(e) > 7 and e[7] else None, 'fl': st.fl(no), 'ast': st.avg_st(no)})
                    X1, X2, X3 = SM.features(boats, ven)
                    order = [top[i][1] - 1 for i in range(3)]
                    rows.append((day, jcd, X1, X2, X3, [b['c'] for b in boats], order, old_strength(boats)))
        st.add_day(day, data)
        if day.endswith('01') and day[6:] == '01':
            print(f'  {day} {len(rows)}レース {time.time() - t0:.0f}秒', flush=True)
    return rows


def fit(X, y, mask=None, iters=1500, lr=0.03, l2=1e-5):
    """条件付きロジット（艇の中でのソフトマックス）。X: (R,K,F) y: (R,) mask: (R,K) True=候補"""
    R, K, F = X.shape
    w = np.zeros(F)
    m = np.zeros(F)
    v = np.zeros(F)
    if mask is None:
        mask = np.ones((R, K), bool)
    for t in range(1, iters + 1):
        z = X @ w
        z = np.where(mask, z, -1e9)
        z -= z.max(1, keepdims=True)
        e = np.exp(z) * mask
        p = e / e.sum(1, keepdims=True)
        g = (np.einsum('rk,rkf->f', p, X) - X[np.arange(R), y].sum(0)) / R + l2 * w
        m = 0.9 * m + 0.1 * g
        v = 0.999 * v + 0.001 * g * g
        w -= lr * (m / (1 - 0.9 ** t)) / (np.sqrt(v / (1 - 0.999 ** t)) + 1e-8)
    z = np.where(mask, X @ w, -1e9)
    z -= z.max(1, keepdims=True)
    e = np.exp(z) * mask
    p = e / e.sum(1, keepdims=True)
    ll = -np.log(p[np.arange(R), y] + 1e-12).mean()
    return w, ll


def arrays(rows, cp2=None, cp3=None):
    R = len(rows)
    X1 = np.array([r[2] for r in rows])
    X2 = np.array([r[3] for r in rows])
    X3 = np.array([r[4] for r in rows])
    C = np.array([r[5] for r in rows])
    O = np.array([r[6] for r in rows])
    if cp2 is not None:
        ci = SM.F2.index('cond')
        ar = np.arange(R)
        cw = C[ar, O[:, 0]]
        cs = C[ar, O[:, 1]]
        cp2a = np.array(cp2)
        X2[:, :, ci] = np.log(cp2a[(cw - 1)[:, None], C - 1])
        cp3a = np.full((6, 6, 6), 1 / 6)
        for k, v in cp3.items():
            cp3a[int(k[0]) - 1, int(k[1]) - 1] = v
        X3[:, :, ci] = np.log(cp3a[(cw - 1)[:, None], (cs - 1)[:, None], C - 1])
    return X1, X2, X3, C, O


def cond_tables(rows):
    c2 = np.ones((6, 6))
    c3 = {f'{a}{b}': np.ones(6) for a in range(1, 7) for b in range(1, 7) if a != b}
    for r in rows:
        C, O = r[5], r[6]
        a, b, c = C[O[0]], C[O[1]], C[O[2]]
        c2[a - 1][b - 1] += 1
        c3[f'{a}{b}'][c - 1] += 1
    for a in range(6):
        c2[a][a] = 0
        c2[a] /= c2[a].sum()
    out3 = {}
    for k, v in c3.items():
        v[int(k[0]) - 1] = 0
        v[int(k[1]) - 1] = 0
        out3[k] = (v / v.sum()).tolist()
    c2 = np.maximum(c2, 1e-6)
    return c2.tolist(), {k: [max(x, 1e-6) for x in v] for k, v in out3.items()}


def main():
    print('材料づくり（過去のレースを日付順に）...')
    rows = build()
    tr = [r for r in rows if r[0] < TRAIN_END]
    va = [r for r in rows if r[0] >= TRAIN_END]
    print(f'学習 {len(tr)}レース / 検証 {len(va)}レース')
    cp2, cp3 = cond_tables(tr)
    X1, X2, X3, C, O = arrays(tr, cp2, cp3)
    R = len(tr)
    w1, ll1 = fit(X1, O[:, 0])
    m2 = np.ones((R, 6), bool)
    m2[np.arange(R), O[:, 0]] = False
    w2, ll2 = fit(X2, O[:, 1], m2)
    m3 = m2.copy()
    m3[np.arange(R), O[:, 1]] = False
    w3, ll3 = fit(X3, O[:, 2], m3)
    print(f'学習の対数損失 1着{ll1:.4f} 2着{ll2:.4f} 3着{ll3:.4f}')
    print('1着の重み', dict(zip(SM.F1, np.round(w1, 3))))
    print('2着の重み', dict(zip(SM.F2, np.round(w2, 3))))
    print('3着の重み', dict(zip(SM.F3, np.round(w3, 3))))
    model = {'w1': w1.tolist(), 'w2': w2.tolist(), 'w3': w3.tolist(), 'cp2': cp2, 'cp3': cp3,
             'f1': SM.F1, 'f2': SM.F2, 'trained': f'{WARM}-{TRAIN_END}', 'n': R}
    (ROOT / 'data' / 'samurai_model_base.json').write_text(json.dumps(model, separators=(',', ':')), encoding='utf-8')
    evaluate(va, model)


def evaluate(va, model):
    """検証期間で新旧を比べる（1着・3連単の上位N点に入る割合）"""
    Ns = [1, 3, 5, 8, 10, 15, 20, 30]
    new = {n: 0 for n in Ns}
    old = {n: 0 for n in Ns}
    w_new = w_old = base = 0
    ll_new = ll_old = 0.0
    for r in va:
        X1, X2, X3, C, O, zo = r[2], r[3], r[4], r[5], r[6], r[7]
        boats = [{'c': c, 'lane': i + 1} for i, c in enumerate(C)]
        # 新
        p, tri = predict_from(X1, X2, X3, C, model)
        key = (O[0] + 1, O[1] + 1, O[2] + 1)
        ranks = [t[0] for t in tri]
        k = ranks.index(key)
        for n in Ns:
            new[n] += k < n
        w_new += int(np.argmax(p)) == O[0]
        ll_new -= math.log(dict(tri)[key])
        # 旧（ハーヴィル）
        po = SM.softmax(zo)
        to = []
        for a in range(6):
            for b in range(6):
                for c in range(6):
                    if len({a, b, c}) == 3:
                        to.append(((a + 1, b + 1, c + 1), po[a] * po[b] / (1 - po[a]) * po[c] / (1 - po[a] - po[b])))
        to.sort(key=lambda t: -t[1])
        ko = [t[0] for t in to].index(key)
        for n in Ns:
            old[n] += ko < n
        w_old += int(np.argmax(po)) == O[0]
        ll_old -= math.log(dict(to)[key])
        base += C[O[0]] == 1
    n = len(va)
    print(f'\n検証 {n}レース（学習に使っていない {va[0][0]}〜{va[-1][0]}）')
    print(f'  本命の1着   新 {w_new / n * 100:.1f}%  旧 {w_old / n * 100:.1f}%  （1コースがいつも1着 {base / n * 100:.1f}%）')
    print(f'  3連単の対数損失 新 {ll_new / n:.3f}  旧 {ll_old / n:.3f}（小さいほど良い）')
    for k in Ns:
        print(f'  3連単 上位{k:2d}点に入る  新 {new[k] / n * 100:5.1f}%  旧 {old[k] / n * 100:5.1f}%')
    json.dump({'n': n, 'from': va[0][0], 'to': va[-1][0], 'win': round(w_new / n * 100, 1), 'winOld': round(w_old / n * 100, 1),
               'base': round(base / n * 100, 1), 'tri': {k: round(new[k] / n * 100, 1) for k in Ns},
               'triOld': {k: round(old[k] / n * 100, 1) for k in Ns}},
              open(ROOT / 'data' / 'samurai_eval.json', 'w'), ensure_ascii=False)


def predict_from(X1, X2, X3, C, model):
    w1, w2, w3 = model['w1'], model['w2'], model['w3']
    ci = SM.F2.index('cond')
    p = SM.softmax([sum(a * b for a, b in zip(w1, x)) for x in X1])
    tri = []
    for i in range(6):
        rest = [j for j in range(6) if j != i]
        z2 = []
        for j in rest:
            x = list(X2[j])
            x[ci] = math.log(model['cp2'][C[i] - 1][C[j] - 1])
            z2.append(sum(a * b for a, b in zip(w2, x)))
        q = SM.softmax(z2)
        for jj, j in enumerate(rest):
            rest2 = [k for k in rest if k != j]
            z3 = []
            for k in rest2:
                x = list(X3[k])
                x[ci] = math.log(model['cp3'][f'{C[i]}{C[j]}'][C[k] - 1])
                z3.append(sum(a * b for a, b in zip(w3, x)))
            r = SM.softmax(z3)
            for kk, k in enumerate(rest2):
                tri.append(((i + 1, j + 1, k + 1), p[i] * q[jj] * r[kk]))
    tri.sort(key=lambda t: -t[1])
    return p, tri


# ---------------------------------------------------------------- 2段目: 答え合わせの補正を足す
def stage2():
    """1段目のモデルで毎レース予想 → 結果との差（点数）をモーター（120日）と選手（90日）ごとに貯め、
    それを特徴に足して学び直す。差が次のレースの予想を良くするかを検証で確かめる。"""
    from collections import deque, defaultdict
    from samurai_state import d8, ymd
    from datetime import timedelta
    import samurai_wx as WXM
    base = json.loads((ROOT / 'data' / 'samurai_model_base.json').read_text(encoding='utf-8'))
    st = State()
    wxt, wxall = WXM.WxTable(), WXM.load_all()   # 風・波（前日までの全レースの表）
    adj = {'m': defaultdict(lambda: [0.0, 0]), 'r': defaultdict(lambda: [0.0, 0])}
    qm, qr = deque(), deque()
    rows = []
    t0 = time.time()
    for day, data in hist_files(START, END):
        st.expire(day)
        lo_m, lo_r = ymd(d8(day) - timedelta(days=120)), ymd(d8(day) - timedelta(days=90))
        while qm and qm[0][0] < lo_m:
            _, k, v = qm.popleft()
            adj['m'][k][0] -= v
            adj['m'][k][1] -= 1
        while qr and qr[0][0] < lo_r:
            _, k, v = qr.popleft()
            adj['r'][k][0] -= v
            adj['r'][k][1] -= 1
        todo = []
        if day >= '20220601':
            for v in data['venues']:
                jcd = v['jcd']
                ven = st.venue(jcd)
                for r in v['races']:
                    es = r['e']
                    if len(es) != 6 or sorted(e[2] or 0 for e in es) != [1, 2, 3, 4, 5, 6]:
                        continue
                    pos = {e[1]: e[4] for e in es}
                    if any(isinstance(p, str) and p.startswith('K') for p in pos.values()):
                        continue
                    boats = []
                    for e in sorted(es, key=lambda e: e[1]):
                        no, lane, c = e[0], e[1], e[2]
                        boats.append({'no': no, 'lane': lane, 'c': c, 'cs': st.course_stats(no, c), 'nat': st.nat(no),
                                      'local': st.local(no, jcd), 'motor': st.motor(jcd, e[5]) if len(e) > 5 else None,
                                      'mkey': f'{jcd}-{e[5]}' if len(e) > 5 else '',
                                      'ex': e[7] if len(e) > 7 and e[7] else None, 'fl': st.fl(no), 'ast': st.avg_st(no)})
                    X1, X2, X3 = SM.features(boats, ven)
                    _, tri = SM.predict(boats, ven, base)
                    E = SM.expected_points(SM.pos_probs([b['lane'] for b in boats], tri))
                    A = [SM.adj_feats(adj, b) for b in boats]
                    for b in boats:
                        p = pos[b['lane']]
                        todo.append((b, SM.POINT.get(p, 0) - E[b['lane']]))
                    top = sorted((p, l) for l, p in pos.items() if isinstance(p, int))
                    if day >= WARM and len(top) >= 3 and [p for p, _ in top[:3]] == [1, 2, 3]:
                        w = wxall.get(day, {}).get(str(jcd), {}).get(str(r['r']))
                        X1 = [x + a + wxt.feats(jcd, w, b['c']) for x, a, b in zip(X1, A, boats)]
                        X2 = [x + a for x, a in zip(X2, A)]
                        X3 = [x + a for x, a in zip(X3, A)]
                        rows.append((day, jcd, X1, X2, X3, [b['c'] for b in boats], [top[i][1] - 1 for i in range(3)], [0] * 6))
        for b, d in todo:
            if b['mkey']:
                adj['m'][b['mkey']][0] += d
                adj['m'][b['mkey']][1] += 1
                qm.append((day, b['mkey'], d))
            k = str(b['no'])
            adj['r'][k][0] += d
            adj['r'][k][1] += 1
            qr.append((day, k, d))
        st.add_day(day, data)
        wxt.add_day(day, data, wxall.get(day))
        if day[6:] == '01' and day[4:6] in ('01', '07'):
            print(f'  {day} {len(rows)}レース {time.time() - t0:.0f}秒', flush=True)
    F1, F2 = SM.F1 + ['mres', 'rres'] + WXM.NAMES, SM.F2 + ['mres', 'rres']
    tr = [r for r in rows if r[0] < TRAIN_END]
    va = [r for r in rows if r[0] >= TRAIN_END]
    cp2, cp3 = base['cp2'], base['cp3']
    X1, X2, X3, C, O = arrays(tr, cp2, cp3)
    R = len(tr)
    w1, ll1 = fit(X1, O[:, 0])
    m2 = np.ones((R, 6), bool)
    m2[np.arange(R), O[:, 0]] = False
    w2, ll2 = fit(X2, O[:, 1], m2)
    m3 = m2.copy()
    m3[np.arange(R), O[:, 1]] = False
    w3, ll3 = fit(X3, O[:, 2], m3)
    print(f'学習の対数損失 1着{ll1:.4f} 2着{ll2:.4f} 3着{ll3:.4f}')
    print('1着の重み', dict(zip(F1, np.round(w1, 3))))
    print('2着の重み', dict(zip(F2, np.round(w2, 3))))
    print('3着の重み', dict(zip(F2, np.round(w3, 3))))
    model = dict(base, w1=w1.tolist(), w2=w2.tolist(), w3=w3.tolist(), f1=F1, f2=F2, adj={'m': 120, 'r': 90}, wx=True)
    (ROOT / 'data' / 'samurai_model.json').write_text(json.dumps(model, separators=(',', ':')), encoding='utf-8')
    evaluate(va, model)


if __name__ == '__main__':
    if '--stage2' in sys.argv:
        stage2()
    else:
        main()
