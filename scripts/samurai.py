#!/usr/bin/env python3
"""ガチイク侍（v2）の予想・買い目・収支・反省会 → data/samurai/YYYYMMDD.json

予想（scripts/samurai_model.py）
  場のコース別の傾向、選手のコース別成績・ST・決まり手の癖（1コースの負け方 × 攻める艇の勝ち方）、
  勝率・当地勝率・モーター・展示タイム、そして「答え合わせの補正」
  （モーターと選手が、侍の見込みより何点上・下で走っているか。モーター120日・選手90日。その日の結果もすぐ足す）
  から、1着・2着・3着を別々に計算する。重みは2023〜2026/6の約19万レースで学習（scripts/samurai_train.py）。

買い目（1レース5000円・100円単位）: BET の通り。欠場艇を含む組は返還、中止は買わない。
反省会: 結果が出たら、当たり外れの理由（スタート・決まり手・選手の癖・モーター）と、補正がどう動いたかを書く。
一度結果を記録したレースは作り直さない。

  python3 scripts/samurai.py                 # 今日（data/today.json）
  python3 scripts/samurai.py --back 20261122 20261203   # 過去の日を作り直す（data/archive）
  python3 scripts/samurai.py --bt 20261113 20261203     # 買い方の試算
"""
import json
import math
import pickle
import sys
from collections import defaultdict, deque
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import samurai_model as SM  # noqa: E402
import samurai_wx as WXM  # noqa: E402
import samurai_notes as SN  # noqa: E402
from samurai_state import State, hist_files, d8, ymd, HIST  # noqa: E402

# キャッシュ（pickle）を、スクリプトとして実行しても import しても同じ名前で読めるように
sys.modules.setdefault('samurai', sys.modules[__name__])

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'data' / 'samurai'
CACHE = ROOT / 'data' / '.samurai_ctx.pkl'
BUDGET = 5000
UNIT = 100
BET = {'cover': 0.55, 'max': 24, 'min': 5, 'conf': 0.12}
# conf: 侍の本命の組（3連単で一番確率が高い組）がこれ未満のレースは見送り。7/1〜12/8の2.45万レースで、
#   全レース買うと回収率 82.8%（7-9月）/ 83.0%（10-12月）→ 12%以上だけ買うと 86.1% / 89.1%（1日あたり約39レース）   # 3連単の確率の合計が55%に届くまで（5〜24点）、確率に比例して配る
ADJ_M, ADJ_R = 120, 90
Z = str.maketrans('０１２３４５６ＫＬＦＳ', '0123456KLFS')


def models():
    return (json.loads((ROOT / 'data' / 'samurai_model_base.json').read_text(encoding='utf-8')),
            json.loads((ROOT / 'data' / 'samurai_model.json').read_text(encoding='utf-8')))


def _zero():
    return [0.0, 0]


# ---------------------------------------------------------------- 材料（その日の朝の時点）
class Ctx:  # noqa: E302
    """State（直近の成績）と、答え合わせの補正（モーター・選手）を、日を追って進める"""

    def __init__(self, base):
        self.base = base
        self.st = State()
        self.adj = {'m': defaultdict(_zero), 'r': defaultdict(_zero)}
        self.qm, self.qr = deque(), deque()
        self.day = None
        self.wx = None  # 風・波の表（samurai_wx.WxTable）

    def expire(self, day):
        self.st.expire(day)
        lo_m, lo_r = ymd(d8(day) - timedelta(days=ADJ_M)), ymd(d8(day) - timedelta(days=ADJ_R))
        for q, key, lo in ((self.qm, 'm', lo_m), (self.qr, 'r', lo_r)):
            while q and q[0][0] < lo:
                _, k, v = q.popleft()
                self.adj[key][k][0] -= v
                self.adj[key][k][1] -= 1

    def add_resid(self, day, mkey, no, d):
        if mkey:
            self.adj['m'][mkey][0] += d
            self.adj['m'][mkey][1] += 1
            self.qm.append((day, mkey, d))
        self.adj['r'][str(no)][0] += d
        self.adj['r'][str(no)][1] += 1
        self.qr.append((day, str(no), d))

    def add_hist_day(self, day, data, learn=True):
        """hist の1日分: 補正（侍の見込みとの差）を足してから、成績に足す"""
        if learn:
            for v in data['venues']:
                jcd = v['jcd']
                ven = self.st.venue(jcd)
                for r in v['races']:
                    es = r['e']
                    if len(es) != 6 or sorted(e[2] or 0 for e in es) != [1, 2, 3, 4, 5, 6]:
                        continue
                    pos = {e[1]: e[4] for e in es}
                    if any(isinstance(p, str) and p.startswith('K') for p in pos.values()):
                        continue
                    boats = [self.boat(e[0], e[1], e[2], jcd, e[5] if len(e) > 5 else None, e[7] if len(e) > 7 else None) for e in sorted(es, key=lambda e: e[1])]
                    _, tri = SM.predict(boats, ven, self.base)
                    E = SM.expected_points(SM.pos_probs([b['lane'] for b in boats], tri))
                    for b in boats:
                        self.add_resid(day, b['mkey'], b['no'], SM.POINT.get(pos[b['lane']], 0) - E[b['lane']])
        self.st.add_day(day, data)
        if self.wx is not None:
            self.wx.add_day(day, data, wx_all().get(day))
        self.day = day

    def boat(self, no, lane, c, jcd, mno, ex):
        st = self.st
        return {'no': no, 'lane': lane, 'c': c, 'cs': st.course_stats(no, c), 'nat': st.nat(no),
                'local': st.local(no, jcd), 'motor': st.motor(jcd, mno) if mno else None,
                'mkey': f'{jcd}-{mno}' if mno else '', 'ex': ex or None, 'fl': st.fl(no)}


Ctx.__module__ = 'samurai'
_zero.__module__ = 'samurai'


_WX = None


def wx_all():
    global _WX
    if _WX is None:
        _WX = WXM.load_all()
    return _WX


