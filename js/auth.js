// GACHIIKU 会員ログイン（Googleログイン）と、選手・モーターのメモ
//   保存先: Firestore  users/{uid}/notes/{key}  { text, label, updatedAt }
//   key: 選手 r_<登番>、モーター m_<場コード>_<機番>
//   画面側は <div class="memo-box" data-memo="key" data-label="表示名"> と
//   <span class="memo-mk" data-memo="key"> を置くだけ。中身はこのファイルが入れる。
import { initializeApp } from 'https://www.gstatic.com/firebasejs/13.5.1/firebase-app.js';
import { getAuth, onAuthStateChanged, GoogleAuthProvider, signInWithPopup, signInWithRedirect, signOut }
  from 'https://www.gstatic.com/firebasejs/13.5.1/firebase-auth.js';
import { getFirestore, collection, getDocs, doc, setDoc, deleteDoc, serverTimestamp }
  from 'https://www.gstatic.com/firebasejs/13.5.1/firebase-firestore.js';

// ウェブ用の公開設定（サイトに埋め込む前提の値。守りは Firestore のルールで行う）
const app = initializeApp({
  apiKey: 'AIzaSyA6M4nNxEDGxNrcxkFmyLC7Fld9vVUWHFo',
  authDomain: 'gachiiku-ca1b0.firebaseapp.com',
  projectId: 'gachiiku-ca1b0',
  storageBucket: 'gachiiku-ca1b0.firebasestorage.app',
  messagingSenderId: '558177422706',
  appId: '1:558177422706:web:2a774c4734a42abd7ca1eb',
});
const auth = getAuth(app);
const db = getFirestore(app);
const MAX = 1000;  // 1件のメモの文字数

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
let user = null;
let notes = {};      // key → { text, label, at }
let loaded = false;

// ---------- ログイン ----------
async function login() {
  const p = new GoogleAuthProvider();
  p.setCustomParameters({ prompt: 'select_account' });
  try {
    await signInWithPopup(auth, p);
  } catch (e) {
    if (e && (e.code === 'auth/popup-blocked' || e.code === 'auth/operation-not-supported-in-this-environment')) return signInWithRedirect(auth, p);
    if (e && e.code !== 'auth/popup-closed-by-user' && e.code !== 'auth/cancelled-popup-request') alert('ログインできませんでした。時間をおいてもう一度お試しください。');
  }
}
async function logout() {
  await signOut(auth);
}

async function loadNotes() {
  notes = {};
  pins = {};
  loaded = false;
  if (!user) return;
  try {
    const snap = await getDocs(collection(db, 'users', user.uid, 'notes'));
    snap.forEach((d) => { const x = d.data(); notes[d.id] = { text: x.text || '', label: x.label || '', at: x.updatedAt ? x.updatedAt.toMillis() : 0, ev: evOf(x) }; });
  } catch (e) {
    console.warn('メモを読み込めませんでした', e);
  }
  await loadPins();
  loaded = true;
}

