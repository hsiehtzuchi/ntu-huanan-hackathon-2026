// 首頁的捲動 3D 故事：頁面照常往下捲，固定在畫面上的 canvas 跟著捲到哪一幕，鏡頭就飛到哪一幕。
// 做法照 pmndrs camera-scroll（規格 work/web_style/scroll3d_規格.md）：進度 = scrollY / 可捲長度，
// 鏡頭每幀追目標 5% 的差距（換成跟幀率無關的 1 - 0.95^(dt×60)），差距小於 REST 就停迴圈。
// 七幕：0 第一幕、1 穿過玻璃、2 查訊息、3 對帳單、4 網友照片、5 轉帳前擋一下、6 撥 165。
// 模型接口看 work/web_style/scroll3d_介面.md：每個模型檔 export create(THREE, ctx) → { group, update(local, dt), pointer(x, y), dispose() }。
// 退路：沒有 WebGL2、著色器失敗、context 遺失、要減少動態時，拿掉 canvas、html 去掉 s3d，頁面照一般往下排（字卡本來就是 HTML）。
// html 上的狀態：data-s3d = load（載入中）、run（迴圈在跑）、rest（停了）、plain（一般頁面）；data-s3d-scene = 現在第幾幕。
export const SCENES = 7;
export const REST = 0.0005;
export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const progress = (y, max) => (max > 0 ? clamp(y / max) : 0);
export const smooth = (a, b, x) => { const t = clamp((x - a) / (b - a)); return t * t * (3 - 2 * t); };
// 阻尼：一幀追上差距的 5%（60fps），dt 秒；切回分頁時 dt 很大，最多算 0.1 秒免得跳過去
export const damp = (x, t, dt) => x + (t - x) * (1 - Math.pow(0.95, Math.min(dt, 0.1) * 60));
// 進度 p（0 到 1）換成第幾幕的小數：anchors 是每一幕中線對齊畫面中線時的進度，由小到大
export function sceneAt(p, anchors) {
  if (!anchors.length || p <= anchors[0]) return 0;
  for (let i = 1; i < anchors.length; i++) {
    if (p <= anchors[i]) { const a = anchors[i - 1], b = anchors[i]; return i - 1 + (b > a ? (p - a) / (b - a) : 1); }
  }
  return anchors.length - 1;
}
export const nearest = (u, n = SCENES) => clamp(Math.round(u), 0, n - 1);
// 每一幕的模型這一幕自己的進度：0 剛進來、0.5 正中間、1 要離開。
// 手機管 0、1 兩幕：u 從 0（第一幕，頁面頂）到 1（穿玻璃那一幕的中線，鏡頭貼滿螢幕）對到 local 0 到 1，0 到 0.5 第一幕、0.5 到 1 穿過玻璃
export const localOf = (u, from, span = 1) => (span === 2 ? clamp(u) : clamp(u - from + 0.5));
// 哪一站要畫：這一站和正在飛過去的那一站；停在鄰站（差 1）時一定收掉，不會漏進別站的畫面。
// 第一站（from 2）鏡頭一穿過玻璃就畫，穿過去馬上看得到它從遠處飛近
export const near = (u, from) => u < from + 0.75 && u > (from === 2 ? 1 : from - 0.75);
// 霧（近, 遠）：d = 鏡頭到這一站的距離。站上的東西（2x2x2 內）在霧前面，鄰站整個埋在霧裡（霧色就是頁面底色），
// 收掉或出現的那一刻看不出來。手機和穿玻璃那段不起霧，穿過去以後一路收緊
export function fogFor(u, d) {
  const k = smooth(1, 2, u);
  return [40 + (d + 1.2 - 40) * k, 80 + (d + 4.5 - 80) * k];
}
// 第一幕照片：鏡頭貼滿螢幕（u 接近 1）就收掉，往下捲不會再回來；捲回第一幕才出現
export const photoOn = (u) => u < 0.98;
// 手機殼：鏡頭還沒穿過螢幕才畫。z 要用路線上的鏡頭位置，直式往後拉的那一段會把鏡頭拉回玻璃前面，用拉完的 z 手機殼會跑回來
export const phoneOn = (u, pathZ, glassZ) => u <= 1 || pathZ > glassZ + 0.01;
// 停在第 k 幕要亮哪個點（nums 是點的幕號，由小到大）：沒有自己的點（穿玻璃那幕）就亮它前面那個
export const dotFor = (k, nums) => nums.filter((n) => n <= k).pop() ?? nums[0];
// 直式畫面：模型放在頂欄底（nav）和這一站字卡頂（card）中間，字卡不蓋到模型。
// vis = 鏡頭在原本距離時畫面高多少單位；模型約 2.4 單位高，放不下就把鏡頭往後拉（f 倍，最多 1.6），
// 空間比三成畫面還少（字卡比一屏還高）就照三成算。回傳 { oy: 視窗往下偏幾 px, f }
export function above(H, nav, card, vis) {
  const gap = Math.max(card - nav, 0.3 * H);
  const f = clamp((2.4 * H) / (vis * 0.9 * gap), 1, 1.6), h = (2.4 * H) / (vis * f);
  return { oy: H / 2 - (nav + Math.max(gap, h) / 2), f };  // 拉到最遠還放不下：模型頂貼頂欄底，往下蓋到字卡
}