def context(day, base):
    """day の朝の時点の Ctx（前日までの hist）。同じ日・同じ hist ならキャッシュを使う"""
    last = max((p.name[:8] for p in HIST.glob('*/*.json.gz') if p.name[:8] < day), default='')
    try:
        c = pickle.loads(CACHE.read_bytes())
        if c.get('day') == day and c.get('last') == last and getattr(c['ctx'], 'wx', None) is not None:
            return c['ctx']
    except Exception:
        pass
    ctx = Ctx(base)
    learn_from = ymd(d8(day) - timedelta(days=ADJ_M + 1))
    for dt, data in hist_files(d8(day) - timedelta(days=366 + ADJ_M), d8(day)):
        ctx.expire(dt)
        ctx.add_hist_day(dt, data, learn=dt >= learn_from)
    ctx.expire(day)
    ctx.wx = WXM.build(day)
    try:
        CACHE.write_bytes(pickle.dumps({'day': day, 'last': last, 'ctx': ctx}))
    except Exception:
        pass
    return ctx


# ---------------------------------------------------------------- 1レースの予想
def race_boats(ctx, v, r):
    bs = r['boats']
    cs = [b.get('exCourse') or b['lane'] for b in bs]
    if sorted(cs) != [1, 2, 3, 4, 5, 6]:
        cs = [b['lane'] for b in bs]
    return [ctx.boat(b['no'], b['lane'], c, v['id'], b.get('motorNo'), b.get('exTime')) for b, c in zip(bs, cs)]


def predict_race(ctx, model, base, v, r, adj):
    boats = race_boats(ctx, v, r)
    ven = ctx.st.venue(v['id'])
    X1, X2, X3 = SM.features(boats, ven)
    A = [SM.adj_feats(adj, b) for b in boats]
    if model.get('wx'):
        # 風・波（その場の最新の水面気象）。A の後ろに足す（1着の重みだけが使う。2・3着は重みの数で切れる）
        w = WXM.live(v)
        for b in boats:
            b['_wx'] = (w, ctx.wx.rates(v['id'], w, b['c']) if ctx.wx and w else None)
        A = [a + (ctx.wx.feats(v['id'], w, b['c']) if ctx.wx else [0.0] * 4) for a, b in zip(A, boats)]
    p, tri = predict_with(X1, X2, X3, A, [b['c'] for b in boats], [b['lane'] for b in boats], model)
    _, tb = SM.predict(boats, ven, base)
    eb = SM.expected_points(SM.pos_probs([b['lane'] for b in boats], tb))
    boats[0]['_ven'] = ven
    return boats, X1, A, p, tri, eb


def predict_with(X1, X2, X3, A, C, lanes, model):
    w1, w2, w3 = model['w1'], model['w2'], model['w3']
    ci = SM.F2.index('cond')
    X1 = [x + a for x, a in zip(X1, A)]
    X2 = [x + a for x, a in zip(X2, A)]
    X3 = [x + a for x, a in zip(X3, A)]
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
            rr = SM.softmax(z3)
            for kk, k in enumerate(rest2):
                tri.append(((lanes[i], lanes[j], lanes[k]), p[i] * q[jj] * rr[kk]))
    tri.sort(key=lambda t: -t[1])
    return p, tri


# ---------------------------------------------------------------- 買い方
def pool(tri, cover=None, mx=None, mn=None):
    """買う候補: 確率の高い順に、合計が cover に届くまで（mn〜mx点）"""
    cover = BET['cover'] if cover is None else cover
    mx = BET['max'] if mx is None else mx
    mn = BET['min'] if mn is None else mn
    pick, s = [], 0.0
    for k, p in tri:
        if (s >= cover and len(pick) >= mn) or len(pick) >= mx:
            break
        pick.append((k, p))
        s += p
    return pick


def allocate(tri, cover=None, mx=None, mn=None):
    """オッズが無いときの配分（確率に比例）。オッズがあれば main_bets でガミらない配分にする"""
    pick = pool(tri, cover, mx, mn)
    units = BUDGET // UNIT
    tot = sum(p for _, p in pick)
    raw = [p / tot * units for _, p in pick]
    u = [max(1, int(x)) for x in raw]
    order = sorted(range(len(pick)), key=lambda i: -(raw[i] - int(raw[i])))
    i = 0
    while sum(u) < units:
        u[order[i % len(order)]] += 1
        i += 1
    while sum(u) > units:
        j = max(range(len(u)), key=lambda k: u[k])
        u[j] -= 1
    return [(k, n * UNIT) for (k, _), n in zip(pick, u)]


GAMI = 1.25  # ガミらない余裕: 締切前のオッズで「当たれば5,000円×1.25以上戻る」ように配る。決めてから締切までに、オッズは10組に1組が2〜3割下がるため（12/8〜9の実測）