// ---------- レースのピン留め（users/{uid}/pins/{日付_場_R}） ----------
let pins = {};   // id → { d, j, r, label, dl, at }
const todayStr = () => { const t = new Date(); return `${t.getFullYear()}${String(t.getMonth() + 1).padStart(2, '0')}${String(t.getDate()).padStart(2, '0')}`; };
async function loadPins() {
  pins = {};
  if (!user) return;
  try {
    const snap = await getDocs(collection(db, 'users', user.uid, 'pins'));
    const old = [];
    snap.forEach((d) => {
      const x = d.data();
      if (String(x.d) < todayStr()) old.push(d.id);  // 終わった日のピンは片付ける
      else pins[d.id] = { d: x.d, j: x.j, r: x.r, label: x.label || '', dl: x.dl ?? null, at: x.at ? x.at.toMillis() : 0 };
    });
    old.forEach((id) => deleteDoc(doc(db, 'users', user.uid, 'pins', id)).catch(() => {}));
  } catch (e) {
    console.warn('ピンを読み込めませんでした', e);
  }
}
async function togglePin(id, label, dl) {
  if (!user) { login(); return; }
  const ref = doc(db, 'users', user.uid, 'pins', id);
  const [d, j, r] = id.split('_');
  if (pins[id]) {
    const keep = pins[id];
    delete pins[id];
    paintAll();
    try { await deleteDoc(ref); } catch (e) { pins[id] = keep; paintAll(); alert('ピンを外せませんでした。もう一度お試しください。'); }
  } else {
    pins[id] = { d, j: +j, r: +r, label, dl: dl === '' || dl == null ? null : +dl, at: Date.now() };
    paintAll();
    try {
      await setDoc(ref, { d, j: +j, r: +r, label: String(label).slice(0, 40), dl: pins[id].dl, at: serverTimestamp() });
    } catch (e) {
      delete pins[id];
      paintAll();
      alert('ピン留めできませんでした。もう一度お試しください。');
    }
  }
}
const hmOf = (m) => (m == null ? '' : `${Math.floor(m / 60)}:${String(m % 60).padStart(2, '0')}`);
function paintPinBtn(el) {
  const on = !!(user && pins[el.dataset.pin]);
  el.innerHTML = `<button type="button" class="pin-btn__b ${on ? 'is-on' : ''}" aria-pressed="${on}">📌 ${on ? 'ピン留め中' : 'ピン留め'}</button>`;
}
function paintPinBar(el) {
  const list = user ? Object.entries(pins).sort((a, b) => (a[1].d + String(a[1].dl ?? 9999).padStart(4, '0')).localeCompare(b[1].d + String(b[1].dl ?? 9999).padStart(4, '0'))) : [];
  if (!list.length) { el.innerHTML = ''; return; }
  const td = todayStr();
  const now = new Date();
  const nowM = now.getHours() * 60 + now.getMinutes();
  el.innerHTML = `<span class="pin-bar__h">📌 ピン留め</span>${list.map(([id, p]) => {
    const isT = p.d === td;
    const past = isT && p.dl != null && p.dl < nowM;
    const href = `race.html?${isT ? '' : `d=${p.d}&`}j=${p.j}&r=${p.r}`;
    return `<span class="pin-chip ${past ? 'is-past' : ''}"><a href="${href}">${isT ? '' : `<small>${+p.d.slice(4, 6)}/${+p.d.slice(6)}</small>`}<b>${esc(p.label)}</b>${p.dl != null ? `<small>${hmOf(p.dl)}</small>` : ''}</a><button type="button" class="pin-chip__x" data-unpin="${id}" aria-label="ピンを外す">×</button></span>`;
  }).join('')}`;
}
setInterval(() => document.querySelectorAll('.pin-bar').forEach(paintPinBar), 60000);

// モーターの自分の評価: 出足・行き足・伸び足 1〜5（GACHIIKU評価と同じ物差し）
const EV = [['de', '出足'], ['iki', '行き足'], ['nobi', '伸び足']];
const evOf = (x) => { const o = {}; EV.forEach(([k]) => { const n = +x[k]; if (n >= 1 && n <= 5) o[k] = n; }); return Object.keys(o).length ? o : null; };
const evGrade = (ev) => {
  const xs = ev ? Object.values(ev) : [];
  if (!xs.length) return null;
  const a = xs.reduce((p, q) => p + q, 0) / xs.length;
  return a >= 4.5 ? 'S' : a >= 3.5 ? 'A' : a >= 2.5 ? 'B' : a >= 1.5 ? 'C' : 'E';
};
const evText = (ev) => EV.filter(([k]) => ev && ev[k]).map(([k, l]) => `${l}${ev[k]}`).join('・');

