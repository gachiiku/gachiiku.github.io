#!/usr/bin/env python3
"""選手ページの「GACHIIKUの分析」（データから組み立てる独自の解説文）

全選手の直近1年の平均（コース別の1着率・決まり手・ST）と比べて、その選手の
  ・強いコース / 弱いコース
  ・1コースでの逃げと負け方（差され・捲られ）
  ・2〜6コースでの攻め方（差し・まくり・まくり差し）
  ・スタートの傾向（平均ST・安定・出遅れ）
  ・得意な場
  ・舟券の目線（どう買うと活きるか）
を文章にする。数字はすべて GACHIIKU が公式の競走成績から集計したもの。
"""
VEN = {1: '桐生', 2: '戸田', 3: '江戸川', 4: '平和島', 5: '多摩川', 6: '浜名湖', 7: '蒲郡', 8: '常滑', 9: '津', 10: '三国',
       11: 'びわこ', 12: '住之江', 13: '尼崎', 14: '鳴門', 15: '丸亀', 16: '児島', 17: '宮島', 18: '徳山', 19: '下関',
       20: '若松', 21: '芦屋', 22: '福岡', 23: '唐津', 24: '大村'}
KN = ['差し', 'まくり', 'まくり差し']
KL = ['差され', '捲られ', '捲られ差']


def baseline(all_s):
    """全選手の直近1年の平均（出走数で重み付け）"""
    b = {'r1': [0.0] * 6, 'r2': [0.0] * 6, 'st': [0.0] * 6, 'n': [0] * 6, 'k': [[0.0] * 4 for _ in range(6)], 'kn': [0] * 6}
    for s in all_s:
        for i, c in enumerate(s.get('c1y') or []):
            n = c.get('n') or 0
            if not n:
                continue
            b['n'][i] += n
            b['r1'][i] += (c.get('r1') or 0) * n
            b['r2'][i] += (c.get('r2') or 0) * n
            if c.get('st'):
                b['st'][i] += c['st'] * n
        for i, row in enumerate(((s.get('kimt') or {}).get('all') or {}).get('1y') or []):
            if row and row[0]:
                b['kn'][i] += row[0]
                for j in range(4):
                    b['k'][i][j] += (row[j + 1] or 0) * row[0]
    for i in range(6):
        n = b['n'][i] or 1
        b['r1'][i] /= n
        b['r2'][i] /= n
        b['st'][i] /= n
        kn = b['kn'][i] or 1
        b['k'][i] = [x / kn for x in b['k'][i]]
    return b


def pct(x):
    return f'{x:.0f}%'


