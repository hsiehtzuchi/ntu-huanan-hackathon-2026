"""端對端：bot.py 開在隨機空埠，無頭 Chrome 390 寬開首頁和問小幫手，真的大腦、OFFLINE=1 不連 AWS，讀圖和照片檢查換假的。
量不橫捲、按鈕至少 44 高、問到有出處的答案、詐騙句亮燈、傳圖出結果卡、首頁的字和圖帶到 /ask。截圖存 work/e2e/web_*.png。"""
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
from web_app import app, photo  # noqa: E402
from test_web_image import CHECKED  # noqa: E402
from test_web_statement import RED  # noqa: E402

CHECK = """<!doctype html><meta charset="utf-8"><body><script>
const wait = ms => new Promise(r => setTimeout(r, ms));
const frame = src => { const f = document.createElement('iframe'); f.width = 390; f.height = 844; f.src = src; document.body.append(f); return f; };
const loaded = f => new Promise(r => { f.onload = () => r(f.contentWindow); });  // 下一次載入完（首頁送出後換到 /ask 也算）
const load = src => { const f = frame(src); return loaded(f); };
const small = (d, sel) => [...d.querySelectorAll(sel)].filter(e => e.getBoundingClientRect().height < 44).map(e => e.outerHTML.slice(0, 80));  // 按不到的列出來
const pickFile = (w, input, bytes) => {  // 像使用者按加號選了一張圖
  const dt = new w.DataTransfer(); dt.items.add(new w.File([bytes], 'a.png', {type: 'image/png'}));
  input.files = dt.files; input.dispatchEvent(new w.Event('change'));
};
// 無頭 Chrome 的虛擬時間不一定等頁面裡的請求：每圈打一次本機請求，讓真實時間走一點，等的東西才做得完
const tick = () => fetch('/kit/site.css', {cache: 'no-store'}).catch(() => 0);
const until = async (ok, n = 100) => { for (let i = 0; i < n && !ok(); i++) { await tick(); await wait(100); } };
const labels = d => [...d.querySelectorAll('#quick > *')].map(b => b.textContent);
const out = {step: 'start'}, dump = () => { if (document.getElementById('e2e')) return;
  const pre = document.createElement('pre'); pre.id = 'e2e'; pre.textContent = JSON.stringify(out); document.body.append(pre); };
setTimeout(dump, 55000);  // 卡住也把走到哪一步吐出來
(async () => {
  // 首頁
  const hf = frame('/'), h = await loaded(hf), hd = h.document;
  await wait(300);
  out.homeWide = hd.documentElement.scrollWidth; out.homeText = hd.body.innerText;
  const add = hd.querySelector('.hero .btn--primary');
  out.add = add.getAttribute('href'); out.addTop = add.getBoundingClientRect().bottom <= h.innerHeight;
  out.qr = hd.querySelectorAll('.qr img').length; out.homeSmall = small(hd, 'main a, footer a, #hplus, #hsend, #hq');
  out.askHref = hd.querySelector('.hero a[href="/ask"]').getAttribute('href');
  out.tools = [...hd.querySelectorAll('.tool a.tool__go')].map(a => a.getAttribute('href'));  // 四件事一屏一件，每屏一顆按鈕
  out.homeFx = hd.querySelectorAll('[data-s3d-mount][aria-hidden="true"]').length;  // 首頁改成捲動 3D 故事，盾牌只留在 /ask
  out.homeFake = hd.querySelectorAll('.hero .chat-frame, .hero .msg').length;  // 下面工具卡的燈號樣子不算
  out.homePlaceholder = hd.getElementById('hq').placeholder;
  out.homeTyping = 0; hd.addEventListener('helper:typing', () => out.homeTyping++);
  hd.getElementById('hq').value = '被騙了怎麼辦'; hd.getElementById('hq').dispatchEvent(new h.Event('input'));
  // 首頁打字送出：換到 /ask，那邊接著問
  const next = loaded(hf); hd.getElementById('hf').requestSubmit();
  const c = await next, cd = c.document;
  await until(() => cd.querySelector('.msg.bot:not(.wait)'));
  out.carryPath = c.location.pathname; out.carryMe = (cd.querySelector('.msg.me') || {}).textContent;
  const cb = cd.querySelector('.msg.bot') || {};
  out.carryBot = cb.textContent || ''; out.carrySrc = cb.querySelectorAll ? cb.querySelectorAll('.src a, a[href^="tel:"]').length : 0;  // 求救那則和 LINE 一樣是撥號卡，不是來源
  out.carryQuick = labels(cd); out.carryLeft = cd.defaultView.sessionStorage.getItem('helper:q');
  out.step = 'home image';
  // 首頁按加號：圖不在首頁讀也不存，直接到 /ask 請使用者按鍵選圖
  const g = frame('/'), gw = await loaded(g); let iw = null; loaded(g).then(w => { iw = w; });
  out.homeFileInputs = gw.document.querySelectorAll('input[type=file]').length;
  await wait(200); gw.document.getElementById('hplus').click();
  out.step = 'plus'; await until(() => iw); const id = iw.document; out.step = 'carried';
  await until(() => id.querySelector('.msg.bot'));
  out.imgCarryPath = iw.location.pathname + iw.location.search;
  out.imgCarryBot = (id.querySelector('.msg.bot') || {}).textContent || ''; out.imgCarryQuick = labels(id);
  out.imgOpened = 0; id.getElementById('file').click = () => out.imgOpened++;  // 無頭 Chrome 開不了選檔視窗，記下有叫就好
  [...id.querySelectorAll('#quick button')].find(b => b.textContent === '看對帳單或轉帳截圖').click();
  pickFile(iw, id.getElementById('file'), new Uint8Array([137, 80, 78, 71, 1]));
  await until(() => id.querySelector('.msg.result'));
  out.imgCarryPic = id.querySelectorAll('.msg.me.pic img').length;
  out.imgCarry = (id.querySelector('.msg.result .light') || {}).textContent || '';
  out.imgStored = iw.sessionStorage.length + iw.localStorage.length + gw.sessionStorage.length + gw.localStorage.length;
  out.step = 'ask';
  // /ask：開場三顆鍵、問一句詐騙、傳圖
  const w = await load('/ask'), d = w.document, last = () => [...d.querySelectorAll('.msg.bot')].pop();
  out.events = []; out.typing = 0;
  d.addEventListener('helper:light', e => out.events.push(e.detail.light));
  d.addEventListener('helper:typing', () => out.typing++);
  out.openQuick = labels(d); out.askFx = d.querySelectorAll('[data-fx="shield"][aria-hidden="true"]').length;
  out.openText = d.querySelector('.opening').textContent;
  d.querySelector('#quick button').click(); out.prompt = d.getElementById('q').value;
  d.getElementById('q').value = '老師說到 web.hanlve-touzi.tw 開戶就能穩賺';  // 165 涉詐網址，LINE 判紅燈
  d.getElementById('q').dispatchEvent(new w.Event('input'));
  d.getElementById('send').click();
  await until(() => d.querySelectorAll('.msg.bot').length >= 1);
  out.light = (last().querySelector('.light') || {}).className || '';
  pickFile(w, d.getElementById('file'), new Uint8Array([137, 80, 78, 71, 2]));
  await until(() => d.querySelector('.msg.result'));
  const r = d.querySelector('.msg.result');
  out.pics = d.querySelectorAll('.msg.me.pic img').length;
  out.resultKind = r.dataset.kind; out.resultLight = r.querySelector('.light').textContent;
  out.resultTrades = r.querySelectorAll('.trades li').length;
  out.step = 'retake';
  // 看不出是對帳單：請重拍，按這是人物照片改查照片
  pickFile(w, d.getElementById('file'), new TextEncoder().encode('RETAKE'));
  await until(() => d.querySelectorAll('.msg.result').length >= 2);
  out.retake = [...d.querySelectorAll('.msg.result')].pop().textContent; out.retakeQuick = labels(d);
  [...d.querySelectorAll('#quick button')].find(b => b.textContent === '這是人物照片').click();
  await until(() => d.querySelectorAll('.msg.result').length >= 3);
  const ph = [...d.querySelectorAll('.msg.result')].pop();
  out.photoKind = ph.dataset.kind; out.photoLight = (ph.querySelector('.light') || {}).textContent || '';
  out.askWide = d.documentElement.scrollWidth; out.askText = d.body.innerText;
  out.askSmall = small(d, '#quick button, #quick a, #send, #q, #plus');
  const f = d.getElementById('f').getBoundingClientRect(), q = d.getElementById('q').getBoundingClientRect(), p = d.getElementById('plus').getBoundingClientRect();
  out.form = getComputedStyle(d.getElementById('f')).display; out.formW = f.width; out.inputW = q.width;
  out.plusLeft = p.left - f.left; out.plusBeforeInput = p.right <= q.left;
  out.sendW = d.getElementById('send').getBoundingClientRect().width; out.plusW = p.width;
  out.formBottom = w.innerHeight - f.bottom; out.pageScroll = d.scrollingElement.scrollTop;
  out.via = d.querySelectorAll('.via').length;
  out.step = 'busy';
  // 一次只送一個請求：送出中的請求先卡住，連點、交錯按都不能多送（評審 r_webA 第 3 件）
  const bw = await load('/ask'), bd = bw.document, real = bw.fetch.bind(bw), sent = [], holds = [];
  bw.fetch = (u, o) => { sent.push(String(u)); return new Promise(r => holds.push(() => r(real(u, o)))); };
  const release = () => holds.splice(0).forEach(go => go()), btns = () => [...bd.querySelectorAll('#quick button')];
  pickFile(bw, bd.getElementById('file'), new TextEncoder().encode('RETAKE'));  // 先弄出這是人物照片那顆鍵
  release(); await until(() => labels(bd).includes('這是人物照片'));
  sent.length = 0;
  bd.getElementById('q').value = '小幫手怎麼用'; bd.getElementById('send').click();  // 文字請求在跑；這句的回覆帶文字快速鍵
  out.busyQuickOff = btns().length > 0 && btns().every(b => b.disabled);
  out.busySendOff = bd.getElementById('send').disabled && bd.getElementById('plus').disabled;
  const again = btns().find(b => b.textContent === '這是人物照片'); again.click(); again.click();  // 交錯：再按圖片重查
  bw.image(new bw.File([new Uint8Array([1])], 'a.png', {type: 'image/png'}), 'photo', true);  // 繞過按鈕直接叫也擋
  bw.ask('再問一句'); bd.getElementById('f').requestSubmit();
  out.interleaveSent = sent.slice();
  out.step = 'busy release'; release(); await until(() => btns().length && !bd.getElementById('send').disabled);
  out.step = 'busy rapid'; out.afterOn = btns().every(b => !b.disabled);
  sent.length = 0;
  const one = btns()[0]; out.rapidKey = one.textContent; one.click(); one.click(); one.click();  // 文字快速鍵連點三下
  out.rapidSent = sent.slice(); release();
  await until(() => !bd.getElementById('send').disabled);
  out.step = 'done'; dump();
})();
</script>"""


