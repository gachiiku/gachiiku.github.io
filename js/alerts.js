/* =========================================================
   GACHIIKU — 展示の特殊アラート（前づけ・3角）
   スタート展示で前づけ（枠より内のコースに入った）や、3角（3コースの艇がダッシュに引いた）が出たレースを
   ・レース番号や場の枠の色を変える（cls / badge）
   ・新しく出たときに画面の上にお知らせを出す（notify）
   3角は data/exkado.json（展示映像を見て判定したもの）、前づけは today.json の展示コース（exCourse）から。
   ========================================================= */
(() => {
  let exk = { races: {} };
  const subs = [];
  const load = () => fetch('data/exkado.json', { cache: 'no-store' }).then((r) => (r.ok ? r.json() : null))
    .then((d) => { if (d) { const changed = JSON.stringify(d) !== JSON.stringify(exk); exk = d; if (changed) subs.forEach((f) => f()); } })
    .catch(() => {});

  // 進入の動きを見分ける。枠番順に並べたとき、並びを崩した艇（動いた艇）を最少になるよう選ぶ。
  //   mae   … 自分から内のコースに入った（前づけ）
  //   out   … 自分から外のコースに出た（新人が6コースに出る など）
  //   shift … 他の艇が動いたせいで、ずれただけ（進入変化）
  // 例：4号艇が6コースに出て 5・6号艇が4・5コースにずれた → 4号艇 out、5・6号艇 shift（前づけではない）
  function moves(boats, key = 'exCourse') {
    const bs = (boats || []).filter((b) => b[key]).sort((a, b) => a.lane - b.lane);
    const out = {};
    if (!bs.some((b) => b[key] !== b.lane)) return out;
    let best = null;
    for (let m = 0; m < 1 << bs.length; m++) {
      const keep = bs.filter((_, i) => m & (1 << i));
      if (keep.some((b, i) => i && keep[i - 1][key] > b[key])) continue; // 残した艇はコースが枠番順のまま
      // 残す艇が多いほど良い。同じなら、内へ入った艇を「動いた艇」とみる（隣どうしの入れ替わりは外の艇の前づけ）
      // ただし新人が6コースへ出たときは、その新人が動いたとみる（新人の5号艇が6コースに出た → 6号艇は前づけではない）
      // 新人＝B2級か、登録番号5300以上（ここ3年ほどのデビュー）
      const rookie = (b) => b.cls === 'B2' || b.no >= 5300;
      const score = keep.length * 100 - keep.reduce((t, b) => t + Math.max(0, b.lane - b[key]) + (b[key] === 6 && b.lane < 6 && rookie(b) ? 3 : 0), 0);
      if (!best || score > best.score) best = { score, keep: new Set(keep) };
    }
    bs.forEach((b) => {
      if (!best.keep.has(b)) out[b.lane] = b[key] < b.lane ? 'mae' : 'out';
      else if (b[key] !== b.lane) out[b.lane] = 'shift';
    });
    return out;
  }

  // 前づけした艇が4コースより後ろ（4〜6コース）に入ったときは、3コースがダッシュでも3角とは呼ばない
  // （前づけで隊形が深くなっただけで、3コースの艇が自分から引いたのではないため）
  function kadoOk(boats, key = 'exCourse') {
    const mv = moves(boats, key);
    return !(boats || []).some((b) => mv[b.lane] === 'mae' && b[key] >= 4);
  }

  // そのレースのアラート。なければ null
  function info(v, r, date) {
    const mv = moves(r.boats);
    const mae = (r.boats || []).filter((b) => mv[b.lane] === 'mae');
    const ek = exk.date === date ? exk.races[`${v.id}-${r.no}`] : null;
    const kado = !!(ek && ek.k === 1) && kadoOk(r.boats);
    if (!mae.length && !kado) return null;
    const three = (r.boats || []).find((b) => b.exCourse === 3);
    const text = [
      kado ? `3コース${three ? `の${three.lane}号艇` : ''}がダッシュに引いて3角` : '',
      ...mae.map((b) => `${b.lane}号艇が${b.exCourse}コースへ前づけ`),
    ].filter(Boolean).join('・');
    return { kado, mae: mae.length > 0, label: kado && mae.length ? '3角・前づけ' : kado ? '3角' : '前づけ', text };
  }
  const cls = (a) => (a ? (a.kado ? 'is-al is-al-kado' : 'is-al is-al-mae') : '');
  const badge = (a) => (a ? `<span class="al-badge ${a.kado ? 'al-badge--kado' : ''}">${a.kado && a.mae ? '3角・前' : a.kado ? '3角' : '前'}</span>` : '');
  // その場で、まだ終わっていないレースのアラート（締切が近い順）
  const upcoming = (v, date) => v.races.filter((r) => !r.result).map((r) => ({ r, a: info(v, r, date) })).filter((x) => x.a);

  // ---- お知らせ（新しく出たものだけ。同じものは1日1回）
  function toast(v, r, a, href) {
    let box = document.getElementById('al-toasts');
    if (!box) { box = document.createElement('div'); box.id = 'al-toasts'; document.body.appendChild(box); }
    const el = document.createElement('a');
    el.className = `al-toast ${a.kado ? 'al-toast--kado' : ''}`;
    el.href = href;
    el.innerHTML = `<b>展示で${a.label}　${v.name} ${r.no}R</b><span>${a.text}</span><i role="button" aria-label="閉じる">×</i>`;
    el.querySelector('i').addEventListener('click', (e) => { e.preventDefault(); el.remove(); });
    box.appendChild(el);
    setTimeout(() => el.remove(), 20000);
  }
  function notify(venues, date, link) {
    const key = `gachiiku_alert_seen_${date}`;
    let seen;
    try { seen = new Set(JSON.parse(localStorage.getItem(key) || '[]')); } catch (e) { seen = new Set(); }
    const fresh = [];
    venues.filter((v) => v.open).forEach((v) => upcoming(v, date).forEach(({ r, a }) => {
      const id = `${v.id}-${r.no}-${a.label}`;
      if (!seen.has(id)) { seen.add(id); fresh.push({ v, r, a }); }
    }));
    try { localStorage.setItem(key, JSON.stringify([...seen])); } catch (e) { /* 保存できなくても表示はする */ }
    fresh.slice(0, 3).forEach(({ v, r, a }) => toast(v, r, a, link(v, r)));
  }

  window.GALERT = { moves, kadoOk, load, info, cls, badge, upcoming, notify, onChange: (f) => subs.push(f) };
  load();
  setInterval(load, 60 * 1000);
})();
