// fx/s3d/transfer.js：第 5 幕轉帳前擋一下。左邊一疊金色厚片沿弧線流向右邊的陌生帳戶，低多邊形綠盾從上方落到正中間擋住，
// 錢停在盾牌前面；右下家人的手機螢幕亮綠，旁邊一行字：家人已收到通知。
// 姿勢只看 local（0.5 時全部到位）；pointer 帶幾度視差，彈簧收住就停。
import { clamp, seg, back, rounded, label, glowTexture, fade, parallax, disposeAll } from './photo.js';

const P0 = [-0.72, -0.2, 0.05], P1 = [0, 1.0, 0.15], P2 = [0.7, 0.14, -0.15];  // 錢走的弧線：疊錢頂 → 弧頂 → 帳戶投入口
const STOP = 0.25;  // 錢最前面停在弧線這個位置，剛好碰不到盾牌

export function create(THREE, ctx) {
  const C = ctx.colors, cs = ctx.mobile ? 3 : 6;
  const group = new THREE.Group(), rig = new THREE.Group();
  group.add(rig);
  const curve = new THREE.QuadraticBezierCurve3(...[P0, P1, P2].map((p) => new THREE.Vector3(...p)));

  // 金色厚片：圓角長方形擠出來再放平
  const slabGeo = new THREE.ExtrudeGeometry(rounded(THREE, 0.44, 0.26, 0.04), { depth: 0.045, bevelEnabled: true, bevelThickness: 0.008, bevelSize: 0.008, bevelSegments: 1, curveSegments: cs });
  slabGeo.translate(0, 0, -0.0225);
  slabGeo.rotateX(-Math.PI / 2);
  const gold = () => new THREE.MeshStandardMaterial({ color: C.accent, metalness: 0.4, roughness: 0.38, emissive: '#3a2a08', transparent: true });
  const stack = new THREE.Group();
  [0.01, -0.02, 0.015, -0.01, 0].forEach((dx, i) => {
    const s = new THREE.Mesh(slabGeo, gold());
    s.position.set(dx, i * 0.064, (i % 2) * 0.012);
    s.rotation.y = dx * 2;
    stack.add(s);
  });
  stack.position.set(-0.72, -0.5, 0.05);
  rig.add(stack);

  const flow = [0, 1, 2].map(() => {
    const s = new THREE.Mesh(slabGeo, gold());
    s.scale.setScalar(0.45);
    s.rotation.order = 'ZYX';  // 先往鏡頭翻開看得到正面，再順著弧線轉
    rig.add(s);
    return s;
  });

  // 弧線用一串小點畫，盾牌後面那段擋下來後變淡
  const dotGeo = new THREE.SphereGeometry(0.009, ctx.mobile ? 5 : 8, ctx.mobile ? 4 : 6);
  const dots = Array.from({ length: 22 }, (_, i) => {
    const t = (i + 0.5) / 22;
    const d = new THREE.Mesh(dotGeo, new THREE.MeshBasicMaterial({ color: t > 0.45 ? C.red : C.muted, transparent: true, opacity: 0.7 }));
    d.position.copy(curve.getPoint(t));
    d.userData.t = t;
    rig.add(d);
    return d;
  });

  // 陌生帳戶：暗色方盒，正面紅字，頂上一條投入口
  const box = new THREE.Group();
  const boxGeo = new THREE.ExtrudeGeometry(rounded(THREE, 0.46, 0.4, 0.05), { depth: 0.34, bevelEnabled: true, bevelThickness: 0.012, bevelSize: 0.012, bevelSegments: 1, curveSegments: cs });
  boxGeo.translate(0, 0, -0.17);
  box.add(new THREE.Mesh(boxGeo, new THREE.MeshStandardMaterial({ color: '#2a363c', roughness: 0.6, metalness: 0.15 })));
  const slot = new THREE.Mesh(new THREE.BoxGeometry(0.26, 0.012, 0.05), new THREE.MeshBasicMaterial({ color: '#06090a' }));
  slot.position.y = 0.207;
  const boxText = label(THREE, ctx, '陌生帳戶', 0.1, { size: 64, color: C.red, weight: 700, pad: 0.2 });
  boxText.position.set(0, -0.02, 0.185);
  const boxGlow = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({ map: glowTexture(THREE, 'rgba(255,143,128,.22)'), transparent: true, blending: THREE.AdditiveBlending, depthWrite: false }));
  boxGlow.position.z = -0.25;
  box.add(slot, boxText, boxGlow);
  box.position.set(0.7, -0.07, -0.15);
  box.rotation.y = -0.25;
  rig.add(box);

  // 盾牌：直邊多角形擠出、斜角一段、平面著色，看得到一片片的面；正面一個深色勾
  const shield = new THREE.Group();
  const outline = [[-0.23, 0.28], [0.23, 0.28], [0.245, 0.06], [0.17, -0.13], [0, -0.32], [-0.17, -0.13], [-0.245, 0.06]];
  const shape = new THREE.Shape(outline.map(([x, y]) => new THREE.Vector2(x, y)));
  const shieldGeo = new THREE.ExtrudeGeometry(shape, { depth: 0.05, bevelEnabled: true, bevelThickness: 0.045, bevelSize: 0.035, bevelSegments: 1 });
  shieldGeo.translate(0, 0, -0.025);
  shield.add(new THREE.Mesh(shieldGeo, new THREE.MeshStandardMaterial({ color: C.green, roughness: 0.42, metalness: 0.1, emissive: '#0e2a1e', flatShading: true, transparent: true })));
  shield.add(new THREE.LineSegments(new THREE.EdgesGeometry(shieldGeo, 15), new THREE.LineBasicMaterial({ color: '#d9f5e6', transparent: true, opacity: 0.35 })));
  const tick = new THREE.Group();
  const tickMat = new THREE.MeshBasicMaterial({ color: C.bg, transparent: true });
  const a = new THREE.Mesh(new THREE.BoxGeometry(0.11, 0.04, 0.01), tickMat), b = new THREE.Mesh(new THREE.BoxGeometry(0.22, 0.04, 0.01), tickMat);
  a.position.set(-0.06, -0.01, 0); a.rotation.z = -Math.PI / 4;
  b.position.set(0.045, 0.035, 0); b.rotation.z = Math.PI / 4;
  tick.add(a, b);
  tick.position.set(0, 0, 0.074);
  shield.add(tick);
  const shieldGlow = new THREE.Mesh(new THREE.PlaneGeometry(1.4, 1.4), new THREE.MeshBasicMaterial({ map: glowTexture(THREE, 'rgba(127,209,168,.35)'), transparent: true, blending: THREE.AdditiveBlending, depthWrite: false }));
  shieldGlow.position.z = -0.12;
  shield.add(shieldGlow);
  rig.add(shield);
  const ripple = new THREE.Mesh(new THREE.RingGeometry(0.34, 0.355, ctx.mobile ? 24 : 48), new THREE.MeshBasicMaterial({ color: C.green, transparent: true, depthWrite: false }));
  rig.add(ripple);

  // 家人的手機：右下，螢幕由暗轉綠，上面一個勾；左邊一顆通知膠囊寫家人已收到通知
  const phone = new THREE.Group();
  const phoneGeo = new THREE.ExtrudeGeometry(rounded(THREE, 0.22, 0.42, 0.04), { depth: 0.025, bevelEnabled: true, bevelThickness: 0.006, bevelSize: 0.006, bevelSegments: 1, curveSegments: cs });
  phone.add(new THREE.Mesh(phoneGeo, new THREE.MeshStandardMaterial({ color: '#151c1f', roughness: 0.35, metalness: 0.5 })));
  const screenMat = new THREE.MeshBasicMaterial({ color: '#10181b' });
  const screen = new THREE.Mesh(new THREE.ShapeGeometry(rounded(THREE, 0.195, 0.39, 0.03), cs), screenMat);
  screen.position.z = 0.032;
  const check = label(THREE, ctx, '✓', 0.14, { size: 96, color: C.bg, weight: 700, pad: 0.1 });
  check.position.set(0, 0.03, 0.034);
  phone.add(screen, check);
  phone.position.set(0.8, -0.7, 0.25);
  phone.rotation.set(-0.08, -0.3, -0.1);
  rig.add(phone);
  const pill = new THREE.Group();
  pill.add(new THREE.Mesh(new THREE.ShapeGeometry(rounded(THREE, 0.56, 0.15, 0.075), cs), new THREE.MeshBasicMaterial({ color: '#1d2a2e', transparent: true })));
  const pillText = label(THREE, ctx, '家人已收到通知', 0.1, { size: 64, color: C.green, weight: 600, pad: 0.15 });
  pillText.position.z = 0.002;
  pill.add(pillText);
  rig.add(pill);

  const view = parallax(ctx.reduce), dark = new THREE.Color('#10181b'), lit = new THREE.Color(C.green), p = new THREE.Vector3(), tan = new THREE.Vector3();

  function pose(l) {
    // 錢 0.04 起流、盾牌 0.18 到 0.4 落下（衝一點再回來）、0.42 碰到後錢往回退一點、0.44 到 0.54 家人收到通知
    const drop = clamp((l - 0.18) / 0.22);
    shield.position.set(-0.02, 1.2 + (0.42 - 1.2) * back(drop), 0.1);
    shield.rotation.y = (1 - seg(l, 0.18, 0.42)) * 0.9;
    fade(shield, clamp((l - 0.18) / 0.06));
    const r = seg(l, 0.4, 0.58);
    ripple.position.set(-0.02, 0.42, 0.06);
    ripple.scale.setScalar(1 + r * 0.6);
    fade(ripple, r > 0 && r < 1 ? (1 - r) * 0.8 : 0);
    const head = STOP * seg(l, 0.04, 0.42) - 0.03 * seg(l, 0.42, 0.52);
    flow.forEach((s, i) => {
      const t = head - i * 0.12;
      curve.getPoint(Math.max(t, 0), p);
      curve.getTangent(Math.max(t, 0), tan);
      s.position.copy(p);
      s.rotation.set(1.05, 0, Math.atan2(tan.y, tan.x));
      fade(s, clamp(t / 0.05));
    });
    const blocked = seg(l, 0.38, 0.46);
    for (const d of dots) fade(d, d.userData.t > 0.45 ? 1 - blocked * 0.75 : 1);
    const n = seg(l, 0.44, 0.54);
    screenMat.color.copy(dark).lerp(lit, n);
    fade(check, n);
    pill.position.set(0.32, -0.8 + (1 - n) * -0.06, 0.32);
    fade(pill, n);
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
