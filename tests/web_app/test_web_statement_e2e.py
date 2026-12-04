"""端對端：bot.py 開在隨機空埠，無頭 Chrome 開 /statement，真的選一張截圖上傳、等到結果。
圖用 demo/cases/fake_statement_01.png：judge_image 認得指紋，走事先讀好的欄位，不跑讀圖引擎、不連證交所；
另傳一張陌生小圖，筆電沒讀圖引擎時要回讀不了並說明。截圖存這條線的 shots_1/。"""
import json
import re
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests" / "e2e"))
from test_elder_page import chrome, pytestmark  # noqa: E402,F401
from line_bot import bot  # noqa: E402
from web_app import app  # noqa: E402

LANE = Path("/Volumes/X10 Pro/hackathon_華南2026/work/loops/web-statement")
SHOTS = (LANE if LANE.exists() else ROOT / "work" / "e2e") / "shots_3"
DOT = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")  # 1x1 PNG

CHECK = """<!doctype html><meta charset="utf-8"><body style="margin:0"><script>
const [W, H] = (location.hash.slice(1) || '390x844').split('x'), wait = ms => new Promise(r => setTimeout(r, ms));
const f = document.createElement('iframe'); Object.assign(f, {width: W, height: H, src: '/statement'}); f.style.border = 0;
document.body.append(f);
const pick = async (w, url, name) => {
  const b = await (await fetch(url)).blob(), dt = new w.DataTransfer();
  dt.items.add(new w.File([b], name, {type: 'image/png'}));
  const i = w.document.getElementById('file'); i.files = dt.files; i.dispatchEvent(new w.Event('change'));
};
f.onload = async () => {
  const w = f.contentWindow, d = w.document, out = {}, $ = id => d.getElementById(id);
  const settle = async () => { for (let i = 0; i < 100 && (d.getElementById('file').disabled || !$('status').textContent && $('result').hidden); i++) await wait(100); };
  out.before = d.body.innerText;
  await pick(w, '/dot.png', 'dot.png'); await wait(50); await settle();
  out.unknown = $('status').textContent; out.unknownHidden = $('result').hidden;
  await pick(w, '/case.png', 'case.png'); await wait(50); await settle();
  out.light = $('light').className; out.title = $('light').textContent;
  out.reasons = [...d.querySelectorAll('#reasons li')].map(li => li.textContent);
  out.rows = [...d.querySelectorAll('.trade')].map(r => r.textContent);
  out.bad = [...d.querySelectorAll('.got.bad')].length;
  const css = sel => { const e = d.querySelector(sel); return e && [w.getComputedStyle(e).color, w.getComputedStyle(e).fontWeight]; };
  out.low = css('.got.low'); out.sub = css('.trade small'); out.badc = css('.got.bad');
  out.frame = !!d.querySelector('header.nav > .wrap') && [...d.querySelectorAll('main > section')].map(s => !!s.querySelector(':scope > .wrap'));
  out.wide = d.documentElement.scrollWidth; out.text = d.body.innerText;
  out.small = [...d.querySelectorAll('.back, .call, .guard, button')].filter(e => e.offsetParent && e.getBoundingClientRect().height < 44).map(e => e.outerHTML.slice(0, 80));
  const pre = document.createElement('pre'); pre.id = 'e2e'; pre.textContent = JSON.stringify(out); document.body.append(pre);
};
</script>"""


@pytest.fixture(scope="module")
def site():
    tmp = Path(tempfile.mkdtemp())
    (tmp / "e2e.html").write_text(CHECK, encoding="utf-8")
    (tmp / "dot.png").write_bytes(DOT)
    with pytest.MonkeyPatch.context() as m:
        m.setenv("OFFLINE", "1")
        m.setitem(app.KINDS, ".png", "image/png")
        m.setitem(app.PAGES, "/e2e.html", tmp / "e2e.html")
        m.setitem(app.PAGES, "/dot.png", tmp / "dot.png")
        m.setitem(app.PAGES, "/case.png", ROOT / "demo" / "cases" / "fake_statement_01.png")
        m.setattr(app, "GAP", 0)  # 虛擬時間會跳過等待，伺服器用真的時鐘；限速另有單元測試
        m.setattr(bot.statement, "engine_ok", lambda: False)  # 假讀圖引擎：一律沒裝，桌機跑也一樣
        m.setattr(bot.statement, "read", lambda data, lines=False: None)
        s = ThreadingHTTPServer(("127.0.0.1", 0), bot.handler("s3cret", bot.Api(token="fake-token", base="http://127.0.0.1:9")))
        threading.Thread(target=s.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{s.server_address[1]}"
        s.shutdown()


@pytest.fixture(scope="module")
def got(site):
    dom = chrome("--dump-dom", "--window-size=600,900", "--virtual-time-budget=30000", site + "/e2e.html#390x844").stdout
    m = re.search(r'<pre id="e2e">(.*?)</pre>', dom, re.S)
    assert m, dom[-2000:]
    return json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">"))


def test_unknown_image_without_engine_says_so(got):
    assert "讀不了" in got["unknown"] and "165" in got["unknown"] and got["unknownHidden"]


def test_fake_statement_lights_red_with_the_bad_trade(got):
    assert "red" in got["light"] and got["title"].startswith("紅燈")
    assert got["reasons"][:2] == ["下面紅字那 1 筆，那天根本買不到", "另外 2 筆買進，剛好都買在當天最低價附近，太巧了"]
    assert sum("買在最低" in r for r in got["rows"]) == 2
    assert got["bad"] == 1 and any("2330 台積電" in r and "買不到" in r for r in got["rows"])


def test_low_rows_stand_out_from_plain_and_bad(got):
    assert got["low"] and got["low"][0] not in (got["sub"][0], got["badc"][0]) and int(got["low"][1]) >= 600


def test_page_uses_site_frame(got):
    assert got["frame"] and len(got["frame"]) >= 2 and all(got["frame"])


def test_result_points_to_huanan(got):
    assert "撥華南客服" in got["text"] and "華南網銀怎麼先幫你擋下來" in got["text"]


def test_fits_phone_and_buttons_big(got):
    assert got["wide"] <= 390 and got["small"] == []


def test_screen_has_no_banned_words(got):
    for t in (got["before"], got["text"]):
        assert not re.search(r"示範|模擬|乾跑|假資料|demo|測試模式|127\.0\.0\.1", t, re.I)


@pytest.mark.parametrize("w,h", [(390, 844), (390, 1500), (1280, 900)])
def test_screenshots(site, w, h):
    SHOTS.mkdir(parents=True, exist_ok=True)
    out = SHOTS / f"statement_result_{w}x{h}.png"
    chrome(f"--screenshot={out}", f"--window-size={max(w, 600)},{h}", "--virtual-time-budget=30000", f"{site}/e2e.html#{w}x{h}")
    assert out.stat().st_size > 5000
