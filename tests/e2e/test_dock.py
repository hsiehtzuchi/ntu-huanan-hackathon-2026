"""端對端：底部只留一列。第 29 輪評審第 1、2 件的驗法。

改價後重新判斷和選單膠囊同一列貼底，所有 fixed、sticky 合起來 76 像素內；從選單點打 165 後，示意那句不蓋住重新判斷；
選單按 Esc、點外面都收得起來，打開時焦點進第一項；從結果頁點檢查一則訊息回首頁回到頂端。
三句白話數字和量詞同一行、沒有一行只剩 1 到 2 個字；320x640 紅燈第一屏三句不碰膠囊。
"""
import json
import re

from test_elder_page import ROOT, chrome, pytestmark  # noqa: F401  共用 Chrome 設定和沒有 Chrome 就跳過

CHECK = r"""<!doctype html><meta charset="utf-8"><body>
<script>
const wait = ms => new Promise(r => setTimeout(r, ms));
const load = (hash, w, h) => new Promise(r => { const f = document.createElement('iframe');
  Object.assign(f, {width: w, height: h, src: 'demo/web/index.html' + hash}); f.onload = async () => { await wait(80); r(f.contentWindow); };
  document.body.append(f); });
const box = el => { const r = el.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom].map(Math.round); };
const hit = (a, b) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];
const still = d => d.head.append(Object.assign(d.createElement('style'), {textContent: '#nav{transition:none!important}'}));
// 每個字在第幾行：同一個 top 算一行
const lines = (d, el) => { const out = [], wk = d.createTreeWalker(el, NodeFilter.SHOW_TEXT), r = d.createRange();
  for (let n; (n = wk.nextNode());) for (let i = 0; i < n.length; i++) {
    r.setStart(n, i); r.setEnd(n, i + 1); const c = r.getClientRects()[0]; if (c) out.push([n.data[i], Math.round(c.top)]); }
  return out; };
(async () => {
  const out = {sizes: {}, wrap: {}};
  for (const [W, H] of [[320, 640], [390, 844], [1440, 900]]) {
    const w = await load('#fake_statement_01', W, H), d = w.document, $ = id => d.getElementById(id); still(d);
    const s = out.sizes[W] = {};
    s.firstHit = [...d.querySelectorAll('#reasons li')].filter(li => hit(box(li), box($('nav')))).length;
    $('proof').open = true; await wait(80);
    const inp = d.querySelector('#evidence input'); inp.scrollIntoView({block: 'center'});
    inp.value = '1460'; inp.dispatchEvent(new w.Event('input', {bubbles: true})); await wait(80);
    // 看得見的 fixed、sticky 合起來的高度
    const fl = [...d.querySelectorAll('body *')].filter(e => ['fixed', 'sticky'].includes(w.getComputedStyle(e).position) && e.checkVisibility())
      .map(box).filter(b => b[3] > b[1] && b[3] > 0 && b[1] < H);
    s.floatH = fl.length ? Math.max(...fl.map(b => b[3])) - Math.min(...fl.map(b => b[1])) : 0;
    $('navbtn').click(); await wait(80);
    s.focus = d.activeElement && d.activeElement.closest('#navlist') ? d.activeElement.textContent.trim() : '';
    [...d.querySelectorAll('#navlist button')].find(b => b.textContent.trim() === '打 165').click(); await wait(80);
    const rj = $('rejudge').getBoundingClientRect();
    const at = d.elementFromPoint(rj.left + rj.width / 2, rj.top + rj.height / 2);
    s.rejudgeTop = !!at && (at === $('rejudge') || $('rejudge').contains(at));
    s.rejudgeShown = $('rejudge').checkVisibility(); s.say = $('navsay').textContent;
    const openNav = async () => { if (!$('nav').classList.contains('open')) { $('navbtn').click(); await wait(80); } };
    await openNav();
    d.dispatchEvent(new w.KeyboardEvent('keydown', {key: 'Escape', bubbles: true})); await wait(30);
    s.escOpen = $('nav').classList.contains('open');
    await openNav();
    $('light').dispatchEvent(new w.PointerEvent('pointerdown', {bubbles: true})); await wait(30);
    s.outsideOpen = $('nav').classList.contains('open');
    await openNav(); w.scrollTo(0, 279); await wait(30);
    [...d.querySelectorAll('#navlist button')].find(b => b.textContent.trim() === '檢查一則訊息').click(); await wait(80);
    s.homeY = w.scrollY; s.home = !$('home').hidden; s.rejudgeOnHome = $('rejudge').checkVisibility();
  }
  for (const [W, H] of [[320, 640], [390, 844]]) for (const id of ['fake_statement_01', 'scam_chat_01', 'scam_chat_02', 'normal_chat_01', 'claim_monthly_01']) {
    const w = await load('#' + id, W, H), d = w.document, bad = [];
    for (const li of d.querySelectorAll('#reasons li')) {
      const ch = lines(d, li), tops = [...new Set(ch.map(c => c[1]))];
      for (const t of tops) { const n = ch.filter(c => c[1] === t && c[0].trim()).length; if (tops.length > 1 && n <= 2) bad.push(['short', li.textContent, n]); }
      const text = ch.map(c => c[0]).join('');
      for (const m of text.matchAll(/[\d][\d,.]*\s?(?:筆|句|萬|元|%|個月|天|年)?/g)) {
        const t = new Set(ch.slice(m.index, m.index + m[0].length).map(c => c[1]));
        if (t.size > 1) bad.push(['split', m[0], li.textContent]);
      }
    }
    out.wrap[W + id] = bad;
  }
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


def test_one_bottom_row_and_menu_closes(tmp_path):
    r = run(tmp_path)
    for w, s in r["sizes"].items():
        assert s["floatH"] <= 76, (w, s)
        assert s["rejudgeShown"] and s["rejudgeTop"] and "165" in s["say"], (w, s)
        assert s["focus"] == "檢查一則訊息", (w, s)
        assert not s["escOpen"] and not s["outsideOpen"], (w, s)
        assert s["home"] and s["homeY"] == 0 and not s["rejudgeOnHome"], (w, s)
    assert r["sizes"]["320"]["firstHit"] == 0, r["sizes"]["320"]
    assert all(v == [] for v in r["wrap"].values()), {k: v for k, v in r["wrap"].items() if v}
