// Same four costs and local weights as src/traffictwin/maut.py.
const policies = {
  vanilla: ['Fiksni plan', C.third],
  cameras: ['Kamere', C.alt],
  ml: ['Kamere + model', C.model],
};
const criteria = ['Čakanje', 'Razpon', 'Čakanje pri 20 % okvar', 'Čakanje pri 40 % okvar'];
const limits = [60, 10, 60, 60];
const byId = id => document.getElementById(id);

function measure({ repeated }, policy) {
  const base = repeated[policy];
  const failure = level => policy === 'vanilla' ? base : repeated[policy + '_f' + level];
  const rows = [base, failure(20), failure(40)];
  if (rows.some(r => r.runs !== 5 || r.jammed_runs || !(0 <= r.wait_min &&
    r.wait_min <= r.wait_median && r.wait_median <= r.wait_max && Number.isFinite(r.wait_max)))) {
    throw new Error('Invalid SUMO repeats');
  }
  return [base.wait_median, base.wait_max - base.wait_min, rows[1].wait_median, rows[2].wait_median];
}

function costs(seconds) {
  const utilities = seconds.map((v, i) => Math.max(0, 1 - v / limits[i]));
  return { seconds, utilities };
}

function evaluatePolicy(samples, policy, normal = .7, wait = .8, moderate = .5) {
  const weights = [normal * wait, normal * (1 - wait), (1 - normal) * moderate, (1 - normal) * (1 - moderate)];
  const u = criteria.map((_, i) => samples.reduce((sum, s) => sum + s[policy].utilities[i], 0) / samples.length);
  const total = u.reduce((sum, value, i) => sum + value * weights[i], 0);
  return { policy, weights, total, utilities: u };
}

function showExample(sample) {
  const { seconds, utilities: u } = sample.ml;
  const { total } = evaluatePolicy([sample], 'ml');
  const normal = .8 * u[0] + .2 * u[1], failure = (u[2] + u[3]) / 2;
  const leaf = (i, weight) => `<div class="leaf" data-step style="--delay:${.5+i*.55}s">
    ${criteria[i]}<b>${fmt(seconds[i])} s</b>
    <em>Utež ${weight} %</em>
    <div class="maut-track"><i style="width:${100*u[i]}%"></i></div>
    <small>Koristnost ${fmt(u[i], 4)}</small></div>`;
  const branch = (leaves, title, score, delay) => `<div class="branch">
    <div class="leaves">${leaves}</div>
    <div data-step style="--delay:${delay}s"><div class="fork"></div>
      <h3>${title} · ${fmt(score, 4)}</h3></div></div>`;
  byId('maut-tree').innerHTML =
    branch(leaf(0,80) + leaf(1,20), 'Brez okvar (70 %)', normal, 3.6) +
    branch(leaf(2,50) + leaf(3,50), 'Ob okvarah (30 %)', failure, 4.7);
  byId('maut-total').innerHTML = `0,70 × ${fmt(normal,4)} + 0,30 × ${fmt(failure,4)} ≈ <strong>${fmt(total,4)}</strong>`;
}