def fake_judge(data):  # 不連 AWS：RETAKE 開頭的當看不出來，其他當一張紅燈對帳單
    return {"light": "unclear"} if data.startswith(b"RETAKE") else RED


def fake_photo(data):
    return CHECKED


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
        m.setattr(app, "GAP", 0)  # 一頁連問好幾句，限速另有單元測試
        m.setattr(bot, "judge_image", fake_judge)
        m.setattr(photo, "result", fake_photo)
        m.setitem(app.PAGES, "/e2e.html", page)
        m.setitem(app.PAGES, "/frame.html", frame)
        s = ThreadingHTTPServer(("127.0.0.1", 0), bot.handler("s3cret", bot.Api(token="fake-token", base="http://127.0.0.1:9")))
        threading.Thread(target=s.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{s.server_address[1]}"
        s.shutdown()


@pytest.fixture(scope="module")
def got(site):
    dom = chrome("--dump-dom", "--window-size=1000,1800", "--virtual-time-budget=60000", site + "/e2e.html").stdout
    m = re.search(r'<pre id="e2e">(.*?)</pre>', dom, re.S)
    assert m, dom[-2000:]
    return json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">"))


def test_home_fits_phone_and_leads_to_line_and_ask(got):
    assert got["homeWide"] <= 390 and got["addTop"] and got["qr"] == 0  # 12/04 取消 LINE，首頁不放加好友條碼
    assert got["add"] == "/ask" and got["askHref"] == "/ask"
    assert got["homeSmall"] == []
    assert got["tools"] == ["/check", "/statement", "/photo", "/bank"]  # 四條頁面線都併進來了，不再寫下一版開放


