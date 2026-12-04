// 對帳單那一幕：一張立著的對帳單，旁邊三根立柱是那三天的最低到最高價，柱上小球是對帳單的成交價。
// local 往 0.5 走：卡片進場、柱子從地面長高、小球落下；第三顆落在柱子上方範圍外，變紅、跟卡片第三列一起標紅。
// 姿勢只看 local；pointer 只讓整組輕轉幾度。共用小工具借 message.js 的（ponytail：兩個模組同一套，不另開檔）。
import { clamp01, ramp, out3, roundRect, parallax, disposeAll, label } from './message.js';

// 名稱一律一般化。lo、hi、px 是柱高的比例（0 地面、1 柱頂），第三筆的成交價高過當天最高
const ROWS = [
  { name: '甲公司', date: '11/03', price: '52.40', lo: 0.26, hi: 0.66, px: 0.5 },
  { name: '乙公司', date: '11/04', price: '38.15', lo: 0.34, hi: 0.78, px: 0.44 },
  { name: '丙公司', date: '11/05', price: '71.20', lo: 0.2, hi: 0.56, px: 0.9 },
];

export function create(THREE, ctx) {
  const C = ctx.colors, lo = ctx.mobile, seg = lo ? 10 : 24;
  const group = new THREE.Group(), rig = new THREE.Group();
  group.add(rig);
  const fades = [];  // [材質, 屬於哪一塊]，每幀照該塊的進度設透明度
  const std = (color, o = {}) => new THREE.MeshStandardMaterial({ color, roughness: 0.5, metalness: 0.04, transparent: true, ...o });
  const add = (parent, mesh, part) => { parent.add(mesh); fades.push([mesh.material, part]); return mesh; };

  // 卡片
  const card = new THREE.Group(), CW = 1.22, CH = 1.62;
  card.position.set(-0.4, 0.06, 0);
  rig.add(card);
  const paper = new THREE.ExtrudeGeometry(roundRect(THREE, CW, CH, 0.08), {
    depth: 0.025, bevelEnabled: true, bevelThickness: 0.012, bevelSize: 0.012, bevelSegments: lo ? 1 : 2, curveSegments: lo ? 4 : 8 });
  paper.translate(0, 0, -0.0125);
  add(card, new THREE.Mesh(paper, std(C.ink, { roughness: 0.75 })), 'paper');
  const ink = C.bg, z = 0.04, L = -CW / 2 + 0.1, Rt = CW / 2 - 0.1;
  const put = (m, x, y, part = 'card') => { m.position.set(x, y, z); return add(card, m, part); };
  put(label(THREE, ctx, '成交明細', 0.13, ink), L, 0.63, 'head');
  put(label(THREE, ctx, '11 月', 0.075, '#6f6a60', { weight: 500, anchor: 1 }), Rt, 0.63, 'head');
  const cols = [L, -0.06, Rt], ys = [0.17, -0.1, -0.37];
  ['股票', '日期', '成交價'].forEach((t, i) => put(label(THREE, ctx, t, 0.072, '#6f6a60', { weight: 500, anchor: i === 2 ? 1 : -1 }), cols[i], 0.4, 'head'));
  const rule = new THREE.Mesh(new THREE.PlaneGeometry(CW - 0.2, 0.006), new THREE.MeshBasicMaterial({ color: '#cfc8b8', transparent: true }));
  put(rule, 0, 0.32, 'head');
  // 第三列的紅底和底下的紅色說明條（先畫，字疊在上面）
  const mark = new THREE.Mesh(new THREE.ShapeGeometry(roundRect(THREE, CW - 0.1, 0.22, 0.05), lo ? 3 : 6),
    new THREE.MeshBasicMaterial({ color: C.red, transparent: true, depthWrite: false }));
  mark.renderOrder = 1;
  put(mark, 0, ys[2], 'red');
  ROWS.forEach((r, i) => [r.name, r.date, r.price].forEach((t, j) =>
    put(label(THREE, ctx, t, 0.11, ink, { anchor: j === 2 ? 1 : -1 }), cols[j], ys[i])));
  const pill = new THREE.Mesh(new THREE.ShapeGeometry(roundRect(THREE, CW - 0.1, 0.2, 0.1), lo ? 3 : 6),
    new THREE.MeshBasicMaterial({ color: C.red, transparent: true, depthWrite: false }));
  pill.renderOrder = 1;
  put(pill, 0, -0.63, 'red');
  put(label(THREE, ctx, '成交價高於當天最高價', 0.1, ink, { anchor: 0 }), 0, -0.63, 'red');

  // 立柱
  const G = -0.8, H = 1.42, base = new THREE.Group();
  base.position.set(0.66, G, 0.12);
  rig.add(base);
  const plinth = new THREE.ExtrudeGeometry(roundRect(THREE, 0.86, 0.42, 0.08), {
    depth: 0.04, bevelEnabled: false, curveSegments: lo ? 4 : 8 });
  plinth.rotateX(-Math.PI / 2);
  plinth.translate(0, -0.04, 0);
  add(base, new THREE.Mesh(plinth, std(C.surface, { roughness: 0.8 })), 'card');
  const ballGeo = new THREE.SphereGeometry(0.072, seg, Math.round(seg * 0.6));
  const glowTex = (() => {
    const c = document.createElement('canvas'); c.width = c.height = 128;
    const g = c.getContext('2d'), r = g.createRadialGradient(64, 64, 0, 64, 64, 64);
    r.addColorStop(0, 'rgba(255,255,255,.75)'); r.addColorStop(0.35, 'rgba(255,255,255,.25)'); r.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = r; g.fillRect(0, 0, 128, 128);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
  })();
  const pillars = ROWS.map((r, i) => {
    const x = (i - 1) * 0.26, stem = new THREE.Group();
    stem.position.x = x;
    base.add(stem);
    const axis = new THREE.Mesh(new THREE.CylinderGeometry(0.007, 0.007, H * 0.84, 6), std(C.muted, { emissive: C.muted, emissiveIntensity: 0.2 }));
    axis.geometry.translate(0, H * 0.42, 0);  // 軸只到 0.84：第三顆球浮在軸頂外面
    add(stem, axis, 'stem');
    const bar = new THREE.Mesh(new THREE.CylinderGeometry(0.048, 0.048, (r.hi - r.lo) * H, seg), std(C.green, { emissive: C.green, emissiveIntensity: 0.18 }));
    bar.geometry.translate(0, (r.lo + r.hi) / 2 * H, 0);
    add(stem, bar, 'stem');
    for (const f of [r.lo, r.hi]) {  // 最低、最高的小橫槓
      const cap = new THREE.Mesh(new THREE.CylinderGeometry(0.075, 0.075, 0.012, seg), std(C.green));
      cap.position.y = f * H;
      add(stem, cap, 'stem');
    }
    const ball = new THREE.Mesh(ballGeo, std(C.ink, { roughness: 0.3, emissive: '#000000' }));
    ball.position.set(x, r.px * H, 0.06);
    add(base, ball, 'ball' + i);
    const date = label(THREE, ctx, r.date, 0.075, C.muted, { weight: 500, anchor: 0 });
    date.position.set(x, -0.12, 0.215);
    add(base, date, 'card');
    return { stem, ball, ...r };
  });
  const red = new THREE.Color(C.red), white = new THREE.Color(C.ink);
  const third = pillars[2];
  const glow = new THREE.Mesh(new THREE.PlaneGeometry(0.42, 0.42),
    new THREE.MeshBasicMaterial({ map: glowTex, color: C.red, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending }));
  glow.position.set(third.ball.position.x, third.px * H, -0.02);
  add(base, glow, 'red');
  const tag = label(THREE, ctx, '71.20', 0.09, C.red, { anchor: 0 });
  tag.position.set(third.ball.position.x, third.px * H + 0.14, 0);
  add(base, tag, 'red');

  function pose(local) {
    const enter = out3(ramp(local, 0, 0.22)), gone = ramp(local, 0.6, 0.97);
    const hot = out3(ramp(local, 0.44, 0.52));
    const part = { card: enter, paper: enter, head: enter, stem: 1, red: hot };
    rig.position.set(0, -0.3 * (1 - enter), -1.2 * (1 - enter) - 1.4 * gone);
    card.rotation.set(0, 0.2 + 0.45 * (1 - enter) - 0.15 * gone, 0);
    base.rotation.y = -0.18 + 0.12 * gone;
    pillars.forEach((p, i) => {
      const g = out3(ramp(local, 0.12 + 0.07 * i, 0.32 + 0.07 * i));
      p.stem.scale.y = Math.max(g, 1e-3);
      p.stem.visible = g > 0.001;
      const d = ramp(local, 0.24 + 0.06 * i, 0.38 + 0.06 * i);
      p.ball.position.y = p.px * H + (1 - out3(d)) * (H * 1.02 - p.px * H + 0.1);  // 從柱頂上方落到成交價
      p.ball.scale.setScalar(i === 2 ? 1 + 0.25 * hot : 1);
      part['ball' + i] = clamp01(d * 3);
    });
    third.ball.material.color.copy(white).lerp(red, hot);
    third.ball.material.emissive.copy(red).multiplyScalar(0.55 * hot);
    // 退場：紙一變暗，灰色小標題就跟紙同色看不見；紙改 1-gone²、小標題 1-gone³，都比其他部件慢淡，
    // 小標題的字同時壓暗，跟變灰的紙還拉得開
    const keep = { paper: 1 - gone * gone, head: 1 - gone ** 3 };
    for (const [m, k] of fades) {
      m.opacity = part[k] * (keep[k] ?? 1 - gone);
      if (k === 'head' && m.map) m.color.setScalar(1 - 0.65 * gone);
    }
    group.traverse((o) => { if (o.material) o.visible = o.material.opacity > 0.001; });
  }
  const tilt = parallax(rig, ctx.reduce);
  let last = -1;
  pose(0);

  return {
    group,
    update(local, dt = 1 / 60) {
      local = clamp01(local);
      if (local !== last) pose((last = local));
      return tilt.update(dt);
    },
    pointer: tilt.pointer,
    dispose() { disposeAll(group); },
  };
}