def no_gami(cand, odds, mx=None):
    """ガミらない配分。cand = [(組, 重み)] を優先順に。odds = {組: オッズ}
    どの組が当たっても払戻が予算（5,000円）を下回らないよう、各組に「予算×GAMI÷オッズ」以上を置く。
    入りきらない組（オッズが低すぎる・点数が多すぎる）は買わない。余った分は重みに比例して足す"""
    mx = BET['max'] if mx is None else mx
    units = BUDGET // UNIT
    pick, need = [], []
    for k, w in cand:
        o = odds.get(k)
        if not o or len(pick) >= mx:
            continue
        n = -(-BUDGET * GAMI // (o * UNIT))   # 必要な100円単位の口数（切り上げ）
        n = max(1, int(n))
        if sum(need) + n > units:
            continue
        pick.append((k, w))
        need.append(n)
    if not pick:
        return []
    rest = units - sum(need)
    tot = sum(w for _, w in pick) or 1
    raw = [w / tot * rest for _, w in pick]
    add = [int(x) for x in raw]
    order = sorted(range(len(pick)), key=lambda i: -(raw[i] - add[i]))
    for i in range(rest - sum(add)):
        add[order[i % len(order)]] += 1
    return [(k, (n + a) * UNIT) for (k, _), n, a in zip(pick, need, add)]


def main_bets(tri, rec):
    """侍の買い目。締切前のオッズがあればガミらない配分（[組, 円, オッズ]）、無ければ確率比例の仮の配分"""
    o = odds_of(rec)
    if not o:
        return [(k, y, None) for k, y in allocate(tri)], False
    return [(k, y, o[k]) for k, y in no_gami(pool(tri), o)], True


def odds_of(rec):
    """締切前のオッズ（無ければ None）。{組: オッズ}"""
    if not rec or not rec.get('pre'):
        return None
    return {k: v for k, v in zip(TRI, rec['pre']) if v}


def settle(bets, res):
    order = tuple(res['order'][:3])
    absent = {int(k) for k, c in (res.get('full') or {}).items() if str(c).translate(Z).strip()[:1] in ('K', '欠')}
    ret = refund = 0
    for k, yen in bets:
        k = tuple(int(x) for x in str(k).split('-')) if isinstance(k, str) else tuple(k)
        if absent & set(k):
            refund += yen
        elif k == order:
            ret += yen // 100 * res['payout']
    return ret, refund


# ---------------------------------------------------------------- 言葉にする
KIMN = [('差し', '差され'), ('まくり', '捲られ'), ('まくり差し', '捲られ差')]


def word(name, b, card, ven, boats, adj):
    """特徴を、数字の入った言葉にする"""
    c, s = b['c'], b['cs']
    n = s['n']
    byc = {x['c']: x for x in boats}
    p1 = (ven.get('p1') or SM.PRI1)[c - 1]
    if name == 'skill':
        return f'{c}コースの1着率 {s["w1"] / n * 100:.0f}%（{n}走・この場の平均 {p1 * 100:.0f}%）' if n else None
    if name == 'r2':
        p2 = (ven.get('p2') or SM.PRI2)[c - 1]
        return f'{c}コースの2連率 {(s["w1"] + s["w2"]) / n * 100:.0f}%（平均 {(p1 + p2) * 100:.0f}%）' if n else None
    if name == 'nat':
        return f'勝率 {card["nat"]:.2f}' if card.get('nat') else None
    if name == 'loc':
        if not card.get('local') or not card.get('nat'):
            return None
        return f'当地勝率 {card["local"]:.2f}（全国 {card["nat"]:.2f}。この場が{"得意" if card["local"] > card["nat"] else "苦手"}）'
    if name == 'motor':
        return f'モーター2連率 {card["motor2"]:.1f}%' if card.get('motor2') is not None else None
    if name in ('ex', 'ex_out'):
        if not b.get('ex'):
            return None
        rank = sorted(x['ex'] for x in boats if x.get('ex')).index(b['ex']) + 1
        return f'展示タイム {b["ex"]:.2f}（6艇で{rank}番目）'
    if name == 'st':
        return f'{c}コースの平均ST {s["st"]:.2f}' if s.get('st') else None
    if name == 'slit':
        nb = byc.get(c - 1 if c > 1 else 2)
        if nb and s.get('st') and nb['cs'].get('st'):
            return f'{"内" if c > 1 else "2コース"}の艇よりSTが平均{abs(nb["cs"]["st"] - s["st"]):.2f}{"速い" if s["st"] < nb["cs"]["st"] else "遅い"}'
        return None
    if name == 'att' and c >= 2 and byc.get(1):
        inn = byc[1]['cs']
        # 計算と同じく、出走数が少ないと全国の目安に寄せた数字で、一番効いている組み合わせを選ぶ
        a = [SM.shrink(s['kim'][i + 2], n, SM.KPRI_ATT[c][i], 20) for i in range(3)]
        lo = [SM.shrink(inn['kim'][i + 2], inn['n'], SM.KPRI_IN[i], 20) for i in range(3)]
        best = max(range(3), key=lambda i: a[i] * lo[i] / (SM.KPRI_ATT[c][i] * SM.KPRI_IN[i]))
        if a[best] * lo[best] >= SM.KPRI_ATT[c][best] * SM.KPRI_IN[best]:
            return f'1コースの{KIMN[best][1]}率 {inn["kim"][best + 2]:.0f}% × この選手の{c}コース{KIMN[best][0]}率 {s["kim"][best + 2]:.0f}%（目安 {SM.KPRI_ATT[c][best]}%）'
        worst = min(range(3), key=lambda i: a[i] / SM.KPRI_ATT[c][i])
        return f'この選手の{c}コース{KIMN[worst][0]}率 {s["kim"][worst + 2]:.0f}%（目安 {SM.KPRI_ATT[c][worst]}%）。1コースを崩しにくい'
    if name == 'threat' and c == 1:
        o = max((x for x in boats if x['c'] >= 2), key=lambda x: sum(x['cs']['kim'][2:5]))
        k = max(range(3), key=lambda i: o['cs']['kim'][i + 2])
        base = SM.KPRI_ATT[o['c']][k]
        return f'外の{o["c"]}コース（{o["lane"]}号艇）の{KIMN[k][0]}率 {o["cs"]["kim"][k + 2]:.0f}%（目安 {base}%）'
    if name == 'mres':
        m = adj['m'].get(b['mkey']) if b['mkey'] else None
        return f'モーター（{b["mkey"].split("-")[1]}号機）が侍の見込みより平均{m[0] / m[1]:+.1f}点/走（直近{m[1]}走）' if m and m[1] else None
    if name == 'rres':
        r = adj['r'].get(str(b['no']))
        return f'最近の調子：侍の見込みより平均{r[0] / r[1]:+.1f}点/走（直近{r[1]}走）' if r and r[1] else None
    if name == 'fl':
        return 'F持ち（スタートを控えやすい）'
    if name in ('wx_w', 'wx_v', 'wspd_in', 'wave_in') and b.get('_wx') and b['_wx'][0] and b['_wx'][1]:
        w, (base, rw, rv, n) = b['_wx']
        if name == 'wx_w':
            return f'{w[1]}{"" if w[1] == "無風" else f"の風{w[2]}m"}のとき、この場の{c}コースの1着率 {rw * 100:.0f}%（いつも {base * 100:.0f}%）'
        if name == 'wx_v':
            return f'波{w[3]}cmのとき、この場の{c}コースの1着率 {rv * 100:.0f}%（いつも {base * 100:.0f}%）'
        if name == 'wspd_in':
            return f'風{w[2]}m（風が強いとインは不利になりやすい）'
        if name == 'wave_in':
            return f'波{w[3]}cm（波が高いとインは不利になりやすい）'
    return None


def reasons(boats, X1, A, model, card, ven, adj):
    """各艇の「上げた・下げた」理由（重み×特徴が6艇の平均から大きくずれているもの）"""
    f1 = model['f1']
    w = model['w1']
    out = []
    for b, x, a, cd in zip(boats, X1, A, card):
        xx = list(x) + list(a)
        contrib = []
        for i, name in enumerate(f1):
            if name in ('venue', 'nat_in', 'nbmk'):
                continue
            avg = sum((list(X1[j]) + list(A[j]))[i] for j in range(6)) / 6
            contrib.append((w[i] * (xx[i] - avg), name))
        contrib.sort(key=lambda t: -abs(t[0]))
        words = []
        for v, name in contrib:
            if abs(v) < 0.12 or len(words) >= 3:
                break
            t = word(name, b, cd, ven, boats, adj)
            if t:
                words.append(['+' if v > 0 else '-', t])
        out.append(words)
    return out


def describe_adj(adj, b):
    m = adj['m'].get(b['mkey']) if b['mkey'] else None
    r = adj['r'].get(str(b['no']))
    return (round(m[0] / max(m[1], 1), 2) if m and m[1] else None, m[1] if m else 0,
            round(r[0] / max(r[1], 1), 2) if r and r[1] else None, r[1] if r else 0)


def review(x, boats, res, adj_before, adj_after, cs_in):
    """反省会: 当たり外れの理由と、侍が学んだこと"""
    order = res['order'][:3]
    key = '-'.join(map(str, order))
    p = {b['lane']: x['p'][i] for i, b in enumerate(boats)}
    honmei = max(p, key=p.get)
    bl = {b['lane']: b for b in boats}
    crs = {int(k): v for k, v in (res.get('crs') or {}).items()}
    st = {int(k): v for k, v in (res.get('st') or {}).items()}
    kim = res.get('kim') or ''
    full = {int(k): str(c).translate(Z).strip() for k, c in (res.get('full') or {}).items()}
    lines = []
    if x['ret']:
        verdict = 'hit'
        head = f'的中（{key}・{x["ret"]:,}円）'
    elif order[0] == honmei:
        verdict = 'near'
        head = f'本命の{honmei}号艇は1着。2・3着が外れ'
    else:
        verdict = 'miss'
        hp = full.get(honmei, '')
        head = f'外れ。本命の{honmei}号艇は{hp + "着" if hp.isdigit() else hp or "着外"}'
    w = order[0]
    wc = crs.get(w) or bl[w]['c']
    lines.append(f'{wc}コースの{w}号艇が「{kim or "?"}」で1着（侍の1着確率 {p[w] * 100:.0f}%）')
    # スタート
    if st:
        sts = {l: v for l, v in st.items() if v and v > 0}
        c1 = next((l for l, c in crs.items() if c == 1), None)
        c2 = next((l for l, c in crs.items() if c == 2), None)
        if c1 and c2 and c1 in sts and c2 in sts and sts[c1] - sts[c2] >= 0.05 and wc != 1:
            lines.append(f'1コースの{c1}号艇のSTが{fmt_st(sts[c1])}と、2コース（{fmt_st(sts[c2])}）より遅れた')
        if sts and w in sts:
            best = min(sts.values())
            if sts[w] == best and wc >= 3:
                lines.append(f'{w}号艇がST{fmt_st(sts[w])}でスリット一番。そのまま攻めきった')
        f = [l for l, v in st.items() if v is not None and v < 0]
        if f:
            lines.append(f'フライング: {"・".join(f"{l}号艇" for l in f)}')
    # 選手の癖
    inn = next((b for b in boats if (crs.get(b['lane']) or b['c']) == 1), None)
    if inn and wc != 1:
        s = inn['cs']
        lose = {'差し': (2, '差され'), 'まくり': (3, '捲られ'), 'まくり差し': (4, '捲られ差')}.get(kim)
        if lose and s['n'] >= 10:
            rate = s['kim'][lose[0]]
            avg = SM.KPRI_IN[lose[0] - 2]
            if rate >= avg * 1.3:
                lines.append(f'癖どおり：1コースの{inn["lane"]}号艇は{lose[1]}率 {rate:.0f}%（全国の目安 {avg}%）の選手')
            elif rate <= avg * 0.6:
                lines.append(f'癖の外：1コースの{inn["lane"]}号艇は{lose[1]}率 {rate:.0f}%と低い選手だった')
    if wc >= 2 and kim in ('差し', 'まくり', 'まくり差し'):
        s = bl[w]['cs']
        i = {'差し': 2, 'まくり': 3, 'まくり差し': 4}[kim]
        avg = SM.KPRI_ATT.get(wc, [1, 1, 1])[i - 2]
        if s['n'] >= 10 and s['kim'][i] >= avg * 1.5:
            lines.append(f'{w}号艇は{wc}コースで{kim}が多い選手（{s["kim"][i]:.0f}%、目安 {avg}%）。持ち味が出た')
    # モーター・調子（今回の結果で補正がどう動いたか）
    learn = []
    for b in boats:
        d = x['eb'][b['lane'] - 1]
        fin = full.get(b['lane'], '')
        pts = SM.POINT.get(int(fin), 0) if fin.isdigit() else 0
        diff = pts - d
        if abs(diff) >= 4:
            m0 = describe_adj(adj_before, b)
            m1 = describe_adj(adj_after, b)
            mno = b['mkey'].split('-')[1] if b['mkey'] else '?'
            if m1[0] is not None:
                learn.append({'lane': b['lane'], 'diff': round(diff, 1), 'motor': mno, 'm0': m0[0], 'm1': m1[0], 'mn': m1[1],
                              'text': f'{b["lane"]}号艇（{mno}号機）は見込みより{diff:+.1f}点。モーターの補正 {fmt_pm(m0[0])} → {fmt_pm(m1[0])}（{m1[1]}走）'})
    if verdict == 'near':
        P = {b['lane']: x['P'][i] for i, b in enumerate(boats)}
        a, c = order[1], order[2]
        lines.append(f'2着は{a}号艇（侍の2着確率 {P[a][1] * 100:.0f}%）、3着は{c}号艇（3着確率 {P[c][2] * 100:.0f}%）')
    if not x['ret'] and verdict == 'miss' and p[w] < 0.08:
        lines.append(f'侍の見立て（{w}号艇の1着 {p[w] * 100:.0f}%）を超える展開。荒れたレース')
    return {'v': verdict, 'head': head, 'lines': lines, 'learn': sorted(learn, key=lambda t: -abs(t['diff']))[:3]}


def fmt_st(v):
    return f'{v:.2f}'.lstrip('0') if v < 1 else f'{v:.2f}'


def fmt_pm(v):
    return '±0' if v is None or abs(v) < 0.005 else f'{v:+.2f}'


# ---------------------------------------------------------------- オッズ勝負（期待値で買う・見送りあり）
TRI = [(a, b, c) for a in range(1, 7) for b in range(1, 7) for c in range(1, 7) if len({a, b, c}) == 3]
ODDS = {'alpha': 0.4, 'ev': 1.2, 'minp': 0.004, 'max': 10}
# alpha: 侍の確率とオッズ（売れ方）の確率の混ぜ方（幾何平均）。12/4の153レースで、侍4:オッズ6 が一番結果に近かった（対数損失 侍だけ3.689・オッズだけ3.653・混ぜて3.634）
# ev: 期待値（混ぜた確率 × オッズ）がこれ以上の組だけ買う。1.2 = 100円が平均120円で返ってくる見込み


def load_odds(day):
    out = {}
    for p in (ROOT / 'data' / 'odds' / day).glob('*.json'):
        try:
            for r, x in json.loads(p.read_text(encoding='utf-8')).items():
                out[(int(p.stem), int(r))] = x
        except Exception:
            pass
    return out


def odds_bets(tri, odds, alpha=None, ev=None, minp=None, mx=None):
    """オッズ（TRI順の120個）と侍の3連単確率から、期待値の高い組を買う。無ければ見送り（[]）"""
    alpha = ODDS['alpha'] if alpha is None else alpha
    ev = ODDS['ev'] if ev is None else ev
    minp = ODDS['minp'] if minp is None else minp
    mx = ODDS['max'] if mx is None else mx
    o = dict(zip(TRI, odds))
    p = dict(tri)
    inv = {k: 1 / v for k, v in o.items() if v}
    s = sum(inv.values())
    if not s:
        return [], {}
    q = {k: v / s for k, v in inv.items()}
    mix = {k: (p.get(k, 1e-9) ** alpha) * (q[k] ** (1 - alpha)) for k in q}
    t = sum(mix.values())
    mix = {k: v / t for k, v in mix.items()}
    cand = []
    for k, pb in mix.items():
        e = pb * o[k]
        if e >= ev and pb >= minp:
            kelly = (pb * o[k] - 1) / (o[k] - 1)
            cand.append((k, pb, o[k], e, kelly))
    cand.sort(key=lambda c: -c[4])
    cand = cand[:mx]
    if not cand:
        return [], mix
    info = {c[0]: c for c in cand}
    bets = no_gami([(c[0], c[4]) for c in cand], o)
    return [(k, y, info[k][2], round(info[k][3], 2), round(info[k][1], 4)) for k, y in bets], mix


def odds_part(tri, rec, res):
    """1レースぶんのオッズ勝負。締切前のオッズ（pre）で決める。無い日は締切時オッズ（fin・参考）"""
    src = 'pre' if rec and rec.get('pre') else 'fin' if rec and rec.get('fin') else None
    if not src:
        return {'src': None, 'bets': []}
    bets, mix = odds_bets(tri, rec[src])
    # なぜ買ったか: 侍の確率と、オッズの売れ方から逆算した確率（市場の見方）を並べて残す
    p = dict(tri)
    inv = {k: 1 / v for k, v in zip(TRI, rec[src]) if v}
    s = sum(inv.values()) or 1
    q = {k: v / s for k, v in inv.items()}
    out = {'src': src, 't': rec.get('t') if src == 'pre' else None,
           'bets': [['-'.join(map(str, k)), y, od, e, pb, round(p.get(k, 0), 4), round(q.get(k, 0), 4)] for k, y, od, e, pb in bets]}
    if bets:
        # 艇ごと: [1着の確率 侍, 市場, 3着以内の確率 侍, 市場]
        bt = []
        for lane in range(1, 7):
            bt.append([round(sum(v for k, v in p.items() if k[0] == lane), 3), round(sum(v for k, v in q.items() if k[0] == lane), 3),
                       round(sum(v for k, v in p.items() if lane in k), 3), round(sum(v for k, v in q.items() if lane in k), 3)])
        out['bt'] = bt
    if res and res.get('order') and res.get('payout'):
        r, ref = settle([(k, y) for k, y, *_ in out['bets']], res) if out['bets'] else (0, 0)
        out.update({'ret': r, 'refund': ref})
    return out


# ---------------------------------------------------------------- アナ姫（大穴）
# 締切前のオッズが50倍以上の組だけを、1点200円・最大5点で買う。1点でも当たれば、そのレースは必ず投資の10倍（回収率1000%）以上になる。
# 選び方: 侍の確率とオッズの売れ方（市場の確率）を 侍0.6・市場0.4 で混ぜ、期待値（混ぜた確率×オッズ）が1.3以上の組を高い順に。
# 12/4〜12/12 のオッズがある約1,170レースで試した成績: 920レースで買い14回的中、回収率63.9%（大穴は当たりが少なく、ぶれがとても大きい）。
# アナ姫: 締切前オッズ50倍以上・期待値1.3以上を最大10点。1レース5,000円を、どれが当たっても
# 5,000円×8倍（回収率800%）以上になるように配分する（そのときのオッズで計算・100円単位）
# レース選定: 侍の確率で「買い目のどれかが当たる確率」が7%以上のレースだけ買う（12/15から）
ANA = {'alpha': 0.6, 'ev': 1.3, 'minodds': 50, 'max': 10, 'budget': 5000, 'mult': 8, 'hitp': 0.07}


def ana_stakes(odds):
    if not odds:
        return None
    need = [math.ceil(ANA['budget'] * ANA['mult'] / o / 100) * 100 for o in odds]
    if sum(need) > ANA['budget']:
        return None
    while sum(need) + 100 <= ANA['budget']:  # 余りは払戻が一番少ない組に足して、払戻をそろえる
        i = min(range(len(need)), key=lambda j: need[j] * odds[j])
        need[i] += 100
    return need


def ana_part(tri, rec, res):
    src = 'pre' if rec and rec.get('pre') else None
    if not src:
        return {'src': None, 'bets': []}
    od = {k: v for k, v in zip(TRI, rec[src]) if v}
    if len(od) < 60:
        return {'src': src, 't': rec.get('t'), 'bets': []}
    p = dict(tri)
    inv = {k: 1 / v for k, v in od.items()}
    s_ = sum(inv.values())
    q = {k: v / s_ for k, v in inv.items()}
    mix = {k: (max(p.get(k, 0), 1e-6) ** ANA['alpha']) * (q[k] ** (1 - ANA['alpha'])) for k in od}
    ms = sum(mix.values())
    cand = sorted(((mix[k] / ms * o, k, o) for k, o in od.items() if o >= ANA['minodds']), key=lambda t: -t[0])
    pick = []
    for t in cand:
        if t[0] < ANA['ev'] or len(pick) >= ANA['max']:
            break
        if ana_stakes([o for *_, o in pick + [t]]):
            pick.append(t)
    hp = sum(p.get(k, 0) for _, k, _ in pick)
    if hp < ANA['hitp']:
        pick = []
    st = ana_stakes([o for *_, o in pick]) or []
    out = {'src': src, 't': rec.get('t'), 'hp': round(hp, 4),
           'bets': [['-'.join(map(str, k)), y, o, round(e, 2), round(p.get(k, 0), 4), round(q[k], 4)] for (e, k, o), y in zip(pick, st)]}
    if res and res.get('order') and res.get('payout'):
        r, ref = settle([(k, y) for k, y, *_ in out['bets']], res) if out['bets'] else (0, 0)
        out.update({'ret': r, 'refund': ref})
    return out


def ana_sum(fin):
    xs = [x['an'] for x in fin if x.get('an') and x['an'].get('src') and 'ret' in x['an']]
    played = [o for o in xs if o['bets']]
    bet = sum(sum(b[1] for b in o['bets']) - o['refund'] for o in played)
    ret = sum(o['ret'] for o in played)
    return {'n': len(played), 'skip': len(xs) - len(played), 'hit': sum(1 for o in played if o['ret']),
            'bet': bet, 'ret': ret, 'diff': ret - bet, 'roi': round(ret / bet * 100, 1) if bet else 0,
            'best': max((o['ret'] for o in played), default=0)}


def odds_sum(fin):
    xs = [x['ob'] for x in fin if x.get('ob') and x['ob'].get('src') and 'ret' in x['ob']]
    played = [o for o in xs if o['bets']]
    bet = sum(sum(b[1] for b in o['bets']) - o['refund'] for o in played)
    ret = sum(o['ret'] for o in played)
    return {'n': len(played), 'skip': len(xs) - len(played), 'hit': sum(1 for o in played if o['ret']),
            'bet': bet, 'ret': ret, 'diff': ret - bet, 'roi': round(ret / bet * 100, 1) if bet else 0,
            'best': max((o['ret'] for o in played), default=0), 'pre': sum(1 for o in xs if o['src'] == 'pre')}


# ---------------------------------------------------------------- 1日分
def day_ledger(data, ctx, model, base, prev=None, now_min=None):
    day = data['date']
    odds = load_odds(day)
    # 結果が出たレースと、締切を過ぎたレースは、その時点の予想・買い目で固定する（後から変えない）
    done = {(x['j'], x['r']): x for x in (prev or {}).get('races', [])
            if x.get('res') or (now_min is not None and x.get('dl') is not None and now_min >= x['dl'])}
    adj = {'m': defaultdict(_zero, {k: list(v) for k, v in ctx.adj['m'].items()}),
           'r': defaultdict(_zero, {k: list(v) for k, v in ctx.adj['r'].items()})}
    races = [(v, r) for v in data['venues'] if v.get('open') for r in v.get('races', []) if len(r['boats']) == 6]
    races.sort(key=lambda t: (t[1].get('deadline') or 0, t[0]['id']))
    out = []
    for v, r in races:
        res = r.get('result')
        key = (v['id'], r['no'])
        if res and res.get('canceled'):
            continue
        if key in done and done[key].get('res'):
            x = done[key]
            boats = race_boats(ctx, v, r)
            if res and res.get('full'):
                learn_from(adj, boats, x['eb'], res)
            out.append(x)
            continue
        if key in done:
            # 締切を過ぎたレース: 締切前に決めた予想・買い目のまま、結果を待つ
            x = done[key]
            boats = race_boats(ctx, v, r)
            bets = [(k, y) for k, y, *_ in x['bets']]
        else:
            boats, X1, A, p, tri, eb = predict_race(ctx, model, base, v, r, adj)
            sk = tri[0][1] < BET['conf']
            mb, gm = ([], bool(odds_of(odds.get(key)))) if sk else main_bets(tri, odds.get(key))
            bets = [(k, y) for k, y, _ in mb]
            x = {'j': v['id'], 'v': v['name'], 'r': r['no'], 'dl': r.get('deadline'), 'name': r['name'],
                 'ex': all(b.get('exTime') for b in r['boats']), 'at': now_min,
                 'c': [b['c'] for b in boats],
                 'p': [round(a, 4) for a in p],
                 'P': [[round(a, 3) for a in v3] for v3 in SM.pos_probs([b['lane'] for b in boats], tri).values()],
                 'nm': [b['name'] for b in r['boats']],
                 'why': reasons(boats, X1, A, model, r['boats'], boats[0].get('_ven') or {}, adj),
                 'nt': [SN.for_boat(b['no'], b['c'], day) for b in boats],   # 見立てメモ（確率には入れていない）
                 'adj': [[describe_adj(adj, b)[0], describe_adj(adj, b)[1], describe_adj(adj, b)[2], describe_adj(adj, b)[3]] for b in boats],
                 'tri': [['-'.join(map(str, k)), round(q, 4)] for k, q in tri[:12]],
                 'bets': [['-'.join(map(str, k)), y] + ([o] if o else []) for k, y, o in mb],
                 'sk': sk, 'gm': gm, 'oat': (odds.get(key) or {}).get('t') if gm else None,
                 'eb': [round(eb[b['lane']], 2) for b in boats],
                 'ob': odds_part(tri, odds.get(key), None),
                 'an': ana_part(tri, odds.get(key), None)}
        if res and res.get('order') and res.get('payout'):
            for ob in (x.get('ob') or {}, x.get('an') or {}):
                if ob.get('src') and 'ret' not in ob:
                    if ob['bets']:
                        ob['ret'], ob['refund'] = settle([(k, y) for k, y, *_ in ob['bets']], res)
                    else:
                        ob['ret'], ob['refund'] = 0, 0
            ret, refund = settle(bets, res)
            x.update({'res': '-'.join(map(str, res['order'][:3])), 'pay': res['payout'], 'ret': ret, 'refund': refund})
            before = {'m': {k: list(v) for k, v in adj['m'].items()}, 'r': {k: list(v) for k, v in adj['r'].items()}}
            if res.get('full'):
                learn_from(adj, boats, x['eb'], res)
                full = {int(k): str(c).translate(Z).strip() for k, c in res['full'].items()}
                x['dpt'] = [None if full.get(b['lane'], '').startswith('K') else round((SM.POINT.get(int(full[b['lane']]), 0) if full.get(b['lane'], '').isdigit() else 0) - e, 2)
                            for b, e in zip(boats, x['eb'])]
            x['mk'] = [b['mkey'] for b in boats]
            x['no'] = [b['no'] for b in boats]
            x['rev'] = review(x, boats, res, before, adj, None)
        out.append(x)
    fin = [x for x in out if x.get('res')]
    bet = sum(sum(b[1] for b in x['bets']) - x['refund'] for x in fin)
    ret = sum(x['ret'] for x in fin)
    hon = sum(1 for x in fin if x['res'].split('-')[0] == str(x['p'].index(max(x['p'])) + 1))
    return {
        'date': day, 'budget': BUDGET, 'rule': BET, 'gami': GAMI, 'ver': 2,
        'races': out,
        'sum': {'n': len(fin), 'all': len(out), 'pl': sum(1 for x in fin if x['bets']), 'hit': sum(1 for x in fin if x['ret']), 'hon': hon,
                'bet': bet, 'ret': ret, 'diff': ret - bet, 'roi': round(ret / bet * 100, 1) if bet else 0,
                'best': max((x['ret'] for x in fin), default=0),
                'gami': sum(1 for x in fin if 0 < x['ret'] < sum(b[1] for b in x['bets']) - x['refund']),
                'skip': sum(1 for x in fin if not x['bets'])},
        'odds': odds_sum(fin), 'oddsRule': ODDS,
        'ana': ana_sum(fin), 'anaRule': ANA,
        'learn': day_learn(fin, adj, ctx),
    }


def learn_from(adj, boats, eb, res):
    full = {int(k): str(c).translate(Z).strip() for k, c in (res.get('full') or {}).items()}
    for b, e in zip(boats, eb):
        f = full.get(b['lane'], '')
        if f.startswith('K'):
            continue
        d = (SM.POINT.get(int(f), 0) if f.isdigit() else 0) - e
        if b['mkey']:
            adj['m'][b['mkey']][0] += d
            adj['m'][b['mkey']][1] += 1
        adj['r'][str(b['no'])][0] += d
        adj['r'][str(b['no'])][1] += 1


def day_learn(fin, adj, ctx):
    """その日の反省会のまとめ: 外れ方の内訳と、侍の見込みより走った・走らなかったモーターと選手"""
    kinds = defaultdict(int)
    mot = defaultdict(lambda: [0.0, 0, '', ''])
    rac = defaultdict(lambda: [0.0, 0, ''])
    for x in fin:
        rv = x.get('rev') or {}
        kinds[rv.get('v', '?')] += 1
        for t in rv.get('lines', []):
            if 'STが' in t and '遅れ' in t:
                kinds['st_late'] += 1
            if t.startswith('癖どおり'):
                kinds['kuse'] += 1
            if '荒れた' in t:
                kinds['upset'] += 1
        for i, d in enumerate(x.get('dpt') or []):
            if d is None:
                continue
            mk = (x.get('mk') or [''] * 6)[i]
            if mk:
                m = mot[mk]
                m[0] += d
                m[1] += 1
                m[2] = x['v']
                m[3] = mk.split('-')[1]
            no = (x.get('no') or [0] * 6)[i]
            if no:
                r = rac[no]
                r[0] += d
                r[1] += 1
                r[2] = (x.get('nm') or [''] * 6)[i]

    def cur(kind, key):
        a = adj[kind].get(key)
        return round(a[0] / a[1], 2) if a and a[1] else None

    ms = [{'v': v[2], 'motor': v[3], 'sum': round(v[0], 1), 'n': v[1], 'adj': cur('m', k)} for k, v in mot.items() if v[1]]
    rs = [{'no': k, 'name': v[2], 'sum': round(v[0], 1), 'n': v[1], 'adj': cur('r', str(k))} for k, v in rac.items() if v[1]]
    ms.sort(key=lambda t: -t['sum'])
    rs.sort(key=lambda t: -t['sum'])
    return {'kinds': dict(kinds), 'mUp': ms[:5], 'mDown': ms[::-1][:5], 'rUp': rs[:5], 'rDown': rs[::-1][:5]}


def write(s):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f'{s["date"]}.json').write_text(json.dumps(s, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    idx = []
    for p in sorted(OUT.glob('2*.json')):
        try:
            d = json.loads(p.read_text(encoding='utf-8'))
            idx.append({'date': d['date'], 'ver': d.get('ver', 1), **d['sum'], 'odds': d.get('odds'), 'ana': d.get('ana')})
        except Exception:
            pass
    (OUT / 'index.json').write_text(json.dumps(idx, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')


def run_today():
    base, model = models()
    data = json.loads((ROOT / 'data' / 'today.json').read_text(encoding='utf-8'))
    day = data['date']
    ctx = context(day, base)
    p = OUT / f'{day}.json'
    prev = None
    if p.exists():
        prev = json.loads(p.read_text(encoding='utf-8'))
        if prev.get('ver') != 2:
            prev = None
    from datetime import datetime
    now = datetime.now()
    now_min = now.hour * 60 + now.minute if now.strftime('%Y%m%d') == day else None
    s = day_ledger(data, ctx, model, base, prev, now_min)
    write(s)
    x, o = s['sum'], s['odds']
    print(f'侍 {day}: {x["n"]}/{x["all"]}R 的中{x["hit"]} 収支{x["diff"]:+,}円 回収率{x["roi"]}%'
          f' ／ オッズ勝負 {o["n"]}R（見送り{o["skip"]}）的中{o["hit"]} 収支{o["diff"]:+,}円 回収率{o["roi"]}%')


def back(a, b, bt=False):
    """過去の日を順に（その日の朝までの材料で）作り直す。bt=True なら買い方の試算だけ"""
    base, model = models()
    ctx = context(a, base)
    d = d8(a)
    rules = [(c, mx, mn) for c in (0.35, 0.45, 0.55, 0.6, 0.65, 0.7, 0.75) for mx, mn in ((15, 3), (24, 5), (40, 8))] + [('top', n, n) for n in (5, 10, 15, 20, 30)]
    agg = {r: [0, 0, 0, 0] for r in rules}
    while d <= d8(b):
        day = ymd(d)
        try:
            data = json.loads((ROOT / 'data' / 'archive' / f'{day}.json').read_text(encoding='utf-8'))
        except Exception:
            data = None
        if data:
            if bt:
                for v in data['venues']:
                    for r in v.get('races', []):
                        res = r.get('result')
                        if not res or res.get('canceled') or len(r['boats']) < 6 or not res.get('payout'):
                            continue
                        boats, X1, A, p, tri, eb = predict_race(ctx, model, base, v, r, ctx.adj)
                        for rule in rules:
                            if rule[0] == 'top':
                                bets = [(k, BUDGET // rule[1] // UNIT * UNIT) for k, _ in tri[:rule[1]]]
                            else:
                                bets = allocate(tri, *rule)
                            ret, _ = settle(bets, res)
                            g = agg[rule]
                            g[0] += sum(y for _, y in bets)
                            g[1] += ret
                            g[2] += 1
                            g[3] += 1 if ret else 0
            else:
                enrich(data, day)
                s = day_ledger(data, ctx, model, base)
                write(s)
                x = s['sum']
                print(f'侍 {day}: {x["n"]}R 的中{x["hit"]} 本命1着{x["hon"]} 収支{x["diff"]:+,}円 回収率{x["roi"]}%', flush=True)
        # 次の日へ（その日の hist を足す）
        p = HIST / day[:4] / f'{day}.json.gz'
        if p.exists():
            import gzip
            ctx.expire(day)
            ctx.add_hist_day(day, json.load(gzip.open(p, 'rt', encoding='utf-8')))
        d += timedelta(days=1)
        ctx.expire(ymd(d))
    if bt:
        for rule, (bet, ret, n, hit) in agg.items():
            name = f'上位{rule[1]}点 均等' if rule[0] == 'top' else f'確率合計{rule[0] * 100:.0f}%まで（{rule[2]}〜{rule[1]}点）'
            print(f'{name:26s} {n}R 的中{hit / n * 100:5.1f}% 回収率{ret / bet * 100:6.1f}% 収支{ret - bet:+,}円')


def enrich(data, day):
    """結果ページの詳しい情報が無い日（12/1より前など）に、公式の競走成績（hist）から 全着順・進入・ST・決まり手 を足す"""
    import gzip
    p = HIST / day[:4] / f'{day}.json.gz'
    if not p.exists():
        return
    h = json.load(gzip.open(p, 'rt', encoding='utf-8'))
    hv = {v['jcd']: {r['r']: r for r in v['races']} for v in h['venues']}
    for v in data['venues']:
        for r in v.get('races', []):
            res = r.get('result')
            hr = hv.get(v['id'], {}).get(r['no'])
            if not res or res.get('canceled') or not hr:
                continue
            if not res.get('full'):
                res['full'] = {str(e[1]): ('K' if isinstance(e[4], str) and e[4].startswith('K') else str(e[4])) for e in hr['e']}
            if 'kim' not in res:
                res['kim'] = hr.get('kim') or ''
                res['crs'] = {str(e[1]): e[2] for e in hr['e'] if e[2]}
                res['st'] = {str(e[1]): e[3] for e in hr['e'] if e[3] is not None}


def main():
    args = [x for x in sys.argv[1:] if not x.startswith('--')]
    if '--bt' in sys.argv:
        return back(args[0], args[1], bt=True)
    if '--back' in sys.argv:
        return back(args[0], args[1])
    run_today()


if __name__ == '__main__':
    sys.exit(main())
