"""端對端：乾跑的 src/line_bot/bot.py 開在隨機空埠，無頭 Chrome 斷網點完 demo/web/line_group.html 的 Demo 一條線。

外層 e2e.html 由測試多掛在同一支伺服器上，同源才讀得到 iframe 裡的畫面；頁面每一步 POST /demo，走機器人同一支 handle 和 bank。
斷言：群組亮紅燈、女兒那欄 4 則通知含被踢出群組、2 張各 2 顆按鈕的卡、外人看不到放行鈕、畫面寫模擬畫面、390 寬不橫捲。截圖存 work/e2e/。
"""
import json
import re
import sys
import threading
from http.server import ThreadingHTTPServer

import pytest

from test_elder_page import ROOT, SHOTS, chrome, pytestmark  # noqa: F401  共用 Chrome 設定和沒有 Chrome 就跳過

sys.path.insert(0, str(ROOT / "src"))
from line_bot import bot  # noqa: E402

OFFLINE = "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"
PAGE = ROOT / "demo" / "web" / "line_group.html"

CHECK = """<!doctype html><meta charset="utf-8"><body>
<script>
const wait = ms => new Promise(r => setTimeout(r, ms));
const load = (w, h, src = 'line_group.html') => new Promise(r => { const f = document.createElement('iframe');
  Object.assign(f, {width: w, height: h, src}); f.onload = async () => { await wait(80); r(f.contentWindow); };
  document.body.append(f); });
(async () => {
  const out = {}, n = await load(390, 844);
  out.narrow = {wide: n.document.documentElement.scrollWidth, view: n.innerWidth};
  out.sizes = {};
  for (const [sw, sh] of [[1440, 900], [1366, 768], [1280, 800]]) {  // 筆電和投影機常見的大小，兩支手機都要在一屏裡
    const v = await load(sw, sh), vd = v.document;
    out.sizes[`${sw}x${sh}`] = {h: sh, wide: vd.documentElement.scrollWidth, view: v.innerWidth,
      bottom: [...vd.querySelectorAll('.phone')].map(p => Math.round(p.getBoundingClientRect().bottom)),
      stepsBottom: Math.round(vd.getElementById('steps').getBoundingClientRect().bottom)};
    v.frameElement.remove();
  }
  const w = await load(1920, 1080), d = w.document;  // 投影機的大小
  const step = async s => { d.querySelector(`[data-step="${s}"]`).click(); await w.lineQueue(); };
  const bots = box => [...d.querySelectorAll(`#${box} .bot`)].map(b => ({red: b.classList.contains('red'),
    text: b.querySelector('.body').textContent, buttons: [...b.querySelectorAll('.act')].map(a => a.textContent)}));
  out.tag = d.querySelector('.tag').textContent;
  out.modeOff = d.getElementById('modeOff')?.hidden ?? null; out.disabledSteps = [...d.querySelectorAll('#steps [data-step]')].filter(b => b.disabled).map(b => b.dataset.step);
  out.headH = Math.round(d.querySelector('header').getBoundingClientRect().height);
  await step('join'); out.join = bots('group');
  await step('site'); await step('statement');
  out.img = [...d.querySelectorAll('#group img')].map(i => [i.getAttribute('width'), i.getAttribute('height'), Math.round(i.getBoundingClientRect().width / i.getBoundingClientRect().height * 100)]);
  out.red = bots('group').filter(b => b.red).map(b => b.text);
  out.checkLink = [...d.querySelectorAll('#group a.act')].map(a => a.getAttribute('href')).find(h => h.startsWith('/check/'));
  out.checkStatus = out.checkLink ? (await fetch(out.checkLink)).status : 0;
  const notify = [...d.querySelectorAll('#group .act')].find(b => b.textContent === '通知家人');
  for (let i = 0; i < 5; i++) { notify.click(); await w.lineQueue(); }  // 有人狂按，女兒只收一則
  const cw = await load(390, 844, out.checkLink), cb = cw.document.querySelector('form button');
  cb.click(); out.checkBusy = {disabled: cb.disabled, busy: cb.getAttribute('aria-busy')};  // 按下去馬上看得出送出中
  cw.frameElement.remove();
  await step('transfer');
  await load(1920, 1080);  // 台上中途多開一個分頁，不能清掉這一次
  await step('kick'); out.kickSys = [...d.querySelectorAll('#group .sys')].pop().textContent;
  await step('off');
  out.family = bots('family');
  out.groupButtons = [...d.querySelectorAll('#group .act')].map(a => a.textContent);
  out.bank = [...d.querySelectorAll('#bank .bank')].map(p => p.textContent);
  out.bankInGroup = d.querySelectorAll('#group .bank').length;
  out.phoneBottom = [...d.querySelectorAll('.phone')].map(p => Math.round(p.getBoundingClientRect().bottom));
  const stop = [...d.querySelectorAll('#family .act')].filter(b => b.textContent === '先擋著').pop();
  stop.click(); await w.lineQueue(); out.afterStop = bots('family').pop().text;
  out.familyBefore = d.querySelectorAll('#family > *').length;
  await step('private');  // 第 7 步：阿嬤一對一問小幫手，照畫面順序按快速回覆
  out.privAsk = bots('private').map(b => b.text);
  const tap = async label => { [...d.querySelectorAll('#private .quick button')].find(b => b.textContent === label).click(); await w.lineQueue(); };
  out.quick = [...d.querySelectorAll('#private .quick > *')].map(x => x.textContent);
  await tap('已經給了'); await tap('匯款轉帳');
  const pc = d.getElementById('private'), sm = [...pc.querySelectorAll('.bot')].find(b => b.textContent.includes('1. 馬上撥 165'));
  out.stepsTop = sm ? Math.round(sm.getBoundingClientRect().top - pc.getBoundingClientRect().top) : null;  // 三步那則開頭要在聊天框最上面
  out.priv = bots('private');
  out.privMe = [...d.querySelectorAll('#private .me .body')].map(b => b.textContent);
  out.privTel = [...d.querySelectorAll('#private a')].map(a => a.getAttribute('href'));
  out.groupHidden = d.getElementById('group').hidden; out.bar = d.getElementById('gmaBar').textContent;
  out.familyAfter = d.querySelectorAll('#family > *').length;
  out.err = d.getElementById('err').textContent;
  const privN = d.querySelectorAll('#private > *').length;
  d.getElementById('backGroup')?.click();  // 標題列回到群組
  out.back = {group: !d.getElementById('group').hidden, bank: !d.getElementById('bank').hidden, priv: d.getElementById('private').hidden,
              bar: d.getElementById('gmaBar').textContent, red: d.querySelectorAll('#group .bot.red').length};
  out.backFocus = d.activeElement?.id || d.activeElement?.tagName;
  d.getElementById('backHelper')?.click();  // 第 40 輪：群組標題列再回小幫手，一對一那段原樣
  out.helper = {priv: !d.getElementById('private').hidden, group: d.getElementById('group').hidden, n0: privN,
                n: d.querySelectorAll('#private > *').length, focus: d.activeElement?.id || d.activeElement?.tagName,
                bar: d.getElementById('gmaBar').textContent};
  d.getElementById('backGroup')?.click(); out.backFocus2 = d.activeElement?.id || d.activeElement?.tagName;
  out.sentBefore = await (await fetch('sent.json')).json();
  const nw = await load(390, 844), nd = nw.document;  // 手機寬：聊天框 560 高，三步那則開頭和原因要在框的最上面
  nd.querySelector('[data-step="private"]').click(); await nw.lineQueue();
  for (const label of ['已經給了', '匯款轉帳']) { [...nd.querySelectorAll('#private .quick button')].find(b => b.textContent === label).click(); await nw.lineQueue(); }
  const npc = nd.getElementById('private'), nsm = [...npc.querySelectorAll('.bot')].find(b => b.textContent.includes('1. 馬上撥 165'));
  out.stepsTop390 = nsm ? Math.round(nsm.getBoundingClientRect().top - npc.getBoundingClientRect().top) : null;
  out.wide390 = nd.documentElement.scrollWidth;
  nw.frameElement.remove();
  const again = new Promise(r => w.frameElement.onload = async () => { await wait(80); r(w.frameElement.contentWindow); });
  d.getElementById('restart').click();
  const r = await again, rd = r.document; await r.lineQueue();
  out.restart = {group: rd.querySelectorAll('#group > *').length, family: rd.querySelectorAll('#family > *').length,
                 private: rd.querySelectorAll('#private > *').length,
                 done: rd.querySelectorAll('#steps .done').length, sent: await (await fetch('sent.json')).json()};
  const pre = document.createElement('pre'); pre.id = 'e2e'; pre.textContent = JSON.stringify(out); document.body.append(pre);
})();
</script>"""


