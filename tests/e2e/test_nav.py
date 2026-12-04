"""端對端：底部變形導覽列（DIRECTION 12/02 13:1x）。

畫面底部一顆寫著選單的玻璃膠囊，按下去長成選單面板，再按縮回；選單字是宋體，每項 44 像素以上；
點每一項都到對的地方、點完收起來；320、390、1440 寬膠囊不蓋住打電話三顆按鈕，改價後重新判斷和膠囊同一列、不疊住。
"""
import json
import re

from test_elder_page import ROOT, chrome, pytestmark  # noqa: F401  共用 Chrome 設定和沒有 Chrome 就跳過

CHECK = """<!doctype html><meta charset="utf-8"><body>
<script>
const wait = ms => new Promise(r => setTimeout(r, ms));
const load = (hash, w, h) => new Promise(r => { const f = document.createElement('iframe');
  Object.assign(f, {width: w, height: h, src: 'demo/web/index.html' + hash}); f.onload = async () => { await wait(80); r(f.contentWindow); };
  document.body.append(f); });
const box = el => { const r = el.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom].map(Math.round); };
const hit = (a, b) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];
(async () => {
  const out = {sizes: {}};
  let w = await load('#fake_statement_01', 390, 844), d = w.document, $ = id => d.getElementById(id);
  const btn = $('navbtn'), nav = $('nav');
  out.closed = {text: btn.textContent.trim(), h: box(btn)[3] - box(btn)[1], bottom: box(nav)[3], pos: w.getComputedStyle(nav.closest('#dock')).position,
                glass: w.getComputedStyle(nav).backdropFilter.includes('url('), expanded: btn.getAttribute('aria-expanded'),
                dur: w.getComputedStyle(nav).transitionDuration};
  // --dump-dom 的虛擬時間不跑 CSS 轉場，量之前關掉轉場只量長完的樣子；變形過程另外用 CDP 實拍
  const still = d => d.head.append(Object.assign(d.createElement('style'), {textContent: '#nav{transition:none!important}'}));
  still(d);
  btn.click(); await wait(700);
  const items = [...d.querySelectorAll('#navlist button')];
  out.open = {expanded: btn.getAttribute('aria-expanded'), h: box(nav)[3] - box(nav)[1], labels: items.map(b => b.textContent.trim()),
              small: items.filter(b => box(b)[3] - box(b)[1] < 44).length, font: w.getComputedStyle(items[0]).fontFamily,
              inView: items.every(b => box(b)[1] >= 0 && box(b)[3] <= 844)};
  btn.click(); await wait(700);
  out.reclosed = {expanded: btn.getAttribute('aria-expanded'), h: box(nav)[3] - box(nav)[1]};
  // 點每一項：到對的地方、選單收起來
  const pick = async label => { btn.click(); await wait(700);
    [...d.querySelectorAll('#navlist button')].find(b => b.textContent.trim() === label).click(); await wait(700);
    return btn.getAttribute('aria-expanded'); };
  out.go = {};
  let e = await pick('這些判斷從哪來');
  out.go.from = {e, open: $('from').open, top: box($('from'))[1], inView: box($('from'))[1] >= 0 && box($('from'))[1] < 844};
  e = await pick('打 165'); out.go.call165 = {e, say: $('navsay').textContent, shown: $('navsay').checkVisibility()};
  e = await pick('打給家人'); out.go.family = {e, say: $('navsay').textContent};
  e = await pick('檢查一則訊息'); out.go.home = {e, home: !$('home').hidden, result: !$('result').hidden, say: $('navsay').textContent};
  // 三種寬度：膠囊不蓋住打電話三顆按鈕；改價後重新判斷和膠囊同一列貼底、不疊住
  for (const [W, H] of [[320, 640], [390, 844], [1440, 900]]) {
    w = await load('#fake_statement_01', W, H); d = w.document; still(d);
    const n = box(d.getElementById('nav')), calls = [...d.querySelectorAll('#calls button')].map(box);
    d.getElementById('proof').open = true; await wait(50);
    const inp = d.querySelector('#evidence input'); inp.scrollIntoView({block: 'center'});
    inp.value = '1460'; inp.dispatchEvent(new w.Event('input', {bubbles: true})); await wait(80);
    const rj = box(d.getElementById('rejudge'));
    // 捲到最底，最後的來源展開鈕不被膠囊蓋住
    w.scrollTo(0, 1e6); await wait(80);
    const last = box(d.getElementById('from').querySelector('summary'));
    out.sizes[W] = {callsHit: calls.filter(c => hit(c, n)).length, rejudgeHit: hit(rj, n), sameRow: rj[3] === n[3],
                    lastHit: hit(last, n), hscroll: d.documentElement.scrollWidth - w.innerWidth};
  }
  // 首頁也有選單，這些判斷從哪來只在結果頁才有
  w = await load('', 390, 844); d = w.document; still(d);
  out.homeHit = [...d.querySelectorAll('#list button')].filter(b => hit(box(b), box(d.getElementById('nav')))).length;  // 收著的膠囊
  d.getElementById('navbtn').click(); await wait(700);
  out.homeLabels = [...d.querySelectorAll('#navlist button')].filter(b => b.offsetParent).map(b => b.textContent.trim());
  const pre = document.createElement('pre'); pre.id = 'e2e'; pre.textContent = JSON.stringify(out);
  document.body.append(pre);
})();
</script>"""


