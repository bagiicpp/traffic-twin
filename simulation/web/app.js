// TrafficTwin replay: one intersection on one day, three signal modes side by side.
const T = {
  title: 'TrafficTwin · Luzern, tri križišča',
  intersection: 'Križišče:', day: 'Dan:', playAll: '▶ Predvajaj', pauseAll: '❚❚ Ustavi',
  days: { workday1: 'Delovni dan 1', workday2: 'Delovni dan 2', weekend: 'Vikend' },
  policies: {
    vanilla: ['Brez kamer', 'Fiksni časovni plan semaforja'],
    cameras: ['S kamerami', 'Semafor se odziva na zaznana vozila'],
    ml: ['Kamere + naš model', 'Napoved prometa za 15 min razporedi najdaljše zelene čase med smeri, kamere jih prilagajajo'],
    ml_noise: ['Kamere + model s šumom', 'Enako, napovedi namerno pokvarjene (±30 %)'],
    cameras_f20: ['S kamerami, 20 % okvarjenih detektorjev', ''],
    ml_f20: ['Kamere + model, 20 % okvarjenih detektorjev', ''],
    cameras_f40: ['S kamerami, 40 % okvarjenih detektorjev', ''],
    ml_f40: ['Kamere + model, 40 % okvarjenih detektorjev', ''],
  },
  waiting: 'vozil stoji', wait: 'povp. čakanje [s]', inNet: 'vozil v omrežju',
  results: 'Rezultati za izbrano križišče in dan (5 ponovitev simulacije)',
  cols: ['Način', 'Čakanje [s]', 'Čas potovanja [s]', 'Zadnje vozilo [min]', 'Ponovitve z zastojem', 'Prikazana ponovitev: čakanje / čas [s]'],
  moving: 'vozi', slow: 'počasi', stopped: 'stoji', green: 'zelena', red: 'rdeča',
  notes: (m) => `${m.intersection} ${m.name}, ${m.date}, začetek ${m.start.slice(11, 16)}, 2 uri prometa iz detektorjev UTD19 ×${m.scale}. ` +
    'Med načini se spreminja le osrednji semafor, sosednji imajo fiksni plan. ' +
    'Krmiljenje s kamerami po praksi mesta Bern (HB LSA BE V2.1): najkrajša zelena 4 s, časovna vrzel 3 s, detektor 3 s vožnje pred stop črto, ' +
    'najdaljša zelena iz fiksnega plana. Okvarjen detektor stalno javlja vozilo (Daueranmeldung); okvarjeni pasovi so pri kamerah in modelu isti. ' +
    'Zavijanja so ocenjena (routeSampler), dejanski časovni plani semaforjev v Luzernu niso javni. ' +
    'Čas potovanja vključuje čakanje na vstop v omrežje. Mediana in razpon (min–max) povprečij na vozilo čez 5 ponovitev z različnim naključnim ' +
    'obnašanjem voznikov; razlike, manjše od razpona, niso zanesljive. Zastoj: več kot 2 % vozil teleportiranih. ' +
    'Zemljevid © OpenStreetMap contributors (ODbL).',
};
const POLICIES = ['vanilla', 'cameras', 'ml'];
const SPEEDS = [1, 30, 300, 1000];
const VIEW = 95;               // m shown from the centre to the nearest canvas edge
const CAR_LEN = 7, CAR_WID = 3.2;  // m, drawn larger than real cars so they read at a glance
const COLORS = { stopped: '#d92f45', slow: '#e09a12', moving: '#0c9a63', green: '#22c97f', yellow: '#ffb547', red: '#ff5c6c' };  // site/index.html palette
const $ = (id) => document.getElementById(id);
// Map colours come from CSS variables in index.html, which match the story page.
const cssVar = (n, d) => getComputedStyle(document.documentElement).getPropertyValue(n).trim() || d;
const MAP = { bg: cssVar('--map-bg', '#dfe5d8'), road: cssVar('--map-road', '#50565d'), mark: cssVar('--map-mark', '#f4f4f4') };