// 能不能開 3D：要 WebGL2，而且沒有要減少動態。探測用的 context 馬上放掉，手機上 context 名額少，不佔一個等回收
export function canStage(w = window) {
  if (w.matchMedia('(prefers-reduced-motion: reduce)').matches) return false;
  try {
    const g = w.document.createElement('canvas').getContext('webgl2');
    g?.getExtension('WEBGL_lose_context')?.loseContext();
    return !!g;
  } catch { return false; }
}

const COLORS = { bg: '#0f1416', surface: '#182226', ink: '#f4efe4', muted: '#b9b2a3', accent: '#e3b65c', red: '#ff8f80', green: '#7fd1a8' };
// 模型檔：還沒合進來的先用同接口的方塊佔位（REAL 裡有名字的才去載真的檔，載不到也退回佔位）
const PARTS = [
  { name: 'phone', from: 0, span: 2 },
  { name: 'message', from: 2 }, { name: 'statement', from: 3 }, { name: 'photo', from: 4 },
  { name: 'transfer', from: 5 }, { name: 'call165', from: 6 },
];
const REAL = new Set(['phone', 'message', 'statement', 'photo', 'transfer', 'call165']);
// 每站在 3D 空間的位置：沿 -Z 往前，左右交錯，鏡頭從 +Z 看過去
const SPOTS = { 2: [0, 0, -7], 3: [2.2, 0.5, -14], 4: [-2.2, -0.3, -21], 5: [2.0, 0.2, -28], 6: [0, 0.4, -35] };

function placeholder(name, label, color) {
  return (THREE, ctx) => {
    const group = new THREE.Group();
    const mat = new THREE.MeshStandardMaterial({ color, roughness: 0.6 });
    const box = new THREE.Mesh(new THREE.BoxGeometry(1.3, 1.3, 1.3), mat);
    const t = ctx.textTexture?.(THREE, label, { size: 72, align: 'center' });  // text.js 載不到就只有方塊
    const tag = t && new THREE.Mesh(new THREE.PlaneGeometry(0.5 * t.aspect, 0.5), new THREE.MeshBasicMaterial({ map: t.texture, transparent: true }));
    if (tag) { tag.position.set(0, -1.0, 0.2); group.add(tag); }
    group.add(box); group.name = name;
    return {
      group,
      update(local) { box.rotation.set(0.3, (local - 0.5) * 1.2, 0); return false; },
      pointer() {},
      dispose() { box.geometry.dispose(); mat.dispose(); tag?.geometry.dispose(); tag?.material.dispose(); t?.texture.dispose(); },
    };
  };
}
function phonePlaceholder(THREE) {
  const group = new THREE.Group();
  const body = new THREE.Mesh(new THREE.BoxGeometry(0.76, 1.56, 0.08), new THREE.MeshStandardMaterial({ color: 0xc9ccd1, metalness: 0.6, roughness: 0.35 }));
  const glass = new THREE.Mesh(new THREE.PlaneGeometry(0.68, 1.44), new THREE.MeshStandardMaterial({ color: 0x05070a, roughness: 0.15, metalness: 0.3, transparent: true }));
  glass.position.z = 0.045;
  const sweep = new THREE.Mesh(new THREE.PlaneGeometry(0.22, 1.6), new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.18, blending: THREE.AdditiveBlending, depthWrite: false }));
  sweep.position.z = 0.05; sweep.rotation.z = 0.35;
  group.add(body, glass, sweep); group.name = 'phone';
  let tilt = [0, 0];
  const pose = (local) => {
    const k = smooth(0, 0.5, local);
    group.rotation.set(-0.08 * (1 - k) + tilt[1] * 0.18 * (1 - k), -0.25 * (1 - k) + tilt[0] * 0.25 * (1 - k), 0);
    sweep.position.x = -0.5 + smooth(0.3, 0.6, local);
    sweep.visible = local > 0.25 && local < 0.65;
    glass.material.opacity = 1 - smooth(0.52, 0.6, local);
  };
  return {
    group,
    update(local) { pose(local); return false; },
    pointer(x, y) { tilt = [x, y]; },
    screenAt() { return { center: new THREE.Vector3(0, 0, 0.045), width: 0.68, height: 1.44 }; },
    dispose() { group.traverse((o) => { o.geometry?.dispose(); o.material?.dispose(); }); },
  };
}
const FAKE = {
  phone: phonePlaceholder,
  message: placeholder('message', '查訊息', 0x3a4a52), statement: placeholder('statement', '對帳單', 0x3a4a52),
  photo: placeholder('photo', '網友照片', 0x3a4a52), transfer: placeholder('transfer', '轉帳', 0x3a4a52),
  call165: placeholder('call165', '165', 0x6b5526),
};

