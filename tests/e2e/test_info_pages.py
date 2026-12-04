"""端對端：無頭 Chrome 用 320、390 寬 iframe 開教學頁和怎麼用頁（file://，不連網），量每個連結的點擊高度。
評審第 29 輪第 2 件：段落裡的文字連結只有 18 像素高，手機點擊目標至少 44。"""
import json
import re
import shutil
import sys

import pytest

from tests.e2e.test_elder_page import CHROME, ROOT, chrome

sys.path.insert(0, str(ROOT / "src"))

pytestmark = pytest.mark.skipif(not CHROME.exists(), reason="沒有本機 Chrome")

CHECK = """<!doctype html><meta charset="utf-8">%s
<script>
const out = []; let left = %d;
for (const f of document.querySelectorAll('iframe')) f.onload = () => {
  for (const a of f.contentDocument.querySelectorAll('a')) {
    const r = a.getBoundingClientRect();
    out.push([f.src.split('/').pop(), f.width, a.getAttribute('href'), Math.round(r.width), Math.round(r.height)]);
  }
  if (--left === 0) { const p = document.createElement('pre'); p.id = 'e2e'; p.textContent = JSON.stringify(out); document.body.append(p); }
};
</script>"""


def test_every_link_on_info_pages_is_at_least_44_tall(tmp_path):
    shutil.copytree(ROOT / "demo" / "web", tmp_path / "demo" / "web")
    frames = [(n, w) for n in ("guide.html", "how.html") for w in (320, 390)]
    tags = "".join(f'<iframe src="demo/web/{n}" width="{w}" height="844"></iframe>' for n, w in frames)
    (tmp_path / "e2e.html").write_text(CHECK % (tags, len(frames)), encoding="utf-8")
    m = re.search(r'<pre id="e2e">(.*?)</pre>', chrome("--dump-dom", (tmp_path / "e2e.html").as_uri()).stdout, re.S)
    assert m
    links = json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&"))
    assert {x[2] for x in links} >= {"tel:0221810101", "/guide.html", "tel:165"}
    small = [x for x in links if x[4] < 44]
    assert not small, small


# DIRECTION 12/03 04:1x：Vercel 準則設計段 MUST increase contrast on :hover/:active。用 CDP 強制狀態，不真的點連結。
MEASURE = """el => {
  const lum = c => { const v = c.match(/[\\d.]+/g).slice(0, 3).map(x => { x /= 255; return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; });
                     return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]; };
  const s = getComputedStyle(el); let bg = el;
  while (bg && /rgba\\(.*, 0\\)|transparent/.test(getComputedStyle(bg).backgroundColor)) bg = bg.parentElement;
  const b = bg ? getComputedStyle(bg).backgroundColor : 'rgb(255, 255, 255)';
  const [x, y] = [lum(s.color), lum(b)].sort((p, q) => q - p);
  return {color: s.color, bg: b, ratio: (x + 0.05) / (y + 0.05), transform: s.transform};
}"""


def states(url, reduce):
    sync_playwright = pytest.importorskip("playwright.sync_api").sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=str(CHROME))
        pg = b.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce" if reduce else "no-preference")
        pg.goto(url)
        cdp = pg.context.new_cdp_session(pg)
        cdp.send("DOM.enable"), cdp.send("CSS.enable")
        root = cdp.send("DOM.getDocument")["root"]["nodeId"]
        ids = cdp.send("DOM.querySelectorAll", {"nodeId": root, "selector": "a:not(.skip), .btn, summary"})["nodeIds"]
        els = pg.query_selector_all("a:not(.skip), .btn, summary")
        out = []
        for nid, el in zip(ids, els):
            row = {"el": el.evaluate("e => e.outerHTML.slice(0, 50)")}
            for st in ("default", "hover", "active"):
                cdp.send("CSS.forcePseudoState", {"nodeId": nid, "forcedPseudoClasses": [] if st == "default" else [st]})
                pg.wait_for_timeout(350)
                row[st] = el.evaluate(MEASURE)
            cdp.send("CSS.forcePseudoState", {"nodeId": nid, "forcedPseudoClasses": []})
            out.append(row)
        b.close()
    return out


def pages(tmp_path):
    from line_bot.check_page import check_page
    case = json.loads(sorted((ROOT / "demo" / "out").glob("*.json"))[0].read_text(encoding="utf-8"))
    (tmp_path / "check.html").write_text(check_page(case), encoding="utf-8")
    return [(ROOT / "demo" / "web" / n).as_uri() for n in ("guide.html", "how.html")] + [(tmp_path / "check.html").as_uri()]


def test_hover_and_active_go_one_shade_deeper_without_losing_contrast(tmp_path):
    for url in pages(tmp_path):
        rows = states(url, reduce=False)
        assert rows, url
        for r in rows:
            d, h, a = r["default"], r["hover"], r["active"]
            assert (h["color"], h["bg"]) != (d["color"], d["bg"]), r
            assert (a["color"], a["bg"]) not in ((d["color"], d["bg"]), (h["color"], h["bg"])), r
            assert h["ratio"] >= d["ratio"] - 0.01 and a["ratio"] >= h["ratio"] - 0.01, r
            assert d["ratio"] >= 4.5, r
            if 'class="btn' in r["el"]:
                assert a["transform"].startswith("matrix(0.98,"), r


