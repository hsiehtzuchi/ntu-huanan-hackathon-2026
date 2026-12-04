"""端對端：bot.py 開在隨機空埠，無頭 Chrome 390 寬開 /check，按範例、自己貼字送出，拿到燈號和撥號鍵。
OFFLINE=1、假 LINE API；這頁本來就不叫 Bedrock、不讀圖。截圖存 work/e2e/web_check_*.png。"""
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
from test_elder_page import SHOTS, chrome, pytestmark  # noqa: E402,F401
from line_bot import bot  # noqa: E402
from web_app import app  # noqa: E402

CHECK = """<!doctype html><meta charset="utf-8"><body><script>
const wait = ms => new Promise(r => setTimeout(r, ms));
const load = src => new Promise(r => { const f = document.createElement('iframe'); f.width = 390; f.height = 844;
  f.src = src; f.onload = () => r(f.contentWindow); document.body.append(f); });
(async () => {
  const out = {}, w = await load('/check'), d = w.document;
  const light = async () => { for (let i = 0; i < 80 && !d.querySelector('#out .light'); i++) await wait(100);
    return d.querySelector('#out .light'); };
  const ex = d.querySelectorAll('.ex button');
  ex[0].click(); out.firstMsg = d.getElementById('msg').value;
  d.getElementById('msg').value = '明天中午一起吃飯嗎'; d.getElementById('go').click();  // 連按：第一則還沒回來時不准蓋掉
  out.first = (await light()).className; out.firstCalls = [...d.querySelectorAll('#out a.go')].map(a => a.getAttribute('href'));
  out.firstSrc = [...d.querySelectorAll('#out .src a')].map(a => a.href);
  d.getElementById('out').replaceChildren();
  d.getElementById('msg').value = '明天中午一起吃飯嗎';
  d.getElementById('msg').dispatchEvent(new Event('input'));
  out.staleHidden = d.getElementById('out').hidden;  // 改了字，上一則的燈號要收起來
  d.getElementById('go').click();
  out.second = (await light()).className; out.secondText = d.getElementById('out').innerText;
  out.gap = Math.round(d.getElementById('out').getBoundingClientRect().top - d.getElementById('f').getBoundingClientRect().bottom);
  out.card = d.getElementById('out').className; out.formShown = d.getElementById('f').getBoundingClientRect().bottom > 0;
  d.getElementById('out').replaceChildren();
  d.getElementById('msg').value = '我是台北地檢署檢察官，你的帳戶涉及洗錢，請把存款轉到監管帳戶配合調查';
  d.getElementById('go').click();
  out.sos = (await light()).className; out.sosSteps = [...d.querySelectorAll('#out ol li')].map(e => e.textContent);
  out.sosText = d.getElementById('out').innerText;
  const li = d.querySelectorAll('#out ol li');  // 三步一般字重，只粗動作詞
  out.stepWeight = li.length ? w.getComputedStyle(li[0]).fontWeight : '';
  out.bold = [...d.querySelectorAll('#out ol strong')].map(e => e.textContent);
  out.wide = d.documentElement.scrollWidth; out.text = d.body.innerText;
  out.small = [...d.querySelectorAll('button, a, summary, textarea')].filter(e => !e.closest('header.nav') && e.getBoundingClientRect().height < 44)  // 共用導覽列另由 test_site_kit 和設計檢查管
    .map(e => e.outerHTML.slice(0, 80));
  // 連線卡住：fetch 永遠不回（照樣理會中止訊號），10 秒內要出錯誤卡、按鍵能再按
  const h = await load('/check'), hd = h.document;
  h.fetch = (u, o) => new Promise((_, no) => o.signal && o.signal.addEventListener('abort', () => no(o.signal.reason)));
  hd.getElementById('msg').value = '明天中午一起吃飯嗎'; hd.getElementById('go').click();
  for (let i = 0; i < 120 && !hd.querySelector('#out .err'); i++) await wait(100);
  out.hangErr = (hd.querySelector('#out .err') || {}).textContent || '';
  out.hangCall = [...hd.querySelectorAll('#out a.go')].map(a => a.getAttribute('href'));
  out.hangGo = [hd.getElementById('go').disabled, hd.getElementById('go').textContent];
  const pre = document.createElement('pre'); pre.id = 'e2e'; pre.textContent = JSON.stringify(out); document.body.append(pre);
})();
</script>"""