async function saveNote(key, text, label, ev) {
  if (!user) return false;
  text = String(text || '').slice(0, MAX);
  ev = key.startsWith('m_') ? evOf(ev || {}) : null;
  const ref = doc(db, 'users', user.uid, 'notes', key);
  if (!text.trim() && !ev) {
    await deleteDoc(ref);
    delete notes[key];
  } else {
    await setDoc(ref, { text, label: String(label || '').slice(0, 60), updatedAt: serverTimestamp(), ...(ev || {}) });
    notes[key] = { text, label, at: Date.now(), ev };
  }
  paintAll();
  return true;
}

// ---------- ヘッダーのボタン ----------
const hdr = document.querySelector('.hdr__inner');
const btn = document.createElement('button');
btn.className = 'hdr__user';
btn.type = 'button';
btn.setAttribute('aria-haspopup', 'true');
const menu = document.createElement('div');
menu.className = 'umenu';
menu.hidden = true;
if (hdr) {
  // 時計・締切表示とログインボタンを右に寄せる（時計が出ないページでもボタンが右端に来るように）
  const sp = document.createElement('span');
  sp.className = 'hdr__sp';
  hdr.insertBefore(sp, hdr.querySelector('.hdr__next, .hdr__clock'));
  hdr.appendChild(btn);
  document.body.appendChild(menu);
}

function paintBtn() {
  if (user) {
    const ini = (user.displayName || user.email || '?').trim().slice(0, 1);
    btn.innerHTML = user.photoURL ? `<img src="${esc(user.photoURL)}" alt="" referrerpolicy="no-referrer">` : `<span>${esc(ini)}</span>`;
    btn.setAttribute('aria-label', 'マイメニュー');
    btn.classList.add('is-in');
  } else {
    btn.innerHTML = '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><circle cx="12" cy="8" r="4" fill="none" stroke="currentColor" stroke-width="2"/><path d="M4 21c0-4 4-6 8-6s8 2 8 6" fill="none" stroke="currentColor" stroke-width="2"/></svg><b>ログイン</b>';
    btn.setAttribute('aria-label', 'ログイン');
    btn.classList.remove('is-in');
  }
}
function openMenu() {
  const list = Object.entries(notes).sort((a, b) => b[1].at - a[1].at);
  menu.innerHTML = `<div class="umenu__in">
    <p class="umenu__who"><b>${esc(user.displayName || 'ログイン中')}</b><small>${esc(user.email || '')}</small></p>
    <h5>メモ <small>${list.length}件</small></h5>
    ${list.length ? `<ul class="umenu__list">${list.map(([k, n]) => `<li>${k.startsWith('r_') ? `<a href="#r/${k.slice(2)}">${esc(n.label || '登番' + k.slice(2))}</a>` : `<span>${esc(n.label || k)}</span>`}${n.ev ? `<small class="umenu__ev">${evGrade(n.ev)}（${evText(n.ev)}）</small>` : ''}${n.text ? `<p>${esc(n.text)}</p>` : ''}</li>`).join('')}</ul>`
      : '<p class="umenu__empty">まだメモはありません。選手ページやモーター機歴の「メモ」から書けます。</p>'}
    <button type="button" class="umenu__out" data-act="logout">ログアウト</button></div>`;
  menu.hidden = false;
}
btn.addEventListener('click', (e) => {
  e.stopPropagation();
  if (!user) { login(); return; }
  if (menu.hidden) openMenu(); else menu.hidden = true;
});
menu.addEventListener('click', (e) => {
  e.stopPropagation();
  if (e.target.closest('[data-act="logout"]')) { menu.hidden = true; logout(); }
  if (e.target.closest('a')) menu.hidden = true;
});
document.addEventListener('click', () => { menu.hidden = true; });

