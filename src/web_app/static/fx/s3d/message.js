// 查訊息那一幕：三個 3D 對話泡泡錯落浮在空中。local 往 0.5 走時依序從遠處滑進定位，
// 帶網址那個泡泡外面一圈紅光慢慢亮起、輕微放大後停住；過了 0.5 往後散開淡掉。
// 姿勢只看 local；pointer 只讓整組輕轉幾度（彈簧，追上就停）。接口看 work/web_style/scroll3d_介面.md。

export const clamp01 = (x) => Math.min(1, Math.max(0, x));
export const ramp = (x, a, b) => { const t = clamp01((x - a) / (b - a)); return t * t * (3 - 2 * t); };
export const out3 = (t) => 1 - (1 - t) ** 3;

// 圓角長方形，置中在原點；tail = -1 左下角拉一個小尾巴、1 右下角、0 沒有
export function roundRect(THREE, w, h, r, tail = 0) {
  const s = new THREE.Shape(), x = w / 2, y = h / 2, k = tail ? -tail : 1;
  // 以 k 翻左右：尾巴畫在 -k 那一側的下角
  s.moveTo(-k * (x - r), -y);
  s.lineTo(k * (x - r), -y);
  s.quadraticCurveTo(k * x, -y, k * x, -y + r);
  s.lineTo(k * x, y - r);
  s.quadraticCurveTo(k * x, y, k * (x - r), y);
  s.lineTo(-k * (x - r), y);
  s.quadraticCurveTo(-k * x, y, -k * x, y - r);
  if (tail) {
    s.lineTo(-k * x, -y + r * 0.6);
    s.quadraticCurveTo(-k * x, -y - r * 0.15, -k * (x + r * 0.55), -y - r * 0.35);  // 尾巴尖
    s.quadraticCurveTo(-k * (x - r * 0.25), -y - r * 0.2, -k * (x - r), -y);
  } else {
    s.lineTo(-k * x, -y + r);
    s.quadraticCurveTo(-k * x, -y, -k * (x - r), -y);
  }
  return s;
}

// 臨界阻尼彈簧，不回彈；一幀拆成不超過 1/120 秒的小步，掉幀也不發散
export function parallax(rig, reduce) {
  const s = [{ x: 0, v: 0, t: 0 }, { x: 0, v: 0, t: 0 }], W = (2 * Math.PI) / 0.6;
  return {
    pointer(x, y) {
      if (reduce) return;
      s[0].t = -(clamp01((y + 1) / 2) * 2 - 1) * 0.05;  // 上下最多約 3 度
      s[1].t = (clamp01((x + 1) / 2) * 2 - 1) * 0.08;   // 左右最多約 4.5 度
    },
    update(dt) {
      for (let n = Math.ceil(Math.min(dt, 0.1) / (1 / 120)), h = Math.min(dt, 0.1) / n; n > 0; n--)
        for (const p of s) { p.v += (-W * W * (p.x - p.t) - 2 * W * p.v) * h; p.x += p.v * h; }
      let moving = false;
      for (const p of s) {
        if (Math.abs(p.x - p.t) < 1e-4 && Math.abs(p.v) < 1e-4) { p.x = p.t; p.v = 0; } else moving = true;
      }
      rig.rotation.set(s[0].x, s[1].x, 0);
      return moving;
    },
  };
}

export function disposeAll(root) {
  const seen = new Set();
  root.traverse((o) => {
    for (const m of [].concat(o.material || [])) seen.add(m), m.map && seen.add(m.map);
    if (o.geometry) seen.add(o.geometry);
  });
  for (const x of seen) x.dispose();
  root.clear();
}

// 一張字貼在平面上，高 hgt（世界單位）；anchor -1 左邊對齊 x、0 置中、1 右邊對齊
export function label(THREE, ctx, text, hgt, color, { weight = 700, anchor = -1 } = {}) {
  const { texture, aspect } = ctx.textTexture(THREE, text, { size: 96, color, weight, pad: 0.15 });
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(hgt * aspect, hgt),
    new THREE.MeshBasicMaterial({ map: texture, transparent: true, depthWrite: false }));
  mesh.geometry.translate(-anchor * hgt * aspect / 2, 0, 0);
  mesh.userData.w = hgt * aspect;
  mesh.renderOrder = 2;  // 字最後畫、不寫深度：透明的字框不會把後面的泡泡挖空
  return mesh;
}