@pytest.fixture(scope="module")
def site():
    yield from serve()


def serve(guard=None, check=CHECK):
    api = bot.Api(token=None)
    Hook = bot.handler(bot.DRY_SECRET, api, guard)

    class WithCheck(Hook):
        def do_GET(self):
            if self.path == "/sent.json":  # 測試看機器人記憶體裡送出幾則
                body, kind = json.dumps(len(api.sent)).encode(), "application/json"
            elif self.path == "/e2e.html":
                body, kind = check.encode(), "text/html; charset=utf-8"
            else:
                return super().do_GET()
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.end_headers()
            self.wfile.write(body)

    s = ThreadingHTTPServer(("127.0.0.1", 0), WithCheck)  # 隨機空埠，不佔 8774
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}", api
    s.shutdown()


@pytest.fixture(scope="module")
def page(site):
    dom = chrome("--dump-dom", "--window-size=1100,1600", "--virtual-time-budget=20000", OFFLINE, site[0] + "/e2e.html").stdout
    m = re.search(r'<pre id="e2e">(.*?)</pre>', dom, re.S)
    assert m, dom[-2000:]
    return json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">"))


def test_demo_line_runs_in_browser_offline(page, site):
    assert page["tag"] == "模擬畫面" and page["err"] == ""
    assert page["join"] == []  # 加進群組不講話
    assert len(page["red"]) == 2 and "web.hanlve-touzi.tw 被 165 列為涉詐網站" in page["red"][0]
    assert "1,440 買不到" in page["red"][1]
    fam = page["family"]
    texts = [b for b in fam if not b["buttons"]]
    cards = [b for b in fam if b["buttons"]]
    assert len(texts) == 4 and "165" in texts[0]["text"]  # 狂按 5 次只推 1 則，加匯款、被踢、關保護
    assert "踢出去" in texts[2]["text"] and "可疑" in texts[2]["text"] and "移出群組" in page["kickSys"]
    assert "30 萬元" in texts[1]["text"] and "尾號 0123" in texts[1]["text"]
    assert [c["buttons"] for c in cards] == [["我問過了放行", "先擋著"], ["同意關掉保護", "先擋著"]]
    assert not {"我問過了放行", "同意關掉保護"} & set(page["groupButtons"])  # 群組裡沒有放行鈕
    assert len(page["bank"]) == 2 and "先擋下" in page["bank"][0] and "冷靜期" in page["bank"][1]
    assert all(re.search(r"最晚等到 \d\d/\d\d \d\d:\d\d", p) or re.search(r"\d\d/\d\d \d\d:\d\d 前", p) for p in page["bank"])
    assert "保護照舊開著" in page["afterStop"]
    assert page["sentBefore"] > 0