// ---------- メモ欄・マーク ----------
function paintBox(el) {
  const key = el.dataset.memo;
  const label = el.dataset.label || '';
  const n = notes[key];
  if (!user) {
    el.innerHTML = `<div class="memo memo--out"><b>${key.startsWith('m_') ? '自分の評価・メモ' : 'メモ'}</b><p>${key.startsWith('m_') ? 'ログインすると、このモーターを自分で評価（出足・行き足・伸び足 1〜5）したり、メモを残したりできます。出走表の「自分の評価」に出ます。' : 'ログインすると、この選手に自分だけのメモを残せます。出走表にもマークが出ます。'}</p>
      <button type="button" class="memo__login" data-act="login">Googleでログイン</button></div>`;
    return;
  }
  if (!loaded) { el.innerHTML = '<div class="memo"><b>メモ</b><p class="memo__st">読み込み中…</p></div>'; return; }
  if (el.dataset.editing === '1') return;
  const isM = key.startsWith('m_');
  const g = n && evGrade(n.ev);
  const evHtml = isM ? `<div class="memo__ev">${g ? `<span class="mgrade mgrade--${g}">${g}</span><span>${evText(n.ev)}</span>` : '<span class="memo__st">自分の評価はまだありません</span>'}</div>` : '';
  el.innerHTML = `<div class="memo ${n ? 'has-note' : ''}"><b>${isM ? '自分の評価・メモ' : 'メモ'} <small>自分だけに見えます</small></b>
    ${evHtml}
    ${n && n.text ? `<p class="memo__txt">${esc(n.text)}</p>` : isM ? '' : '<p class="memo__st">まだメモはありません</p>'}
    <button type="button" class="memo__edit" data-act="edit">${n ? '書き直す' : isM ? '評価・メモを書く' : 'メモを書く'}</button></div>`;
  el.dataset.label = label;
}
function editBox(el) {
  const key = el.dataset.memo;
  const n = notes[key];
  el.dataset.editing = '1';
  const isM = key.startsWith('m_');
  const evIn = isM ? `<div class="memo__evin">${EV.map(([k, l]) => `<div class="memo__evrow" data-k="${k}"><span>${l}</span>${[1, 2, 3, 4, 5].map((v) =>
    `<button type="button" data-act="ev" data-v="${v}" class="${n && n.ev && n.ev[k] === v ? 'is-on' : ''}">${v}</button>`).join('')}</div>`).join('')}
    <p class="memo__st">1＝弱い〜5＝強い。同じ数字をもう一度押すと消えます。総合（S〜E）は3つの平均から自動で出します。</p></div>` : '';
  el.innerHTML = `<div class="memo is-edit"><b>${isM ? '自分の評価・メモ' : 'メモ'} <small>自分だけに見えます・${MAX}文字まで</small></b>
    ${evIn}
    <textarea maxlength="${MAX}" rows="4" placeholder="例：伸び型。展示で外を回ると伸びる／前づけしてくる">${esc(n ? n.text : '')}</textarea>
    <div class="memo__btns"><button type="button" class="memo__save" data-act="save">保存</button><button type="button" data-act="cancel">やめる</button>${n ? '<button type="button" class="memo__del" data-act="del">消す</button>' : ''}<span class="memo__st"></span></div></div>`;
  if (!isM) el.querySelector('textarea').focus();
}
function paintMark(el) {
  const n = user && notes[el.dataset.memo];
  el.innerHTML = n && n.text ? `<button type="button" class="memo-mk__b" data-tip="${esc(n.text)}" aria-label="メモ">📝</button>` : '';
}
function paintAll(root = document) {
  root.querySelectorAll('.memo-box').forEach(paintBox);
  root.querySelectorAll('.memo-mk').forEach(paintMark);
  root.querySelectorAll('.memo-ev').forEach(paintEv);
  root.querySelectorAll('.pin-btn').forEach(paintPinBtn);
  document.querySelectorAll('.pin-bar').forEach(paintPinBar);
}
document.addEventListener('click', (e) => {
  const b = e.target.closest('.pin-btn__b');
  const x = e.target.closest('[data-unpin]');
  if (b) { const el = b.closest('.pin-btn'); e.preventDefault(); togglePin(el.dataset.pin, el.dataset.label, el.dataset.dl); }
  if (x) { e.preventDefault(); const p = pins[x.dataset.unpin]; if (p) togglePin(x.dataset.unpin, p.label, p.dl); }
});
// 出走表の「自分の評価」行
function paintEv(el) {
  const n = user && notes[el.dataset.memo];
  const part = el.dataset.part || 'total';
  if (part === 'total') {
    const g = n && evGrade(n.ev);
    el.innerHTML = `<button type="button" class="memo-ev__b" aria-label="自分の評価をつける">${g ? `<span class="mgrade mgrade--${g}">${g}</span>` : '<em>評価<span class="ev-sfx">する</span></em>'}</button>`;
    return;
  }
  const v = n && n.ev ? n.ev[part] : null;
  el.innerHTML = `<button type="button" class="memo-ev__b" aria-label="自分の評価をつける">${v ? `<span class="mnum mnum--${v}"><b>${v}</b><i style="--w:${v * 20}%"></i></span>` : '<small>—</small>'}</button>`;
}
// 出走表の「自分の評価」を押したら、その場で 出足・行き足・伸び足 を1〜5で選べる小窓を出す（押すたびに保存）
let evPop = null;
function closeEvPop() { if (evPop) { evPop.remove(); evPop = null; } }
function openEvPop(cell) {
  closeEvPop();
  const key = cell.dataset.memo;
  const label = cell.dataset.label || '';
  const n = notes[key];
  const cur = { ...((n && n.ev) || {}) };
  const p = document.createElement('div');
  p.className = 'ev-pop';
  p.innerHTML = `<div class="ev-pop__h"><b>${esc(label)}</b><small>自分の評価・押すと保存</small><button type="button" class="ev-pop__x" aria-label="閉じる">×</button></div>
    ${EV.map(([k, l]) => `<div class="memo__evrow" data-k="${k}"><span>${l}</span>${[1, 2, 3, 4, 5].map((v) =>
      `<button type="button" data-v="${v}" class="${cur[k] === v ? 'is-on' : ''}">${v}</button>`).join('')}</div>`).join('')}
    <p class="ev-pop__st">1＝弱い〜5＝強い。同じ数字をもう一度押すと消えます。</p>`;
  document.body.appendChild(p);
  // 評価の4行が隠れないように、伸び足の行の下に出す
  const tbl = cell.closest('table');
  const anchor = (tbl && tbl.querySelector(`.memo-ev[data-part="nobi"][data-memo="${key}"]`)) || cell;
  const r = anchor.closest('td') ? anchor.closest('td').getBoundingClientRect() : anchor.getBoundingClientRect();
  const w = Math.min(260, innerWidth - 16);
  p.style.width = `${w}px`;
  p.style.left = `${Math.max(8, Math.min(innerWidth - w - 8, r.left + r.width / 2 - w / 2))}px`;
  p.style.top = `${r.bottom + scrollY + 6}px`;
  evPop = p;
  let timer = null;
  const st = p.querySelector('.ev-pop__st');
  p.addEventListener('click', (e) => {
    e.stopPropagation();
    if (e.target.closest('.ev-pop__x')) { closeEvPop(); return; }
    const b = e.target.closest('.memo__evrow button');
    if (!b) return;
    const k = b.parentNode.dataset.k, v = +b.dataset.v;
    if (cur[k] === v) delete cur[k]; else cur[k] = v;
    b.parentNode.querySelectorAll('button').forEach((x) => x.classList.toggle('is-on', +x.dataset.v === cur[k]));
    // 表の数字はすぐ変える（保存は少し待ってまとめて）
    const prev = notes[key];
    const ev = evOf(cur);
    if (ev || (prev && prev.text)) notes[key] = { text: prev ? prev.text : '', label: label || (prev && prev.label) || '', at: Date.now(), ev };
    else delete notes[key];
    paintAll();
    st.textContent = '保存中…';
    clearTimeout(timer);
    timer = setTimeout(async () => {
      try {
        const now = notes[key];
        await saveNote(key, now ? now.text : '', label || (now && now.label) || '', cur);
        st.textContent = '保存しました';
      } catch (err) {
        st.textContent = '保存できませんでした。もう一度押してください。';
        console.warn(err);
      }
    }, 500);
  });
}
document.addEventListener('click', (e) => {
  const b = e.target.closest('.memo-ev__b');
  if (!b) { if (evPop && !e.target.closest('.ev-pop')) closeEvPop(); return; }
  e.preventDefault();
  e.stopPropagation();
  if (!user) { login(); return; }
  if (!loaded) return;
  const cell = b.closest('.memo-ev');
  if (evPop && evPop.dataset.for === cell.dataset.memo) { closeEvPop(); return; }
  openEvPop(cell);
  evPop.dataset.for = cell.dataset.memo;
});

