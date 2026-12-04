// fx/s3d/photo.js：第 4 幕網友照片。一張網友傳來的拍立得（剪影不畫臉）被掃描，拉出三條細光線連到後面三張一模一樣的小照片，
// 各標軍官、醫生、老師（同一張照片在很多地方被冒用），大照片角落亮起紅色盜用標記。
// 姿勢只看 local（0.5 時全部到位，之後只隨 local 微微轉）；pointer 帶幾度視差，彈簧收住就停。
// 下面幾個小工具 transfer.js、call165.js 也用。

export const clamp = (x) => Math.min(1, Math.max(0, x));
export const seg = (l, a, b) => { const t = clamp((l - a) / (b - a)); return t * t * (3 - 2 * t); };
export const back = (t) => 1 + 2.2 * (t - 1) ** 3 + 1.2 * (t - 1) ** 2;  // 稍微衝過頭再回來的緩出，t 只看 local

export function rounded(THREE, w, h, r) {
  const s = new THREE.Shape(), x = -w / 2, y = -h / 2;
  s.moveTo(x + r, y); s.lineTo(x + w - r, y); s.quadraticCurveTo(x + w, y, x + w, y + r);
  s.lineTo(x + w, y + h - r); s.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
  s.lineTo(x + r, y + h); s.quadraticCurveTo(x, y + h, x, y + h - r);
  s.lineTo(x, y + r); s.quadraticCurveTo(x, y, x + r, y);
  return s;
}

// ShapeGeometry 的 uv 是原始座標，貼圖要壓回 0 到 1
export function fitUV(geo) {
  geo.computeBoundingBox();
  const b = geo.boundingBox, p = geo.attributes.position, uv = geo.attributes.uv;
  for (let i = 0; i < p.count; i++) uv.setXY(i, (p.getX(i) - b.min.x) / (b.max.x - b.min.x), (p.getY(i) - b.min.y) / (b.max.y - b.min.y));
  return geo;
}

// 字貼在一塊平面上，高 h
export function label(THREE, ctx, text, h, opts) {
  const { texture, aspect } = ctx.textTexture(THREE, text, opts);
  return new THREE.Mesh(new THREE.PlaneGeometry(h * aspect, h), new THREE.MeshBasicMaterial({ map: texture, transparent: true, depthWrite: false }));
}