def test_home_has_real_input_not_a_fake_chat(got):
    assert got["homeFake"] == 0 and got["homeFx"] == 1 and got["homeTyping"] >= 1
    assert got["homePlaceholder"] == "貼上可疑訊息或網址"


def test_home_text_carries_over_to_ask(got):
    assert got["carryPath"] == "/ask" and got["carryMe"] == "被騙了怎麼辦" and got["carryLeft"] is None
    assert "165" in got["carryBot"] and got["carrySrc"] >= 1


def test_home_image_carries_over_to_ask(got):
    """評審 r_webA 第 1、4 件：首頁沒有選檔也不讀圖，按加號到 /ask 再按鍵選圖，圖不放任何瀏覽器儲存"""
    assert got["homeFileInputs"] == 0 and got["imgCarryPath"] == "/ask" and "選一張" in got["imgCarryBot"]
    assert got["imgCarryQuick"] == ["看對帳單或轉帳截圖", "查網友傳來的照片"] and got["imgOpened"] == 1
    assert got["imgCarryPic"] == 1 and got["imgCarry"].startswith("紅燈") and got["imgStored"] == 0


def test_pages_never_put_images_in_browser_storage():
    """評審 r_webA 第 1 件：IndexedDB、localStorage 都不用；sessionStorage 只放首頁帶過去的那句字"""
    for name in ("home.html", "ask.html"):
        js = (ROOT / "src" / "web_app" / "static" / name).read_text(encoding="utf-8")
        js = "\n".join(line.split("//")[0] for line in js.splitlines())  # 註解裡講到的不算
        assert not re.search(r"indexedDB|localStorage|caches\.|arrayBuffer", js), name
        assert set(re.findall(r"sessionStorage\.\w+\(([^,)]*)", js)) <= {"'helper:q'"}, name