document.addEventListener('click', async (e) => {
  const a = e.target.closest('[data-act]');
  if (!a) return;
  const box = a.closest('.memo-box');
  if (a.dataset.act === 'login') { e.preventDefault(); login(); return; }
  if (!box) return;
  const key = box.dataset.memo;
  if (a.dataset.act === 'edit') editBox(box);
  if (a.dataset.act === 'ev') a.parentNode.querySelectorAll('button').forEach((b) => b.classList.toggle('is-on', b === a && !a.classList.contains('is-on')));
  if (a.dataset.act === 'cancel') { box.dataset.editing = ''; paintBox(box); }
  if (a.dataset.act === 'save' || a.dataset.act === 'del') {
    const st = box.querySelector('.memo__st');
    const del = a.dataset.act === 'del';
    const text = del ? '' : box.querySelector('textarea').value;
    const ev = {};
    if (!del) box.querySelectorAll('.memo__evrow').forEach((r) => { const on = r.querySelector('.is-on'); if (on) ev[r.dataset.k] = +on.dataset.v; });
    if (st) st.textContent = '保存中…';
    try {
      box.dataset.editing = '';
      await saveNote(key, text, box.dataset.label, ev);
    } catch (err) {
      box.dataset.editing = '1';
      if (st) st.textContent = '保存できませんでした。もう一度お試しください。';
      console.warn(err);
    }
  }
});
// 出走表の📝を押したらメモを出す
document.addEventListener('click', (e) => {
  const b = e.target.closest('.memo-mk__b');
  document.querySelectorAll('.memo-pop').forEach((p) => p.remove());
  if (!b) return;
  e.preventDefault();
  e.stopPropagation();
  const p = document.createElement('div');
  p.className = 'memo-pop';
  p.textContent = b.dataset.tip;
  document.body.appendChild(p);
  const r = b.getBoundingClientRect();
  const w = Math.min(280, innerWidth - 16);
  p.style.width = `${w}px`;
  p.style.left = `${Math.max(8, Math.min(innerWidth - w - 8, r.left + r.width / 2 - w / 2))}px`;
  p.style.top = `${r.bottom + scrollY + 6}px`;
}, true);

// 画面が描き直されたら、新しく出てきたメモ欄・マークを埋める
new MutationObserver((ms) => {
  for (const m of ms) {
    for (const nd of m.addedNodes) {
      if (nd.nodeType !== 1) continue;
      if (nd.matches && (nd.matches('.memo-box') || nd.matches('.memo-mk') || nd.matches('.memo-ev') || nd.matches('.pin-btn'))) paintAll(nd.parentNode || document);
      else if (nd.querySelector && nd.querySelector('.memo-box, .memo-mk, .memo-ev, .pin-btn')) paintAll(nd);
    }
  }
}).observe(document.body, { childList: true, subtree: true });

onAuthStateChanged(auth, async (u) => {
  user = u;
  paintBtn();
  paintAll();
  await loadNotes();
  paintAll();
});
paintBtn();

window.GMEMO = { has: (key) => !!(user && notes[key]), get: (key) => (user && notes[key] ? notes[key].text : ''), login };
