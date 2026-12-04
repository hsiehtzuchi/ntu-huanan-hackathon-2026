// plot.js — hand-written SVG line chart for Money Multiverse.
// x = age, y = liquid assets (today's NTD). Red = original, green = Huanan.
// Supports progressive drawing (addPoint) and redraws on resize.

const SVG_NS = 'http://www.w3.org/2000/svg';
const PAD = { top: 18, right: 22, bottom: 34, left: 78 };

function el(name, attrs = {}, text) {
  const node = document.createElementNS(SVG_NS, name);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, String(v));
  if (text !== undefined) node.textContent = text;
  return node;
}

function niceStep(range, count) {
  const raw = range / Math.max(1, count);
  const mag = Math.pow(10, Math.floor(Math.log10(raw || 1)));
  const norm = raw / mag;
  const nice = norm < 1.5 ? 1 : norm < 3 ? 2 : norm < 7 ? 5 : 10;
  return nice * mag;
}

export function createChart(container, { formatMoney = (n) => String(Math.round(n)) } = {}) {
  const model = {
    x0: 20, x1: 65,
    target: null,
    reserveY: [],
    bands: { red: null, green: null },  // 蒙地卡羅：1,000 條命運每一歲的 p10–p90
    series: {
      red: { color: 'var(--red)', points: [] },
      green: { color: 'var(--green)', points: [] },
    },
  };
  const svg = el('svg', { class: 'chart-svg', role: 'img', 'aria-label': '可動用資產折線圖' });
  container.appendChild(svg);

  function allY() {
    const ys = [...model.reserveY];
    if (model.target != null) ys.push(model.target);
    for (const s of Object.values(model.series)) for (const p of s.points) ys.push(p.y);
    return ys;
  }

  function yDomain() {
    const ys = allY();
    let lo = Math.min(0, ...ys);
    let hi = Math.max(1, ...ys);
    const span = hi - lo || 1;
    hi += span * 0.08;
    if (lo < 0) lo -= span * 0.05;
    return [lo, hi];
  }

  function scales(w, h) {
    const [lo, hi] = yDomain();
    const iw = Math.max(10, w - PAD.left - PAD.right);
    const ih = Math.max(10, h - PAD.top - PAD.bottom);
    const sx = (x) => PAD.left + ((x - model.x0) / (model.x1 - model.x0 || 1)) * iw;
    const sy = (y) => PAD.top + (1 - (y - lo) / (hi - lo)) * ih;
    return { sx, sy, lo, hi, iw, ih };
  }

  function drawAxes(g, s, w, h) {
    const step = niceStep(s.hi - s.lo, 5);
    for (let v = Math.ceil(s.lo / step) * step; v <= s.hi; v += step) {
      const y = s.sy(v);
      g.appendChild(el('line', { x1: PAD.left, x2: w - PAD.right, y1: y, y2: y, class: v === 0 ? 'axis-zero' : 'grid' }));
      g.appendChild(el('text', { x: PAD.left - 8, y: y + 4, class: 'tick tick-y' }, formatMoney(v)));
    }
    const xStep = w < 560 ? 10 : 5;
    const first = Math.ceil(model.x0 / xStep) * xStep;
    for (let a = first; a <= model.x1; a += xStep) {
      const x = s.sx(a);
      g.appendChild(el('line', { x1: x, x2: x, y1: PAD.top, y2: h - PAD.bottom, class: 'grid grid-x' }));
      g.appendChild(el('text', { x, y: h - PAD.bottom + 20, class: 'tick tick-x' }, `${a} 歲`));
    }
  }

  function drawTarget(g, s, w) {
    if (model.target == null) return;
    const y = s.sy(model.target);
    g.appendChild(el('line', { x1: PAD.left, x2: w - PAD.right, y1: y, y2: y, class: 'target-line' }));
    g.appendChild(el('text', { x: w - PAD.right - 4, y: y - 7, class: 'target-label' }, `退休目標 ${formatMoney(model.target)}`));
  }

  // 色帶不撐大 y 軸（p90 常常比這條命運高很多，會把兩條線壓扁），超出的部分切在圖框
  function drawBand(g, s, key, h) {
    const b = model.bands[key];
    if (!b || !b.length) return;
    const cl = (y) => Math.min(h - PAD.bottom, Math.max(PAD.top, y)).toFixed(1);
    const up = b.map((p, i) => `${i ? 'L' : 'M'}${s.sx(p.age).toFixed(1)},${cl(s.sy(p.p90))}`).join(' ');
    const down = b.slice().reverse().map((p) => `L${s.sx(p.age).toFixed(1)},${cl(s.sy(p.p10))}`).join(' ');
    g.appendChild(el('path', { d: `${up} ${down} Z`, class: `band band-${key}`, fill: model.series[key].color }));
  }

  function drawSeries(g, s, key) {
    const { points, color } = model.series[key];
    if (!points.length) return;
    const d = points.map((p, i) => `${i ? 'L' : 'M'}${s.sx(p.x).toFixed(1)},${s.sy(p.y).toFixed(1)}`).join(' ');
    g.appendChild(el('path', { d, class: `series series-${key}`, stroke: color }));
    for (const p of points) {
      if (!p.card) continue;
      g.appendChild(el('circle', { cx: s.sx(p.x), cy: s.sy(p.y), r: 5.5, class: `card-dot dot-${key}`, fill: color }));
    }
    const last = points[points.length - 1];
    g.appendChild(el('circle', { cx: s.sx(last.x), cy: s.sy(last.y), r: 7, class: `head head-${key}`, fill: color }));
  }

  function redraw() {
    const w = container.clientWidth || 600;
    const h = container.clientHeight || 320;
    svg.setAttribute('viewBox', `0 0 ${w} ${h}`);
    svg.setAttribute('width', w);
    svg.setAttribute('height', h);
    svg.replaceChildren();
    const s = scales(w, h);
    const g = el('g');
    drawAxes(g, s, w, h);
    drawBand(g, s, 'red', h);
    drawBand(g, s, 'green', h);
    drawTarget(g, s, w);
    drawSeries(g, s, 'red');
    drawSeries(g, s, 'green');
    svg.appendChild(g);
  }

  const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(() => redraw()) : null;
  if (ro) ro.observe(container);
  else window.addEventListener('resize', redraw);

  return {
    setDomain(x0, x1) { model.x0 = x0; model.x1 = x1; redraw(); },
    setTarget(t) { model.target = t; redraw(); },
    reserve(ys) { model.reserveY = ys.filter(Number.isFinite); redraw(); },
    addPoint(key, p) { model.series[key].points.push(p); redraw(); },
    setSeries(key, pts) { model.series[key].points = pts.slice(); redraw(); },
    setBands(key, bands) { model.bands[key] = bands; redraw(); },
    markCard(key, x) {
      const p = model.series[key].points.find((q) => q.x === x);
      if (p) { p.card = true; redraw(); }
    },
    clear() {
      model.series.red.points = [];
      model.series.green.points = [];
      model.reserveY = [];
      model.bands = { red: null, green: null };
      redraw();
    },
    redraw,
  };
}