function initMaut(scenarios) {
  const rows = location.protocol === 'file:' ? localRows : scenarios.map(s =>
    [s.id, ...Object.keys(policies).map(p => measure(s, p))]);
  const samples = rows.map(([id, fixed, cameras, ml]) => ({
    id, site: id.split('/')[0], vanilla: costs(fixed), cameras: costs(cameras), ml: costs(ml),
  }));
  const day = samples.find(s => s.id === 'FD106/workday1');
  showExample(day);
  const rank = wait => Object.keys(policies).map(p => evaluatePolicy(samples, p, .7, wait))
    .sort((a, b) => b.total - a.total);
  const initial = rank(.8), alternative = rank(1);
  const name = row => policies[row.policy][0];
  const slide = byId('izbira');
  const note = byId('maut-note');
  note.textContent = `Z razponom vodi »${name(initial[0])}« (${fmt(initial[0].total,4)}). Brez razpona vodi »${name(alternative[0])}« (${fmt(alternative[0].total,4)}). Uteži ob okvarah ostanejo enake.`;

  const list = byId('maut-ranking');
  const bars = {};
  for (const {policy} of initial) {
    const [label, color] = policies[policy];
    const row = document.createElement('div');
    row.className = 'maut-score';
    row.innerHTML = `<span>${label}</span><b></b><div class="maut-track"><i style="background:${color}"></i></div>`;
    list.append(row);
    bars[policy] = {row, number:row.querySelector('b'), fill:row.querySelector('i')};
  }

  let leader;
  function draw(wait, animate = false) {
    const scores = rank(wait);
    const [best, next] = scores;
    const percent = Math.round(wait * 100);
    byId('wait-share').textContent = `Čakanje ${percent} %`;
    byId('spread-share').textContent = `Razpon ${100-percent} %`;
    slide.querySelector('.weights-live i').style.width = wait*100 + '%';
    for (const {policy,total} of scores) {
      bars[policy].number.textContent = fmt(total,4);
      bars[policy].fill.style.width = total*100 + '%';
    }
    const change = leader !== best.policy;
    if (change) {
      const first = bars[best.policy].row;
      const previous = list.firstElementChild;
      const distance = first.offsetTop - previous.offsetTop;
      // Swap the two contenders without restarting their bar animations.
      list.prepend(first);
      leader = best.policy;
      byId('maut-outcome').style.setProperty('--winner', policies[leader][1]);
      byId('maut-leader').textContent = name(best);
      if (animate) {
        const move = (el, y) => el.animate([{transform:`translateY(${y}px)`,opacity:.45},
          {transform:'translateY(0)',opacity:1}], {duration:700,easing:'ease-in-out'});
        move(first, distance);
        move(previous, -distance);
        move(byId('maut-leader'), 12);
      }
    }
    const differences = best.utilities.map((v,i) => (v-next.utilities[i])*best.weights[i]);
    const driver = ['krajše čakanje brez okvar', 'manjši razpon med ponovitvami',
      'krajše čakanje pri 20 % okvar', 'krajše čakanje pri 40 % okvar'][differences.indexOf(Math.max(...differences))];
    byId('maut-reason').textContent = `K prednosti ${fmt(best.total-next.total,4)} največ prispeva ${driver}.`;
  }

  let timer, frameId;
  function play() {
    clearTimeout(timer);
    cancelAnimationFrame(frameId);
    draw(.8);
    if (reduce || !slide.classList.contains('active')) return;
    timer = setTimeout(() => {
      const start = performance.now();
      function transition(now) {
        const t = Math.max(0, Math.min(1, (now-start)/4000));
        draw(.8 + .2*t*t*(3-2*t), true);
        if (t < 1) frameId = requestAnimationFrame(transition);
      }
      frameId = requestAnimationFrame(transition);
    }, 9000);
  }
  new MutationObserver(play).observe(slide, {attributes:true, attributeFilter:['class']});
  play();
}

// Double-clicking index.html uses a snapshot from measurements() because file: blocks fetch.
// Each row has the scenario id followed by the four seconds for fixed, cameras and ML.
const localRows = [
  ["FD106/workday1", [34.9, 6.4, 34.9, 34.9], [29.3, 0.3, 33.3, 35.8], [28.7, 1.4, 32.8, 33.5]],
  ["FD106/workday2", [30.4, 0.3, 30.4, 30.4], [26.9, 0.5, 29.6, 30.7], [26.4, 0.7, 29.6, 30.8]],
  ["FD106/weekend", [33.0, 3.8, 33.0, 33.0], [27.9, 7.4, 31.1, 31.5], [27.5, 1.4, 30.9, 32.4]],
  ["FD104/workday1", [25.1, 0.3, 25.1, 25.1], [20.0, 0.3, 21.9, 28.5], [20.3, 0.6, 20.3, 34.2]],
  ["FD104/workday2", [24.7, 0.3, 24.7, 24.7], [20.0, 0.5, 22.4, 29.4], [20.3, 0.6, 21.1, 37.4]],
  ["FD104/weekend", [24.3, 0.4, 24.3, 24.3], [19.3, 0.7, 21.2, 32.0], [19.4, 0.7, 19.7, 34.2]],
  ["FD203/workday1", [39.0, 1.2, 39.0, 39.0], [37.9, 1.4, 40.5, 40.3], [37.9, 1.4, 39.5, 39.4]],
  ["FD203/workday2", [45.8, 7.3, 45.8, 45.8], [44.5, 4.4, 48.2, 48.2], [45.1, 3.1, 48.4, 48.4]],
  ["FD203/weekend", [34.9, 0.7, 34.9, 34.9], [34.0, 0.7, 36.6, 36.6], [34.0, 0.7, 35.4, 35.4]]
];

simReady.then(initMaut).catch(() => {
  for (const id of ['maut-total', 'maut-outcome']) byId(id).textContent = 'Preverite podatke SUMO in ponovitve simulacije.';
});
