/* 潮の満ち引き（海水・汽水の場だけ）。気象庁の潮位表（推算値）から、締切時刻の潮と、その潮のときの1コース1着率を出す */
(function () {
  const STN_NAME = { TK: '東京', MI: '舞阪', G5: '形原', ZD: '鬼崎', G3: '四日市港', ZG: '三国', KM: '小松島', TX: '多度津', MM: '水島', Q8: '広島', QA: '徳山', CF: '長府', N1: '日明', QF: '博多', QD: '佐世保' };
  const WORD = ['干潮ごろ・下げ潮', '干潮ごろ・上げ潮', '中くらい・下げ潮', '中くらい・上げ潮', '満潮ごろ・下げ潮', '満潮ごろ・上げ潮'];
  let stats = null;
  const txt = {};
  const loadStats = () => (stats = stats || fetch('data/tide_stats.json').then((r) => (r.ok ? r.json() : null)).catch(() => null));
  const loadTxt = (stn, y) => (txt[stn + y] = txt[stn + y] || fetch(`data/tide/${stn}/${y}.txt`).then((r) => (r.ok ? r.text() : '')).catch(() => ''));

  function parseDay(text, d) {
    const key = d.slice(2, 4) + String(+d.slice(4, 6)).padStart(2, ' ') + String(+d.slice(6)).padStart(2, ' ');
    const line = text.split('\n').find((l) => l.slice(72, 78) === key);
    if (!line) return null;
    const hs = [...Array(24)].map((_, i) => +line.slice(i * 3, i * 3 + 3));
    const ev = (o) => [...Array(4)].map((_, k) => {
      const t = line.slice(o + k * 7, o + k * 7 + 4);
      if (t === '9999' || !t.trim()) return null;
      return { m: (+t.slice(0, 2)) * 60 + (+t.slice(2, 4)), h: +line.slice(o + k * 7 + 4, o + k * 7 + 7) };
    }).filter(Boolean);
    return { hs, hi: ev(80), lo: ev(108) };
  }

  const hm = (m) => `${Math.floor(m / 60)}:${String(m % 60).padStart(2, '0')}`;

  function svg(day, min) {
    const W = 240, H = 44, lo = Math.min(...day.hs), hi = Math.max(...day.hs);
    const y = (h) => H - 4 - ((h - lo) / ((hi - lo) || 1)) * (H - 8);
    const pts = day.hs.map((h, i) => `${(i / 23 * W).toFixed(1)},${y(h).toFixed(1)}`).join(' ');
    const x = Math.min(W, (min / 60) / 23 * W);
    return `<svg class="tide__svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true">
      <polyline points="${pts}" fill="none" stroke="currentColor" stroke-width="2"/>
      <line x1="${x}" x2="${x}" y1="0" y2="${H}" class="tide__now"/></svg>`;
  }

  // el に潮のカードを入れる（潮位表のない場・日は何も出さない）
  async function fill(el, jcd, date, min) {
    if (!el || min == null) return;
    const st = await loadStats();
    const vs = st && st.venues[String(jcd)];
    if (!vs) return;
    const text = await loadTxt(vs.stn, date.slice(0, 4));
    const day = text && parseDay(text, date);
    if (!day) return;
    const t = min / 60, i = Math.min(Math.floor(t), 22), f = t - i;
    const h = day.hs[i] * (1 - f) + day.hs[i + 1] * f;
    const slope = day.hs[Math.min(i + 1, 23)] - day.hs[i];
    const lo = Math.min(...day.hs), hi = Math.max(...day.hs);
    const rel = hi > lo ? (h - lo) / (hi - lo) : 0.5;
    const b = (rel < 1 / 3 ? 0 : rel < 2 / 3 ? 1 : 2) * 2 + (slope > 0 ? 1 : 0);
    const a = vs.all, x = vs.b[b];
    const base = a[0] ? a[1] / a[0] * 100 : null, now = x[0] >= 300 ? x[1] / x[0] * 100 : null;
    const diff = now != null && base != null ? now - base : 0;
    const tone = diff >= 2 ? 'up' : diff <= -2 ? 'down' : '';
    const evs = (l) => l.map((e) => hm(e.m)).join('・') || '—';
    el.innerHTML = `<div class="tide">
      <div class="tide__h"><b>潮</b><span>締切${hm(min)}は <strong>${WORD[b]}</strong>（${Math.round(h)}cm）</span></div>
      ${svg(day, min)}
      <div class="tide__ev"><span>満潮 ${evs(day.hi)}</span><span>干潮 ${evs(day.lo)}</span></div>
      ${now != null ? `<p class="tide__r ${tone ? 'is-' + tone : ''}">この潮のときの1コース1着率 <b>${now.toFixed(1)}%</b>（この場のふだん ${base.toFixed(1)}%・${x[0].toLocaleString()}R）${tone === 'up' ? '：イン有利' : tone === 'down' ? '：インがやや不利' : ''}</p>` : ''}
      <small class="tide__src">潮位は気象庁の潮位表（${STN_NAME[vs.stn] || vs.stn}）の推算値</small></div>`;
  }

  window.GTIDE = { fill };
})();