def test_home_form_never_puts_text_in_url():
    """Codex 審 f495177 第 1 件：沒跑 JS 時表單原生 GET 送出，有名字的欄位會變成 /ask?q=字，進網址和伺服器紀錄"""
    html = (ROOT / "src" / "web_app" / "static" / "home.html").read_text(encoding="utf-8")
    form = re.search(r'<form id="hf".*?</form>', html, re.S).group(0)
    form = re.sub(r"<!--.*?-->", "", form, flags=re.S)
    assert re.search(r'action="/ask"', form) and not re.search(r"\sname=", form), form


def test_ask_sends_one_request_at_a_time(got):
    """評審 r_webA 第 3 件：請求中快速鍵、送出、加號全停用；交錯按圖片重查、直接叫 ask 和 image、連點都只送一次"""
    assert got["busyQuickOff"] and got["busySendOff"] and got["afterOn"]
    assert got["interleaveSent"] == ["/api/ask"]
    assert got["rapidKey"] and got["rapidSent"] == ["/api/ask"]


def test_ask_opening_has_three_quick_keys(got):
    assert got["openQuick"] == ["查一則訊息或網址", "看對帳單或轉帳截圖", "查網友傳來的照片"]
    assert all(k in got["openText"] for k in ("訊息", "對帳單", "照片")) and got["askFx"] == 1
    assert got["prompt"].startswith("幫我看這則訊息")


