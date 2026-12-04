// 防護形體：每個 [data-fx="shield"] 掛一個低多邊形球殼，裝飾用（aria-hidden、不收點擊、不搶焦點）。
// 用法：<div data-fx="shield" style="height:240px"></div> 加 <script type="module" src="/fx/shield.js?v=3"></script>
// /fx/ 快取一週：改了這個檔，每個引用它的頁把 ?v= 加一。
// 聽 document 的 CustomEvent('helper:typing')：輕輕鼓一下；CustomEvent('helper:light', {detail: {light}})：
// red 轉紅收緊、yellow 轉琥珀輕晃、green 轉綠放鬆、null 回原色（宿主的 --accent）。
// three.js r185.1 官方壓縮檔（MIT；r186 起官方不再附 .min.js）由 /vendor/three-0.185.1/ 本機送，看得到才載入；沒有 WebGL2 掛一張 SVG，照樣換色。
// 動畫：彈簧從當下的值出發、隨時可被下一個燈號打斷（apple-design）；預設不回彈，只有琥珀輕晃留回彈；
// 收緊 0.25 秒、回原色 0.4 秒、放鬆 0.6 秒，警告要快、安心可以慢（animate、emil-design-eng 的不對稱時間）。
// prefers-reduced-motion：不轉不晃不鼓，只畫一張換好顏色的靜態圖。
// 不一直動：出現在畫面上、換燈號、打字時醒來動 3 秒，彈簧收住就停，最長 4.5 秒（動超過 5 秒要給暫停鈕，長輩看久了也分心）。
// 著色器編譯失敗（舊顯示卡、驅動擋掉）時 three 不會丟錯只會畫空白，這裡接 onShaderError 換成 SVG。
// 資源：宿主第一次被看見才開 WebGL context（一個宿主最多一個），開不了就換 SVG；context 遺失或宿主被移除時 dispose() 全部收掉。

const LIGHTS = { red: '#c4281c', yellow: '#8a5a00', green: '#248a3d' };
// 每個燈號的目標：殼大小、外殼間距、轉速（弧度/秒）、彈簧反應秒數
const POSE = {
  null: { size: 1, shell: 1.32, spin: 0.14, response: 0.4 },
  red: { size: 0.88, shell: 1.14, spin: 0.04, response: 0.25 },
  yellow: { size: 1, shell: 1.3, spin: 0.1, response: 0.4 },
  green: { size: 1.06, shell: 1.42, spin: 0.18, response: 0.6 },
};
const reduce = matchMedia('(prefers-reduced-motion: reduce)');
const AWAKE = 3000, SETTLE = 1500;  // 毫秒：醒來動多久、之後最多再等彈簧收多久
const shields = [];
let light = null;

// 半隱式歐拉彈簧，damping 1 = 臨界阻尼不回彈；x 是當下的值，所以中途換目標不會跳
export function spring(x) {
  return { x, v: 0, t: x, response: 0.4, damping: 1 };
}
function step(s, dt) {
  const w = (2 * Math.PI) / s.response;
  s.v += (-w * w * (s.x - s.t) - 2 * s.damping * w * s.v) * dt;
  s.x += s.v * dt;
}
// 一幀拆成不超過 1/120 秒的小步：紅燈 response 0.25 時 w·h ≈ 0.21，離半隱式歐拉的穩定上限 0.83 很遠，掉到 20 FPS 也不發散
const H = 1 / 120;
export function advance(springs, dt) {
  for (let n = Math.ceil(dt / H), h = dt / n; n > 0; n--) for (const s of springs) step(s, h);
}

