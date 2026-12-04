"""端對端：人審核那一下。對帳單看證據裡每筆成交價可以改，按重新判斷就在頁面上重算，不再叫 Bedrock。

第 7 輪評審第 1 件的驗法：11/5 那筆 1440 改 1460 → 那行變落在範圍內、三句跟著換、標示這筆經你修改；改回 1440 → 回到紅燈。
第 9 輪評審第 1 件：1460 那段 3 筆買進有 2 筆在當天最低，要黃燈，第一句含 3 筆裡 2 筆。
沒改就按重新判斷，結果要和 demo/out 逐字相同，網頁重算和 verdict.py 對不上就會紅。
"""
import json
import re

from test_elder_page import ROOT, chrome, pytestmark  # noqa: F401  共用 Chrome 設定和沒有 Chrome 就跳過

CHECK = """<!doctype html><meta charset="utf-8">
<iframe id="f" src="demo/web/index.html#fake_statement_01" width="390" height="844"></iframe>
<script>
document.getElementById('f').onload = async () => {
  const w = document.getElementById('f').contentWindow, d = w.document, $ = id => d.getElementById(id), out = {};
  const said = []; w.speechSynthesis.speak = u => said.push(u.text);
  const snap = () => ({light: $('light').dataset.light, reasons: [...d.querySelectorAll('#reasons li')].map(li => li.textContent.trim()),
    money: $('money').textContent.trim(), calls: !$('calls').hidden, redo: $('redo').textContent.trim(),
    btn: $('rejudge').textContent.trim(), off: $('rejudge').disabled,
    ink: w.getComputedStyle($('rejudge')).color === w.getComputedStyle(d.body).color,
    redoLines: (r => (r.selectNodeContents($('redo')), new Set([...r.getClientRects()].map(x => Math.round(x.top))).size))(d.createRange()),
    lines: [...d.querySelectorAll('#evidence li')].map(li => li.textContent.trim()),
    says: [...d.querySelectorAll('#evidence li .say')].map(s => s.textContent.trim()), wide: d.documentElement.scrollWidth});
  const box = () => d.querySelector('#evidence input[data-i="0"]');  // 照日期排第一筆是 11/5 的 1440；重算會重畫，每次重找
  out.first = box().value;
  out.boxes = d.querySelectorAll('#evidence input').length;
  d.getElementById('proof').open = true;
  out.fresh = {btn: $('rejudge').textContent.trim(), off: $('rejudge').disabled};
  out.same = ($('rejudge').click(), snap());
  const type = v => { box().value = v; box().dispatchEvent(new w.Event('input', {bubbles: true})); };
  type('1460'); out.typed = {btn: $('rejudge').textContent.trim(), off: $('rejudge').disabled};
  const st = () => d.querySelector('#evidence .stale');  // 第 30 輪評審第 1 件：改了還沒重算，卡上要說舊說明還沒更新
  out.stale = st() && {text: st().textContent.trim(), card: st().closest('li') === box().closest('li'),
    ink: w.getComputedStyle(st()).color === w.getComputedStyle(d.body).color, bg: w.getComputedStyle(st().closest('li')).backgroundColor};
  $('rejudge').click(); out.edited = snap();
  out.staleAfter = !!st();
  $('speak').click(); out.said = said.join(' ');
  type('1440'); $('rejudge').click(); out.back = snap();
  const pre = document.createElement('pre'); pre.id = 'e2e'; pre.textContent = JSON.stringify(out);
  document.body.append(pre);
};
</script>"""


def run(tmp_path):
    import shutil
    shutil.copytree(ROOT / "demo" / "web", tmp_path / "demo" / "web")
    shutil.copytree(ROOT / "demo" / "out", tmp_path / "demo" / "out")
    (tmp_path / "e2e.html").write_text(CHECK, encoding="utf-8")
    dom = chrome("--dump-dom", (tmp_path / "e2e.html").as_uri()).stdout
    m = re.search(r'<pre id="e2e">(.*?)</pre>', dom, re.S)
    assert m, dom[-2000:]
    import html
    return json.loads(html.unescape(m.group(1)).replace("\xa0", " "))  # 那句的 AI 前面是不斷行空白，比對時當一般空白


def test_edit_price_rejudges_on_page(tmp_path):
    exp = json.loads((ROOT / "demo" / "out" / "fake_statement_01.json").read_text(encoding="utf-8"))
    r = run(tmp_path)
    assert r["boxes"] == len(exp["trades"]) and r["first"] == "1440"
    # 沒改就重算：和 verdict.py 產的逐字相同
    assert r["same"]["light"] == exp["light"] and r["same"]["reasons"] == exp["reasons"]
    assert r["same"]["money"] == exp["money_line"]
    assert [e.split("：", 1)[-1] for e in exp["evidence"]] == r["same"]["says"]  # 2330 在 11/5 移到卡片第一行
    # 1440 改 1460：那天 1,455 到 1,485，落在範圍內；燈號和三句跟著換
    e = r["edited"]
    line = next(x for x in e["lines"] if "11/5" in x)
    assert "1,460 落在範圍內" in line and "經你修改，原本讀到 1,440" in line
    # 3 筆買進裡 11/7、11/11 仍在當天最低：二項尾機率約 0.0072，黃燈
    assert e["light"] == "yellow" and e["reasons"][0].startswith("買進 3 筆裡 2 筆") and not e["calls"]
    assert not any("1440 買不到" in s for s in e["reasons"])
    assert "沒有再送 AI" in e["redo"] and e["wide"] <= 390
    # 第 24 輪評審第 1 件：按下去按鈕改字、不能再按；改了數字才又能按；下面那句兩行內
    assert r["fresh"] == {"btn": "改好了，重新判斷", "off": False}
    assert r["same"]["btn"] == "已重新判斷：還是紅燈" and r["same"]["off"] and r["same"]["ink"]
    assert r["typed"] == {"btn": "改好了，重新判斷", "off": False}
    # 改了還沒按：同一張卡寫已改成 1,460、按下面重新判斷才會更新，白底墨字；按了就拿掉
    assert r["stale"] and r["stale"]["card"] and r["stale"]["ink"] and r["stale"]["bg"] == "rgb(255, 255, 255)"
    assert "已改成 1,460" in r["stale"]["text"] and "重新判斷" in r["stale"]["text"] and not r["staleAfter"]
    # 第 25 輪評審第 2 件：按過不變淡，前後燈號寫在按鈕上
    assert e["btn"] == "已重新判斷：紅燈變黃燈" and e["off"] and e["ink"] and e["redoLines"] <= 2
    assert all(s in r["said"] for s in e["reasons"])
    # 改回 1440：回到紅燈，和原本一樣
    b = r["back"]
    assert b["light"] == "red" and b["reasons"] == exp["reasons"] and b["calls"]
    assert not any("經你修改" in x for x in b["lines"])
