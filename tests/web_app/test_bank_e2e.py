"""端對端：bot.py 開在隨機空埠、假 LINE API，無頭 Chrome 在 390 寬操作 /bank：
常轉的帳戶直接轉出；新帳戶 30 萬被擋、女兒那欄收到通知、按放行再自己確定才轉出；按先擋著要臨櫃。
另外 390 和 1280 寬各截一張擋下等女兒回覆的畫面，存 work/e2e/bank_*.png。"""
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
from web_app import app, bank  # noqa: E402

# #check 跑完整流程把結果寫進 <pre>；#WxH 只做到擋下等女兒回覆，給截圖用
CHECK = """<!doctype html><meta charset="utf-8"><body style="margin:0"><script>
const wait = ms => new Promise(r => setTimeout(r, ms));
const [mode, w, h] = location.hash.slice(1).split(/[x,]/);
const f = document.createElement('iframe'); Object.assign(f, {width: w || 390, height: h || 844, src: '/bank'}); f.style.border = 0;
document.body.append(f);
f.onload = async () => {
  const win = f.contentWindow, d = win.document, $ = id => d.getElementById(id);
  const until = async ok => { for (let i = 0; i < 80 && !ok(); i++) await wait(100); };
  const pay = async (to, amount, acct) => {
    if ($('go').textContent !== '轉出') $('go').click();  // 上一筆結束後先按再轉一筆
    d.querySelector(`input[value="${to}"]`).click();
    if (acct) $('acct').value = acct;
    $('amount').value = amount; const before = $('resSay').textContent;
    $('go').click(); await until(() => $('resSay').textContent && $('resSay').textContent !== before);
  };
  const press = async id => { const before = $('resSay').textContent; $(id).click(); await until(() => $('resSay').textContent !== before); };
  if (mode !== 'check') return pay('new', '300,000', '822-000123456');
  const out = {};
  await pay('008-000111222', '300000');
  const head = () => ($('resHead').hidden ? '' : $('resHead').textContent) + '|' + $('resSay').textContent;
  const after = () => ({amount: $('amount').value, go: $('go').hidden ? '' : $('go').textContent});
  out.known = head(); out.knownFam = $('msg').hidden; out.knownAfter = after();
  await pay('new', '300,000', '822-000123456');
  out.held = $('resHead').textContent; out.why = $('why').textContent; out.fam = $('famText').textContent; out.famShown = !$('msg').hidden;
  const r = $('h1') || d.querySelector('h1'), t = r.getBoundingClientRect(); out.h1 = [t.top, t.bottom];
  out.goHidden = $('go').hidden; out.hint = $('hint').hidden ? '' : $('hint').textContent;
  out.wide = d.documentElement.scrollWidth;
  out.small = [...d.querySelectorAll('button:not([hidden]), input, a')].filter(e => e.offsetParent && !e.closest('header.nav') && e.getBoundingClientRect().height < 44 && e.type !== 'radio')  // 共用導覽列是 web 線的
    .map(e => e.outerHTML.slice(0, 80));
  await press('release'); out.okShown = !$('ok').hidden; out.afterRelease = $('resSay').textContent; out.famSay = $('famSay').textContent;
  await press('ok'); out.done = head(); out.doneAfter = after(); out.whyAfter = $('why').textContent; out.goBack = !$('go').hidden;
  await pay('new', '300000', '822-000123456'); await press('stop'); out.stop = $('resSay').textContent; out.stopAfter = after();
  $('go').click(); out.reset = [$('res').hidden, $('go').textContent, $('msg').hidden];
  $('amount').value = 'abc'; $('go').click(); await until(() => $('err').textContent); out.bad = $('err').textContent;
  out.text = d.body.innerText.replace($('sim').innerText, '');
  // 女兒那塊是一則 LINE：泡泡、上面一行小幫手和時間、按鈕上面講明這兩顆在女兒手機上
  await pay('new', '300000', '822-000123456');
  out.bubble = $('famText').classList.contains('msg'); out.who = $('who').textContent; out.only = $('only').textContent;
  out.heldSay = $('resSay').textContent;
  const realFetch = win.fetch;
  win.fetch = () => Promise.reject(new TypeError('offline'));  // 女兒按放行時斷網：錯誤字在她那欄
  $('err').textContent = ''; $('release').click(); await until(() => $('famErr').textContent);
  out.famErr = $('famErr').textContent; out.leftErr = $('err').textContent;
  win.fetch = () => new Promise(() => {});  // 伺服器一直不回：10 秒後要有字、按鈕能再按
  $('go').hidden = false; $('go').textContent = '轉出'; $('amount').value = '3000'; $('go').click();
  await wait(9000); out.hang9 = $('err').textContent; await wait(2000);
  out.hang = $('err').textContent; out.hangBtn = $('go').disabled;
  win.fetch = realFetch;
  const pre = document.createElement('pre'); pre.id = 'e2e'; pre.textContent = JSON.stringify(out); document.body.append(pre);
};
</script>"""