function hex(c) {
  const n = parseInt(c.slice(1), 16);
  return [(n >> 16) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
}

function idle(host) {
  const c = getComputedStyle(host).getPropertyValue('--accent').trim();
  return /^#[0-9a-f]{6}$/i.test(c) ? c : '#1a4be0';
}

function fallback(host) {
  host.insertAdjacentHTML('beforeend', '<svg viewBox="-60 -60 120 120" style="position:absolute;inset:0;width:100%;height:100%;'
    + 'pointer-events:none;transition:color 200ms ease" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round">'
    + '<polygon points="0,-44 38,-22 38,22 0,44 -38,22 -38,-22" fill="currentColor" fill-opacity=".1"/>'
    + '<polygon points="0,-44 38,22 -38,22" opacity=".45"/><polygon points="0,44 38,-22 -38,-22" opacity=".45"/>'
    + '<circle r="54" opacity=".2"/></svg>');
  const svg = host.lastElementChild;
  const paint = () => { svg.style.color = LIGHTS[light] || idle(host); };
  paint();
  return { paint, typing() {}, dispose() {} };
}

// 柔光：一張徑向漸層貼圖墊在形體後面，比後製泛光便宜很多；白底上加法混色看不見，用一般混色
function glowTexture(THREE) {
  const c = document.createElement('canvas');
  c.width = c.height = 128;
  const g = c.getContext('2d');
  const r = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  r.addColorStop(0, 'rgba(255,255,255,.32)');
  r.addColorStop(0.45, 'rgba(255,255,255,.1)');
  r.addColorStop(1, 'rgba(255,255,255,0)');
  g.fillStyle = r;
  g.fillRect(0, 0, 128, 128);
  return new THREE.CanvasTexture(c);
}

async function webgl(host, slot, canvas, gl) {
  const THREE = await import(new URL('../vendor/three-0.185.1/three.module.min.js', import.meta.url).href);
  if (!host.isConnected || !shields.includes(slot)) throw 0;  // 下載途中宿主被拿掉（或已被 forget）：交給 start() 收
  const renderer = new THREE.WebGLRenderer({ canvas, context: gl });
  renderer.debug.onShaderError = () => {  // 同一個 renderer 只換一次；dispose 會取消還沒跑的切換
    if (broke) return;
    broke = true;
    fail = setTimeout(() => { if (dead) return; dispose(); if (host.isConnected && shields.includes(slot)) Object.assign(slot, fallback(host)); else forget(slot); });
  };
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  canvas.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;pointer-events:none';
  canvas.tabIndex = -1;
  host.append(canvas);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 20);
  camera.position.set(0, 0, 6.2);
  scene.add(new THREE.HemisphereLight(0xffffff, 0x404048, 1.6));
  const key = new THREE.DirectionalLight(0xffffff, 2.2);
  key.position.set(-2, 3, 4);
  scene.add(key);

  const body = new THREE.Group();
  const core = new THREE.Mesh(new THREE.IcosahedronGeometry(0.9, 1),
    new THREE.MeshStandardMaterial({ flatShading: true, roughness: 0.55, metalness: 0.1 }));
  const shellMat = new THREE.LineBasicMaterial({ transparent: true, opacity: 0.35 });
  const shell = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.IcosahedronGeometry(1, 1)), shellMat);
  const glow = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTexture(THREE), depthWrite: false, transparent: true }));
  glow.scale.setScalar(4.2);
  glow.position.z = -1.2;
  body.add(core, shell);
  scene.add(glow, body);

  const color = new THREE.Color();
  const rgb = hex(idle(host)).map(spring);
  const size = spring(1), gap = spring(POSE.null.shell), pulse = spring(0), sway = spring(0);
  pulse.response = 0.5; pulse.damping = 0.7;  // 打字：鼓一下就回來
  sway.response = 0.9; sway.damping = 0.3;    // 琥珀：左右晃兩三下停住
  const springs = [...rgb, size, gap, pulse, sway];
  let spin = POSE.null.spin, angle = 0, last = 0, raf = 0, seen = false, dead = false, broke = false, awake = 0, fail = 0;

  function resize() {
    const w = host.clientWidth || 1, h = host.clientHeight || 1;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    // 柔光要在畫布邊緣前淡到 0，不然灰底上會看到一圈方框：寬度不超過柔光那一層看得到的寬
    const vis = 2 * (camera.position.z - glow.position.z) * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
    glow.scale.setScalar(Math.min(4.2, vis * Math.min(1, camera.aspect)));
  }
  function draw() {
    color.setRGB(rgb[0].x, rgb[1].x, rgb[2].x, THREE.SRGBColorSpace);
    core.material.color.copy(color);
    shellMat.color.copy(color);
    glow.material.color.copy(color);
    body.scale.setScalar(size.x * (1 + pulse.x));
    shell.scale.setScalar(gap.x);
    body.rotation.set(0.35 + angle * 0.3, angle, sway.x);
    renderer.render(scene, camera);
  }
  function frame(now) {
    const dt = Math.min((now - (last || now)) / 1000, 0.1);  // 切回分頁那種大跳只算 0.1 秒
    last = now;
    angle += spin * dt;
    advance(springs, dt);
    const t = performance.now();  // 和 wake() 同一個時鐘，不用畫面幀的時間戳
    if (t > awake && (t > awake + SETTLE || springs.every((s) => Math.abs(s.x - s.t) < 1e-3 && Math.abs(s.v) < 1e-3))) {
      snap(); draw(); raf = 0; return;  // 動夠了：停在目標姿勢，等下一次醒來
    }
    draw();
    raf = requestAnimationFrame(frame);
  }
  function wake() {
    awake = performance.now() + AWAKE;
    run();
  }
  function run() {
    if (dead) return;
    const go = seen && !document.hidden && !reduce.matches && performance.now() < awake + SETTLE;
    if (go && !raf) { last = 0; raf = requestAnimationFrame(frame); }
    if (!go && raf) { cancelAnimationFrame(raf); raf = 0; }
    if (!go) { if (performance.now() >= awake + SETTLE) snap(); draw(); }  // 期限過了（例如分頁藏著時換了燈）直接收到目標再畫
  }
  function paint() {
    const p = POSE[light] || POSE.null;
    hex(LIGHTS[light] || idle(host)).forEach((v, i) => { rgb[i].t = v; rgb[i].response = p.response; });
    size.t = p.size; size.response = p.response;
    gap.t = p.shell; gap.response = p.response;
    spin = p.spin;
    if (light === 'yellow' && !reduce.matches) sway.v += 0.9;
    if (reduce.matches) snap();
    wake();
  }
  function snap() {
    for (const s of springs) { s.x = s.t; s.v = 0; }
  }
  function typing() {
    if (!reduce.matches) pulse.v = Math.min(pulse.v + 0.35, 0.5);  // 一直打字也只鼓一點點
    wake();
  }

  // 可重複呼叫；lost = context 已經掉了，不必再 forceContextLoss
  function dispose(lost) {
    if (dead) return;
    dead = true;
    clearTimeout(fail);
    cancelAnimationFrame(raf);
    raf = 0;
    ro.disconnect();
    io.disconnect();
    document.removeEventListener('visibilitychange', run);
    reduce.removeEventListener('change', paint);
    canvas.removeEventListener('webglcontextlost', lose);
    scene.traverse((o) => { if (!o.isSprite) o.geometry?.dispose(); o.material?.map?.dispose(); o.material?.dispose(); });  // Sprite 的幾何是 three 全域共用的，不收
    renderer.dispose();
    if (!lost) renderer.forceContextLoss();
    canvas.remove();
  }
  function lose() {
    dispose(true);
    Object.assign(slot, fallback(host));  // 先收乾淨再換 SVG，留在 shields 裡照樣換色
  }

  const ro = new ResizeObserver(() => { if (!dead) { resize(); if (!raf) draw(); } });
  const io = new IntersectionObserver(([e]) => {
    if (dead) return;
    if (!host.isConnected) return forget(slot);
    seen = e.isIntersecting;
    if (seen) wake(); else run();
  });
  ro.observe(host);
  io.observe(host);
  document.addEventListener('visibilitychange', run);
  reduce.addEventListener('change', paint);
  canvas.addEventListener('webglcontextlost', lose);
  resize();
  Object.assign(slot, { paint, typing, dispose });
  paint();
  snap();  // 第一次出現直接是當下的燈號，不從原色慢慢變過去
  draw();
}