def test_bank_note_outside_group_and_one_screen(page):
    assert page["bankInGroup"] == 0  # 網銀通知在阿嬤手機上方，不夾在詐騙群組裡
    assert len(page["phoneBottom"]) == 2 and max(page["phoneBottom"]) <= 1080  # 1920×1080 兩支手機一屏看完


def test_laptop_sizes_fit_one_screen(page):
    """1366×768、1280×800 這類筆電和投影機，兩支手機底緣和步驟都不超過視窗高、不橫捲。"""
    for size, v in page["sizes"].items():
        assert max(v["bottom"]) <= v["h"] and v["stepsBottom"] <= v["h"], (size, v)
        assert v["wide"] <= v["view"], size


def test_red_card_opens_check_page(page):
    assert page["checkLink"].startswith("/check/") and page["checkStatus"] == 200


def test_statement_image_has_size_no_jump(page):
    memes = [i for i in page["img"] if i == ["200", "200", 100]]
    stmt = [i for i in page["img"] if i not in memes]
    assert stmt == [["900", "760", round(900 / 760 * 100)]]  # 寫了寬高才不跳版，比例照原圖
    assert memes and all(m == ["200", "200", 100] for m in memes)  # 紅燈梗圖也寫寬高


def test_check_page_notify_shows_busy(page):
    assert page["checkBusy"] == {"disabled": True, "busy": "true"}