def run(tmp_path):
    import html
    import shutil
    shutil.copytree(ROOT / "demo" / "web", tmp_path / "demo" / "web")
    shutil.copytree(ROOT / "demo" / "out", tmp_path / "demo" / "out")
    (tmp_path / "e2e.html").write_text(CHECK, encoding="utf-8")
    dom = chrome("--dump-dom", "--virtual-time-budget=30000", (tmp_path / "e2e.html").as_uri()).stdout
    m = re.search(r'<pre id="e2e">(.*?)</pre>', dom, re.S)
    assert m, dom[-2000:]
    return json.loads(html.unescape(m.group(1)))


def test_bottom_morph_nav(tmp_path):
    r = run(tmp_path)
    c = r["closed"]
    # 膠囊：寫選單兩個字、56 像素以上、貼視窗底部、玻璃、變形 0.4 到 0.6 秒
    assert c["text"] == "選單" and c["h"] >= 56 and c["pos"] == "fixed" and c["bottom"] <= 844 and c["glass"], c
    assert c["expanded"] == "false" and 0.4 <= float(c["dur"].split(",")[0].rstrip("s")) <= 0.6, c
    o = r["open"]
    assert o["expanded"] == "true" and o["h"] > c["h"] + 150 and o["inView"], o
    assert o["labels"] == ["檢查一則訊息", "打 165", "打給家人", "我的防護規則", "這些判斷從哪來"] and o["small"] == 0, o
    assert "Songti" in o["font"], o["font"]
    assert r["reclosed"]["expanded"] == "false" and r["reclosed"]["h"] == c["h"], r["reclosed"]
    g = r["go"]
    assert all(v["e"] == "false" for v in g.values()), g
    assert g["from"]["open"] and g["from"]["inView"], g["from"]
    assert g["call165"]["shown"] and "Demo 示意" in g["call165"]["say"] and "165" in g["call165"]["say"], g["call165"]
    assert "家人" in g["family"]["say"], g["family"]
    assert g["home"]["home"] and not g["home"]["result"] and g["home"]["say"] == "", g["home"]
    for w, s in r["sizes"].items():
        assert s == {"callsHit": 0, "rejudgeHit": False, "sameRow": True, "lastHit": False, "hscroll": 0}, (w, s)
    assert r["homeLabels"] == ["檢查一則訊息", "打 165", "打給家人", "我的防護規則"] and r["homeHit"] == 0, r


def test_nav_respects_reduced_motion():
    css = (ROOT / "demo" / "web" / "nav.css").read_text(encoding="utf-8")
    assert re.search(r"prefers-reduced-motion:\s*reduce\)\s*\{[^}]*transition:\s*none", css), css