// 宿主被移除：收掉資源、不再收事件
function forget(slot) {
  slot.dispose();
  const i = shields.indexOf(slot);
  if (i >= 0) shields.splice(i, 1);
}
function live() {
  shields.filter((s) => !s.host.isConnected).forEach(forget);
  return shields;
}

function start(host, slot) {
  // 正式用的 context 自己開、直接交給 three，不另外探測；r163 起只吃 WebGL2，開不了就 SVG，不讓 three 在 console 報錯
  const canvas = document.createElement('canvas');
  const gl = canvas.getContext('webgl2', { alpha: true, antialias: devicePixelRatio < 2, powerPreference: 'low-power' });
  if (!gl) return Object.assign(slot, fallback(host));
  webgl(host, slot, canvas, gl).catch(() => {
    slot.dispose();  // 半路失敗：已掛上的先收；dispose 都可重複呼叫
    gl.getExtension('WEBGL_lose_context')?.loseContext();
    canvas.remove();
    if (host.isConnected && shields.includes(slot)) Object.assign(slot, fallback(host)); else forget(slot);
  });
}

function mount(host) {
  host.setAttribute('aria-hidden', 'true');
  if (getComputedStyle(host).position === 'static') host.style.position = 'relative';
  // 看得到才開 context、拿 750KB 的 three.js
  const io = new IntersectionObserver(([e]) => {
    if (!e.isIntersecting) return;
    io.disconnect();
    if (host.isConnected) start(host, slot);
  });
  const slot = { host, paint() {}, typing() {}, dispose: () => io.disconnect() };
  shields.push(slot);
  io.observe(host);
}

document.addEventListener('helper:light', (e) => {
  const l = e.detail && e.detail.light;
  light = l in LIGHTS ? l : null;
  live().forEach((s) => s.paint());
});
document.addEventListener('helper:typing', () => live().forEach((s) => s.typing()));
document.querySelectorAll('[data-fx="shield"]').forEach(mount);
