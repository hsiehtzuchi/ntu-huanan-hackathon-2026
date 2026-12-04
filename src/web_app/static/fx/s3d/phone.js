// fx/s3d/phone.js：3D 智慧型手機，管第 0 幕（local 0 到 0.5，手機浮著、螢幕上一則可疑簡訊）和第 1 幕（0.5 到 1，轉正、亮起、反光掃過、整片亮）。
// 接口照 work/web_style/scroll3d_介面.md：create(THREE, ctx) 回傳 { group, update, pointer, dispose, screenAt }。
// 姿勢只看 local 和 pointer：同一個 local 永遠同一個畫面；pointer 用臨界阻尼彈簧追，追上就停。
// pointer(x, y)：-1 到 1，x 往右、y 往上為正（和 NDC 同向）；手機最多轉 14 度、俯仰 11 度，第 1 幕越後面影響越小，到底完全正對鏡頭。
// screenAt(local)：{ center, width, height, normal }，螢幕發光區在世界座標的中心、寬高、朝外法線，引擎拿來把鏡頭推進螢幕。

const W = 0.96, H = 1.98, R = 0.15;      // 機身外框（含倒角）
const BS = 0.02, DEPTH = 0.06;            // 倒角寬、機身直段厚；總厚 DEPTH + 2·BS
const FRONT = DEPTH / 2 + BS;             // 正面玻璃所在的 z
const SW = W - 2 * BS - 0.07, SH = H - 2 * BS - 0.07, SR = 0.11;  // 螢幕發光區（玻璃內縮一圈黑邊）
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const ease = (t) => t * t * (3 - 2 * t);
const band = (x, a, b) => ease(clamp((x - a) / (b - a)));

function roundRect(THREE, w, h, r) {
  const s = new THREE.Shape(), x = w / 2, y = h / 2;
  s.moveTo(-x + r, -y);
  s.lineTo(x - r, -y); s.absarc(x - r, -y + r, r, -Math.PI / 2, 0);
  s.lineTo(x, y - r); s.absarc(x - r, y - r, r, 0, Math.PI / 2);
  s.lineTo(-x + r, y); s.absarc(-x + r, y - r, r, Math.PI / 2, Math.PI);
  s.lineTo(-x, -y + r); s.absarc(-x + r, -y + r, r, Math.PI, Math.PI * 1.5);
  return s;
}

// ShapeGeometry 的 uv 是原始 xy，改成 0 到 1，貼圖才鋪得滿
function flat(THREE, w, h, r, seg) {
  const g = new THREE.ShapeGeometry(roundRect(THREE, w, h, r), seg);
  const p = g.attributes.position, uv = g.attributes.uv;
  for (let i = 0; i < p.count; i++) uv.setXY(i, p.getX(i) / w + 0.5, p.getY(i) / h + 0.5);
  return g;
}