async function loadPart(name) {
  if (!REAL.has(name)) return FAKE[name];
  try { return (await import(new URL(`./s3d/${name}.js?v=1`, import.meta.url).href)).create; } catch { return FAKE[name]; }
}
// 畫字工具也用動態載入：缺檔或載不到時舞台照開，佔位方塊不帶字，真模型拿到 null 自己丟錯就換回佔位
const loadText = () => import(new URL('./s3d/text.js?v=1', import.meta.url).href).then((m) => m.textTexture, () => null);

// 舞台：開 renderer、建鏡頭路線、接模型；回傳 { render(u, px, py, dt) → 還有東西在動回 true, resize(), dispose() }
// lay 由 start() 量：low = 第一幕按鈕列底在頁面上的 y，span = 捲到穿玻璃那一幕要捲幾 px（直式畫面把手機排在字下面用）
async function stage(canvas, gl, fail, lay) {
  const THREE = await import(new URL('../vendor/three-0.185.1/three.module.min.js', import.meta.url).href);
  const renderer = new THREE.WebGLRenderer({ canvas, context: gl });
  renderer.debug.onShaderError = () => fail();
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.setClearColor(0x000000, 0);
  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0x0f1416, 6, 14);
  const camera = new THREE.PerspectiveCamera(35, 1, 0.03, 60);
  scene.add(camera, new THREE.HemisphereLight(0xf4efe4, 0x0f1416, 1.4));
  const sun = new THREE.DirectionalLight(0xffffff, 2.0);
  sun.position.set(2, 3, 4); camera.add(sun);  // 燈跟著鏡頭，每站都從同一個方向照
  const mobile = matchMedia('(max-width: 639px)').matches;
  const ctx = { colors: COLORS, mobile, textTexture: await loadText(), reduce: false };
  // 星點：3D 空間的深度感，穿過玻璃後才看得到；固定亂數種子，每次畫面一樣
  let seed = 7; const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  const pts = new Float32Array((mobile ? 220 : 420) * 3);
  for (let i = 0; i < pts.length; i += 3) { pts[i] = (rnd() - 0.5) * 16; pts[i + 1] = (rnd() - 0.5) * 10; pts[i + 2] = 2 - rnd() * 42; }
  const starGeo = new THREE.BufferGeometry(); starGeo.setAttribute('position', new THREE.BufferAttribute(pts, 3));
  const stars = new THREE.Points(starGeo, new THREE.PointsMaterial({ color: 0xe3b65c, size: 0.035, transparent: true, opacity: 0.7, depthWrite: false }));
  scene.add(stars);
  const parts = [];
  for (const p of PARTS) {
    let m;
    try { m = (await loadPart(p.name))(THREE, ctx); } catch { m = FAKE[p.name](THREE, ctx); }  // 真模型建不起來也不拖垮整個舞台
    if (SPOTS[p.from]) m.group.position.set(...SPOTS[p.from]);
    scene.add(m.group);
    parts.push({ ...p, m });
  }
  const phone = parts[0].m;
  let cam, look, W = 1, H = 1, portrait = false, heroPx = 0, glassZ = 0, stand = 1, vis = 1;
  function build() {
    W = innerWidth; H = innerHeight; portrait = W / H < 0.9;
    camera.fov = portrait ? 50 : 35; camera.aspect = W / H; renderer.setSize(W, H, false);
    const tan = Math.tan((camera.fov * Math.PI) / 360);
    stand = Math.max(1.8, 1.25 / camera.aspect) / tan;        // 一站的物件（2x2x2 內）佔畫面約一半
    vis = 2 * stand * tan;
    const s = phone.screenAt?.(1) || {};  // 穿玻璃那一刻（local 1）螢幕的位置、大小、朝向
    const c = s.center || s.position || new THREE.Vector3();
    const sw = s.width ?? s.w ?? 0.68, sh = s.height ?? s.h ?? 1.44;
    const n = s.normal || new THREE.Vector3(0, 0, 1);
    glassZ = c.z;
    const fill = Math.min(sh / 2 / tan, sw / 2 / (tan * camera.aspect)) * 0.92;  // 螢幕蓋滿整個畫面
    const hero = portrait ? 7.4 + 0.6 * Math.max(0, 0.6 - camera.aspect) / 0.15 : 5.4;  // 手機約佔畫面高三成（直式）、六成（橫式）
    heroPx = ((sh * 1.1) / (2 * hero * tan)) * H;  // 第一幕手機在畫面上幾 px 高
    const cp = [new THREE.Vector3(0, 0, hero), c.clone().addScaledVector(n, fill)];
    const lp = [new THREE.Vector3(0, 0, 0), c.clone().addScaledVector(n, -1)];
    for (let k = 2; k < SCENES; k++) {
      const [x, y, z] = SPOTS[k];
      cp.push(new THREE.Vector3(x, y + 0.08 * stand, z + stand)); lp.push(new THREE.Vector3(x, y, z));  // 正面稍微由上往下看，疊起來的東西看得到每一層
    }
    cam = new THREE.CatmullRomCurve3(cp, false, 'centripetal');
    look = new THREE.CatmullRomCurve3(lp, false, 'centripetal');
  }
  build();
  const at = new THREE.Vector3();
  // 直式畫面每站的位置：照這一站字卡頂在畫面上的高度（lay.cards，start() 量），兩站中間照進度內插
  const fit = (k) => above(H, lay.nav, lay.cards[k] ?? H * 0.66, vis);
  function frameAt(u) {
    if (!portrait) return { oy: 0, f: 1 };
    const k0 = clamp(Math.floor(u), 2, SCENES - 1), k1 = Math.min(k0 + 1, SCENES - 1), w = clamp(u - k0);
    const a = fit(k0), b = fit(k1);
    return { oy: a.oy + (b.oy - a.oy) * w, f: a.f + (b.f - a.f) * w };
  }
  function render(u, px, py, dt) {
    const t = clamp(u / (SCENES - 1));
    cam.getPoint(t, camera.position); look.getPoint(t, at);
    const pathZ = camera.position.z;
    const spotK = smooth(1, 2, u), fr = frameAt(u), f = 1 + (fr.f - 1) * spotK;
    camera.position.sub(at).multiplyScalar(f).add(at);  // 字卡太高時鏡頭往後拉，模型變小放得進字卡上面
    [scene.fog.near, scene.fog.far] = fogFor(u, stand * f);
    const wob = smooth(1.4, 2, u) * 0.12;  // 3D 空間裡滑鼠帶一點視差；第一幕和穿玻璃不帶，手機自己轉
    camera.position.x += px * wob; camera.position.y += py * wob;
    camera.lookAt(at);
    // 物件的位置：第一幕手機在右邊，穿玻璃那一刻置中，四站在右邊，左下留給字卡。
    // 直式畫面：第一幕手機排在按鈕列下面，跟著字一起往上捲，捲到畫面中間才停（小螢幕一開始在畫面外）；四站在上面
    const heroK = 1 - smooth(0, 1, u);
    const down = portrait ? Math.max(0, lay.low + 16 + heroPx / 2 - u * lay.span - H / 2) : 0;
    const ox = portrait ? 0 : (-0.2 * heroK - 0.17 * spotK) * W;
    const oy = portrait ? -down + fr.oy * spotK : 0;
    camera.setViewOffset(W, H, ox, oy, W, H);
    camera.updateProjectionMatrix();
    stars.visible = u > 0.9; stars.material.opacity = 0.7 * smooth(0.9, 1.6, u);
    let moving = false;
    for (const p of parts) {
      // 只畫鏡頭附近的，別站不擋路也省電；手機在鏡頭穿過螢幕那一刻就收掉，不會看到機身裡面
      const on = p.span === 2 ? phoneOn(u, pathZ, glassZ) : near(u, p.from);
      p.m.group.visible = on;
      if (!on) continue;
      p.m.pointer?.(px, py);
      if (p.m.update(localOf(u, p.from, p.span), dt)) moving = true;
    }
    renderer.render(scene, camera);
    return moving;
  }
  let dead = false;
  function dispose(lost) {
    if (dead) return; dead = true;
    for (const p of parts) { try { p.m.dispose(); } catch { /* 模型自己收不乾淨也要繼續收 */ } scene.remove(p.m.group); }
    scene.traverse((o) => { if (!o.isSprite) o.geometry?.dispose(); o.material?.map?.dispose(); o.material?.dispose(); });
    renderer.dispose();
    if (!lost) renderer.forceContextLoss();
  }
  return { render, resize: build, dispose };
}

