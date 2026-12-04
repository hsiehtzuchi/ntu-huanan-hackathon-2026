// 3D 物件上的字：用 canvas 畫系統黑體，回傳 three 的 CanvasTexture 和長寬比。字少、夠大，重要的字 HTML 字卡也要有。
// 用法：const { texture, aspect } = textTexture(THREE, '可疑網址', { size: 64, color: '#f4efe4', bg: 'rgba(0,0,0,0)', weight: 700 })
// 多行用 \n。回傳的 texture 交給 MeshBasicMaterial({ map: texture, transparent: true })；用完 texture.dispose()。
export const FONT = '"PingFang TC", "Noto Sans TC", "Microsoft JhengHei", system-ui, sans-serif';

export function textTexture(THREE, text, { size = 64, color = '#f4efe4', bg = 'rgba(0,0,0,0)', weight = 700, pad = 0.4, align = 'left' } = {}) {
  const lines = String(text).split('\n');
  const c = document.createElement('canvas');
  const g = c.getContext('2d');
  const font = `${weight} ${size}px ${FONT}`;
  g.font = font;
  const w = Math.ceil(Math.max(...lines.map((l) => g.measureText(l).width)) + size * pad * 2);
  const lh = Math.round(size * 1.35);
  const h = Math.ceil(lh * lines.length + size * pad * 2);
  c.width = w; c.height = h;
  g.font = font;  // 改尺寸會清掉設定
  g.fillStyle = bg; g.fillRect(0, 0, w, h);
  g.fillStyle = color; g.textBaseline = 'middle'; g.textAlign = align;
  const x = align === 'center' ? w / 2 : size * pad;
  lines.forEach((l, i) => g.fillText(l, x, size * pad + lh * (i + 0.5)));
  const texture = new THREE.CanvasTexture(c);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 4;
  return { texture, aspect: w / h };
}