def test_page_follows_apple_outside_line(page):
    """H1 改版：不用宋體或襯線、沒有 2px 以上的邊框、沒有描邊按鈕。"""
    css = PAGE.read_text(encoding="utf-8").lower()
    assert "serif" not in css.replace("sans-serif", "") and "songti" not in css
    assert not re.search(r"border(-top|-bottom|-left|-right)?:[^;]*(?<![\d.])([2-9]|\d\d)px", css)


def test_restart_button_clears_page_and_bot(page):
    assert page["restart"] == {"group": 2, "family": 1, "private": 0, "done": 0, "sent": 0}  # 兩欄只剩開場訊息，機器人也清空


def test_narrow_no_sideways_scroll(page):
    assert page["narrow"]["wide"] <= page["narrow"]["view"]


def test_page_loads_nothing_from_outside():
    html = PAGE.read_text(encoding="utf-8")
    assert not re.search(r'(src|href)=["\']?(https?:)?//', html)
    assert "fetch(\"demo\"" in html  # 只打同一支機器人的 /demo


def test_screenshots_for_people(site):
    SHOTS.mkdir(parents=True, exist_ok=True)
    for name, size in (("line_group_wide.png", "1100,1500"), ("line_group_390.png", "390,1600")):
        out = SHOTS / name
        chrome(f"--screenshot={out}", f"--window-size={size}", OFFLINE, site[0] + "/line_group.html")
        assert out.exists() and out.stat().st_size > 10_000
    fresh = serve()  # 新的一支機器人，從頭點完一條線再截，女兒那欄才是 4 則
    url, _ = next(fresh)
    out = SHOTS / "line_group_done.png"
    chrome(f"--screenshot={out}", "--window-size=1020,1530", "--virtual-time-budget=20000", OFFLINE, url + "/e2e.html")
    next(fresh, None)
    assert out.exists() and out.stat().st_size > 10_000


def test_intro_card_has_hua_nan_number_with_source():
    """評審第 11 輪第 3 件：只看產品頁也要說得出華南哪個數字會變；數字照 docs/line/PRD.md 第 33 行。"""
    head = PAGE.read_text(encoding="utf-8").split("<header>", 1)[1].split("</header>", 1)[0]
    assert "390 件" in head and "3.4 億" in head and "中央社 2026-02-14" in head
    assert "390 件" in (ROOT / "docs/line/PRD.md").read_text(encoding="utf-8")
    assert 'placeholder="打一句助理要說的話…"' in PAGE.read_text(encoding="utf-8")


def test_intro_card_no_taller_than_round_11(page):
    """評審第 12 輪第 3 件：說明卡加了華南數字後變高，盲測輸；第 11 輪版 1920×1080 量到 210 像素，不准再高。"""
    assert page["headH"] <= 210, page["headH"]


def test_step7_grandma_asks_helper_privately_and_gets_three_steps(page):
    """第 33 輪（評審第 32 輪第 1 件）：第 7 步阿嬤一對一問小幫手，打真的 bot，先被問一句，按已經給了、匯款轉帳拿到三步。"""
    assert page["groupHidden"] is True and "防詐小幫手王阿嬤和小幫手一對一聊天" in page["bar"]
    assert page["privAsk"] == [bot.SOS_ASK]
    assert {"已經給了", "還沒有", "打 165"} <= set(page["quick"])
    assert page["privMe"][-2:] == ["已經給了", "匯款轉帳"]
    steps = [b["text"] for b in page["priv"] if "1. 馬上撥 165" in b["text"]]
    assert len(steps) == 1 and bot.SOS_STEP2["wire"] in steps[0]
    assert "tel:165" in page["privTel"]
    assert page["familyAfter"] == page["familyBefore"]  # 一對一求救不推給女兒