// 首頁接上：有 [data-s3d-mount] 才跑；測試頁只 import 上面的純函式不會開舞台
export function start(doc = document) {
  const root = doc.documentElement;
  const mount = doc.querySelector('[data-s3d-mount]');
  const scenes = [...doc.querySelectorAll('[data-s3d-scene]')].sort((a, b) => a.dataset.s3dScene - b.dataset.s3dScene);
  const dots = [...doc.querySelectorAll('[data-s3d-dot]')];
  const photo = doc.querySelector('.hero .layer');
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  let st = null, gl = null, canvas = null, raf = 0, last = 0, since = 0, timer = 0;
  const lay = { low: 0, span: 1, nav: 0, cards: [] };
  let anchors = [0], px0 = [0], max = 0, target = 0, u = 0, tx = 0, ty = 0, px = 0, py = 0, scene = -1, blur = -1;

  const plain = () => {
    clearTimeout(timer); cancelAnimationFrame(raf); raf = 0;
    st?.dispose(gl?.isContextLost?.()); st = null;
    canvas?.remove(); canvas = null;
    root.classList.remove('s3d'); root.dataset.s3d = 'plain';
    if (photo) photo.style.cssText = '';
    for (const d of dots) d.closest('.s3d-dots').hidden = true;
  };
  const measure = () => {
    max = Math.max(0, root.scrollHeight - innerHeight);
    // 每幕中線對齊畫面中線；這一幕被字卡撐得比一屏高時改成字卡頂貼著頂欄，字卡上半才不會在畫面外
    const nav = doc.querySelector('.nav')?.offsetHeight || 0;
    px0 = scenes.map((el) => {
      const card = el.querySelector('.s3d-card'), mid = el.offsetTop + el.offsetHeight / 2 - innerHeight / 2;
      const top = card ? card.getBoundingClientRect().top + scrollY - nav - 8 : mid;
      return clamp(Math.min(mid, top), 0, max);
    });
    px0[0] = 0;
    for (let i = 1; i < px0.length; i++) px0[i] = Math.max(px0[i], px0[i - 1] + 1);  // 一定由小到大
    anchors = px0.map((y) => progress(y, max));
    const row = doc.querySelector('.s3d-hero .btn-row');
    lay.low = row ? row.getBoundingClientRect().bottom + scrollY : 0; lay.span = px0[1] || 1;
    // 停在每一站時字卡頂在畫面上的 y：直式畫面把模型放在頂欄和它中間
    lay.nav = nav;
    lay.cards = scenes.map((el, i) => { const c = el.querySelector('.s3d-card'); return c ? c.getBoundingClientRect().top + scrollY - px0[i] : innerHeight; });
  };
  const read = () => {
    target = sceneAt(progress(scrollY, max), anchors);
    const k = nearest(target, scenes.length);
    if (k !== scene) {
      scene = k; root.dataset.s3dScene = String(k);
      const on = dotFor(k, dots.map((d) => Number(d.dataset.s3dDot)));
      dots.forEach((d) => (Number(d.dataset.s3dDot) === on ? d.setAttribute('aria-current', 'step') : d.removeAttribute('aria-current')));
    }
  };
  const look = () => {  // 第一幕的照片跟著穿玻璃退暗、模糊、放大；模糊只照整數 px 換，省得每幀重畫濾鏡
    if (!photo) return;
    const k = smooth(0.15, 1.1, u);
    root.style.setProperty('--s3d-dim', k.toFixed(3));
    const b = Math.round(k * 10);
    if (b !== blur) { blur = b; photo.style.filter = b ? `blur(${b}px)` : ''; }
    photo.style.visibility = photoOn(u) ? '' : 'hidden';
  };
  const frame = () => {
    raf = 0;
    // 時間一律用 performance.now()：rAF 給的時間戳和 kick 記的不是同一個鐘，有的瀏覽器（無頭虛擬時間）還會卡住不走，dt 一直是 0 就停不下來
    const now = performance.now();
    const dt = clamp((now - last) / 1000, 0, 0.1); last = now;
    u = damp(u, target, dt); px = damp(px, tx, dt); py = damp(py, ty, dt);
    const done = Math.abs(u - target) < REST && Math.abs(px - tx) < REST && Math.abs(py - ty) < REST;
    if (done) { u = target; px = tx; py = ty; }
    look();
    const moving = st.render(u, px, py, dt);
    // 模型說還在動也最多再跑 4 秒，產品標準：動畫 5 秒內停
    if (!done || (moving && now - since < 4000)) raf = requestAnimationFrame(frame);
    else root.dataset.s3d = 'rest';
  };
  const kick = () => {
    if (!st) return;
    since = performance.now();
    if (!raf) { last = since; root.dataset.s3d = 'run'; raf = requestAnimationFrame(frame); }
  };
  const go = (k) => scrollTo({ top: px0[k] ?? 0, behavior: 'smooth' });

  addEventListener('scroll', () => { read(); kick(); }, { passive: true });
  addEventListener('resize', () => { measure(); read(); st?.resize(); kick(); });
  // 指標換成 -1 到 1，x 往右、y 往上為正（和接口、NDC 同向）
  addEventListener('pointermove', (e) => { tx = (e.clientX / innerWidth) * 2 - 1; ty = 1 - (e.clientY / innerHeight) * 2; kick(); }, { passive: true });
  if ('ResizeObserver' in window) new ResizeObserver(() => { measure(); read(); kick(); }).observe(doc.body);
  doc.fonts?.ready.then(() => { measure(); read(); kick(); });
  // 點了跳幕：焦點也移到那一幕（不另外捲），鍵盤接著按 Tab 從那一幕的字卡往下走
  for (const d of dots) d.addEventListener('click', (e) => {
    if (!root.classList.contains('s3d')) return;
    e.preventDefault();
    const k = Number(d.dataset.s3dDot), el = scenes[k];
    if (el) { if (!el.hasAttribute('tabindex')) el.tabIndex = -1; el.focus({ preventScroll: true }); }
    go(k);
  });
  // 鍵盤 Tab 到某一幕字卡裡的鍵：捲到那一幕的中間，鏡頭跟著過去
  doc.addEventListener('focusin', (e) => {
    if (!root.classList.contains('s3d')) return;
    const host = e.target.closest?.('[data-s3d-scene]');
    if (host && Number(host.dataset.s3dScene) !== scene) go(Number(host.dataset.s3dScene));
  });
  reduce.addEventListener?.('change', () => { if (reduce.matches) plain(); });

  if (!mount || !canStage()) { plain(); measure(); read(); return { go, measure }; }
  root.classList.add('s3d'); root.dataset.s3d = 'load';
  for (const d of dots) d.closest('.s3d-dots').hidden = false;
  measure(); read(); u = target;
  canvas = doc.createElement('canvas');
  canvas.className = 's3d-canvas'; canvas.setAttribute('aria-hidden', 'true');
  mount.append(canvas);
  gl = canvas.getContext('webgl2', { alpha: true, antialias: devicePixelRatio < 2, powerPreference: 'low-power' });
  if (!gl) { plain(); return { go, measure }; }
  canvas.addEventListener('webglcontextlost', (e) => { e.preventDefault(); plain(); });
  const fail = () => { timer = setTimeout(plain); };  // 著色器編不過 three 不丟錯只畫空白：下一輪換成一般頁面
  stage(canvas, gl, fail, lay).then((s) => {
    if (!canvas) { s.dispose(); return; }
    st = s; measure(); read(); u = target; kick();
  }).catch(() => plain());
  return { go, measure };
}

if (typeof document !== 'undefined' && document.querySelector('[data-s3d-mount]')) start();
