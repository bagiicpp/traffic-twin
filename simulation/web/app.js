// TrafficTwin replay: three SUMO runs of the same day side by side.
const T = {
  title: 'TrafficTwin · Luzern, koridor Pilatusstrasse–Obergrundstrasse',
  day: 'Dan:', playAll: 'Predvajaj vse sinhrono', pauseAll: 'Ustavi vse', play: 'Predvajaj', pause: 'Ustavi',
  days: { workday1: 'Delovni dan 1', workday2: 'Delovni dan 2', weekend: 'Vikend' },
  policies: {
    vanilla: ['Brez kamer', 'Fiksni časovni plan semaforjev'],
    cameras: ['S kamerami', 'Semaforji se odzivajo na zaznana vozila'],
    ml: ['Kamere + naš model', 'Napoved prometa za 15 min razporedi najdaljše zelene čase med smeri, kamere jih prilagajajo'],
    ml_noise: ['Kamere + model s šumom', 'Enako, napovedi namerno pokvarjene (±30 %)'],
  },
  inNet: 'vozil v omrežju', wait: 'povp. čakanje [s]', trip: 'povp. čas potovanja [s]',
  results: 'Rezultati za izbrani dan (5 ponovitev simulacije)',
  cols: ['Politika', 'Čakanje [s]', 'Čas potovanja [s]', 'Zadnje vozilo [min]', 'Ponovitve z zastojem', 'Prikazana ponovitev: čakanje / čas [s]'],
  moving: 'vozi', slow: 'počasi', stopped: 'stoji',
  notes: (m) => `Datum ${m.date}, začetek ${m.start.slice(11, 16)}, 2 uri prometa iz detektorjev UTD19 ×${m.scale}. ` +
    'Zavijanja so ocenjena (routeSampler), dejanski časovni plani semaforjev v Luzernu niso javni. ' +
    'Čas potovanja vključuje čakanje na vstop v omrežje. Mediana in razpon (min–max) povprečij na vozilo čez 5 ponovitev z različnim naključnim ' +
    'obnašanjem voznikov; razlike, manjše od razpona, niso zanesljive. Zastoj: več kot 2 % vozil teleportiranih.',
};
const POLICIES = ['vanilla', 'cameras', 'ml'];
const SPEEDS = [1, 3, 5];
const $ = (id) => document.getElementById(id);

let net, scenarios, panels = [], playingAll = false, globalSpeed = 1, last = performance.now();

async function loadJSON(path) { const r = await fetch(path); if (!r.ok) throw new Error(path); return r.json(); }

async function loadReplay(path) {
  const buf = await (await fetch(path)).arrayBuffer();
  const n = new Uint32Array(buf, 0, 1)[0];
  const offsets = new Uint32Array(buf, 4, n + 1);
  const total = offsets[n];
  let p = 4 + 4 * (n + 1);
  const take = (Type, bytes) => { const a = new Type(buf, p, total); p += total * bytes; return a; };
  // Copy unaligned views: Int16/Uint16 need 2-byte alignment.
  const copy = (Type, bytes) => { const a = new Type(total); a.set(new Type(buf.slice(p, p + total * bytes))); p += total * bytes; return a; };
  const id = copy(Uint16Array, 2), x = copy(Int16Array, 2), y = copy(Int16Array, 2);
  const angle = take(Uint8Array, 1), speed = take(Uint8Array, 1);
  return { n, offsets, id, x, y, angle, speed };
}

function stateAt(switches, t) {
  if (!switches || !switches.length) return null;
  let lo = 0, hi = switches.length - 1;
  if (t < switches[0][0]) return switches[0][1];
  while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (switches[mid][0] <= t) lo = mid; else hi = mid - 1; }
  return switches[lo][1];
}

function makePanel(policy) {
  const el = document.createElement('div');
  el.className = 'panel';
  const [name, desc] = T.policies[policy];
  el.innerHTML = `<h2>${name}</h2><p class="desc">${desc}</p>
    <div class="stats"><div class="stat"><b data-k="n">0</b><span>${T.inNet}</span></div>
    <div class="stat"><b data-k="wait">–</b><span>${T.wait}</span></div>
    <div class="stat"><b data-k="trip">–</b><span>${T.trip}</span></div></div>
    <canvas role="img" aria-label="${name}"></canvas>
    <div class="controls"><button data-k="play">${T.play}</button>
    ${SPEEDS.map((s) => `<button data-speed="${s}" aria-pressed="${s === 1}">${s}×</button>`).join('')}
    <span class="clock" data-k="clock"></span></div>`;
  $('panels').append(el);
  const panel = { policy, el, canvas: el.querySelector('canvas'), t: 0, playing: false, speed: 1, replay: null };
  el.querySelector('[data-k=play]').onclick = () => { panel.playing = !panel.playing; syncButtons(); };
  el.querySelectorAll('[data-speed]').forEach((b) => b.onclick = () => { panel.speed = +b.dataset.speed; syncButtons(); });
  return panel;
}