let scenarios, nets = {}, net, panels = [], live = {}, tls = {}, sel = {}, playing = false, speed = 30, t = 0, nFrames = 0;
let last = performance.now();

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

function stateAt(switches, time) {
  if (!switches || !switches.length) return null;
  let lo = 0, hi = switches.length - 1;
  if (time < switches[0][0]) return switches[0][1];
  while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (switches[mid][0] <= time) lo = mid; else hi = mid - 1; }
  return switches[lo][1];
}

function makePanel(policy) {
  const el = document.createElement('div');
  el.className = 'panel';
  const [name, desc] = T.policies[policy];
  el.innerHTML = `<h2>${name}</h2><p class="desc">${desc}</p>
    <div class="stats"><div class="stat warn"><b data-k="stop">0</b><span>${T.waiting}</span></div>
    <div class="stat"><b data-k="wait">–</b><span>${T.wait}</span></div>
    <div class="stat"><b data-k="n">0</b><span>${T.inNet}</span></div></div>
    <canvas role="img" aria-label="${name}"></canvas>`;
  $('panels').append(el);
  return { policy, el, canvas: el.querySelector('canvas'), replay: null };
}

const currentMeta = () => scenarios.find((s) => s.id === `${sel.fd}/${sel.day}`);

function clockText(time) {
  const d = new Date(new Date(currentMeta().start.replace(' ', 'T')).getTime() + time * 1000);
  return d.toTimeString().slice(0, 8);
}

function path(ctx, pts, X, Y) { ctx.beginPath(); pts.forEach(([x, y], i) => i ? ctx.lineTo(X(x), Y(y)) : ctx.moveTo(X(x), Y(y))); }

