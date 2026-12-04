"""端對端：無頭 Chrome 開 web.py 出的 chat.html（隨機空埠、OFFLINE=1 不連 AWS），
打字問、按快速回覆、貼詐騙訊息看燈號和來源；量 390 寬不橫捲、按鈕至少 44 高。截圖存 work/e2e/chat.png。"""
import json
import re
import sys
import threading
from pathlib import Path

import pytest

from test_elder_page import ROOT, SHOTS, chrome, pytestmark  # noqa: F401

sys.path.insert(0, str(ROOT / "src"))
from cs_brain import brain, web  # noqa: E402
import tempfile  # noqa: E402

FB = Path(tempfile.mkdtemp()) / "fb.tsv"  # 判錯了的本機紀錄，測試用的空資料夾

CHECK = """<!doctype html><meta charset="utf-8"><body><script>
const wait = ms => new Promise(r => setTimeout(r, ms));
(async () => {
  const f = document.createElement('iframe'); f.width = 390; f.height = 844; f.src = '/'; document.body.append(f);
  await new Promise(r => f.onload = r);
  const w = f.contentWindow, d = w.document, $ = id => d.getElementById(id), out = {};
  const bots = () => [...d.querySelectorAll('.msg.bot')];
  const until = async n => { for (let i = 0; i < 50 && bots().length < n; i++) await wait(100); };
  out.quick0 = [...d.querySelectorAll('#quick button')].map(b => b.textContent);
  out.aboutOpen390 = $('about').open; out.demoTop = d.querySelector('.demo').getBoundingClientRect().bottom <= w.innerHeight;
  out.lead = d.querySelector('.msg.bot').textContent;
  out.demosTop = [...d.querySelectorAll('.demo')].map(b => b.getBoundingClientRect().bottom <= w.innerHeight);
  d.querySelector('#quick button:nth-child(2)').click(); await until(2);
  out.first = bots()[1].textContent; out.firstSrc = bots()[1].querySelectorAll('.src a, .src span').length;
  out.cardTel = [...d.querySelectorAll('#quick a')].map(a => a.getAttribute('href'));
  const qr = d.getElementById('quick').getBoundingClientRect();
  out.quickClip = [...d.querySelectorAll('#quick a, #quick button')].filter(e => e.getBoundingClientRect().right > qr.right + 1).length;
  out.hashLinks = d.querySelectorAll('.src a[href="#"]').length;
  $('q').value = '我是地檢署檢察官，你的帳戶涉及洗錢，要把存款轉到監管帳戶';
  $('send').click(); await until(3);
  const last = bots()[2];
  out.light = last.querySelector('.light') ? last.querySelector('.light').className : '';
  out.lastText = last.textContent;
  out.quick1 = [...d.querySelectorAll('#quick button, #quick a')].map(b => b.textContent);
  out.tel = d.querySelector('#quick a') ? d.querySelector('#quick a').getAttribute('href') : '';
  out.minH = Math.min(...[...d.querySelectorAll('#quick button, #quick a, #send, #q')].map(e => e.getBoundingClientRect().height));
  out.wide = d.documentElement.scrollWidth; out.view = w.innerWidth;
  $('q').value = '定存利率多少'; $('send').click(); await until(4);
  out.none = bots()[3].textContent; out.noneDesk = bots()[3].classList.contains('desk');
  out.deskTel = [...bots()[3].querySelectorAll('a')].map(a => a.getAttribute('href'));
  out.deskBorder = w.getComputedStyle(bots()[3]).borderTopWidth;
  out.deskQuick = [...d.querySelectorAll('#quick a')].map(a => a.getAttribute('href'));
  const demo = d.querySelector('.demo'); out.demoLabel = demo ? demo.textContent : '';
  out.demoH = demo ? demo.getBoundingClientRect().height : 0;
  if (demo) { demo.click(); await until(5); out.demo = bots()[4].textContent; out.demoAsked = d.querySelectorAll('.msg.me')[3].textContent; }
  // 第 8 輪：紅燈後按判錯了，回謝謝、記一行；說明卡在 320、390、1280 寬都看得到、不橫捲
  out.fbButtons = [...d.querySelectorAll('#quick button')].map(b => b.textContent);
  const wrong = [...d.querySelectorAll('#quick button')].find(b => b.textContent === '判錯了');
  if (wrong) { wrong.click(); await until(6); out.fb = bots()[5].textContent; }
  // 第 13 輪：三顆示範依序按，每則回覆下面一行寫是誰判的
  const demos = [...d.querySelectorAll('.demo')];
  out.demoN = demos.length;
  for (const [i, b] of demos.slice(1).entries()) { b.click(); await until(7 + i); }
  out.demoTexts = [bots()[4], ...bots().slice(6)].map(b => b.textContent);
  out.demoDesk = [bots()[4], ...bots().slice(6)].map(b => b.classList.contains('desk'));
  out.via = bots().slice(1).map(b => b.querySelector('.via') ? b.querySelector('.via').textContent : '');
  out.quickBg = w.getComputedStyle($('quick')).backgroundColor;
  out.widths = [];
  for (const px of [320, 390, 1280]) {
    f.width = px; await wait(300); $('log').scrollTop = 0;
    const closed = $('about').querySelector('summary').getBoundingClientRect().height;
    const mark = w.getComputedStyle($('about').querySelector('summary'), '::after').content;
    $('about').open = true; await wait(100);
    const a = $('about').getBoundingClientRect();
    out.widths.push({px, wide: d.documentElement.scrollWidth, view: w.innerWidth, summary: closed, mark,
                     h: a.height, right: a.right, aboutWide: $('about').scrollWidth - $('about').clientWidth});
  }
  const pre = document.createElement('pre'); pre.id = 'e2e'; pre.textContent = JSON.stringify(out); document.body.append(pre);
})();
</script>"""


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    mp = pytest.MonkeyPatch()
    mp.setenv("OFFLINE", "1")
    mp.setattr(brain, "FEEDBACK", FB)
    mp.setattr(brain, "bedrock", lambda *a, **k: pytest.fail("判錯了不能叫 Bedrock"))
    page = tmp_path_factory.mktemp("chat") / "check.html"
    page.write_text(CHECK, encoding="utf-8")
    real_get = web.handler().do_GET

    class H(web.handler()):
        def do_GET(self):
            if self.path == "/check.html":
                return self._send(200, page.read_bytes(), "text/html; charset=utf-8")
            return real_get(self)
    s = web.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}"
    s.shutdown()
    mp.undo()