function syncButtons() {
  for (const p of panels) {
    p.el.querySelector('[data-k=play]').textContent = p.playing ? T.pause : T.play;
    p.el.querySelectorAll('[data-speed]').forEach((b) => b.setAttribute('aria-pressed', +b.dataset.speed === p.speed));
  }
  playingAll = panels.every((p) => p.playing);
  $('playAll').textContent = playingAll ? T.pauseAll : T.playAll;
  document.querySelectorAll('#speedAll button').forEach((b) => b.setAttribute('aria-pressed', +b.dataset.speed === globalSpeed));
}

function clockText(t) {
  const start = new Date(currentMeta().start.replace(' ', 'T'));
  const d = new Date(start.getTime() + t * 1000);
  return d.toTimeString().slice(0, 8);
}

function currentMeta() { return scenarios.find((s) => s.id === $('day').value); }

function draw(panel, live, tls) {
  const c = panel.canvas, ctx = c.getContext('2d');
  const dpr = window.devicePixelRatio || 1;
  if (c.width !== c.clientWidth * dpr) { c.width = c.clientWidth * dpr; c.height = c.clientHeight * dpr; }
  const [W, H] = net.size, k = Math.min(c.width / W, c.height / H) * 0.96;
  const ox = (c.width - W * k) / 2, oy = (c.height + H * k) / 2;
  const X = (x) => ox + x * k, Y = (y) => oy - y * k;
  ctx.fillStyle = '#eef1f4'; ctx.fillRect(0, 0, c.width, c.height);
  ctx.fillStyle = '#c7cdd4';
  for (const j of net.junctions) { ctx.beginPath(); j.forEach(([x, y], i) => i ? ctx.lineTo(X(x), Y(y)) : ctx.moveTo(X(x), Y(y))); ctx.fill(); }
  ctx.strokeStyle = '#c7cdd4'; ctx.lineCap = 'round';
  for (const l of net.lanes) {
    ctx.lineWidth = l.w * k; ctx.beginPath();
    l.s.forEach(([x, y], i) => i ? ctx.lineTo(X(x), Y(y)) : ctx.moveTo(X(x), Y(y))); ctx.stroke();
  }
  // Signals at the stop line of every controlled link.
  const states = tls[panel.policy] || {};
  for (const [id, links] of Object.entries(net.signals)) {
    const s = stateAt(states[id], panel.t);
    if (!s) continue;
    for (const [i, x, y] of links) {
      const ch = s[i];
      ctx.fillStyle = 'Gg'.includes(ch) ? '#1a9850' : 'yYu'.includes(ch) ? '#f0a202' : '#d73027';
      ctx.beginPath(); ctx.arc(X(x), Y(y), Math.max(2, 1.2 * k), 0, 7); ctx.fill();
    }
  }
  const r = panel.replay;
  if (!r) return;
  const f = Math.min(Math.floor(panel.t), r.n - 1), a = panel.t - f;
  const next = new Map();
  if (f + 1 < r.n) for (let j = r.offsets[f + 1]; j < r.offsets[f + 2]; j++) next.set(r.id[j], j);
  const len = 4.5 * k, wid = Math.max(1.5, 1.8 * k);
  for (let j = r.offsets[f]; j < r.offsets[f + 1]; j++) {
    let x = r.x[j] / 10, y = r.y[j] / 10, ang = r.angle[j] / 256 * 2 * Math.PI;
    const m = next.get(r.id[j]);
    if (m !== undefined) { x += (r.x[m] / 10 - x) * a; y += (r.y[m] / 10 - y) * a; }
    const v = r.speed[j] / 4;
    ctx.fillStyle = v < 0.5 ? '#d73027' : v < 5 ? '#f0a202' : '#2b6cb0';
    ctx.save(); ctx.translate(X(x), Y(y)); ctx.rotate(ang); ctx.fillRect(-wid / 2, 0, wid, len); ctx.restore();
  }
  const L = live[panel.policy], i = Math.min(Math.floor(panel.t / L.step), L.arrived.length - 1);
  const q = (key) => panel.el.querySelector(`[data-k=${key}]`);
  q('n').textContent = r.offsets[f + 1] - r.offsets[f];
  q('wait').textContent = L.arrived[i] ? L.wait[i].toFixed(1) : '–';
  q('trip').textContent = L.arrived[i] ? L.trip[i].toFixed(1) : '–';
  q('clock').textContent = clockText(panel.t);
}