def test_ask_answers_scam_and_sends_light_events(got):
    assert "red" in got["light"] and got["typing"] >= 1
    assert got["events"][:2] == ["red", "red"]  # 問句判紅燈、對帳單判紅燈，各派一次 helper:light


def test_ask_image_shows_thumbnail_and_result_card(got):
    assert got["pics"] >= 1 and got["resultKind"] == "statement" and got["resultLight"].startswith("紅燈")
    assert got["resultTrades"] >= 1


def test_ask_unclear_image_asks_retake_then_photo_check(got):
    assert "重拍" in got["retake"] and "這是人物照片" in got["retakeQuick"]
    assert got["photoKind"] == "photo" and got["photoLight"].startswith("黃燈")
    assert got["events"][2:] == [None, "yellow"]


def test_ask_fits_phone(got):
    assert got["askWide"] <= 390 and got["askSmall"] == [] and got["pageScroll"] == 0


def test_ask_input_row_is_one_flex_row_using_the_width(got):
    """評審 1：輸入列是一條：加號在最左，輸入框吃掉剩下的寬，整條貼在畫面底部。"""
    assert got["form"] == "flex" and got["plusBeforeInput"]
    assert 4 <= got["plusLeft"] <= 16  # 加號不貼邊、焦點框不被切
    assert got["inputW"] > got["formW"] - got["sendW"] - got["plusW"] - 48
    assert 0 <= got["formBottom"] <= 90  # 底下只留一行提醒


def test_ask_replies_have_no_engineer_footnote(got):
    """評審 1：每則回覆下面的本機固定轉客服沒送模型這類字，長輩看不懂，拿掉。"""
    assert got["via"] == 0


def test_screens_have_no_banned_words(got):
    for t in (got["homeText"], got["askText"]):
        assert not re.search(r"示範|模擬|乾跑|假資料|demo|測試模式|127\.0\.0\.1", t, re.I)


@pytest.mark.parametrize("path,size", [("/", "390,844"), ("/ask", "390,844"), ("/", "1280,900"), ("/ask", "1280,900")])
def test_screenshots(site, path, size):
    SHOTS.mkdir(parents=True, exist_ok=True)
    out = SHOTS / f"web_{path.strip('/') or 'home'}_{size.split(',')[0]}.png"
    w, h = size.split(",")
    chrome(f"--screenshot={out}", f"--window-size={max(int(w), 600)},{h}", f"{site}/frame.html?{path}#{w}x{h}")
    assert out.stat().st_size > 5000


@pytest.mark.parametrize("path,size", [("/", "390,844"), ("/ask", "1280,900")])  # 問小幫手的盾牌只在 1200 寬以上的側欄
def test_home_and_ask_load_the_3d_shield(site, path, size):
    # 只驗接上：掛載點從 data-fx-shield 改回 data-fx，shield.js 載進來、mount() 把宿主設成 position: relative。
    # 畫出 canvas 或 SVG 要等看得見的通知，無頭 Chrome 虛擬時間下時有時無，那段在 test_shield_e2e 的測試頁驗
    dom = chrome("--dump-dom", f"--window-size={size}", "--virtual-time-budget=15000", site + path).stdout
    if path == "/":  # 首頁改成 fx/scroll3d.js：掛載點在、引擎跑過（html 上有 data-s3d 狀態）；鏡頭和退路在 test_scroll3d_e2e 驗
        assert re.search(r'<div class="s3d-stage" data-s3d-mount="" aria-hidden="true"', dom) and re.search(r'<html[^>]*data-s3d="', dom), dom[:1500]
        return
    host = re.search(r'<div class="fx fx--(?:home|ask)"[^>]*>', dom)
    assert host and 'data-fx="shield"' in host.group(0) and "position: relative" in host.group(0), (host and host.group(0)) or dom[-2000:]