def analyze(name, r, s, base):
    """[(見出し, [段落...])]。データが足りなければ空"""
    if not s or not s.get('c1y'):
        return []
    c1y = s['c1y']
    kim = ((s.get('kimt') or {}).get('all') or {}).get('1y') or []
    total = sum(c.get('n') or 0 for c in c1y)
    if total < 30:
        return []
    out = []

    # ---- 総評: 強いコース・弱いコース（全選手の平均との差）
    diffs = []
    for i, c in enumerate(c1y):
        if (c.get('n') or 0) >= 12:
            diffs.append((c['r2'] - base['r2'][i], i + 1, c))
    diffs.sort(reverse=True)
    para = []
    g = (s.get('grade') or {}).get('総合') or {}
    if g.get('n'):
        fin = f'、優出{g["finals"]}回・優勝{g["champs"]}回' if g.get('finals') else ''
        para.append(f'{name}選手は、GACHIIKUが集計した全{g["n"]}走で勝率{g["win"]:.2f}・1着率{pct(g["r1"])}・2連対率{pct(g["r2"])}{fin}。')
    if diffs:
        d, c, x = diffs[0]
        if d > 3:
            para.append(f'直近1年でいちばん平均より走れているのは{c}コースで、2連対率{pct(x["r2"])}（全選手の平均{pct(base["r2"][c - 1])}）。')
        d2, c2, x2 = diffs[-1]
        if d2 < -3 and c2 != c:
            para.append(f'{"逆に" if d > 3 else "特に"}{c2}コースは2連対率{pct(x2["r2"])}と、平均（{pct(base["r2"][c2 - 1])}）を下回っています。')
    if para:
        out.append(('総評', [''.join(para)]))

    # ---- 1コース: 逃げと負け方
    c1 = c1y[0]
    if (c1.get('n') or 0) >= 10 and kim and kim[0] and kim[0][0]:
        k = kim[0]
        esc = k[1]
        be = base['k'][0][0]
        lose = [(k[j + 2] - base['k'][0][j + 1], j) for j in range(3)]
        lose.sort(reverse=True)
        p = [f'1コースは{c1["n"]}走で逃げ{pct(esc)}（全選手の平均{pct(be)}）。']
        if esc >= be + 8:
            p.append('インでは平均より明らかに逃げており、頭（1着）で信頼しやすいタイプです。')
        elif esc <= be - 8:
            p.append('インでも逃げきれないことが多く、1コースだからと頭で決め打ちするのは危険なタイプです。')
        d, j = lose[0]
        if d >= 3:
            p.append(f'負け方では「{KL[j]}」が{pct(k[j + 2])}（平均{pct(base["k"][0][j + 1])}）と多め。'
                     + ('2コースの差しに注意。ターンの出足や、1マークで流れる癖が考えられます。' if j == 0 else
                        '外からのまくりに注意。スタートで後手を踏むと一気に叩かれる傾向です。' if j == 1 else
                        '3・4コースのまくり差しに注意。内を締めきれず、懐を突かれる形が目立ちます。'))
        out.append(('1コース（イン）の特徴', [''.join(p)]))

    # ---- 2〜6コース: 攻め方
    att = []
    for i in range(1, 6):
        if i >= len(kim) or not kim[i] or (kim[i][0] or 0) < 10:
            continue
        k = kim[i]
        best = max(range(3), key=lambda j: (k[j + 2] or 0) - base['k'][i][j + 1])
        d = (k[best + 2] or 0) - base['k'][i][best + 1]
        if d >= 3:
            att.append(f'{i + 1}コースでは{KN[best]}で{pct(k[best + 2])}勝っており（平均{pct(base["k"][i][best + 1])}）')
    if att:
        txt = '、'.join(att) + '。'
        kinds = ''.join(att)
        if 'まくり差し' in kinds:
            txt += '内の艇が攻めたときに懐へ入るのがうまく、展開を突くタイプです。'
        elif 'まくり' in kinds:
            txt += 'スタートから自力で攻めきれるタイプで、内の艇のスタートが遅れたときは特に要注意です。'
        else:
            txt += '小回りで内を差すのが得意なタイプで、1コースの艇が流れたときに浮上します。'
        out.append(('攻め方（2〜6コース）', [txt]))

    # ---- スタート
    sts = [(c.get('st'), i + 1, c.get('n') or 0) for i, c in enumerate(c1y) if c.get('st') and (c.get('n') or 0) >= 10]
    sta = s.get('sta') or []
    if sts:
        avg = sum(x * n for x, _, n in sts) / sum(n for _, _, n in sts)
        bavg = sum(base['st'][c - 1] * n for _, c, n in sts) / sum(n for _, _, n in sts)
        p = [f'直近1年の平均STは{avg:.2f}（同じコース配分の平均{bavg:.2f}）で、']
        p.append('スタートは速い部類です。' if avg <= bavg - 0.01 else '標準的です。' if avg <= bavg + 0.01 else 'やや遅めです。')
        late = [x for x in sta if x.get('n') and x.get('late') is not None]
        if late:
            ln = sum(x['n'] for x in late)
            lr = sum(x['late'] * x['n'] for x in late) / ln
            if lr >= 12:
                p.append(f'隣の艇より0.05秒以上遅れるスタートが{pct(lr)}あり、出遅れからの展開負けに注意が必要です。')
            elif lr <= 5:
                p.append(f'隣の艇より0.05秒以上遅れるのは{pct(lr)}と少なく、スタートは安定しています。')
        out.append(('スタートの傾向', [''.join(p)]))

    # ---- 得意な場
    ven = s.get('venue') or {}
    vs = [(v['win'], int(j), v) for j, v in ven.items() if (v.get('n') or 0) >= 15]
    if len(vs) >= 3:
        vs.sort(reverse=True)
        top = '、'.join(f'{VEN.get(j, j)}（勝率{w:.2f}・{v["n"]}走）' for w, j, v in vs[:3])
        low = vs[-1]
        out.append(('相性のいい場', [f'GACHIIKUの集計で勝率が高い場は{top}。'
                                       f'一方、{VEN.get(low[1], low[1])}は勝率{low[0]:.2f}（{low[2]["n"]}走）と苦手にしています。']))

    # ---- 舟券の目線
    tips = []
    if c1.get('n', 0) >= 10 and kim and kim[0] and kim[0][0]:
        if kim[0][1] >= base['k'][0][0] + 8:
            tips.append('1コースのときは頭（1着）固定で、相手を絞る買い方が合います')
        elif kim[0][1] <= base['k'][0][0] - 8:
            tips.append('1コースのときでも2・3着付けを押さえ、外の攻め手からの舟券も考えたいところです')
    good = sorted(c for d, c, _ in diffs if d > 5 and c >= 3)
    if good:
        tips.append(f'{"・".join(map(str, good))}コースでは平均以上に舟券に絡むので、外枠でも軽視は禁物です')
    if tips:
        out.append(('舟券の目線（GACHIIKUの見立て）', ['。'.join(tips) + '。']))
    return out


def html(sections, esc):
    if not sections:
        return ''
    body = ''.join(f'<h3>{esc(h)}</h3>' + ''.join(f'<p>{esc(p)}</p>' for p in ps) for h, ps in sections)
    return body