// 徑向柔光貼圖，加法混色墊在東西後面
export function glowTexture(THREE, color) {
  const c = document.createElement('canvas');
  c.width = c.height = 128;
  const g = c.getContext('2d'), r = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  r.addColorStop(0, color); r.addColorStop(1, 'rgba(0,0,0,0)');
  g.fillStyle = r; g.fillRect(0, 0, 128, 128);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

// 整組淡入淡出：材質要建的時候就 transparent，這裡只改 opacity（第一次記下原本的值）
export function fade(obj, a) {
  obj.visible = a > 0.002;
  obj.traverse((o) => { const m = o.material; if (!m) return; m.userData.o ??= m.opacity; m.opacity = m.userData.o * a; });
}

// 視差：x 帶左右轉最多約 4 度、y 帶上下約 3 度；臨界阻尼彈簧，收住就停（同 shield.js 的半隱式歐拉，一步不超過 1/120 秒）
export function parallax(reduce) {
  const s = [{ x: 0, v: 0, t: 0 }, { x: 0, v: 0, t: 0 }], w = (2 * Math.PI) / 0.45;
  return {
    get x() { return s[0].x; }, get y() { return s[1].x; },
    aim(x, y) { if (!reduce) { s[0].t = clamp((x + 1) / 2) * 0.14 - 0.07; s[1].t = clamp((1 - y) / 2) * 0.1 - 0.05; } },
    step(dt) {
      for (let n = Math.ceil(Math.min(dt, 0.1) / (1 / 120)), h = Math.min(dt, 0.1) / n; n > 0; n--) for (const p of s) {
        p.v += (-w * w * (p.x - p.t) - 2 * w * p.v) * h;
        p.x += p.v * h;
      }
      const moving = s.some((p) => Math.abs(p.x - p.t) > 1e-4 || Math.abs(p.v) > 1e-4);
      if (!moving) for (const p of s) { p.x = p.t; p.v = 0; }
      return moving;
    },
  };
}

export function disposeAll(root) {
  root.traverse((o) => {
    o.geometry?.dispose();
    for (const m of [].concat(o.material || [])) { m.map?.dispose(); m.dispose(); }
  });
}

// 網友照片：黃昏天色、逆光的半身剪影（圓頭加肩膀，不畫臉），邊上一圈暖色輪廓光
function photoTexture(THREE) {
  const c = document.createElement('canvas');
  c.width = 380; c.height = 410;
  const g = c.getContext('2d');
  const sky = g.createLinearGradient(0, 0, 0, 410);
  sky.addColorStop(0, '#2f434b'); sky.addColorStop(0.55, '#7d7460'); sky.addColorStop(1, '#d6ad72');
  g.fillStyle = sky; g.fillRect(0, 0, 380, 410);
  const sun = g.createRadialGradient(250, 250, 0, 250, 250, 230);
  sun.addColorStop(0, 'rgba(255,214,150,.6)'); sun.addColorStop(1, 'rgba(255,214,150,0)');
  g.fillStyle = sun; g.fillRect(0, 0, 380, 410);
  const body = (dx) => {
    g.beginPath(); g.arc(190 + dx, 178, 66, 0, Math.PI * 2); g.fill();
    g.fillRect(160 + dx, 220, 60, 70);
    g.beginPath(); g.moveTo(34 + dx, 410); g.bezierCurveTo(34 + dx, 300, 100 + dx, 268, 190 + dx, 268);
    g.bezierCurveTo(280 + dx, 268, 346 + dx, 300, 346 + dx, 410); g.closePath(); g.fill();
  };
  g.fillStyle = 'rgba(255,222,170,.55)'; body(4);  // 輪廓光：亮色往右錯 4px 再蓋暗色
  g.fillStyle = '#182124'; body(0);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

function stripTexture(THREE, color) {
  const c = document.createElement('canvas');
  c.width = 4; c.height = 64;
  const g = c.getContext('2d'), r = g.createLinearGradient(0, 0, 0, 64);
  r.addColorStop(0, 'rgba(0,0,0,0)'); r.addColorStop(1, color);
  g.fillStyle = r; g.fillRect(0, 0, 4, 64);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

const W = 0.86, H = 1.04, PW = 0.76, PH = 0.82, PY = 0.06;  // 拍立得外框、照片大小、照片中心（下緣留白比較寬）
const NAMES = ['軍官', '醫生', '老師'];

export function create(THREE, ctx) {
  const C = ctx.colors, cs = ctx.mobile ? 3 : 6;
  const group = new THREE.Group(), rig = new THREE.Group();
  group.add(rig);
  const photo = photoTexture(THREE);
  const frameGeo = new THREE.ExtrudeGeometry(rounded(THREE, W, H, 0.03), { depth: 0.03, bevelEnabled: true, bevelThickness: 0.008, bevelSize: 0.008, bevelSegments: 1, curveSegments: cs });
  frameGeo.translate(0, 0, -0.03);
  const photoGeo = fitUV(new THREE.ShapeGeometry(rounded(THREE, PW, PH, 0.012), cs));

  function polaroid() {
    const f = new THREE.Group();
    f.add(new THREE.Mesh(frameGeo, new THREE.MeshStandardMaterial({ color: C.ink, roughness: 0.75, metalness: 0, transparent: true })));
    const p = new THREE.Mesh(photoGeo, new THREE.MeshBasicMaterial({ map: photo, transparent: true }));
    p.position.set(0, PY, 0.01);
    f.add(p);
    return f;
  }

  const main = polaroid();
  main.position.set(-0.42, 0.05, 0.25);
  main.rotation.y = 0.1;
  rig.add(main);

  // 掃描光：一條金色細線帶著往上淡掉的光尾，從照片上緣掃到下緣
  const scan = new THREE.Group();
  const bar = new THREE.Mesh(new THREE.PlaneGeometry(PW, 0.012), new THREE.MeshBasicMaterial({ color: C.accent, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false }));
  const tail = new THREE.Mesh(new THREE.PlaneGeometry(PW, 1), new THREE.MeshBasicMaterial({ map: stripTexture(THREE, 'rgba(227,182,92,.55)'), transparent: true, blending: THREE.AdditiveBlending, depthWrite: false }));
  scan.add(tail, bar);
  scan.position.z = 0.016;
  main.add(scan);

  // 盜用標記：紅色膠囊配深色字，貼在右上角往外突出
  const badge = new THREE.Group();
  badge.add(new THREE.Mesh(new THREE.ShapeGeometry(rounded(THREE, 0.34, 0.15, 0.075), cs), new THREE.MeshBasicMaterial({ color: C.red, transparent: true })));
  const badgeText = label(THREE, ctx, '盜用', 0.13, { size: 72, color: C.bg, weight: 700, pad: 0.25 });
  badgeText.position.z = 0.002;
  const badgeGlow = new THREE.Mesh(new THREE.PlaneGeometry(0.6, 0.6), new THREE.MeshBasicMaterial({ map: glowTexture(THREE, 'rgba(255,143,128,.3)'), transparent: true, blending: THREE.AdditiveBlending, depthWrite: false }));
  badgeGlow.position.z = -0.01;
  badge.add(badgeGlow, badgeText);
  badge.position.set(W / 2 - 0.06, H / 2 - 0.02, 0.03);
  main.add(badge);

  // 三張小照片（同一份幾何和貼圖，所以一模一樣）、各自的標籤和連過去的光線
  main.updateMatrix();
  const copies = NAMES.map((name, i) => {
    const f = polaroid();
    f.scale.setScalar(0.4);
    f.position.set(0.6, 0.6 - i * 0.6, -0.4);
    f.rotation.y = -0.3;
    const tag = label(THREE, ctx, name, 0.12, { size: 64, color: C.ink, weight: 600, pad: 0.2 });
    tag.position.set(0.62, 0.6 - i * 0.6 - 0.29, -0.4);
    tag.rotation.y = -0.3;
    rig.add(f, tag);
    f.updateMatrix();
    const a = new THREE.Vector3(W / 2, PY + 0.24 - i * 0.24, 0.01).applyMatrix4(main.matrix);
    const b = new THREE.Vector3(-W / 2, 0, 0.02).applyMatrix4(f.matrix);
    const mid = a.clone().lerp(b, 0.5).add(new THREE.Vector3(0, (1 - i) * 0.08, 0.25));
    const curve = new THREE.QuadraticBezierCurve3(a, mid, b);
    const radial = ctx.mobile ? 3 : 6, tubular = ctx.mobile ? 24 : 48;
    const line = new THREE.Mesh(new THREE.TubeGeometry(curve, tubular, 0.0055, radial, false), new THREE.MeshBasicMaterial({ color: C.red, transparent: true, opacity: 0.9 }));
    const tip = new THREE.Mesh(new THREE.SphereGeometry(0.018, ctx.mobile ? 6 : 10, ctx.mobile ? 4 : 8), new THREE.MeshBasicMaterial({ color: '#ffd2cb', transparent: true }));
    rig.add(line, tip);
    return { f, tag, line, tip, curve, per: radial * 6, total: tubular * radial * 6 };
  });

  const view = parallax(ctx.reduce);

  function pose(l) {
    // 掃描 0.06 到 0.3；光線 0.24 到 0.46 一條接一條；小照片跟著光線到；盜用標記 0.4 跳出來；0.5 全部到位
    const s = clamp((l - 0.06) / 0.24);
    bar.position.y = PY + PH / 2 - s * PH;
    const th = Math.min(0.24, s * PH);
    tail.scale.y = Math.max(th, 1e-3);
    tail.position.y = bar.position.y + th / 2;
    fade(scan, Math.min(1, s * 10, (1 - s) * 10));
    copies.forEach((c, i) => {
      const p = seg(l, 0.24 + i * 0.05, 0.36 + i * 0.05);
      c.line.geometry.setDrawRange(0, Math.round((c.total / c.per) * p) * c.per);
      c.line.visible = p > 0.001;
      c.tip.position.copy(c.curve.getPoint(p));
      fade(c.tip, p > 0 && p < 1 ? 1 : 0);
      const q = seg(l, 0.3 + i * 0.05, 0.38 + i * 0.05);
      fade(c.f, q);
      fade(c.tag, q);
      c.f.position.z = -0.4 - (1 - q) * 0.15;
    });
    const k = clamp((l - 0.4) / 0.1);
    badge.scale.setScalar(Math.max(1e-3, back(k)));
    fade(badge, k);
    rig.rotation.set(view.y + (0.5 - l) * 0.06, view.x + (0.5 - l) * 0.3, 0);
  }

  return {
    group,
    update(local, dt) {
      const moving = view.step(dt || 0);
      pose(clamp(local));
      return moving;
    },
    pointer(x, y) { view.aim(x, y); },
    dispose() { disposeAll(group); group.clear(); },
  };
}
