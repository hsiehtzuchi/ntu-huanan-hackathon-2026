"""端對端：H1 視覺系統。導覽列、首頁案例按鈕、重新判斷三處是液態玻璃（Chrome 走 SVG 位移濾鏡折射），
玻璃上的字就算背景最暗也有 4.5:1；滿版背景和玻璃程式都在本機，斷網能開；標題用宋體。
第 25 輪評審第 1 件的驗法。
"""
import json
import re
import shutil

from test_elder_page import ROOT, chrome, pytestmark  # noqa: F401  共用 Chrome 設定和沒有 Chrome 就跳過

WEB = ROOT / "demo" / "web"

CHECK = """<!doctype html><meta charset="utf-8">
<iframe id="f" src="demo/web/index.html" width="390" height="844"></iframe>
<script>
const lum = c => { const v = c.match(/[\\d.]+/g).map(Number);
  const f = x => (x /= 255) <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4;
  return [0.2126 * f(v[0]) + 0.7152 * f(v[1]) + 0.0722 * f(v[2]), v[3] == null ? 1 : v[3]]; };
document.getElementById('f').onload = async () => {
  const w = document.getElementById('f').contentWindow, d = w.document, $ = id => d.getElementById(id);
  const wait = () => new Promise(r => setTimeout(r, 80));
  // 玻璃的底色是半透明白，最壞情況後面是全黑：把底色疊在黑上再算對比
  const glass = el => { const s = w.getComputedStyle(el), [tl] = lum(s.color), m = s.backgroundColor.match(/[\\d.]+/g).map(Number);
    const a = m[3] == null ? 1 : m[3], bl = lum(`rgb(${m[0] * a},${m[1] * a},${m[2] * a})`)[0];
    const id = (s.backdropFilter.match(/url\\("?#([^")]+)/) || [])[1];
    return {bf: s.backdropFilter, map: !!(id && d.getElementById(id) && d.getElementById(id).querySelector('feDisplacementMap feImage, feImage')),
            disp: !!(id && d.getElementById(id) && d.getElementById(id).querySelector('feDisplacementMap')),
            contrast: (Math.max(tl, bl) + 0.05) / (Math.min(tl, bl) + 0.05), h: el.getBoundingClientRect().height}; };
  await wait();
  // 按鈕內縮 8 像素的框，給截圖量底色
  const box = el => { const r = el.getBoundingClientRect(); return [r.left + 8, r.top + 8, r.right - 8, r.bottom - 8].map(Math.round); };
  const out = {home: [...d.querySelectorAll('#list button')].map(glass), homeRects: [...d.querySelectorAll('#list button')].map(box),
    h1: w.getComputedStyle(d.querySelector('h1')).fontFamily, bg: w.getComputedStyle(d.body).backgroundImage,
    sections: [...d.querySelectorAll('main')].map(m => !!m.querySelector(':scope > section'))};
  d.querySelector('#list button[data-id="fake_statement_01"]').click(); await wait();
  out.back = glass($('back'));
  out.light = w.getComputedStyle($('light')).fontFamily;
  $('proof').open = true; await wait();
  out.rejudge = glass($('rejudge'));
  const pre = document.createElement('pre'); pre.id = 'e2e'; pre.textContent = JSON.stringify(out);
  document.body.append(pre);
};
</script>"""


def run(tmp_path):
    import html
    shutil.copytree(WEB, tmp_path / "demo" / "web")
    shutil.copytree(ROOT / "demo" / "out", tmp_path / "demo" / "out")
    (tmp_path / "e2e.html").write_text(CHECK, encoding="utf-8")
    dom = chrome("--dump-dom", (tmp_path / "e2e.html").as_uri()).stdout
    m = re.search(r'<pre id="e2e">(.*?)</pre>', dom, re.S)
    assert m, dom[-2000:]
    return json.loads(html.unescape(m.group(1)))


def test_three_places_are_refracting_glass_and_readable(tmp_path):
    r = run(tmp_path)
    for g in [*r["home"], r["back"], r["rejudge"]]:
        assert "url(" in g["bf"] and g["disp"] and g["map"], g
        assert g["contrast"] >= 4.5 and g["h"] >= 44, g
    assert len(r["home"]) == 5


def test_editorial_fonts_local_background_and_sections(tmp_path):
    r = run(tmp_path)
    assert r["h1"].startswith('"Songti TC"') and r["light"].startswith('"Songti TC"'), r
    assert "bg.jpg" in r["bg"] and "http" not in r["bg"].replace("file://", ""), r["bg"]
    assert all(r["sections"]), r["sections"]  # check.mjs 量 main > section


def test_vendor_is_local_with_license_and_no_gradient():
    page = (WEB / "index.html").read_text(encoding="utf-8")
    assert re.search(r'<script src="vendor/liquid-glass\.js">', page)
    assert not re.search(r'(src|href)="https?:', page)
    assert "MIT License" in (WEB / "vendor" / "LICENSE").read_text(encoding="utf-8")
    assert "Shu Ding" in (WEB / "vendor" / "liquid-glass.js").read_text(encoding="utf-8")
    assert "gradient" not in page  # A7：不用漸層


def test_phone_home_buttons_even_glass(tmp_path):
    """第 27 輪評審第 1 件：390 寬首頁五顆玻璃按鈕底色 5% 亮度最大減最小 0.1 以內，對墨色 4.5:1 以上。"""
    import numpy as np
    from PIL import Image
    r = run(tmp_path)
    # 無頭 Chrome 的 --window-size 不等於版面寬，所以包一個 390x844 的 iframe 拍
    frame = tmp_path / "frame.html"
    frame.write_text('<body style="margin:0"><iframe src="demo/web/index.html" width="390" height="844" '
                     'style="border:0;display:block"></iframe>', encoding="utf-8")
    shot = tmp_path / "home390.png"
    chrome(f"--screenshot={shot}", "--window-size=600,900", frame.as_uri())
    a = np.asarray(Image.open(shot).convert("RGB"))[:844, :390].astype(float) / 255
    a = np.where(a <= 0.03928, a / 12.92, ((a + 0.055) / 1.055) ** 2.4) @ [0.2126, 0.7152, 0.0722]
    # 玻璃底色疊 62% 白，再暗也在 0.3 以上；低於 0.3 的是墨色字和它的反鋸齒，不算底色
    lums = [float(np.percentile(c[c > 0.3], 5)) for c in (a[t:b, x0:x1] for x0, t, x1, b in r["homeRects"])]
    ink = (0.2126 + 0.7152 + 0.0722) * ((0x1f / 255 + 0.055) / 1.055) ** 2.4
    assert len(lums) == 5 and max(lums) - min(lums) <= 0.1, lums
    assert min((l + 0.05) / (ink + 0.05) for l in lums) >= 4.5, lums
