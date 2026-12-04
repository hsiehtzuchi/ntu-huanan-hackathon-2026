// fx/s3d/call165.js：第 6 幕撥 165。有厚度的金色 165（同一張字貼圖疊十幾層，往後越暗，看起來像擠出來的），
// 後面一圈柔和金色光暈加幾道細光環，前面右下一支綠色話筒（TorusGeometry 弧加兩端聽筒）和兩道來電波紋。
// local 0.05 到 0.45 數字從遠處推近、光暈 0.2 到 0.5 張開，之後停住；pointer 帶幾度視差，彈簧收住就停。
import { clamp, seg, back, label, glowTexture, fade, parallax, disposeAll } from './photo.js';

const DEPTH = 0.14, H = 0.8;  // 數字的厚度和字高

export function create(THREE, ctx) {
  const C = ctx.colors, m = ctx.mobile;
  const group = new THREE.Group(), rig = new THREE.Group();
  group.add(rig);

  // 光暈：柔光貼圖墊底，三道細光環
  const halo = new THREE.Group();
  halo.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.MeshBasicMaterial({ map: glowTexture(THREE, 'rgba(227,182,92,.4)'), transparent: true, blending: THREE.AdditiveBlending, depthWrite: false })));
  [[0.62, 0.5], [0.78, 0.32], [0.94, 0.18]].forEach(([r, o]) => {
    const ring = new THREE.Mesh(new THREE.TorusGeometry(r, 0.005, 3, m ? 48 : 96), new THREE.MeshBasicMaterial({ color: C.accent, transparent: true, opacity: o, depthWrite: false }));
    halo.add(ring);
  });
  halo.position.z = -0.45;
  rig.add(halo);

  // 165：一張白字貼圖，每層材質染不同深淺的金，alphaTest 切邊讓層與層正常前後遮
  const { texture, aspect } = ctx.textTexture(THREE, '165', { size: 220, color: '#ffffff', weight: 800, pad: 0.08 });
  const digitGeo = new THREE.PlaneGeometry(H * aspect, H);
  const digits = new THREE.Group();
  const front = new THREE.Color(C.accent).lerp(new THREE.Color(C.ink), 0.18), rear = new THREE.Color('#4a3510');
  const N = m ? 6 : 12;
  for (let k = 0; k < N; k++) {
    const f = k / (N - 1);
    const col = k === N - 1 ? front : rear.clone().lerp(new THREE.Color(C.accent), f * f * 0.85);
    const layer = new THREE.Mesh(digitGeo, new THREE.MeshBasicMaterial({ map: texture, color: col, alphaTest: 0.5, side: THREE.DoubleSide }));
    layer.position.z = -DEPTH + f * DEPTH;
    digits.add(layer);
  }
  digits.position.y = 0.08;
  digits.rotation.set(0.1, -0.28, 0);  // 斜一點才看得到厚度
  rig.add(digits);

  const sub = label(THREE, ctx, '反詐騙諮詢專線', 0.11, { size: 64, color: C.ink, weight: 600, pad: 0.2 });
  sub.position.set(0, -0.48, 0.05);
  rig.add(sub);

  // 話筒：一段圓環弧當握把，兩端各一顆壓扁的球當聽筒和話筒；旁邊兩道來電波紋
  const green = () => new THREE.MeshStandardMaterial({ color: C.green, roughness: 0.4, metalness: 0.1, emissive: '#0e2a1e', transparent: true });
  const phone = new THREE.Group(), R = 0.17, ARC = 2.3, rs = m ? 6 : 10;
  const grip = new THREE.Group();
  grip.add(new THREE.Mesh(new THREE.TorusGeometry(R, 0.038, rs, m ? 12 : 24, ARC), green()));
  const capGeo = new THREE.SphereGeometry(0.07, rs, m ? 5 : 8);
  for (const th of [0, ARC]) {
    const cap = new THREE.Mesh(capGeo, green());
    cap.position.set(R * Math.cos(th), R * Math.sin(th), 0);
    cap.rotation.z = th;
    cap.scale.set(1.25, 0.62, 0.7);
    grip.add(cap);
  }
  grip.rotation.z = (3 * Math.PI) / 4 - ARC / 2;  // 弧往左上鼓，兩頭朝右下
  phone.add(grip);
  const waves = [0.1, 0.16].map((r) => {
    const w = new THREE.Mesh(new THREE.TorusGeometry(r, 0.011, 3, m ? 12 : 20, 1.3), new THREE.MeshBasicMaterial({ color: C.green, transparent: true, depthWrite: false }));
    w.rotation.z = -0.65;  // 開口朝右上
    w.position.set(0.13, 0.13, 0);
    phone.add(w);
    return w;
  });
  rig.add(phone);

  const view = parallax(ctx.reduce);

  function pose(l) {
    // 數字 0.05 到 0.45 從遠推近；光暈 0.2 到 0.5 張開；話筒 0.25 到 0.48 從下彈上來；波紋 0.4 起一道接一道；0.5 以後停住
    const p = seg(l, 0.05, 0.45);
    digits.position.z = -0.9 + 0.9 * p;
    digits.scale.setScalar(0.6 + 0.4 * p);
    const h = seg(l, 0.2, 0.5);
    halo.scale.setScalar(0.4 + 0.6 * h);
    fade(halo, 0.15 + 0.85 * h);
    fade(sub, seg(l, 0.32, 0.48));
    const k = clamp((l - 0.25) / 0.23);
    phone.position.set(0.66, -0.95 + 0.42 * back(k), 0.4);
    phone.rotation.set(0, 0, (1 - k) * 0.6);
    fade(phone, clamp(k * 3));
    waves.forEach((w, i) => fade(w, seg(l, 0.4 + i * 0.05, 0.47 + i * 0.05)));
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