def test_step7_sentence_does_not_say_already_paid():
    """第 38 輪（評審第 33 輪第 3 件）：阿嬤先說我匯了再被問交出去了沒，台上像沒讀懂；換一句看不出交了沒的，真 bot 回問一句。"""
    say = re.search(r'const SOS = "([^"]+)"', PAGE.read_text(encoding="utf-8"))[1]
    assert "匯了" not in say and not bot.is_sos(say) and bot.is_weak(say), say


def test_step7_steps_scrolled_to_top_with_reason_and_back_to_group(page):
    """第 38 輪（評審第 37 輪第 1 件）：三步收到後捲到那則開頭，第一行是原因；標題列回到群組按了看得到群組紅燈。"""
    steps = [b["text"] for b in page["priv"] if "1. 馬上撥 165" in b["text"]]
    assert steps[0].startswith("先停下來。你按了匯款轉帳") and "止付" in steps[0].split("不要再匯錢")[0]
    assert page["stepsTop"] is not None and page["stepsTop"] >= 0, page["stepsTop"]  # 投影機大小整則都在框裡
    assert page["stepsTop390"] is not None and 0 <= page["stepsTop390"] <= 24, page["stepsTop390"]  # 手機寬捲到那則開頭
    assert page["wide390"] <= 390
    assert page["back"] == {"group": True, "bank": True, "priv": True, "bar": page["back"]["bar"], "red": page["back"]["red"]}, page["back"]
    assert page["back"]["bar"].startswith("飆股 VIP 交流群") and page["back"]["red"] >= 1


def test_back_to_group_then_back_to_helper_keeps_chat_and_focus(page):
    """第 40 輪（評審第 38、39 輪第 2 件）：回到群組後標題列有回小幫手，焦點移過去；按了回一對一，那段則數不變、不用重按第 7 步。"""
    assert page["backFocus"] == "backHelper", page["backFocus"]
    h = page["helper"]
    assert h["priv"] and h["group"] and h["n"] == h["n0"] and h["n0"] > 0, h
    assert h["focus"] == "backGroup" and "王阿嬤和小幫手一對一聊天" in h["bar"], h
    assert page["backFocus2"] == "backHelper", page["backFocus2"]


OFF_CHECK = """<!doctype html><meta charset="utf-8"><body><iframe src="line_group.html" width="390" height="844"></iframe>
<script>
const f = document.querySelector('iframe');
f.onload = async () => { const w = f.contentWindow, d = w.document; await new Promise(r => setTimeout(r, 80)); await w.lineQueue();
  const out = {note: d.getElementById('modeOff')?.hidden === false ? d.getElementById('modeOff').textContent : null,
    disabled: [...d.querySelectorAll('#steps [data-step]')].filter(b => b.disabled).map(b => b.dataset.step)};
  const pre = document.createElement('pre'); pre.id = 'e2e'; pre.textContent = JSON.stringify(out); document.body.append(pre); };
</script>"""


def test_page_says_group_mode_off_and_disables_group_steps():
    """第 39 輪（評審第 37、38 輪第 2 件）：總管忘了設 LINE_GROUP_MODE=1，頁面要看得出來，不要像 Demo 壞掉。"""
    gen = serve(bot.Guard(group_mode=False), OFF_CHECK)
    url, _ = next(gen)
    try:
        dom = chrome("--dump-dom", "--virtual-time-budget=8000", OFFLINE, url + "/e2e.html").stdout
    finally:
        next(gen, None)
    out = json.loads(re.search(r'<pre id="e2e">(.*?)</pre>', dom, re.S).group(1).replace("&quot;", '"'))
    assert out["note"] and "群組模式沒開" in out["note"] and "LINE_GROUP_MODE=1" in out["note"], out
    assert out["disabled"] == ["site", "statement"], out


def test_page_group_mode_on_shows_no_off_note(page):
    assert page["modeOff"] is True and page["disabledSteps"] == []
