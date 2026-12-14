/* =========================================================
   GACHIIKU — AI予想（ガチイク侍）
   出走表のデータだけで、各艇の1着の確率を出し、3連単の買い目を作る。
     強さ = log(コース別1着率) + 0.3×全国勝率の差 + 0.1×モーター2連率の差/10
            + 0.6×展示タイムの差×10 + 0.6×平均STの差×10        （差はそのレース6艇の平均との差）
     コース別1着率は、出走数が少ないと全体の平均（1コース55%…6コース3%）に寄せる
     1着の確率 = 強さのソフトマックス、2・3着は残りの艇で同じ計算（ハーヴィル式）
   重みは過去のレース（data/archive の展示ありのレース）で、1着を一番よく当てる値に合わせた。
   ========================================================= */
(() => {
  const PRI = [55, 14, 12, 10, 6, 3]; // コースごとの全体の1着率（%）
  const W = { nat: 0.3, mot: 0.1, ex: 0.6, st: 0.6 };
  // 過去のレースでの成績（scripts で確かめた数字。重みを変えたら測り直す）
  const BT = { n: 496, win: 58.9, base: 56.9, tri5: 31.7, from: '2026/11/22', to: '2026/11/25' };
  const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const mean = (a) => { const xs = a.filter((x) => x != null); return xs.length ? xs.reduce((s, x) => s + x, 0) / xs.length : null; };

  // boats: [{ b, s }]、courseOf(b)：その艇のコース
  function predict(boats, courseOf) {
    const f = boats.map(({ b, s }) => {
      const c = courseOf(b);
      const a = s && s.c1y ? s.c1y[c - 1] : null;
      const n = a ? a.n : 0, r1 = a && a.r1 != null ? a.r1 : PRI[c - 1];
      return { b, s, c, n, r1: (r1 * n + PRI[c - 1] * 15) / (n + 15), nat: b.nat, mot: b.motor2, ex: b.exTime || null, st: b.st };
    });
    const m = { nat: mean(f.map((x) => x.nat)), mot: mean(f.map((x) => x.mot)), ex: mean(f.map((x) => x.ex)), st: mean(f.map((x) => x.st)) };
    const hasEx = f.every((x) => x.ex);
    f.forEach((x) => {
      x.parts = {
        course: Math.log(Math.max(x.r1, 0.5)),
        nat: x.nat != null ? W.nat * (x.nat - m.nat) : 0,
        mot: x.mot != null ? W.mot * (x.mot - m.mot) / 10 : 0,
        ex: hasEx ? W.ex * (m.ex - x.ex) * 10 : 0,
        st: x.st != null ? W.st * (m.st - x.st) * 10 : 0,
      };
      x.z = Object.values(x.parts).reduce((s, v) => s + v, 0);
    });
    const e = f.map((x) => Math.exp(x.z)), tot = e.reduce((s, v) => s + v, 0);
    f.forEach((x, i) => { x.p = e[i] / tot; });
    // 3連単（ハーヴィル式）
    const tri = [];
    f.forEach((a) => f.forEach((b) => f.forEach((c) => {
      if (a === b || b === c || a === c) return;
      tri.push({ k: [a.b.lane, b.b.lane, c.b.lane], p: a.p * (b.p / (1 - a.p)) * (c.p / (1 - a.p - b.p)) });
    })));
    tri.sort((x, y) => y.p - x.p);
    return { f, tri, hasEx, rank: [...f].sort((x, y) => y.p - x.p) };
  }

  // 侍のひとこと（データから組み立てる。決まった言い回しのみ）
  function talk(pr) {
    const [h, t2, t3] = pr.rank;
    const nm = (x) => `${x.b.lane}号艇 ${esc(x.b.name)}`;
    const lines = [];
    const conf = h.p >= 0.6 ? 'kata' : h.p < 0.35 ? 'kon' : 'futsu';
    if (h.c === 1) lines.push(conf === 'kata' ? `${nm(h)}の逃げ、まず揺るがぬでござる。` : `本命は${nm(h)}の逃げでござる。`);
    else lines.push(`イン受難と見た。${h.c}コースの${nm(h)}を本命に推すでござる。`);
    const ex = pr.hasEx ? [...pr.f].sort((a, b) => a.ex - b.ex)[0] : null;
    if (ex && ex !== h) lines.push(`展示タイム一番の${nm(ex)}${ex.c >= 3 ? 'の攻め' : ''}にも用心めされよ。`);
    else if (t2.c > h.c && t2.c >= 3) lines.push(`相手は外から${t2.c}コースで攻める${nm(t2)}でござる。`);
    else lines.push(`相手筆頭は${nm(t2)}、三番手に${nm(t3)}でござる。`);
    if (conf === 'kon') lines.push('されど、ここは混戦。点数を広げて勝負するがよかろう。');
    if (!pr.hasEx) lines.push('※まだ展示前ゆえ、展示のあとに見直すでござる。');
    return { text: lines.join(''), conf };
  }

  // ---------- 侍v2（scripts/samurai.py が計算した予想・買い目・反省会。data/samurai/日付.json） ----------
  // 学習: 2023〜2026/6の約19万レース。検証（学習に使っていない2026/7〜12/3の2.4万レース）で
  // 3連単の上位10点に入る割合 46.7%→52.3%。買い方の的中率（11/22〜12/1）30.6%→56.7%
  const V2 = { n: 23775, top10: 52.3, top10Old: 46.7 };
  const pc = (v) => (v >= 0.1 ? Math.round(v * 100) : (v * 100).toFixed(1)) + '%';
  // オッズ勝負の理由: 侍が市場（オッズの売れ方）より高く見ている艇と、その理由
  function obWhy(x, nm) {
    const ob = x.ob;
    if (!ob || !ob.bets || !ob.bets.length) return '';
    const lanes = [...new Set(ob.bets.flatMap(([k]) => k.split('-').map(Number)))];
    const out = [];
    if (ob.bt) {
      const gap = lanes.map((l) => ({ l, s3: ob.bt[l - 1][2], m3: ob.bt[l - 1][3], s1: ob.bt[l - 1][0], m1: ob.bt[l - 1][1] }))
        .filter((g) => g.m3 > 0 && g.s3 / g.m3 >= 1.1).sort((a, b) => b.s3 / b.m3 - a.s3 / a.m3).slice(0, 2);
      for (const g of gap) {
        const ups = (x.why && x.why[g.l - 1] || []).filter(([s]) => s === '+').map(([, t]) => esc(t));
        out.push(`<li><span class="ln ln-${g.l}">${g.l}</span><div><b>${nm(g.l - 1)}</b>：侍は3着以内を<b>${pc(g.s3)}</b>と見ているのに、オッズの売れ方では<b>${pc(g.m3)}</b>しか買われていない`
          + `${g.s1 / Math.max(g.m1, 1e-3) >= 1.2 && g.s1 >= 0.05 ? `（1着も 侍${pc(g.s1)}・市場${pc(g.m1)}）` : ''}。`
          + `${ups.length ? `<small>侍が高く見ている理由：${ups.join('・')}</small>` : ''}</div></li>`);
      }
    }
    const best = ob.bets.reduce((m, b) => (b[3] > m[3] ? b : m), ob.bets[0]);
    const head = `${best[0]}は${best[2]}倍。侍の見立て${best[5] != null ? `（${pc(best[5])}）` : ''}とオッズの売れ方${best[6] != null ? `（${pc(best[6])}）` : ''}を混ぜると、100円が平均${Math.round(best[3] * 100)}円で返ってくる計算（期待値${best[3]}）。`;
    return `<div class="ai-obwhy"><p class="ai-obwhy__h"><b>なぜ穴勝負？</b>${head}市場が見落としていると侍が考える艇：</p>
      ${out.length ? `<ul class="ai-whys">${out.join('')}</ul>` : '<p class="ai-ob__skip">（この日の記録には艇ごとの比較がありません）</p>'}</div>`;
  }
  // レースページの上に出す告知（締切8分前ごろに決まる）
  function obBanner(x, result) {
    if (!x || !x.ob || !x.ob.src) return '';
    const ob = x.ob;
    if (!ob.bets.length) return '';
    const best = Math.max(...ob.bets.map((b) => b[3]));
    const done = result && result.order && 'ret' in ob;
    return `<a class="ai-obb ${done ? (ob.ret ? 'is-hit' : 'is-miss') : ''}" href="#ai-ob"><b>侍の穴勝負レース</b>
      <span>${ob.bets.length}点・期待値最大${best}${done ? `・${ob.ret ? `的中 ${ob.ret.toLocaleString()}円` : '外れ'}` : `・締切${x.dl - (ob.t ?? x.dl)}分前のオッズで決定`}</span><i>理由と買い目 ↓</i></a>`;
  }
  function cardV2(x, boats, result) {
    const nm = (i) => esc(x.nm ? x.nm[i] : boats[i].b.name);
    const idx = [0, 1, 2, 3, 4, 5].sort((a, b) => x.p[b] - x.p[a]);
    const h = idx[0], t2 = idx[1];
    const conf = x.p[h] >= 0.6 ? ['堅い', 'is-kata'] : x.p[h] < 0.35 ? ['混戦', 'is-kon'] : ['本線', 'is-futsu'];
    const say = [];
    say.push(x.c[h] === 1 ? (x.p[h] >= 0.6 ? `${h + 1}号艇 ${nm(h)}の逃げ、まず揺るがぬでござる。` : `本命は${h + 1}号艇 ${nm(h)}の逃げでござる。`)
      : `イン受難と見た。${x.c[h]}コースの${h + 1}号艇 ${nm(h)}を本命に推すでござる。`);
    say.push(`相手筆頭は${t2 + 1}号艇 ${nm(t2)}。`);
    const cover = x.bets.reduce((s, [k]) => s + ((x.tri.find((t) => t[0] === k) || [0, 0])[1]), 0);
    say.push(x.sk ? '本命の組でも当たる見込みが薄い。このレースは見送るでござる。' : x.bets.length ? `買い目は${x.bets.length}点、当たる見込みはおよそ${Math.round(cover * 100)}%でござる。` : 'オッズが低すぎて儲からぬゆえ、見送るでござる。');
    if (!x.ex) say.push('※まだ展示前ゆえ、展示のあとに見直すでござる。');
    const mark = ['◎', '○', '▲', '△', '×', ''];
    const bars = idx.map((i, r) => {
      const P = x.P[i];
      return `<li><span class="ai-mk">${mark[r]}</span><span class="ln ln-${i + 1}">${i + 1}</span>
      <span class="ai-nm">${nm(i)}<small>${x.c[i]}コース・2連 ${Math.round((P[0] + P[1]) * 100)}%・3連 ${Math.round((P[0] + P[1] + P[2]) * 100)}%</small></span>
      <span class="ai-bar"><i style="width:${(x.p[i] * 100).toFixed(1)}%"></i></span><b>${(x.p[i] * 100).toFixed(1)}%</b></li>`;
    }).join('');
    const why = idx.slice(0, 4).filter((i) => x.why[i] && x.why[i].length).map((i) => `<li><span class="ln ln-${i + 1}">${i + 1}</span><div>${x.why[i].map(([s, t]) => `<span class="ai-why ${s === '+' ? 'is-up' : 'is-down'}">${s === '+' ? '▲' : '▼'} ${esc(t)}</span>`).join('')}</div></li>`).join('');
    // 見立てメモ：予想家の見立て（Xの投稿を言い換えたもの）とリプレイ実測。侍の確率には入れていない
    const ntl = (x.nt || []).map((l, i) => (l && l.length ? `<li><span class="ln ln-${i + 1}">${i + 1}</span><div>${l.map(([s, t, src]) => `<span class="ai-why ai-nt ${s === '+' ? 'is-up' : s === '-' ? 'is-down' : ''}">${s === '+' ? '▲' : s === '-' ? '▼' : '◆'} ${esc(t)}<small>${esc(src)}</small></span>`).join('')}</div></li>` : '')).join('');
    const hitKey = result && result.order ? result.order.slice(0, 3).join('-') : null;
    const bets = x.bets.map(([k, y, o]) => `<li class="${hitKey === k ? 'is-hit' : ''}">${k.split('-').map((l) => `<span class="ln ln-${l}">${l}</span>`).join('<i>-</i>')}${o ? `<small>${o}倍→${(Math.floor(y / 100) * o * 100).toLocaleString(undefined, { maximumFractionDigits: 0 })}円</small>` : ''}<b>${y.toLocaleString()}円</b>${hitKey === k ? '<em>的中</em>' : ''}</li>`).join('');
    const rv = x.rev;
    const rev = rv ? `<div class="ai-rev ai-rev--${rv.v}"><h5 class="rp-sub">侍の反省会</h5><p class="ai-rev__h">${esc(rv.head)}<small>${x.ret ? `払戻 ${x.ret.toLocaleString()}円 / 5,000円` : '-5,000円'}</small></p>
      <ul>${rv.lines.map((t) => `<li>${esc(t)}</li>`).join('')}</ul>
      ${rv.learn && rv.learn.length ? `<p class="ai-rev__l">次に活かす（答え合わせの補正）</p><ul class="ai-rev__learn">${rv.learn.map((l) => `<li>${esc(l.text)}</li>`).join('')}</ul>` : ''}</div>` : '';
    return `<div class="card ai">
      <h4 class="card__h">AI予想 <small>ガチイク侍がデータで斬る</small>${x.ob && x.ob.bets && x.ob.bets.length ? '<span class="ai-conf is-ana">穴勝負</span>' : ''}<span class="ai-conf ${conf[1]}">${conf[0]}</span></h4>
      <div class="ai-head"><img class="ai-sam" src="img/samurai.svg?v=2" alt="ガチイク侍" width="96" height="96">
        <div class="ai-say"><b>ガチイク侍</b><p>${say.join('')}</p></div></div>
      <div class="ai-grid">
        <div><h5 class="rp-sub">1着の確率</h5><ol class="ai-rank">${bars}</ol></div>
        <div><h5 class="rp-sub">3連単 侍の買い目 <small>5,000円・${x.bets.length}点${x.gm ? '・ガミなし' : ''}</small></h5>
          ${x.bets.length ? `<ol class="ai-bets">${bets}</ol>` : `<p class="ai-ob__skip">見送り：${x.sk ? `侍の本命の組が${Math.round((x.tri[0] || [0, 0])[1] * 100)}%と自信が足りないため、このレースは買いません（12%以上のレースだけ買います）。` : 'どの組もオッズが低く、当たっても5,000円を下回るため買いません。'}</p>`}
          ${x.gm && x.bets.length ? `<p class="ai-ob__skip">締切前のオッズで、どれが当たっても5,000円以上戻るように配分しています（締切までにオッズが下がると届かないことがあります）。</p>`
            : (!result && !x.sk ? '<p class="ai-ob__skip">仮の配分です。締切の8分前ごろにオッズを見て、ガミらない（当たっても損しない）配分に組み直します。</p>' : '')}</div>
      </div>
      ${x.ob && x.ob.src ? `<div class="ai-ob" id="ai-ob"><h5 class="rp-sub">オッズ勝負 <small>${x.ob.src === 'pre' ? '締切前のオッズで判断' : '締切時オッズで計算（参考）'}・期待値1.2以上だけ</small></h5>
        ${x.ob.bets.length ? `<ol class="ai-bets">${x.ob.bets.map(([k, y, o, e, , p, q]) => `<li class="${hitKey === k ? 'is-hit' : ''}">${k.split('-').map((l) => `<span class="ln ln-${l}">${l}</span>`).join('<i>-</i>')}<small>${o}倍・期待値${e}${p != null ? `<br>侍${pc(p)}・市場${pc(q)}` : ''}</small><b>${y.toLocaleString()}円</b>${hitKey === k ? '<em>的中</em>' : ''}</li>`).join('')}</ol>${obWhy(x, nm)}`
          : '<p class="ai-ob__skip">見送り：侍の見立てとオッズを比べて、期待値1.2以上の組がありませんでした。</p>'}</div>`
        : (!result ? '<p class="ai-ob__skip">オッズ勝負：締切の8分前ごろにオッズを見て、買うか見送るかを決めます。</p>' : '')}
      ${why ? `<h5 class="rp-sub">侍の読み <small>▲上げた理由・▼下げた理由</small></h5><ul class="ai-whys">${why}</ul>` : ''}
      ${ntl ? `<h5 class="rp-sub">侍の見立てメモ <small>予想家の見立て・リプレイ実測（確率にはまだ入れていません）</small></h5><ul class="ai-whys">${ntl}</ul>` : ''}
      ${rev}
      <a class="ai-ledger" href="samurai.html?d=${esc(x.date || '')}">侍のこの日の収支・反省会を見る ›</a>
      <p class="rp-def">場のコース別の傾向、選手のコース別成績・ST・決まり手の癖（1コースの負け方×攻める艇の勝ち方）、勝率・モーター・展示タイム、そしてレースが終わるたびの答え合わせ（モーターと選手が侍の見込みより何点上・下で走っているか）から、1着・2着・3着を別々に計算します。重みは2023〜2026年6月の約19万レースで学習。学習に使っていない${V2.n.toLocaleString()}レース（2026/7〜12/3）で、3連単の上位10点に入る割合 ${V2.top10}%（旧侍 ${V2.top10Old}%）。買い目は確率の合計が55%に届くまで（5〜24点）、5,000円を確率に比例して配ります。当たりを約束するものではありません。舟券は20歳になってから、ご自身の判断で。</p>
    </div>`;
  }

  function card(boats, courseOf, result, led) {
    if (boats.length < 6) return '';
    if (led) return cardV2(led, boats, result);
    const pr = predict(boats, courseOf);
    const tk = talk(pr);
    const CONF = { kata: ['堅い', 'is-kata'], futsu: ['本線', 'is-futsu'], kon: ['混戦', 'is-kon'] }[tk.conf];
    const mark = ['◎', '○', '▲', '△', '×', ''];
    const bars = pr.rank.map((x, i) => `<li><span class="ai-mk">${mark[i]}</span><span class="ln ln-${x.b.lane}">${x.b.lane}</span>
      <span class="ai-nm">${esc(x.b.name)}<small>${x.c}コース</small></span>
      <span class="ai-bar"><i style="width:${(x.p * 100).toFixed(1)}%"></i></span><b>${(x.p * 100).toFixed(1)}%</b></li>`).join('');
    const top = pr.tri.slice(0, 5);
    const hitKey = result && result.order ? result.order.join('-') : null;
    const tri = top.map((t, i) => `<li class="${hitKey === t.k.join('-') ? 'is-hit' : ''}"><small>${i + 1}</small>${t.k.map((l) => `<span class="ln ln-${l}">${l}</span>`).join('<i>-</i>')}<b>${(t.p * 100).toFixed(1)}%</b>${hitKey === t.k.join('-') ? '<em>的中</em>' : ''}</li>`).join('');
    const sum5 = top.reduce((s, t) => s + t.p, 0);
    const res = result && result.order ? `<p class="ai-res">結果 ${result.order.join('-')}：${hitKey && top.some((t) => t.k.join('-') === hitKey) ? '<b class="is-hit">3連単的中</b>' : result.order[0] === pr.rank[0].b.lane ? '<b>本命1着</b>（3連単は外れ）' : '外れ'}</p>` : '';
    return `<div class="card ai">
      <h4 class="card__h">AI予想 <small>ガチイク侍がデータで斬る</small><span class="ai-conf ${CONF[1]}">${CONF[0]}</span></h4>
      <div class="ai-head"><img class="ai-sam" src="img/samurai.svg?v=2" alt="ガチイク侍" width="96" height="96">
        <div class="ai-say"><b>ガチイク侍</b><p>${tk.text}</p></div></div>
      <div class="ai-grid">
        <div><h5 class="rp-sub">1着の確率</h5><ol class="ai-rank">${bars}</ol></div>
        <div><h5 class="rp-sub">3連単 おすすめ5点 <small>5点で${(sum5 * 100).toFixed(0)}%</small></h5><ol class="ai-tri">${tri}</ol>${res}</div>
      </div>
      <a class="ai-ledger" href="samurai.html">侍が1レース5,000円ずつ買ったら？ 今日の収支を見る ›</a>
      <p class="rp-def">コース別1着率（直近1年）・全国勝率・モーター2連率・展示タイム・平均STから計算した確率です${pr.hasEx ? '' : '（展示前なので展示タイムは入っていません）'}。過去${BT.n}レース（${BT.from}〜${BT.to}）で試した成績：本命の1着 ${BT.win}%（1号艇がいつも1着とした場合 ${BT.base}%）、3連単5点の的中 ${BT.tri5}%。当たりを約束するものではありません。舟券は20歳になってから、ご自身の判断で。</p>
    </div>`;
  }

  // ---------- 穴予想（アナ姫） ----------
  // 機力や級だけでなく、選手の特徴から「展開」を読む穴予想。
  //   1) 1コースの崩れやすさ：イン逃げ率と、負け方（差され・捲られ・捲られ差し）の割合（直近1年。SG・G1開催ならSG・G1だけ）
  //      1コースの舟足（出足・伸び足）、2コースよりスタートが遅い、F持ち で増減
  //   2) 攻める艇：2〜6コースの艇の、そのコースでの差し・捲り・捲り差しの割合を、
  //      1コースの負け方と合わせ（捲られやすいイン×捲りの多い艇 など）、舟足（捲り＝伸び足、差し・捲り差し＝出足）と
  //      コース別平均ST（内の艇より早いと捲りやすい。F持ちは遅く見る）で増減
  //   3) 展開の恩恵：内の艇が捲りに行くと、その外の艇の捲り差しが届きやすい
  //   この「展開の確率」を、侍のAIの確率に25%混ぜたものが「アナ姫の1着確率」。
  //   人気の目安（コース別1着率と全国勝率だけ）より1.3倍以上高く、10%以上ある艇を穴とし、その艇の1着から5点。
  const ANA = { minP: 0.10, ratio: 1.3, mix: 0.25 };
  const ABT = { n: 945, cover: 243, hit: 11.1, roi: 99, avg: 4441, from: '2026/11/22', to: '2026/11/27' };
  const shrink = (p, n, prior, k = 10) => (p * n + prior * k) / (n + k);

  function scenario(pr, opt) {
    const by = {};
    pr.f.forEach((x) => { by[x.c] = x; });
    const big = !!opt.big;
    const kimOf = (x) => {
      const k = x.s && x.s.kimt ? (x.s.kimt[big ? 'big' : 'all'] || {})['1y'] : null;
      let r = k ? k[x.c - 1] : null;
      if ((!r || !r[0]) && x.s && x.s.kimt) r = x.s.kimt.all['1y'][x.c - 1];
      return r && r[0] ? r : null;
    };
    const avst = (x) => {
      const a = x.s && x.s.c1y ? x.s.c1y[x.c - 1] : null;
      return (a && a.st ? a.st : (x.b.st || 0.17)) + 0.02 * Math.min(x.b.f || 0, 2);
    };
    const ai = (x) => (opt.motorAi && opt.motorAi(x.b)) || { de: 3, nobi: 3, iki: 3 };
    pr.f.forEach((x) => { x.ast = avst(x); x.ai = ai(x); x.kim = kimOf(x); });
    const inn = by[1];
    if (!inn) return null;
    const ki = inn.kim, n1 = ki ? ki[0] : 0;
    const raw = { esc: ki ? ki[1] : null, sasare: ki ? ki[2] : null, makurare: ki ? ki[3] : null, mksare: ki ? ki[4] : null, n: n1 };
    let esc = shrink(ki ? ki[1] : 55, n1, 55), sasare = shrink(ki ? ki[2] : 14, n1, 14), makurare = shrink(ki ? ki[3] : 13, n1, 13), mksare = shrink(ki ? ki[4] : 8, n1, 8);
    esc *= 1 + 0.08 * (inn.ai.de - 3) + 0.05 * (inn.ai.nobi - 3);
    const late = by[2] ? Math.max(0, inn.ast - by[2].ast - 0.02) : 0;
    esc *= 1 - 3 * late;
    if ((inn.b.f || 0) >= 1) esc *= 0.93;
    esc = Math.min(Math.max(esc, 15), 85) / 100;
    const att = {};
    for (let c = 2; c <= 6; c++) {
      const x = by[c];
      if (!x) continue;
      const k = x.kim, n = k ? k[0] : 0;
      let sashi = shrink(k ? k[2] : 0, n, [0, 0, 10, 4, 3, 2, 1][c]);
      let mak = shrink(k ? k[3] : 0, n, [0, 0, 3, 6, 6, 3, 2][c]);
      let mks = shrink(k ? k[4] : 0, n, [0, 0, 1, 4, 5, 4, 2][c]);
      const gap = by[c - 1] ? by[c - 1].ast - x.ast : 0;
      mak *= (1 + 0.25 * (x.ai.nobi - 3)) * (1 + 6 * Math.max(-0.1, Math.min(gap, 0.08))) * Math.pow(makurare / 13, 0.7);
      sashi *= (1 + 0.15 * (x.ai.de - 3)) * Math.pow(sasare / 14, 0.7);
      mks *= (1 + 0.2 * (x.ai.de - 3)) * Math.pow(mksare / 8, 0.7);
      att[c] = { sashi, mak, mks, gap, boost: 0 };
    }
    for (let c = 4; c <= 6; c++) {
      if (att[c] && att[c - 1]) { const bst = att[c - 1].mak / 15; att[c].mks *= 1 + bst; att[c].boost = bst; }
    }
    const tot = {};
    Object.keys(att).forEach((c) => { tot[c] = att[c].sashi + att[c].mak + att[c].mks; });
    const T = Object.values(tot).reduce((s, v) => s + v, 0) || 1;
    const q = { 1: esc };
    Object.keys(tot).forEach((c) => { q[c] = (1 - esc) * tot[c] / T; });
    let sum = 0;
    pr.f.forEach((x) => { x.sp = ANA.mix * (q[x.c] || 0) + (1 - ANA.mix) * x.p; sum += x.sp; });
    pr.f.forEach((x) => { x.sp /= sum; x.att = att[x.c] || null; });
    // 3連単（ハーヴィル式）
    const tri = [];
    pr.f.forEach((a) => pr.f.forEach((b) => pr.f.forEach((c) => {
      if (a === b || b === c || a === c) return;
      tri.push({ k: [a.b.lane, b.b.lane, c.b.lane], p: a.sp * (b.sp / (1 - a.sp)) * (c.sp / (1 - a.sp - b.sp)) });
    })));
    tri.sort((x, y) => y.p - x.p);
    return { by, inn, esc, raw, tri };
  }

  function ana(pr, opt) {
    const z0 = pr.f.map((x) => x.parts.course + x.parts.nat);
    const e0 = z0.map((v) => Math.exp(v)), t0 = e0.reduce((s, v) => s + v, 0);
    pr.f.forEach((x, i) => { x.q = e0[i] / t0; });
    const sc = scenario(pr, opt);
    if (!sc) return { sc: null, opt };
    const fav = [...pr.f].sort((a, b) => b.sp - a.sp)[0];
    const cand = pr.f.filter((x) => x !== fav && x.sp >= ANA.minP && x.sp / x.q >= ANA.ratio);
    if (!cand.length) return { sc, fav, opt };
    const a = cand.reduce((m, x) => (x.sp / x.q > m.sp / m.q ? x : m));
    return { sc, fav, a, opt, tri: sc.tri.filter((t) => t.k[0] === a.b.lane).slice(0, 5) };
  }

  // 根拠（選手の特徴から読んだ展開）
  function anaReasons(pr, x) {
    const { sc, a } = x;
    const out = [];
    const nm = (y) => `${y.b.lane}号艇 ${esc(y.b.name)}`;
    const p0 = (v) => (v == null ? '—' : `${Math.round(v)}%`);
    const inn = sc.inn, r = sc.raw;
    if (r.n) {
      const lose = [['差され', r.sasare], ['捲られ', r.makurare], ['捲られ差し', r.mksare]].sort((p, q) => q[1] - p[1]);
      out.push(['1コース', `${nm(inn)}のイン逃げ率 ${p0(r.esc)}（${r.n}走）。負け方は${lose[0][0]} ${p0(lose[0][1])}が一番多い`]);
    } else out.push(['1コース', `${nm(inn)}は1コースのデータが少ない`]);
    const flags = [];
    if ((inn.b.f || 0) >= 1) flags.push(`F${inn.b.f}持ちでスタートは慎重になりやすい`);
    if (inn.ai.de <= 2 || inn.ai.nobi <= 2) flags.push(`舟足は出足${inn.ai.de}・伸び足${inn.ai.nobi}と見劣り`);
    if (pr.f.find((y) => y.c === 2) && inn.ast - pr.f.find((y) => y.c === 2).ast > 0.02) flags.push('2コースより平均STが遅い');
    if (flags.length) out.push(['イン不安', flags.join('、')]);
    // 隊形・調整（確率には入れず、読みの材料として出す。過去のレースで確率への効き目が確かめられないため）
    const form = [];
    const moved = pr.f.filter((y) => y.b.exCourse && y.b.exCourse !== y.b.lane);
    if (moved.length) {
      const mv = window.GALERT ? GALERT.moves(pr.f.map((y) => y.b)) : {};
      const mae = moved.filter((y) => mv[y.b.lane] === 'mae').map((y) => `${y.b.lane}号艇が${y.b.exCourse}コースへ前づけ`);
      const outs = moved.filter((y) => mv[y.b.lane] === 'out').map((y) => `${y.b.lane}号艇が${y.b.exCourse}コースに出た`);
      form.push(`展示で進入が変化（${mae.concat(outs).join('・') || moved.map((y) => `${y.b.lane}号艇→${y.b.exCourse}コース`).join('・')}）`);
    }
    const c3 = pr.f.find((y) => y.c === 3);
    if (x.opt.exKado && c3) form.push(`展示で3角：3コースの${nm(c3)}がダッシュに引き、スローは2艇だけ`);
    else if (c3 && window.GTAG && GTAG.kadoCount(c3.b.no)) form.push(`3コースの${nm(c3)}は本番で3角にした歴あり（${GTAG.kadoCount(c3.b.no)}回）`);
    const c2 = pr.f.find((y) => y.c === 2);
    if (c2 && window.GTAG) { const m = GTAG.marks(c2.b.no, 2).find(([l]) => l === '握'); if (m) form.push(`2コースの${nm(c2)}は握る傾向（${m[1].replace(/^2コース握り率 /, '')}）。3・4コースの捲るすき間が狭くなる`); }
    pr.f.filter((y) => y.b.tilt != null && y.b.tilt >= 1.5 && y.c < 6).forEach((y) => {
      const out1 = pr.f.find((z) => z.c === y.c + 1);
      form.push(`${nm(y)}はチルト+${y.b.tilt}で伸び型${out1 ? `。外の${out1.b.lane}号艇はこの艇をマークして捲り差しを狙える` : ''}`);
    });
    if (form.length) out.push(['隊形', form.join('／')]);
    if (a) {
      const t = a.att || {};
      const way = [['差し', t.sashi || 0], ['捲り', t.mak || 0], ['捲り差し', t.mks || 0]].sort((p, q) => q[1] - p[1])[0][0];
      const k = a.kim;
      const rate = k ? { 差し: k[2], 捲り: k[3], 捲り差し: k[4] }[way] : null;
      out.push(['攻め手', `${nm(a)}は${a.c}コースからの${way}が${rate != null ? ` ${p0(rate)}（${k[0]}走）` : '武器'}`]);
      out.push(['舟足', `出足${a.ai.de}・行き足${a.ai.iki}・伸び足${a.ai.nobi}（モーターのAI評価）`]);
      const st = [`${a.c}コースの平均ST .${String(Math.round(a.ast * 100)).padStart(2, '0')}`];
      if (t.gap > 0.01) st.push(`内の艇より ${t.gap.toFixed(2)} 早い`);
      if ((a.b.f || 0) >= 1) st.push(`F${a.b.f}持ち`);
      out.push(['スタート', st.join('・')]);
      if (t.boost > 0.15) {
        const inner = pr.f.find((y) => y.c === a.c - 1);
        out.push(['展開', `内の${nm(inner)}が捲りに行けば、その外から捲り差しが届く形`]);
      }
      out.push(['期待値', `アナ姫の1着確率 ${(a.sp * 100).toFixed(1)}% に対し、コースと勝率だけの人気の目安は ${(a.q * 100).toFixed(1)}%`]);
    }
    return out;
  }

  function anaTalk(pr, x) {
    if (!x.sc) return 'あら、今回はデータが足りませんの。見送りですわ。';
    const r = x.sc.raw;
    const inn = x.sc.inn;
    const lose = r.n ? [['差され', r.sasare], ['捲られ', r.makurare], ['捲られ差し', r.mksare]].sort((p, q) => q[1] - p[1])[0][0] : null;
    if (!x.a) return `${inn.b.lane}号艇 ${esc(inn.b.name)}のイン戦は${Math.round(x.sc.esc * 100)}%ほどと見ますわ。崩れる筋も人気どおりで、わたくしの眼鏡にかなう穴は見当たりませんの。今回は見送りですわ。`;
    const a = x.a, t = a.att || {};
    const way = [['差し', t.sashi || 0], ['捲り', t.mak || 0], ['捲り差し', t.mks || 0]].sort((p, q) => q[1] - p[1])[0][0];
    const lines = [`見つけましたわ！ ${a.b.lane}号艇 ${esc(a.b.name)}（${a.c}コース）の${way}ですの。`];
    if (lose) lines.push(`1号艇 ${esc(inn.b.name)}は${lose}負けが目立ちますから、${way === '差し' || way === '捲り差し' ? '内が空く' : '外から叩かれる'}形がありますわ。`);
    if (t.boost > 0.15) lines.push(`内の艇が捲りに行けば、その外から捲り差しがきれいに決まりますわよ。`);
    else if (way === '捲り' && t.gap > 0.01) lines.push('スタートで内より前に出られる分、伸びで押し切れますわ。');
    lines.push('級や勝率だけでは見過ごされそうな一撃、お狙いあそばせ。');
    if (!pr.hasEx) lines.push('まだ展示前ですから、展示のあとにもう一度見て差し上げますわ。');
    return lines.join('');
  }

  // opt: { big: SG・G1開催か, motorAi: (b) => {de, iki, nobi}, exKado: 展示で3角だったか, sam: 侍のこのレースの記録 }
  // 買い目（v2）: 締切前のオッズ50倍以上の組から、侍の確率と市場の確率を混ぜた期待値1.3以上を最大10点。1レース5,000円を、どれが当たっても回収率800%以上になるように配分。侍の確率で買い目のどれかが当たる確率が7%以上のレースだけ買う（サーバーの samurai.py で決める。12/13は最大5点・1点200円）
  const ABT2 = { n: 232, all: 920, hit: 14, roi: 141.9, days: 8, from: '12/5', to: '12/12', best: '208,700円（12/12 唐津6R）' };
  function anaCard(boats, courseOf, result, opt = {}) {
    if (boats.length < 6) return '';
    const pr = predict(boats, courseOf);
    const x = ana(pr, opt);
    const an = opt.sam && opt.sam.an;
    const hitKey = result && result.order ? result.order.join('-') : null;
    const reasons = x.sc ? anaReasons(pr, x) : [];
    const why = reasons.length ? `<dl class="ana-why">${reasons.map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join('')}</dl>` : '';
    const bets = an && an.bets ? an.bets : [];
    const spent = bets.reduce((t, b) => t + b[1], 0);
    const minRet = bets.length ? Math.floor(Math.min(...bets.map((b) => b[2] * b[1]))) : 0;
    let state, talk;
    if (bets.length) {
      state = ['大穴あり', 'is-ana'];
      talk = `見つけましたわ！ 締切前のオッズが50倍以上の組から、わたくしの見立てで期待値の高い${bets.length}点ですの${an.hp ? `（どれかが当たる見込み${(an.hp * 100).toFixed(1)}%）` : ''}。${bets.length > 1 ? `${spent.toLocaleString()}円をオッズに合わせて配分しましたから、どれか1つでも当たれば` : `${spent.toLocaleString()}円を1点に入れましたから、当たれば`}${minRet.toLocaleString()}円以上、回収率${Math.floor(minRet / spent * 100).toLocaleString()}%以上になりますわ。`;
    } else if (an && an.src && an.hp) {
      state = ['見送り', 'is-futsu'];
      talk = `狙える大穴はありましたけれど、当たる見込みが${(an.hp * 100).toFixed(1)}%で、わたくしの基準の7%に届きませんの。しっかり当てに行けるレースだけ買いますわ。今回は見送りですの。`;
    } else if (an && an.src) {
      state = ['見送り', 'is-futsu'];
      talk = '50倍以上の組をすべて見ましたけれど、オッズに見合う組はありませんでしたわ。今回は見送りですの。';
    } else if (!result) {
      state = ['オッズ待ち', 'is-futsu'];
      talk = '締切の8分前ごろにオッズを見て、50倍以上の大穴から選んで差し上げますわ。';
    } else {
      state = ['記録なし', 'is-futsu'];
      talk = 'このレースは締切前のオッズが取れず、大穴の判断をしていませんわ。';
    }
    const ret = an && 'ret' in an ? an.ret : null;
    const list = bets.length ? `<ol class="ai-bets">${bets.map(([k, y, o, e, p, q]) => `<li class="${hitKey === k ? 'is-hit' : ''}">${k.split('-').map((l) => `<span class="ln ln-${l}">${l}</span>`).join('<i>-</i>')}<small>${o}倍・期待値${e}<br>侍${pc(p)}・市場${pc(q)}</small><b>${y.toLocaleString()}円</b>${hitKey === k ? '<em>的中</em>' : ''}</li>`).join('')}</ol>
      ${ret != null ? `<p class="ai-res">${ret ? `<b class="is-hit">大穴的中！</b> 払戻 ${ret.toLocaleString()}円 / 投資 ${spent.toLocaleString()}円（回収率 ${Math.round(ret / spent * 100).toLocaleString()}%）` : `外れ（-${spent.toLocaleString()}円）`}</p>` : ''}` : '';
    const read = x.a ? `<p class="ana-read">展開で見ると、${x.a.b.lane}号艇 ${esc(x.a.b.name)}（${x.a.c}コース）が人気の目安より${(x.a.sp / x.a.q).toFixed(1)}倍走れると見ていますわ。</p>` : '';
    return `<div class="card ai ai--ana">
      <h4 class="card__h">穴予想 <small>アナ姫が50倍以上の大穴だけを狙いますわ</small><span class="ai-conf ${state[1]}">${state[0]}</span></h4>
      <div class="ai-head"><img class="ai-sam" src="img/anahime.svg?v=1" alt="アナ姫" width="96" height="96">
        <div class="ai-say"><b>アナ姫</b><p>${talk}</p></div></div>
      ${list ? `<h5 class="rp-sub">3連単 大穴 <small>締切前オッズ50倍以上・${spent.toLocaleString()}円を配分・どれが当たっても${Math.floor(minRet / spent * 100).toLocaleString()}%以上</small></h5>${list}` : ''}
      ${why || read ? `<h5 class="rp-sub">展開の読み</h5>${read}${why}` : ''}
      <a class="ai-ledger" href="samurai.html#ana">アナ姫の収支を見る ›</a>
      <p class="rp-def">締切の8分前ごろのオッズで、3連単120通りのうち<b>50倍以上の組だけ</b>を見ます。侍のAIの確率とオッズの売れ方（市場の確率）を混ぜ、「混ぜた確率×オッズ」（期待値）が1.3以上の組を高い順に最大10点選び、1レース5,000円を「どれが当たっても払戻が4万円（回収率800%）以上」になるようにオッズに合わせて配分します（100円単位。高いオッズの組ほど少なく、低いオッズの組ほど多く買います。800%に届かない組は入れません）。さらに<b>レースを選びます</b>：侍の確率で「買い目のどれかが当たる確率」が7%以上のレースだけ買い、届かないレースは見送ります。締切までにオッズが下がると800%に届かないことがあります。大穴なので通算の回収率は800%になりません：${ABT2.from}〜${ABT2.to}（${ABT2.days}日）の締切前オッズで試すと、選ぶ前の${ABT2.all}レースから${ABT2.n}レースに絞って、的中${ABT2.hit}回（約17レースに1回）、回収率${ABT2.roi}%、最高払戻 ${ABT2.best}。展開の読みは、1コースの負け方と各艇の決まり手・舟足・STから見た参考です。当たりを約束するものではありません。舟券は20歳になってから、ご自身の判断で。</p>
    </div>`;
  }

  window.GAI = { predict, card, anaCard, obBanner };
})();