@pytest.fixture(scope="module")
def site():
    page = Path(tempfile.mkdtemp()) / "bank_e2e.html"
    page.write_text(CHECK, encoding="utf-8")
    with pytest.MonkeyPatch.context() as m:
        m.setitem(app.PAGES, "/bank_e2e.html", page)
        m.setattr(bank, "holds", {})
        m.setattr(app, "GAP", 0)  # 虛擬時間會跳過等待，伺服器用真的時鐘；限速另有單元測試
        api = bot.Api(token="fake-token", base="http://127.0.0.1:9")  # 假 LINE API：推了會連不上，這頁本來就不該推
        s = ThreadingHTTPServer(("127.0.0.1", 0), bot.handler("s3cret", api))
        threading.Thread(target=s.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{s.server_address[1]}"
        s.shutdown()


@pytest.fixture(scope="module")
def got(site):
    dom = chrome("--dump-dom", "--window-size=600,1000", "--virtual-time-budget=60000", site + "/bank_e2e.html#check").stdout
    m = re.search(r'<pre id="e2e">(.*?)</pre>', dom, re.S)
    assert m, dom[-2000:]
    return json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">"))


AGAIN = {"amount": "", "go": "再轉一筆"}  # 一筆結束：金額清空，轉出鈕換成再轉一筆


def test_known_payee_goes_straight_through(got):
    assert got["known"].startswith("|已轉出 30 萬元到尾號 1222") and got["knownFam"] is True  # 只寫一句，不重複已轉出
    assert got["knownAfter"] == AGAIN


def test_new_payee_held_family_releases_owner_confirms(got):
    assert got["held"] == "紅燈　這筆先等一下" and "第一次" in got["why"]
    assert got["famShown"] and "30 萬元" in got["fam"] and "3456" in got["fam"]
    assert got["okShown"] and "再按一次" in got["afterRelease"] and "放行" in got["famSay"]
    assert got["done"] == "|已轉出 30 萬元到尾號 3456 的帳戶。"
    assert got["whyAfter"] == "" and got["doneAfter"] == AGAIN  # 轉出後不再列擋下的原因，不露 0 元和轉出鈕


def test_held_hides_send_and_points_to_family(got):
    assert got["goHidden"] and "往下看" in got["hint"]  # 390 寬女兒那欄在下面，要講


def test_family_stop_sends_to_counter(got):
    assert "臨櫃" in got["stop"] and got["stopAfter"] == AGAIN  # 擋著了就不留 30 萬和轉出鈕，免得和臨櫃那句打架
    assert got["reset"] == [True, "轉出", True]  # 按再轉一筆回到空白的轉帳畫面


def test_held_heading_not_cut_by_top_bar(got):
    top, bottom = got["h1"]
    assert top >= 56 or bottom <= 0  # 390 寬擋下捲動後，大標不能半截壓在頂端列（共用導覽列手機 56 高）底下


def test_bad_amount_says_so(got):
    assert "金額" in got["bad"]


def test_fits_phone_and_buttons_big_enough(got):
    assert got["wide"] <= 390 and got["small"] == []


def test_screen_has_no_banned_words_outside_sim_note(got):
    assert not re.search(r"示範|模擬|乾跑|假資料|demo|測試模式|127\.0\.0\.1", got["text"], re.I)


@pytest.mark.parametrize("w,h", [(390, 844), (1280, 900)])
def test_screenshots_of_held_transfer(site, w, h):
    SHOTS.mkdir(parents=True, exist_ok=True)
    out = SHOTS / f"bank_{w}.png"
    chrome(f"--screenshot={out}", "--hide-scrollbars", f"--window-size={max(w, 600)},{h}", "--virtual-time-budget=8000",
           f"{site}/bank_e2e.html#shot,{w}x{h}")
    assert out.stat().st_size > 5000


def test_family_side_is_a_line_message_on_her_phone(got):
    assert got["bubble"] and got["who"].startswith("防詐小幫手")
    assert "女兒的手機" in got["only"]  # 本人不會以為放行要自己按
    assert got["heldSay"].startswith("已通知女兒，等她回覆") and "放行" not in got["heldSay"]


def test_family_error_shows_in_her_column(got):
    assert "連不上" in got["famErr"] and got["leftErr"] == ""


def test_server_hang_times_out_in_10_seconds(got):
    assert got["hang9"] == "" and "165" in got["hang"] and got["hangBtn"] is False