let live = {}, tls = {};
function frame(now) {
  const dt = Math.min((now - last) / 1000, 0.25); last = now;
  for (const p of panels) {
    if (!p.replay) continue;
    if (p.playing) p.t = Math.min(p.t + dt * p.speed, p.replay.n - 1);
    if (p.t >= p.replay.n - 1) p.playing = false;
    draw(p, live, tls);
  }
  const lead = panels[0];
  if (lead && lead.replay && document.activeElement !== $('seek')) { $('seek').value = Math.floor(lead.t); $('seekClock').textContent = clockText(lead.t); }
  requestAnimationFrame(frame);
}

function renderResults(meta) {
  // No "winner" highlight: ranges overlap, so ranking rows would overstate the differences.
  const rows = Object.entries(meta.repeated).filter(([p]) => T.policies[p]);
  const cell = (r, k, f = (v) => v) => `${f(r[k + '_median'])} <small>(${f(r[k + '_min'])}–${f(r[k + '_max'])})</small>`;
  const min = (v) => (v / 60).toFixed(1);
  $('results').innerHTML = `<tr>${T.cols.map((c) => `<th>${c}</th>`).join('')}</tr>` + rows.map(([p, r]) => {
    const s = meta.summary[p];
    return `<tr><td>${T.policies[p][0]}</td><td>${cell(r, 'wait')}</td><td>${cell(r, 'trip')}</td>` +
      `<td>${cell(r, 'last', min)}</td><td>${r.jammed_runs} / ${r.runs}</td><td>${s.mean_waiting_s} / ${s.mean_trip_time_s}</td></tr>`;
  }).join('');
  $('notes').textContent = T.notes(meta);
}

async function loadDay(id) {
  const meta = scenarios.find((s) => s.id === id);
  panels.forEach((p) => { p.replay = null; p.playing = false; p.t = 0; });
  ({ live, tls } = await loadJSON(`data/${id}/live.json`));
  await Promise.all(panels.map(async (p) => { p.replay = await loadReplay(`data/${id}/${p.policy}.bin`); }));
  $('seek').max = Math.max(...panels.map((p) => p.replay.n - 1));
  renderResults(meta);
  syncButtons();
}

async function init() {
  document.title = T.title;
  $('title').textContent = T.title; $('dayLabel').textContent = T.day; $('resultsTitle').textContent = T.results;
  $('legend').innerHTML = `<span><i class="dot" style="background:#2b6cb0"></i>${T.moving}</span>` +
    `<span><i class="dot" style="background:#f0a202"></i>${T.slow}</span><span><i class="dot" style="background:#d73027"></i>${T.stopped}</span>`;
  [net, scenarios] = await Promise.all([loadJSON('data/net.json'), loadJSON('data/scenarios.json')]);
  $('day').innerHTML = scenarios.map((s) => `<option value="${s.id}">${T.days[s.id] || s.id} (${s.date})</option>`).join('');
  $('day').onchange = () => loadDay($('day').value);
  $('speedAll').innerHTML = SPEEDS.map((s) => `<button data-speed="${s}" aria-pressed="${s === 1}">${s}×</button>`).join(' ');
  document.querySelectorAll('#speedAll button').forEach((b) => b.onclick = () => {
    globalSpeed = +b.dataset.speed; panels.forEach((p) => { p.speed = globalSpeed; }); syncButtons();
  });
  $('playAll').onclick = () => {
    const go = !playingAll, t = panels[0].t;
    panels.forEach((p) => { p.t = t; p.speed = globalSpeed; p.playing = go; });
    syncButtons();
  };
  $('seek').oninput = () => { panels.forEach((p) => { p.t = +$('seek').value; }); $('seekClock').textContent = clockText(+$('seek').value); };
  panels = POLICIES.map(makePanel);
  await loadDay(scenarios[0].id);
  const t0 = +(location.hash.match(/t=(\d+)/) || [])[1];  // e.g. #t=3600 opens at that second
  if (t0) panels.forEach((p) => { p.t = Math.min(t0, p.replay.n - 1); });
  requestAnimationFrame(frame);
}

init().catch((e) => { document.body.insertAdjacentHTML('beforeend', `<p style="padding:20px;color:#b00">Napaka pri nalaganju: ${e.message}. Zaženi strežnik v mapi simulation/web (python -m http.server).</p>`); });
