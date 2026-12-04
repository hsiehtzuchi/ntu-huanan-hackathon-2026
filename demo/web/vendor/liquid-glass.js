// 改自 Shu Ding 的 liquid-glass（https://github.com/shuding/liquid-glass，2025，MIT，授權全文見同資料夾 LICENSE）。
// 留它的做法：canvas 畫位移圖、SVG feDisplacementMap、backdrop-filter: url(#濾鏡) 讓背後的畫面折射。
// 改的地方：不建拖曳浮窗，改成套在頁面上指定的元素；位移圖照元素的像素大小和圓角算，同尺寸共用一個濾鏡。
// 只有 Chrome 會畫 backdrop-filter 裡的 SVG 濾鏡；其他瀏覽器不動，留 CSS 寫的霧面 blur 加 saturate。
(function () {
  'use strict';
  const NS = 'http://www.w3.org/2000/svg';
  const ok = /Chrome\//.test(navigator.userAgent);

  function smoothStep(a, b, t) {
    t = Math.max(0, Math.min(1, (t - a) / (b - a)));
    return t * t * (3 - 2 * t);
  }

  // 圓角矩形的距離場，原作的同一個函式，這裡用像素座標（中心為 0）
  function roundedRectSDF(x, y, width, height, radius) {
    const qx = Math.abs(x) - width + radius;
    const qy = Math.abs(y) - height + radius;
    return Math.min(Math.max(qx, qy), 0) + Math.hypot(Math.max(qx, 0), Math.max(qy, 0)) - radius;
  }

  let svg;
  const made = new Set();

  // 邊緣一圈往內取樣，像玻璃厚邊把背景往中間折；越靠邊折越多，中間不動
  function filterFor(w, h, r) {
    const id = `lg-${w}x${h}r${r}`;
    if (made.has(id)) return id;
    const band = Math.max(8, Math.min(w, h) * 0.4), push = Math.min(band * 0.7, 22);
    const sdf = (x, y) => roundedRectSDF(x - w / 2, y - h / 2, w / 2, h / 2, r);
    const raw = new Float32Array(w * h * 2);
    let max = 1e-6;
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const d = sdf(x + 0.5, y + 0.5), k = push * (1 - smoothStep(0, band, -d)) ** 2;
        const gx = sdf(x + 1.5, y + 0.5) - sdf(x - 0.5, y + 0.5), gy = sdf(x + 0.5, y + 1.5) - sdf(x + 0.5, y - 0.5);
        const g = Math.hypot(gx, gy) || 1, i = (y * w + x) * 2;
        raw[i] = -gx / g * k; raw[i + 1] = -gy / g * k;  // 沿著往內的方向取樣
        max = Math.max(max, Math.abs(raw[i]), Math.abs(raw[i + 1]));
      }
    }
    const data = new Uint8ClampedArray(w * h * 4);
    for (let p = 0; p < w * h; p++) {
      data[p * 4] = (raw[p * 2] / (2 * max) + 0.5) * 255;
      data[p * 4 + 1] = (raw[p * 2 + 1] / (2 * max) + 0.5) * 255;
      data[p * 4 + 3] = 255;
    }
    const canvas = document.createElement('canvas');
    canvas.width = w; canvas.height = h;
    canvas.getContext('2d').putImageData(new ImageData(data, w, h), 0, 0);

    if (!svg) {
      svg = document.createElementNS(NS, 'svg');
      svg.setAttribute('width', '0'); svg.setAttribute('height', '0'); svg.setAttribute('aria-hidden', 'true');
      svg.style.cssText = 'position:absolute;width:0;height:0;pointer-events:none';
      document.body.append(svg);
    }
    const f = document.createElementNS(NS, 'filter'), img = document.createElementNS(NS, 'feImage'),
          map = document.createElementNS(NS, 'feDisplacementMap');
    Object.entries({ id, filterUnits: 'userSpaceOnUse', 'color-interpolation-filters': 'sRGB', x: 0, y: 0, width: w, height: h })
      .forEach(([a, v]) => f.setAttribute(a, v));
    Object.entries({ href: canvas.toDataURL(), x: 0, y: 0, width: w, height: h, result: 'map' })
      .forEach(([a, v]) => img.setAttribute(a, v));
    Object.entries({ in: 'SourceGraphic', in2: 'map', scale: 2 * max, xChannelSelector: 'R', yChannelSelector: 'G' })
      .forEach(([a, v]) => map.setAttribute(a, v));
    f.append(img, map); svg.append(f); made.add(id);
    return id;
  }

  // 套到符合 selector 的元素；看不見（寬或高 0）的先跳過，等它出現再叫一次
  function apply(selector) {
    if (!ok) return;
    for (const el of document.querySelectorAll(selector)) {
      const b = el.getBoundingClientRect(), w = Math.round(b.width), h = Math.round(b.height);
      if (!w || !h) continue;
      const r = Math.min(Math.round(parseFloat(getComputedStyle(el).borderTopLeftRadius) || 0), w / 2, h / 2);
      el.style.backdropFilter = `url(#${filterFor(w, h, r)}) blur(1.5px) saturate(1.5) brightness(1.05)`;
    }
  }

  window.liquidGlass = { apply };
})();