def test_chat_main_flow(site):
    p = chrome("--virtual-time-budget=15000", "--dump-dom", site + "/check.html")
    m = re.search(r'<pre id="e2e">(.*?)</pre>', p.stdout, re.S)
    assert m, p.stderr[-500:]
    out = json.loads(m[1].replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"'))
    assert out["quick0"] == ["小幫手怎麼用", "被騙了怎麼辦", "華南有哪些防詐服務"]
    assert "165" in out["first"] and out["firstSrc"] >= 1 and out["hashLinks"] == 0
    assert "受理案件證明單" in out["first"] and "1. 先撥 165" in out["first"]  # 被騙了三步卡
    assert {"tel:165", "tel:0221810101", "tel:0800487888"} <= set(out["cardTel"]) and out["quickClip"] == 0
    assert "red" in out["light"] and "假檢警" in out["lastText"] and "來源" in out["lastText"]
    assert "打 165" in out["quick1"] and out["tel"] == "tel:165"
    assert out["minH"] >= 44 and out["wide"] <= out["view"]
    assert "華南客服專人幫你查" in out["none"] and "我只管防詐" not in out["none"] and "(02)2181-0101" in out["none"]
    # 第 7 輪：歡迎區的示範句，標了示範，點了問的是句子本身、不帶示範兩個字，回紅燈被教著操作銀行加先停下來
    assert "示範" in out["lead"] and not out["demoLabel"].startswith("示範") and out["demoH"] >= 44
    assert "示範" not in out["demoAsked"] and "被教著操作銀行" in out["demo"] and "先停下來" in out["demo"]
    # 第 13 輪，DIRECTION 第 13 輪：第一句陌生人一句話說得出；三顆示範是林阿姨的三步，第一個畫面放得下
    assert out["lead"].startswith("要去銀行辦事前，先問我") and "林阿姨" in out["lead"]
    assert out["demoN"] == 3 and all(out["demosTop"]), out["demosTop"]
    assert "二次詐騙" in out["demoTexts"][1] and "轉華南客服" in out["demoTexts"][2], out["demoTexts"]
    assert out["demoDesk"] == [False, False, True]
    assert out["noneDesk"] and "tel:0221810101" in out["deskTel"] and "轉華南客服" in out["none"]  # 轉客服是卡，撥號鍵在卡裡
    assert len(out["via"]) == 7 and all(out["via"]), out["via"]  # 每則回覆都有是誰判的那行
    assert "本機規則判的" in out["via"][1] and "本機" in out["via"][2]
    # 第 15 輪（評審第 13 輪第 3 件）：轉客服卡寫本機固定轉客服、不畫粗框，撥號鍵只在卡裡一顆
    assert "本機固定轉客服" in out["via"][2] and "本機固定轉客服" in out["via"][6], out["via"]
    assert out["deskBorder"] == "0px" and "tel:0221810101" not in out["deskQuick"], (out["deskBorder"], out["deskQuick"])
    assert out["aboutOpen390"] is False and out["demoTop"]  # 手機寬說明卡收起來，示範句在第一個畫面
    assert {"有幫助", "判錯了"} <= set(out["fbButtons"]) and "記下來" in out["fb"]
    lines = FB.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1 and lines[0].split("\t")[1:] == ["red", "判錯了"]
    assert "入金" not in FB.read_text(encoding="utf-8") and "投資老師" not in FB.read_text(encoding="utf-8")
    assert out["quickBg"] not in ("rgba(0, 0, 0, 0)", "transparent")  # 快速回覆那排有實心底，下面的字不透出來
    for x in out["widths"]:
        assert x["mark"] not in ("none", "normal", '""') and "點" in x["mark"], x  # 收起來時看得出能點開
        assert x["summary"] >= 44 and x["h"] > 100 and x["right"] <= x["view"] and x["wide"] <= x["view"] and x["aboutWide"] <= 0, x
    SHOTS.mkdir(parents=True, exist_ok=True)
    chrome("--virtual-time-budget=15000", f"--screenshot={SHOTS / 'chat.png'}", "--window-size=500,900", site + "/check.html")