function draw(panel) {
  const c = panel.canvas, ctx = c.getContext('2d'), dpr = window.devicePixelRatio || 1;
  if (c.width !== Math.round(c.clientWidth * dpr) || c.height !== Math.round(c.clientHeight * dpr)) {
    c.width = Math.round(c.clientWidth * dpr); c.height = Math.round(c.clientHeight * dpr);
  }
  const k = Math.min(c.width, c.height) / (2 * VIEW), [cx, cy] = net.centerXY;
  const X = (x) => c.width / 2 + (x - cx) * k, Y = (y) => c.height / 2 - (y - cy) * k;
  ctx.fillStyle = MAP.bg; ctx.fillRect(0, 0, c.width, c.height);
  // Roads: white pass then a slightly narrower asphalt pass leaves lane and edge markings.
  ctx.fillStyle = MAP.road;
  for (const j of net.junctions) { path(ctx, j, X, Y); ctx.fill(); }
  ctx.lineCap = 'butt'; ctx.lineJoin = 'round';
  ctx.strokeStyle = MAP.mark;
  for (const l of net.lanes) if (!l.j) { ctx.lineWidth = l.w * k; path(ctx, l.s, X, Y); ctx.stroke(); }
  ctx.strokeStyle = MAP.road;
  for (const l of net.lanes) { ctx.lineWidth = Math.max(1, (l.w - (l.j ? 0 : 0.3)) * k); path(ctx, l.s, X, Y); ctx.stroke(); }
  // Stop lines across the end of every lane that enters a signal.
  ctx.strokeStyle = '#ffffff'; ctx.lineWidth = Math.max(2, 0.5 * k);
  for (const l of net.lanes) {
    if (!l.t || l.s.length < 2) continue;
    const [x0, y0] = l.s[l.s.length - 2], [x1, y1] = l.s[l.s.length - 1], len = Math.hypot(x1 - x0, y1 - y0) || 1;
    const nx = -(y1 - y0) / len * l.w / 2, ny = (x1 - x0) / len * l.w / 2;
    ctx.beginPath(); ctx.moveTo(X(x1 + nx), Y(y1 + ny)); ctx.lineTo(X(x1 - nx), Y(y1 - ny)); ctx.stroke();
  }
  const r = panel.replay;
  if (r) {
    const f = Math.min(Math.floor(t), r.n - 1), a = t - f;
    const next = new Map();
    if (f + 1 < r.n) for (let j = r.offsets[f + 1]; j < r.offsets[f + 2]; j++) next.set(r.id[j], j);
    const len = CAR_LEN * k, wid = CAR_WID * k, rad = Math.min(wid / 3, 6);
    let stopped = 0;
    ctx.lineWidth = Math.max(1, 0.25 * k); ctx.strokeStyle = 'rgba(0,0,0,.55)';
    for (let j = r.offsets[f]; j < r.offsets[f + 1]; j++) {
      let x = r.x[j] / 10, y = r.y[j] / 10;
      const m = next.get(r.id[j]);
      if (m !== undefined) { x += (r.x[m] / 10 - x) * a; y += (r.y[m] / 10 - y) * a; }
      const v = r.speed[j] / 4;
      if (v < 0.5) stopped++;
      ctx.fillStyle = v < 0.5 ? COLORS.stopped : v < 5 ? COLORS.slow : COLORS.moving;
      ctx.save(); ctx.translate(X(x), Y(y)); ctx.rotate(r.angle[j] / 256 * 2 * Math.PI);
      ctx.beginPath(); ctx.roundRect(-wid / 2, 0, wid, len, rad); ctx.fill(); ctx.stroke();
      ctx.fillStyle = 'rgba(255,255,255,.75)'; ctx.fillRect(-wid / 2 + wid * 0.18, len * 0.2, wid * 0.64, len * 0.14);  // windscreen
      ctx.restore();
    }
    const q = (key) => panel.el.querySelector(`[data-k=${key}]`);
    const L = live[panel.policy], i = Math.min(Math.floor(t / L.step), L.arrived.length - 1);
    q('stop').textContent = stopped;
    q('n').textContent = r.offsets[f + 1] - r.offsets[f];
    q('wait').textContent = L.arrived[i] ? L.wait[i].toFixed(0) : '–';
  }
  // Signal heads on top of everything, at each controlled stop line.
  const states = tls[panel.policy] || {}, rad = Math.max(5, 1.7 * k);
  for (const [id, links] of Object.entries(net.signals)) {
    const s = stateAt(states[id], t);
    if (!s) continue;
    for (const [i, x, y] of links) {
      const ch = s[i];
      ctx.fillStyle = 'Gg'.includes(ch) ? COLORS.green : 'yYu'.includes(ch) ? COLORS.yellow : COLORS.red;
      ctx.beginPath(); ctx.arc(X(x), Y(y), rad, 0, 7); ctx.fill();
      ctx.lineWidth = Math.max(2, 0.45 * k); ctx.strokeStyle = '#0b1324'; ctx.stroke();
    }
  }
}

function frame(now) {
  const dt = Math.min((now - last) / 1000, 0.25); last = now;
  if (playing && nFrames) { t += dt * speed; if (t >= nFrames - 1) t = 0; }
  if (net) panels.forEach(draw);
  if (nFrames && document.activeElement !== $('seek')) $('seek').value = Math.floor(t);
  if (nFrames) $('seekClock').textContent = clockText(t);
  requestAnimationFrame(frame);
}