function gradient(THREE, stops, w = 4, h = 256) {
  const c = document.createElement('canvas');
  c.width = w; c.height = h;
  const g = c.getContext('2d'), lg = g.createLinearGradient(0, 0, 0, h);
  stops.forEach(([at, col]) => lg.addColorStop(at, col));
  g.fillStyle = lg; g.fillRect(0, 0, w, h);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

// 反光：橫向一條亮帶，兩端透明；ClampToEdge 讓帶子外面都是透明
function glareTexture(THREE) {
  const c = document.createElement('canvas');
  c.width = 256; c.height = 4;
  const g = c.getContext('2d'), lg = g.createLinearGradient(0, 0, 256, 0);
  lg.addColorStop(0, 'rgba(255,255,255,0)');
  lg.addColorStop(0.35, 'rgba(255,255,255,0.12)');
  lg.addColorStop(0.5, 'rgba(255,255,255,0.75)');
  lg.addColorStop(0.62, 'rgba(255,255,255,0.12)');
  lg.addColorStop(0.7, 'rgba(255,255,255,0.3)');
  lg.addColorStop(0.76, 'rgba(255,255,255,0)');
  lg.addColorStop(1, 'rgba(255,255,255,0)');
  g.fillStyle = lg; g.fillRect(0, 0, 256, 4);
  const t = new THREE.CanvasTexture(c);
  t.center.set(0.5, 0.5);
  t.rotation = Math.atan2(-SH, SW);  // 帶子的法線在畫面上朝右下：從左上掃到右下
  t.repeat.set(2.2, 1);
  return t;
}

// 半隱式歐拉彈簧（同 shield.js），damping 1 不回彈
function spring() { return { x: 0, v: 0, t: 0 }; }
function advance(springs, dt, response = 0.45) {
  const w = (2 * Math.PI) / response;
  for (let n = Math.ceil(dt * 120), h = dt / (n || 1); n > 0; n--) {
    for (const s of springs) { s.v += (-w * w * (s.x - s.t) - 2 * w * s.v) * h; s.x += s.v * h; }
  }
  const still = springs.every((s) => Math.abs(s.x - s.t) < 1e-3 && Math.abs(s.v) < 1e-3);
  if (still) for (const s of springs) { s.x = s.t; s.v = 0; }  // 收住就貼齊，之後同一個 local 畫面完全一樣
  return !still;
}

export function create(THREE, ctx) {
  const { colors, mobile, textTexture, reduce } = ctx;
  const seg = mobile ? 5 : 12;
  const group = new THREE.Group();

  // 機身：Shape 擠出加倒角；正反面深色金屬，側邊和倒角是細亮邊
  const body = new THREE.Mesh(
    new THREE.ExtrudeGeometry(roundRect(THREE, W - 2 * BS, H - 2 * BS, R - BS), {
      depth: DEPTH, bevelEnabled: true, bevelThickness: BS, bevelSize: BS,
      bevelSegments: mobile ? 2 : 5, curveSegments: seg,
    }).translate(0, 0, -DEPTH / 2),
    [new THREE.MeshStandardMaterial({ color: '#1b2024', metalness: 0.7, roughness: 0.4 }),
      new THREE.MeshStandardMaterial({ color: '#c9d0d4', metalness: 0.85, roughness: 0.22 })],
  );
  const edge = body.material[1];
  const buttons = new THREE.BoxGeometry(0.018, 1, 0.035);
  for (const [x, y, h] of [[W / 2, 0.42, 0.26], [-W / 2, 0.5, 0.15], [-W / 2, 0.3, 0.15]]) {
    const b = new THREE.Mesh(buttons, edge);
    b.position.set(x, y, 0); b.scale.y = h;
    body.add(b);
  }
  group.add(body);

  // 正面：黑玻璃蓋滿正面，裡面一層層往鏡頭疊，每層差 0.002 免得打架
  // renderOrder 照疊的順序：透明物件 three 預設照中心點遠近排，斜著看會把卡片排到字上面
  let z = FRONT + 0.0005, order = 0;
  const layer = (geo, mat) => { const m = new THREE.Mesh(geo, mat); m.position.z = z; m.renderOrder = ++order; z += 0.002; group.add(m); return m; };
  layer(flat(THREE, W - 2 * BS, H - 2 * BS, R - BS, seg),
    new THREE.MeshStandardMaterial({ color: '#04070a', metalness: 0.3, roughness: 0.12 }));
  const screenGeo = flat(THREE, SW, SH, SR, seg);
  const wall = layer(screenGeo, new THREE.MeshBasicMaterial({
    map: gradient(THREE, [[0, '#335c69'], [0.55, '#1b3038'], [1, '#0e181c']]) }));
  const island = layer(flat(THREE, 0.26, 0.075, 0.0375, seg), new THREE.MeshBasicMaterial({ color: '#000000' }));
  island.position.y = SH / 2 - 0.08;

  // 字：每個字的世界高度固定，左上角對齊（x 給 null 置中）；opacity 跟著最後那層亮螢幕一起退
  const fade = [];
  function label(text, charH, color, x, top, weight = 700) {
    const { texture } = textTexture(THREE, text, { size: 96, color, weight, pad: 0.08 });
    const s = charH / 96, w = texture.image.width * s, h = texture.image.height * s;
    const mat = new THREE.MeshBasicMaterial({ map: texture, transparent: true, depthWrite: false });
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), mat);
    m.position.set(x === null ? 0 : x + w / 2, top - h / 2, z);  // x 給 null 就置中
    m.renderOrder = ++order;
    group.add(m);
    fade.push(mat);
    return m;
  }
  label('21:08', 0.2, colors.ink, null, SH / 2 - 0.17);
  label('12月4日 星期五', 0.05, colors.muted, null, SH / 2 - 0.44, 500);
  z += 0.002;

  // 通知卡：圓角卡片、寄件人、兩行內容、一個短網址
  const CW = SW - 0.08, CH = 0.66, top = 0.2;
  const card = layer(flat(THREE, CW, CH, 0.06, seg),
    new THREE.MeshBasicMaterial({ color: colors.surface, transparent: true, opacity: 0.94, depthWrite: false }));
  card.position.y = top - CH / 2;
  fade.push(card.material);
  const left = -CW / 2 + 0.05;
  const icon = layer(flat(THREE, 0.085, 0.085, 0.022, seg), new THREE.MeshBasicMaterial({ color: colors.green, transparent: true, depthWrite: false }));
  icon.position.x = left + 0.0425; icon.position.y = top - 0.085;
  fade.push(icon.material);
  label('簡訊　剛剛', 0.042, colors.muted, left + 0.11, top - 0.055, 500);
  label('好運抽獎中心', 0.062, colors.ink, left, top - 0.14);
  label('恭喜你中獎！\n點這個連結領取', 0.072, colors.ink, left, top - 0.245, 600);
  label('bit.ly/3Gx-win', 0.064, colors.red, left, top - 0.5);
  z += 0.002;

  // 第 1 幕：一道斜反光掃過，最後整片亮的夜色漸層蓋滿螢幕
  const glare = layer(screenGeo, new THREE.MeshBasicMaterial({
    map: glareTexture(THREE), transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0 }));
  const glow = layer(screenGeo, new THREE.MeshBasicMaterial({
    map: gradient(THREE, [[0, '#3f7486'], [0.5, '#6fa0a6'], [0.85, '#d9c08a'], [1, colors.accent]]),
    transparent: true, depthWrite: false, opacity: 0 }));

  const px = spring(), py = spring();
  let moving = false;

  function pose(local) {
    const l = clamp(local), a = clamp(l / 0.5), e = band(l, 0.5, 1);
    const k = 1 - e;  // 第 1 幕把斜角和指標影響一起收掉
    group.position.set(0, (-0.3 + 0.08 * a) * k, 0);
    group.rotation.set((0.14 - py.x * 0.2) * k, (-0.4 + 0.1 * a + px.x * 0.25) * k, 0.05 * k);
  }

  function update(local, dt = 0) {
    if (!reduce) moving = advance([px, py], Math.min(dt, 0.1));
    pose(local);
    const b = clamp((clamp(local) - 0.5) / 0.5);
    wall.material.color.setScalar(0.6 + 0.4 * band(b, 0, 0.3));  // 螢幕亮起來
    const g = band(b, 0.2, 0.8);
    glare.material.opacity = b > 0.18 && b < 0.82 ? 1 : 0;
    glare.material.map.offset.x = 1.9 - 3.8 * g;  // 從左上角外面掃到右下角外面
    glow.material.opacity = band(b, 0.55, 0.9);
    for (const m of fade) m.opacity = (m === card.material ? 0.94 : 1) * (1 - band(b, 0.6, 0.9));
    return moving;
  }

  function pointer(x, y) {
    if (reduce) return;
    px.t = clamp(x, -1, 1); py.t = clamp(y, -1, 1);
    moving = true;
  }

  // 用 group.localToWorld 算；先套 local 的姿勢再放回來，不改目前畫面
  function screenAt(local) {
    const p = group.position.clone(), q = group.quaternion.clone();
    pose(local);
    group.updateWorldMatrix(true, false);
    const center = group.localToWorld(new THREE.Vector3(0, 0, FRONT));
    const normal = group.localToWorld(new THREE.Vector3(0, 0, FRONT + 1)).sub(center).normalize();
    const s = group.getWorldScale(new THREE.Vector3());
    group.position.copy(p); group.quaternion.copy(q);
    group.updateWorldMatrix(true, false);
    return { center, width: SW * s.x, height: SH * s.y, normal };
  }

  function dispose() {
    const seen = new Set();
    group.traverse((o) => {
      for (const m of [o.material].flat()) if (m) { m.map && seen.add(m.map); seen.add(m); }
      if (o.geometry) seen.add(o.geometry);
    });
    seen.forEach((x) => x.dispose());
    group.clear();
  }

  update(0);
  return { group, update, pointer, dispose, screenAt };
}