@pytest.fixture(scope="module")
def site():
    page = Path(tempfile.mkdtemp()) / "e2e.html"
    page.write_text(CHECK, encoding="utf-8")
    frame = page.with_name("frame.html")  # 桌機 Chrome 視窗最窄約 500，截 390 寬要套一層一樣寬的 iframe
    frame.write_text('<!doctype html><body style="margin:0"><script>const [w, h] = location.hash.slice(1).split("x"), f = '
                     'document.createElement("iframe"); Object.assign(f, {width: w, height: h, src: location.search.slice(1)}); '
                     'f.style.border = 0; document.body.append(f)</script>', encoding="utf-8")
    with pytest.MonkeyPatch.context() as m:
        m.setenv("OFFLINE", "1")
        m.setitem(app.PAGES, "/e2e.html", page)
        m.setitem(app.PAGES, "/frame.html", frame)
        s = ThreadingHTTPServer(("127.0.0.1", 0), bot.handler("s3cret", bot.Api(token="fake-token", base="http://127.0.0.1:9")))
        threading.Thread(target=s.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{s.server_address[1]}"
        s.shutdown()


@pytest.fixture(scope="module")
def got(site):
    dom = chrome("--dump-dom", "--window-size=1000,1800", "--virtual-time-budget=40000", site + "/e2e.html").stdout
    m = re.search(r'<pre id="e2e">(.*?)</pre>', dom, re.S)
    assert m, dom[-2000:]
    return json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">"))


def test_example_url_lights_red_with_calls_and_sources(got):
    assert "red" in got["first"] and "hanlve" in got["firstMsg"]
    assert got["firstCalls"][:2] == ["tel:165", "tel:0221810101"]
    assert any("data.gov.tw" in u for u in got["firstSrc"])


def test_typed_plain_text_says_not_found_without_green(got):
    assert got["staleHidden"] is True
    assert "none" in got["second"] and "沒中不代表安全" in got["secondText"]
    assert "綠燈" not in got["secondText"]


def test_fits_phone_and_buttons_big_enough(got):
    assert got["wide"] <= 390 and got["small"] == []
    assert not re.search(r"示範|模擬|乾跑|假資料|demo|測試模式|127\\.0\\.0\\.1", got["text"], re.I)


@pytest.mark.parametrize("size", ["390,844", "1280,900"])
def test_screenshots(site, size):
    SHOTS.mkdir(parents=True, exist_ok=True)
    w, h = size.split(",")
    out = SHOTS / f"web_check_{w}.png"
    chrome(f"--screenshot={out}", f"--window-size={max(int(w), 600)},{h}", f"{site}/frame.html?/check#{w}x{h}")
    assert out.stat().st_size > 5000


def test_sos_shows_three_numbered_steps_after_the_trick(got):
    assert "sos" in got["sos"] and len(got["sosSteps"]) == 3 and "止付" in got["sosSteps"][1]
    assert got["sosText"].index("假檢警") < got["sosText"].index(got["sosSteps"][0])
    assert "你說的情況" not in got["sosText"]


def test_result_sits_right_under_form_in_white_card(got):
    assert 0 <= got["gap"] <= 24 and "pad" in got["card"] and got["formShown"]  # 第 2 輪結果另開一屏，盲測 4 比 0 輸


def test_hung_request_times_out_to_error_card_and_button_comes_back(got):
    assert "太久" in got["hangErr"] and "165" in got["hangErr"] and got["hangCall"] == ["tel:165"]
    assert got["hangGo"] == [False, "檢查訊息"]  # 第 3 輪卡住 20 秒還是檢查中、不能重按


def test_sos_steps_plain_weight_only_actions_bold(got):
    assert got["stepWeight"] == "400" and {"撥 165", "止付", "報案"} <= set(got["bold"])