def test_reduced_motion_buttons_do_not_shrink(tmp_path):
    for url in pages(tmp_path):
        for r in states(url, reduce=True):
            assert r["active"]["transform"] == "none", r


# 第 32 輪（評審第 31 輪第 3 件）：Vercel 準則互動段載入中的按鈕要保留原字加轉圈；送出中…放進 role=status
def test_notify_family_keeps_label_and_shows_spinner_while_sending(tmp_path):
    from line_bot.check_page import check_page
    case = json.loads(sorted((ROOT / "demo" / "out").glob("*.json"))[0].read_text(encoding="utf-8"))
    page = tmp_path / "check.html"
    page.write_text(check_page(case).replace("</body>", "<script>var f=document.querySelector('form');"
                    "f.addEventListener('submit',e=>e.preventDefault());f.requestSubmit()</script></body>"), encoding="utf-8")
    sync_playwright = pytest.importorskip("playwright.sync_api").sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=str(CHROME))
        pg = b.new_page(viewport={"width": 390, "height": 844})
        pg.goto(page.as_uri())
        btn = pg.locator("form button")
        assert btn.inner_text().strip() == "通知家人"
        assert btn.is_disabled() and btn.get_attribute("aria-busy") == "true"
        spin = pg.locator("form button .spin")
        assert spin.get_attribute("aria-hidden") == "true" and spin.bounding_box()["width"] >= 12
        assert pg.locator("[role=status]").inner_text() == "送出中…"
        b.close()


def test_tap_highlight_is_not_transparent_on_three_pages():
    from line_bot.check_page import CSS
    for s in ((ROOT / "demo" / "web" / n).read_text(encoding="utf-8") for n in ("guide.html", "how.html")):
        assert "tap-highlight-color: transparent" not in s
    assert "tap-highlight-color: transparent" not in CSS


# 第 34 輪（評審第 33 輪第 3 件）：仿 LINE 頁整頁照 Vercel 互動段掃。快速回覆、卡片按鈕、送出鈕滑過按下對比只升不降；
# 步驟列是黑字白底，按下改數字圓圈深一階；連結也要 touch-action: manipulation。快速回覆和卡片是 bot 回了才出現，這裡先塞一份同樣的元素
FAKE = """() => { const b = document.querySelector('#private') || document.body; const q = document.createElement('div'); q.className = 'quick';
  q.innerHTML = '<button>已經給了</button><a href="tel:165">打 165</a>'; const c = document.createElement('div'); c.className = 'card';
  c.innerHTML = '<div class="body"><p>x</p><a class="act" href="tel:165">撥 165</a><button class="act">通知家人</button></div>'; b.append(q, c); }"""


def test_line_page_quick_replies_go_deeper_on_press_and_links_have_touch_action():
    sync_playwright = pytest.importorskip("playwright.sync_api").sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=str(CHROME))
        pg = b.new_page(viewport={"width": 390, "height": 844})
        pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith("file:") else r.abort())
        pg.goto((ROOT / "demo" / "web" / "line_group.html").as_uri())
        pg.evaluate(FAKE)
        pg.evaluate("() => document.querySelector('#steps [data-step]').classList.add('done')")  # 按過的那顆也量
        cdp = pg.context.new_cdp_session(pg)
        cdp.send("DOM.enable"), cdp.send("CSS.enable")
        root = cdp.send("DOM.getDocument")["root"]["nodeId"]
        sel = ".quick button, .quick a, .card .act, #free button, #steps ol button"
        ids = cdp.send("DOM.querySelectorAll", {"nodeId": root, "selector": sel})["nodeIds"]
        els = pg.query_selector_all(sel)
        assert len(ids) == len(els) >= 7
        for nid, el in zip(ids, els):
            probe = el.query_selector(".n") or el  # 步驟列量數字圓圈
            row = {"el": el.evaluate("e => e.outerHTML.slice(0, 60)")}
            for st in ("default", "hover", "active"):
                cdp.send("CSS.forcePseudoState", {"nodeId": nid, "forcedPseudoClasses": [] if st == "default" else [st]})
                pg.wait_for_timeout(50)
                row[st] = probe.evaluate(MEASURE)
            cdp.send("CSS.forcePseudoState", {"nodeId": nid, "forcedPseudoClasses": []})
            d, h, a = row["default"], row["hover"], row["active"]
            assert (h["color"], h["bg"]) != (d["color"], d["bg"]), row
            assert (a["color"], a["bg"]) not in ((d["color"], d["bg"]), (h["color"], h["bg"])), row
            assert h["ratio"] >= d["ratio"] - 0.01 and a["ratio"] >= h["ratio"] - 0.01, row
        touch = pg.eval_on_selector_all("a, button", "es => es.map(e => getComputedStyle(e).touchAction)")
        b.close()
    assert set(touch) == {"manipulation"}, touch