// 紅光圈：canvas 畫一圈描邊加模糊，墊在泡泡後面
function haloTexture(THREE, w, h, r, red) {
  const P = 220, G = 0.36, c = document.createElement('canvas');
  c.width = Math.ceil((w + 2 * G) * P); c.height = Math.ceil((h + 2 * G) * P);
  const g = c.getContext('2d'), m = (G - 0.07) * P;
  g.strokeStyle = red; g.shadowColor = red;
  for (const [blur, lw, a] of [[40, 10, 0.55], [16, 7, 0.8], [0, 5, 1]]) {
    g.globalAlpha = a; g.shadowBlur = blur; g.lineWidth = lw;
    g.beginPath(); g.roundRect(m, m, c.width - 2 * m, c.height - 2 * m, (r + 0.07) * P); g.stroke();
  }
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return { t, w: w + 2 * G, h: h + 2 * G };
}

export function create(THREE, ctx) {
  const C = ctx.colors, lo = ctx.mobile;
  const group = new THREE.Group(), rig = new THREE.Group();
  group.add(rig);
  const LH = 0.2, PX = 0.1, PY = 0.085, R = 0.11;  // 一行字高、泡泡內距、圓角
  const incoming = new THREE.Color(C.surface).lerp(new THREE.Color(C.ink), 0.1);

  // 每個泡泡：幾行字（字、顏色）、哪邊的尾巴、定位、從哪裡飛來、往哪裡散
  const SPEC = [
    { lines: [['老師帶你投資', C.ink], ['穩賺不賠', C.ink]], tail: -1, color: incoming,
      at: [-0.36, 0.6, -0.5], rot: 0.14, from: [-1.4, 0.9, -4], away: [-1.1, 1, -2.6], win: [0.04, 0.26] },
    { lines: [['點這個網址加入會員', C.ink], ['web.hanlve-touzi.tw', C.red]], tail: -1, color: incoming, halo: true,
      at: [-0.2, -0.02, 0.2], rot: 0.06, from: [-1.6, 0.1, -4], away: [-1.4, -0.2, -2.2], win: [0.14, 0.36] },
    { lines: [['小幫手：這個網址在', C.bg], ['165 公布的涉詐名單裡', C.bg]], tail: 1, color: new THREE.Color(C.green),
      at: [0.3, -0.64, -0.1], rot: -0.12, from: [1.6, -0.8, -4], away: [1.2, -1, -2.4], win: [0.3, 0.5] },
  ];

  const bubbles = SPEC.map((b) => {
    const node = new THREE.Group(), mats = [];
    const texts = b.lines.map(([t, col]) => label(THREE, ctx, t, LH * 0.82, col));
    const tw = Math.max(...texts.map((m) => m.userData.w));
    const w = tw + 2 * PX, h = b.lines.length * LH + 2 * PY, D = 0.07;
    const body = new THREE.Mesh(
      new THREE.ExtrudeGeometry(roundRect(THREE, w, h, R, b.tail), {
        depth: D, bevelEnabled: true, bevelThickness: 0.025, bevelSize: 0.025, bevelSegments: lo ? 1 : 3, curveSegments: lo ? 4 : 10 }),
      new THREE.MeshStandardMaterial({ color: b.color, roughness: 0.42, metalness: 0.05, transparent: true }));
    body.geometry.translate(0, 0, -D / 2);
    node.add(body); mats.push(body.material);
    texts.forEach((m, i) => {
      m.position.set(-w / 2 + PX, h / 2 - PY - LH * (i + 0.5), D / 2 + 0.03);
      node.add(m); mats.push(m.material);
    });
    let halo = null;
    if (b.halo) {
      const { t, w: hw, h: hh } = haloTexture(THREE, w, h, R, C.red);
      halo = new THREE.Mesh(new THREE.PlaneGeometry(hw, hh),
        new THREE.MeshBasicMaterial({ map: t, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending }));
      halo.position.z = -0.01;
      halo.renderOrder = -1;
      node.add(halo);
    }
    node.rotation.y = b.rot;
    rig.add(node);
    return { ...b, node, mats, halo };
  });

  const v = new THREE.Vector3(), from = new THREE.Vector3(), away = new THREE.Vector3();
  function pose(local) {
    const gone = ramp(local, 0.58, 0.96);  // 散開
    for (const b of bubbles) {
      const t = out3(ramp(local, ...b.win));
      v.fromArray(b.at);
      from.fromArray(b.from); away.fromArray(b.away);
      b.node.position.copy(from).lerp(v, t).addScaledVector(away, gone);
      b.node.rotation.set(-0.05 * (1 - t) - 0.15 * gone, b.rot + (1 - t) * 0.5 * Math.sign(b.from[0]) * -1, 0);
      const f = t * (1 - gone);
      for (const m of b.mats) m.opacity = f;
      if (b.halo) {
        const k = out3(ramp(local, 0.3, 0.5));  // 亮起、放大到 1.06 停住
        b.halo.material.opacity = k * (1 - gone);
        b.halo.scale.setScalar(0.94 + 0.12 * k);
        b.node.scale.setScalar(1 + 0.04 * k);
      }
      b.node.visible = f > 0.001;
    }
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
