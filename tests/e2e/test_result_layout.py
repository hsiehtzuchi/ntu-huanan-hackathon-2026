"""端對端：結果頁版面。第 26 輪評審第 1、2 件的驗法。

390x844 紅燈頁不捲動就看得到燈號和三顆打電話按鈕；證據每筆是實心卡，第一行日期加公司名；
改了第一筆成交價，重新判斷在貼視窗底部那一列，是玻璃按鈕，不用往下捲就按得到。
390 寬所有看得見的按鈕、展開鈕、數字框 44 像素以上；320 寬不橫捲；195 寬模擬放大 200%，按鈕都在畫面內、回上一頁一行。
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
const IDS = ['fake_statement_01', 'scam_chat_01', 'normal_chat_01', 'claim_monthly_01', 'scam_chat_02'];
(async () => {
  const out = {small: [], wide320: {}};
  let w = await load('#fake_statement_01', 390, 844), d = w.document, $ = id => d.getElementById(id);
  const rect = el => el.getBoundingClientRect();
  out.calls = [...d.querySelectorAll('#calls button')].map(b => Math.round(rect(b).bottom));
  out.lightPx = parseFloat(w.getComputedStyle($('light')).fontSize);
  out.scrollY = w.scrollY;
  $('proof').open = true; await wait(80);
  const card = d.querySelector('#evidence li');
  out.head = card.querySelector('.head') ? card.querySelector('.head').textContent : '';
  out.cardBg = w.getComputedStyle(card).backgroundColor;
  const box = d.querySelector('#evidence input[data-i="0"]');
  box.scrollIntoView({block: 'center'}); box.value = '1460'; box.dispatchEvent(new w.Event('input', {bubbles: true}));
  await wait(80);
  const rj = rect($('rejudge'));
  out.rejudge = {top: Math.round(rj.top), bottom: Math.round(rj.bottom), pos: w.getComputedStyle($('rejudge').closest('#dock')).position,
                 glass: w.getComputedStyle($('rejudge')).backdropFilter.includes('url(')};
  // 第 27 輪評審第 2 件：沒按打電話時 #toast 不佔位，三句或按鈕到看證據 24 像素內；按了才出現 Demo 示意
  out.gap = {};
  for (const id of ['fake_statement_01', 'normal_chat_01', 'claim_monthly_01']) {
    const g = await load('#' + id, 390, 844), gd = g.document, seen = sel => [...gd.querySelectorAll(sel)].filter(e => e.offsetParent);
    const above = seen('#reasons, #calls, #still').pop(), below = seen('#proof, #money')[0];
    out.gap[id] = Math.round(below.getBoundingClientRect().top - above.getBoundingClientRect().bottom);
    if (id === 'fake_statement_01') { gd.querySelector('#calls button').click(); await wait(30);
      out.toast = {shown: !!gd.getElementById('toast').offsetParent, text: gd.getElementById('toast').textContent}; }
  }
  // 每個案例：證據和來源都展開，量看得見的可點元素
  for (const id of IDS) {
    w = await load('#' + id, 390, 844); d = w.document;
    d.querySelectorAll('details').forEach(x => x.open = true); await wait(50);
    for (const el of d.querySelectorAll('button, summary, input')) {
      const r = rect(el);
      if (el.offsetParent && (r.height < 44 || r.width < 44)) out.small.push([id, el.id || el.textContent.trim(), Math.round(r.width), Math.round(r.height)]);
    }
    const n = await load('#' + id, 320, 640);
    out.wide320[id] = n.document.documentElement.scrollWidth - n.innerWidth;
  }
  // 第 31 輪評審第 1 件：網址命中那張證據卡排第一、第一行宋體寫網址、網址不拆行
  out.site = {};
  for (const sw of [320, 390]) {
    const s = await load('#claim_monthly_01', sw, 640), sd = s.document;
    sd.getElementById('proof').open = true; await wait(50);
    const h = sd.querySelector('#evidence li .head'), u = h && h.querySelector('.url');
    out.site[sw] = {head: h ? h.textContent : '', font: h ? s.getComputedStyle(h).fontFamily : '',
                    urlLines: u ? new Set([...u.getClientRects()].map(x => Math.round(x.top))).size : 0};
  }
  // 195 寬約等於 390 寬放大 200%
  w = await load('#fake_statement_01', 195, 422); d = w.document;
  d.getElementById('proof').open = true; await wait(50);
  const r = d.createRange(); r.selectNodeContents(d.getElementById('back'));
  out.backLines = new Set([...r.getClientRects()].map(x => Math.round(x.top))).size;
  out.outside = [...d.querySelectorAll('button')].filter(b => b.offsetParent)
    .filter(b => rect(b).left < 0 || rect(b).right > w.innerWidth + 0.5).map(b => b.textContent.trim());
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
    dom = chrome("--dump-dom", "--virtual-time-budget=20000", (tmp_path / "e2e.html").as_uri()).stdout
    m = re.search(r'<pre id="e2e">(.*?)</pre>', dom, re.S)
    assert m, dom[-2000:]
    return json.loads(html.unescape(m.group(1)))


def test_result_page_layout(tmp_path):
    r = run(tmp_path)
    # 第一屏：燈號 64px 以上，三顆打電話按鈕下緣都在 844 內
    assert r["scrollY"] == 0 and r["lightPx"] >= 64 and len(r["calls"]) == 3 and max(r["calls"]) <= 844, r
    # 證據卡：實心、第一行日期加公司名
    assert "11/5" in r["head"] and "台積電" in r["head"], r["head"]
    assert r["cardBg"].startswith("rgb(") and r["cardBg"] != "rgb(0, 0, 0)", r["cardBg"]
    # 改了第一筆，重新判斷貼在視窗底部，是玻璃
    assert r["rejudge"]["pos"] == "fixed" and r["rejudge"]["glass"], r["rejudge"]
    assert 0 <= r["rejudge"]["top"] and r["rejudge"]["bottom"] <= 844, r["rejudge"]
    # 空的提示段落不佔位；按打 165 才出現
    assert len(r["gap"]) == 3 and all(0 <= v <= 24 for v in r["gap"].values()), r["gap"]
    assert r["toast"]["shown"] and "Demo 示意" in r["toast"]["text"], r["toast"]
    # F3、H2
    assert r["small"] == [], r["small"]
    assert all(v == 0 for v in r["wide320"].values()) and len(r["wide320"]) == 5, r["wide320"]
    assert r["backLines"] == 1 and r["outside"] == [], r


def test_site_card_first_with_serif_domain(tmp_path):
    r = run(tmp_path)["site"]
    for w in ("320", "390"):
        assert "web.hanlve-touzi.tw" in r[w]["head"] and "Songti" in r[w]["font"] and r[w]["urlLines"] == 1, (w, r[w])


def test_company_names_match_twse_fixtures():
    page = (ROOT / "demo" / "web" / "index.html").read_text(encoding="utf-8")
    names = dict(re.findall(r'"(\d{4})": "([^"]+)"', re.search(r"const NAME = \{[^}]*\}", page).group(0)))
    fixtures = {p.stem.split("_")[0]: json.loads(p.read_text(encoding="utf-8"))["title"].split()[2]
                for p in (ROOT / "demo" / "fixtures" / "twse").glob("*.json")}
    assert names == fixtures