function syncButtons() {
  $('playAll').textContent = playing ? T.pauseAll : T.playAll;
  document.querySelectorAll('[data-speed]').forEach((b) => b.setAttribute('aria-pressed', +b.dataset.speed === speed));
  document.querySelectorAll('[data-fd]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.fd === sel.fd));
  document.querySelectorAll('[data-day]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.day === sel.day));
}

function renderResults(meta) {
  // No "winner" highlight: ranges overlap, so ranking rows would overstate the differences.
  const rows = Object.entries(meta.repeated).filter(([p]) => T.policies[p]);
  const cell = (r, key, f = (v) => v) => `${f(r[key + '_median'])} <small>(${f(r[key + '_min'])}–${f(r[key + '_max'])})</small>`;
  const min = (v) => (v / 60).toFixed(1);
  $('results').innerHTML = `<tr>${T.cols.map((c) => `<th>${c}</th>`).join('')}</tr>` + rows.map(([p, r]) => {
    const s = meta.summary[p];
    return `<tr><td>${T.policies[p][0]}</td><td>${cell(r, 'wait')}</td><td>${cell(r, 'trip')}</td>` +
      `<td>${cell(r, 'last', min)}</td><td>${r.jammed_runs} / ${r.runs}</td><td>${s.mean_waiting_s} / ${s.mean_trip_time_s}</td></tr>`;
  }).join('');
  $('notes').textContent = T.notes(meta);
}

async function select(fd, day) {
  sel = { fd, day };
  syncButtons();
  const meta = currentMeta();
  panels.forEach((p) => { p.replay = null; });
  nets[fd] ||= await loadJSON(`data/${fd}/net.json`);
  net = nets[fd];
  ({ live, tls } = await loadJSON(`data/${meta.id}/live.json`));
  await Promise.all(panels.map(async (p) => { p.replay = await loadReplay(`data/${meta.id}/${p.policy}.bin`); }));
  nFrames = Math.max(...panels.map((p) => p.replay.n));
  t = Math.min(t, nFrames - 1);
  $('seek').max = nFrames - 1;
  renderResults(meta);
  syncButtons();
}

async function init() {
  document.title = T.title;
  $('title').textContent = T.title; $('resultsTitle').textContent = T.results;
  const dot = (c, label, cls = '') => `<span><i class="dot ${cls}" style="background:${c}"></i>${label}</span>`;
  $('legend').innerHTML = dot(COLORS.moving, T.moving) + dot(COLORS.slow, T.slow) + dot(COLORS.stopped, T.stopped) +
    dot(COLORS.green, `semafor: ${T.green}`, 'round') + dot(COLORS.red, `semafor: ${T.red}`, 'round');
  scenarios = await loadJSON('data/scenarios.json');
  const fds = [...new Map(scenarios.map((s) => [s.intersection, s])).values()];
  const days = [...new Map(scenarios.map((s) => [s.day, s])).values()];
  $('pickIntersection').innerHTML = `<span>${T.intersection}</span>` +
    fds.map((s) => `<button data-fd="${s.intersection}" title="${s.intersection}">${s.name}</button>`).join('');
  $('pickDay').innerHTML = `<span>${T.day}</span>` +
    days.map((s) => `<button data-day="${s.day}" title="${s.date}">${T.days[s.day] || s.day}</button>`).join('');
  document.querySelectorAll('[data-fd]').forEach((b) => b.onclick = () => select(b.dataset.fd, sel.day));
  document.querySelectorAll('[data-day]').forEach((b) => b.onclick = () => select(sel.fd, b.dataset.day));
  $('speedAll').innerHTML = SPEEDS.map((s) => `<button data-speed="${s}">${s}×</button>`).join('');
  document.querySelectorAll('[data-speed]').forEach((b) => b.onclick = () => { speed = +b.dataset.speed; syncButtons(); });
  $('playAll').onclick = () => { playing = !playing; syncButtons(); };
  $('seek').oninput = () => { t = +$('seek').value; };
  panels = POLICIES.map(makePanel);
  const hash = (k) => (location.hash.match(new RegExp(`${k}=([\\w]+)`)) || [])[1];  // e.g. #fd=FD203&day=weekend&t=3600
  await select(hash('fd') || fds[0].intersection, hash('day') || days[0].day);
  const t0 = +hash('t');
  if (t0) t = Math.min(t0, nFrames - 1);
  requestAnimationFrame(frame);
  // Play while on screen: in the deck this starts the replay when its slide opens and pauses it when the slide is left.
  if (!matchMedia('(prefers-reduced-motion: reduce)').matches) {
    new IntersectionObserver((es) => { playing = es.at(-1).isIntersecting; syncButtons(); }).observe($('panels'));
  }
}

init().catch((e) => { document.body.insertAdjacentHTML('beforeend', `<p style="padding:20px;color:#b00">Napaka pri nalaganju: ${e.message}. Zaženi strežnik v mapi simulation/web (python -m http.server).</p>`); });
