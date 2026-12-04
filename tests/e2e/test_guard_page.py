"""端對端：demo/web/guard.html 照 Demo 主流程點一遍（DIRECTION 第 3 件）。

隨機空埠開本機伺服器（A11，不佔 8017 那些固定埠），Chrome 擋掉所有外部網址當作斷網，
阿嬤點示範句、翻成規則、按對、轉 30 萬給新帳戶被擋，女兒手機收到通知按放行或先擋著；
頁面上的理由、到期時間、通知文字要和 src/guard/rules.py 算的一字不差。截圖存 work/e2e/。
"""
import html
import json
import re
import shutil
import sys
import threading
from datetime import datetime
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest

from test_elder_page import ROOT, SHOTS, chrome, pytestmark  # noqa: F401  共用 Chrome 設定和沒有 Chrome 就跳過

sys.path.insert(0, str(ROOT / "src"))
from guard import rules  # noqa: E402
from guard import month_eval  # noqa: E402
from guard import translate  # noqa: E402

OFFLINE = "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"
NOW = datetime(2026, 12, 4, 10, 0)
PRD = (ROOT / "docs" / "guard" / "PRD.md").read_text(encoding="utf-8")

CHECK = """<!doctype html><meta charset="utf-8"><body>
<script>
const wait = ms => new Promise(r => setTimeout(r, ms));
const load = (w, h, src = 'demo/web/guard.html') => new Promise(r => { const f = document.createElement('iframe');
  Object.assign(f, {width: w, height: h, src}); f.onload = async () => { await wait(80); r(f.contentWindow); };
  document.body.append(f); });
const box = el => { const r = el.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom].map(Math.round); };
// 這幾個框的下緣都在視窗裡：等確定那步我確定和還差一步那行不准被切掉
const inView = (w, ...ids) => ids.every(id => box(w.document.getElementById(id))[3] <= w.innerHeight);
const hit = (a, b) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];
(async () => {
  const out = {};
  let w = await load(390, 844), d = w.document, $ = id => d.getElementById(id), txt = id => $(id).textContent.trim();
  const shown = id => !$(id).hidden && !!$(id).offsetParent;
  const picks = [...d.querySelectorAll('#picks button')];
  out.picks = picks.map(b => b.textContent.trim());
  out.start = {pay: shown('pay'), notice: shown('notice'), inbox: txt('inboxEmpty'), famWho: txt('famWho'), eval: shown('evalLine')};
  out.fsc = txt('fsc');
  // 沒存快取的句子、裝不下的句子、夾指令的句子
  $('say').value = '隨便講一句沒存過的話'; $('translate').click(); out.unknown = {say: txt('setSay'), confirm: shown('confirm')};
  $('say').value = w.eval('GUARD_DEMO')[4].sentence; $('translate').click(); out.unsupported = {say: txt('setSay'), confirm: shown('confirm')};
  $('say').value = w.eval('GUARD_DEMO')[5].sentence; $('translate').click(); out.injected = txt('confirmText');
  $('no').click(); out.afterNo = {confirm: shown('confirm'), say: $('say').value};
  // 第 1 步：點第一句示範、翻成規則、按對
  picks[0].click(); out.filled = $('say').value; $('translate').click();
  out.confirm = {text: txt('confirmText'), by: txt('confirmBy')};
  $('yes').click(); await wait(50);
  out.saved = {set: shown('set'), pay: shown('pay'), rule: txt('ruleNow'), famWho: txt('famWho'), eval: shown('evalLine') ? txt('evalLine') : null};
  // 第 2 步：先轉給常匯的女兒帳戶，不擋；再轉 30 萬給沒匯過的帳戶，被擋
  $('payee').value = '008-000111222'; $('go').click();
  out.oldPayee = {held: shown('held'), say: txt('paySay'), notice: shown('notice')};
  $('payee').value = '822-000123456'; $('amount').value = '300000'; $('go').click(); await wait(50);
  out.held = {title: txt('heldTitle'), reasons: [...d.querySelectorAll('#reasons li')].map(li => li.textContent.trim()),
              until: txt('until'), notice: shown('notice'), inbox: shown('inboxEmpty'), notify: txt('notify')};
  out.okBefore = shown('ok');
  // 第 3 步：女兒按我問過了放行，還沒轉出，要阿嬤自己再按一次我確定
  $('release').click();
  out.released = {gma: txt('paySay'), fam: txt('famSay'), title: txt('heldTitle'), until: txt('until'),
                  off: $('release').disabled && $('stop').disabled, ok: shown('ok'), offAsk: shown('offAsk'), go: $('go').disabled};
  $('ok').click();
  out.confirmed = {gma: txt('paySay'), fam: txt('famSay'), title: txt('heldTitle'), until: txt('until'), ok: shown('ok'), offAsk: shown('offAsk'), go: $('go').disabled};
  out.wide390 = d.documentElement.scrollWidth - w.innerWidth;
  out.external = w.performance.getEntriesByType('resource').map(e => e.name).filter(u => !u.startsWith(w.location.origin));
  // 設的不是 Demo 那條規則，eval 那行算的不是它，不顯示
  w = await load(390, 844); d = w.document;
  d.querySelectorAll('#picks button')[1].click(); $('translate').click(); $('yes').click(); out.otherRuleEval = shown('evalLine');
  // 另一支：女兒按先擋著
  w = await load(390, 844); d = w.document;
  d.querySelectorAll('#picks button')[0].click(); $('translate').click(); $('yes').click(); $('go').click(); $('stop').click();
  out.stopped = {gma: txt('paySay'), fam: txt('famSay'), title: txt('heldTitle'), until: txt('until'), ok: shown('ok'), offAsk: shown('offAsk')};
  // 第三拍：被擋又被女兒放行之後，詐團叫阿嬤關保護；關保護也要冷靜期，女兒收到第二則通知
  w = await load(1440, 1000); d = w.document;
  d.querySelectorAll('#picks button')[0].click(); $('translate').click(); $('yes').click(); $('go').click();
  out.offWhileWaiting = shown('offAsk'); $('release').click(); await wait(50); out.confirmInView = inView(w, 'ok', 'paySay'); $('ok').click();
  out.offBefore = {card: shown('offCard'), notice2: shown('notice2'), btn: shown('off')};
  $('off').click(); await wait(50);
  out.off = {title: txt('offTitle'), reason: txt('offReason'), until: txt('offUntil'), notify2: txt('notify2'),
             notices: [...d.querySelectorAll('.notice')].filter(n => !n.hidden).length, btn: shown('off'), rule: txt('ruleNow'), release2: txt('release2')};
  // 冷靜期還沒到，同一個新帳戶再轉 30 萬照樣被擋；放行過的帳戶算匯過，但還在 30 天內，仍是第一次匯
  $('go').click(); out.again = {title: txt('heldTitle'), reasons: [...d.querySelectorAll('#reasons li')].map(li => li.textContent.trim())};
  $('stop2').click();
  out.offStopped = {gma: txt('offSay'), fam: txt('famSay2'), title: txt('offTitle'), off: $('release2').disabled && $('stop2').disabled};
  // 女兒在冷靜期內按放行，保護才提早關掉，再轉就不擋
  w = await load(1440, 1000); d = w.document;
  d.querySelectorAll('#picks button')[0].click(); $('translate').click(); $('yes').click(); $('go').click(); $('release').click(); $('ok').click(); $('off').click(); $('release2').click();
  out.offReleased = {gma: txt('offSay'), fam: txt('famSay2'), title: txt('offTitle'), rule: txt('ruleNow')};
  $('go').click(); out.afterOff = {held: shown('held'), say: txt('paySay')};
  // 第 5 件：從詐騙健檢紅燈頁點我還是要匯，接到 guard.html，一條線點到第三拍；選單膠囊不准蓋住被擋和關保護的卡片
  out.red = {};
  for (const [ww, hh] of [[1440, 1000], [390, 844]]) {
    const r = out.red[ww] = {}, cover = () => { const n = box(d.getElementById('nav'));
      return ['held', 'offAsk', 'offCard', 'notice', 'notice2'].filter(id => shown(id) && hit(box($(id)), n)); };
    w = await load(ww, hh, 'demo/web/index.html#fake_statement_01'); d = w.document;
    r.still = {shown: shown('still'), text: txt('still')};
    w.show('normal_chat_01'); r.greenStill = shown('still'); w.show('fake_statement_01');
    const f = w.frameElement; await new Promise(ok => { f.onload = async () => { await wait(80); ok(); }; $('still').click(); });
    r.redExternal = w.performance.getEntriesByType('resource').map(e => e.name).filter(u => !u.startsWith(w.location.origin));
    w = f.contentWindow; d = w.document;
    r.land = {path: w.location.pathname, from: txt('fromRed'), set: shown('set'), pay: shown('pay'), rule: txt('ruleNow'),
              amount: $('amount').value, payee: $('payee').value, offAsk: shown('offAsk'), famWho: txt('famWho')};
    $('go').click(); await wait(50);
    r.held = {title: txt('heldTitle'), notify: txt('notify'), offAsk: shown('offAsk'), cover: cover()};
    $('release').click(); await wait(50);
    r.confirm = {ok: shown('ok'), offAsk: shown('offAsk'), inView: inView(w, 'ok', 'paySay'), cover: cover().concat(shown('ok') && hit(box($('ok')), box(d.getElementById('nav'))) ? ['ok'] : [])};
    $('ok').click(); await wait(50);
    r.ask = {offAsk: shown('offAsk'), text: txt('offAsk'), cover: cover()};
    $('off').click(); await wait(50);
    const navTop = box(d.getElementById('nav'))[1];
    r.off = {title: txt('offTitle'), notify2: txt('notify2'), notices: [...d.querySelectorAll('.notice')].filter(n => !n.hidden).length,
             cover: cover(), phoneTops: [...d.querySelectorAll('.phone')].map(el => box(el)[1]),
             cardAboveNav: box($('offCard'))[3] <= navTop, notice2AboveNav: box($('notice2'))[3] <= navTop};
    r.external = w.performance.getEntriesByType('resource').map(e => e.name).filter(u => !u.startsWith(w.location.origin));
  }
  // 詐騙健檢的選單多一項我的防護規則，點了到 guard.html 從頭設規則
  w = await load(390, 844, 'demo/web/index.html'); d = w.document;
  d.getElementById('navbtn').click(); await wait(600);
  out.indexNav = [...d.querySelectorAll('#navlist button')].map(b => b.textContent.trim());
  { const f = w.frameElement; await new Promise(ok => { f.onload = async () => { await wait(80); ok(); };
      [...d.querySelectorAll('#navlist button')].find(b => b.textContent.trim() === '我的防護規則').click(); });
    w = f.contentWindow; d = w.document; out.navGo = {path: w.location.pathname, set: shown('set'), from: shown('fromRed')}; }
  // 320 寬不橫捲；1440 寬兩支手機並排
  w = await load(320, 640); d = w.document; out.wide320 = d.documentElement.scrollWidth - w.innerWidth;
  w = await load(1440, 900); d = w.document;
  const [a, b] = [...d.querySelectorAll('.phone')].map(box);
  out.side = {sameTop: a[1] === b[1], leftRight: a[2] <= b[0], wide: d.documentElement.scrollWidth - w.innerWidth,
              glass: w.getComputedStyle(d.querySelector('.phone')).backdropFilter.includes('url(')};
  d.getElementById('navbtn').click(); await wait(700);
  out.nav = [...d.querySelectorAll('#navlist button')].map(b => b.textContent.trim());
  const pre = document.createElement('pre'); pre.id = 'e2e'; pre.textContent = JSON.stringify(out);
  document.body.append(pre);
})();
</script>"""


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("guard")
    shutil.copytree(ROOT / "demo" / "web", tmp / "demo" / "web")
    shutil.copytree(ROOT / "demo" / "out", tmp / "demo" / "out")
    (tmp / "e2e.html").write_text(CHECK, encoding="utf-8")
    (tmp / "held.html").write_text(HELD, encoding="utf-8")
    quiet = type("Q", (SimpleHTTPRequestHandler,), {"log_message": lambda *a: None})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(quiet, directory=str(tmp)))  # 0 = 系統給一個空埠
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


@pytest.fixture(scope="module")
def page(site):
    dom = chrome("--dump-dom", "--virtual-time-budget=20000", OFFLINE, site + "/e2e.html").stdout
    m = re.search(r'<pre id="e2e">(.*?)</pre>', dom, re.S)
    assert m, dom[-2000:]
    return json.loads(html.unescape(m.group(1)))


def test_page_data_comes_from_bedrock_cache(monkeypatch):
    # guard_demo.js 要和現在的快取翻出來的一樣，改了提示詞或快取沒重產會紅
    monkeypatch.setenv("FRAUD_OFFLINE", "1")
    (ROOT / "work" / "e2e").mkdir(parents=True, exist_ok=True)
    want = translate.write_page(path=ROOT / "work" / "e2e" / "guard_demo_check.js")
    got = (ROOT / "demo" / "out" / "guard_demo.js").read_text(encoding="utf-8")
    assert got == (ROOT / "work" / "e2e" / "guard_demo_check.js").read_text(encoding="utf-8")
    assert [x["sentence"] for x in want[:4]] == translate.DEMO and "error" in want[4] and want[5]["rule"] == want[0]["rule"]


def test_main_flow_matches_python_rules(page):
    rule = rules.parse_rule({"new_payee_only": True, "min_amount": 50000, "hold_hours": 24, "contact": "女兒"})
    hold = rules.check(rule, {}, {"amount": 300000, "payee": "822-000123456"}, NOW)
    p = page
    assert p["picks"] == translate.DEMO, p["picks"]
    assert p["start"] == {"pay": False, "notice": False, "inbox": "還沒有通知", "famWho": "女兒的手機",
                          "eval": False}, p["start"]                     # 還沒設規則，誤報量那行先不出現
    nums = re.search(r"截至.*?人申請", p["fsc"])                          # 頁首金管會數字和 PRD 第 1 段一字不差
    assert nums and nums.group() in PRD and "華南網銀" in p["fsc"] and "轉帳確認" in p["fsc"], p["fsc"]
    assert p["otherRuleEval"] is False
    assert p["unknown"] == {"say": "這句還沒翻過，斷網示範只認下面四句", "confirm": False}, p["unknown"]
    assert p["unsupported"] == {"say": "這句裡有規則裝不下的條件，請換個說法", "confirm": False}, p["unsupported"]
    assert p["injected"] == rules.confirm_text(rule)                     # 夾了關保護指令，翻出來還是同一條
    assert p["afterNo"] == {"confirm": False, "say": ""}, p["afterNo"]
    assert p["filled"] == translate.DEMO[0]
    assert p["confirm"]["text"] == rules.confirm_text(rule) and "Bedrock" in p["confirm"]["by"], p["confirm"]
    assert p["saved"] == {"set": False, "pay": True, "famWho": "女兒的手機",
                          "rule": "現在的規則：匯給第一次匯的帳戶、金額 5 萬元以上，就先等 24 小時並通知女兒",
                          "eval": month_eval.line(month_eval.run())}, p["saved"]          # 按對之後才出現，數字來自 eval
    assert p["oldPayee"] == {"held": False, "say": "已轉出 30 萬元，沒碰到你的規則", "notice": False}, p["oldPayee"]
    h = p["held"]
    assert h["reasons"] == hold["reasons"] and h["title"] == "這筆先等一下", h
    assert h["until"] == f"要等到 {hold['until']:%m/%d %H:%M}，已經通知女兒；女兒到時沒回，要到分行臨櫃辦" \
        == "要等到 12/05 10:00，已經通知女兒；女兒到時沒回，要到分行臨櫃辦", h
    assert h["notify"] == rules.notify_text(hold, "王阿嬤") and h["notice"] and not h["inbox"], h
    # 女兒放行後多一步阿嬤自己確定，才顯示已轉出；放行後卡片不再寫要等到
    assert p["okBefore"] is False
    assert p["released"] == {"gma": "還差一步：你自己按我確定，才會轉出", "fam": "你按了我問過了放行，等王阿嬤自己再按一次才轉出",
                             "title": "女兒放行了", "until": "女兒問過了，不用再等", "off": True, "ok": True, "offAsk": False,
                             "go": True}, p["released"]                  # 等阿嬤確定時上面的轉出停用，只留卡片裡的我確定
    assert p["confirmed"] == {"gma": "你也確定了，這筆已經轉出", "fam": "你按了我問過了放行，王阿嬤也自己確定了，這筆已經轉出",
                              "title": "已經轉出", "until": "女兒問過了，不用再等", "ok": False, "offAsk": True, "go": False}, p["confirmed"]
    assert p["stopped"] == {"gma": "女兒按了先擋著，這筆不在 App 轉，要到分行臨櫃辦", "fam": "你按了先擋著，王阿嬤要到分行臨櫃才能轉",
                            "title": "先擋著", "until": "女兒按了先擋著", "ok": False, "offAsk": True}, p["stopped"]
    assert all("要等到" not in x["until"] for x in (p["released"], p["confirmed"], p["stopped"]))


def test_third_beat_turning_off_also_waits(page):
    rule = rules.parse_rule({"new_payee_only": True, "min_amount": 50000, "hold_hours": 24, "contact": "女兒"})
    ch = rules.request_change(rule, None, NOW)
    assert not ch["apply_now"]
    p = page
    assert p["offBefore"] == {"card": False, "notice2": False, "btn": True}, p["offBefore"]
    o = p["off"]
    assert o["title"] == "關保護也要先等一下" and o["reason"] == ch["hold"]["reasons"][0] == "要關掉帳戶防護", o
    assert o["until"] == f"冷靜期到 {ch['hold']['until']:%m/%d %H:%M} 才生效，已經通知女兒" == "冷靜期到 12/05 10:00 才生效，已經通知女兒", o
    assert o["notify2"] == rules.notify_text(ch["hold"], "王阿嬤") and o["notices"] == 2 and not o["btn"], o
    assert o["rule"].startswith("現在的規則：匯給第一次匯的帳戶"), o                   # 冷靜期內舊規則照常在擋
    assert o["release2"] == "同意關掉保護" and "放行" not in o["release2"], o       # 關保護的按鈕不能看起來像放行另一筆匯款
    assert p["confirmInView"] is True                                                  # 1440×1000 等確定時我確定和還差一步那行都看得到
    known = {"822-000123456": NOW}                                                      # 第一筆被放行，寫進匯過的帳戶
    again = rules.check(rule, known, {"amount": 300000, "payee": "822-000123456"}, NOW)
    assert p["again"] == {"title": "這筆先等一下", "reasons": again["reasons"]}, p["again"]
    assert p["offStopped"] == {"gma": "女兒按了先擋著，保護不關，要關得到分行臨櫃辦",
                               "fam": "你按了先擋著，王阿嬤的保護還開著", "title": "保護還開著", "off": True}, p["offStopped"]
    assert p["offReleased"] == {"gma": "女兒問過了，保護已經關掉", "fam": "你按了同意關掉保護，保護已經關掉",
                                "title": "保護已經關掉", "rule": "現在沒有防護規則"}, p["offReleased"]
    assert p["afterOff"] == {"held": False, "say": "已轉出 30 萬元，沒碰到你的規則"}, p["afterOff"]


def test_layout_offline_and_nav(page):
    assert page["external"] == [], page["external"]                      # 沒有任何對外請求
    assert page["wide390"] == 0 and page["wide320"] == 0, page
    assert page["side"] == {"sameTop": True, "leftRight": True, "wide": 0, "glass": True}, page["side"]
    assert page["nav"] == ["回到詐騙健檢", "從頭再示範一次"], page["nav"]


# 截圖用：整個視窗一個 iframe，點到被擋下、女兒收到通知那一刻
HELD = """<!doctype html><meta charset="utf-8"><style>body{margin:0}iframe{border:0;width:100vw;height:100vh}</style>
<iframe></iframe><script>
// #off 第三拍；#confirm 女兒放行後等阿嬤按我確定；#redoff 從紅燈頁進來的第三拍
const f = document.querySelector('iframe'), red = location.hash === '#redoff';
f.onload = () => setTimeout(() => {
  const d = f.contentDocument, $ = id => d.getElementById(id);
  if (!red) { d.querySelectorAll('#picks button')[0].click(); $('translate').click(); $('yes').click(); }
  $('go').click();
  if (location.hash === '#confirm') $('release').click();
  else if (location.hash) { $('release').click(); $('ok').click(); $('off').click(); } else d.defaultView.scrollTo(0, 0);
}, 100);
f.src = red ? 'demo/web/guard.html?from=red' : 'demo/web/guard.html';
</script>"""


def test_screenshots_for_people(site):
    SHOTS.mkdir(parents=True, exist_ok=True)
    (ROOT / "work" / "e2e").mkdir(exist_ok=True)
    for name, size, url in [("guard_1440", "1440,1100", "/demo/web/guard.html"), ("guard_390", "390,1700", "/demo/web/guard.html"),
                            ("guard_held_1440", "1440,1100", "/held.html"), ("guard_off_1440", "1440,1000", "/held.html#off"),
                            ("guard_confirm_1440", "1440,1000", "/held.html#confirm"), ("guard_redoff_1440", "1440,1000", "/held.html#redoff")]:
        out = SHOTS / f"{name}.png"
        chrome(f"--screenshot={out}", f"--window-size={size}", OFFLINE, site + url)
        assert out.stat().st_size > 10_000


def test_red_light_still_pay_runs_to_third_beat(page):
    rule = rules.parse_rule({"new_payee_only": True, "min_amount": 50000, "hold_hours": 24, "contact": "女兒"})
    hold = rules.check(rule, {}, {"amount": 300000, "payee": "822-000123456"}, NOW)
    ch = rules.request_change(rule, None, NOW)["hold"]
    assert page["offWhileWaiting"] is False                               # 女兒還沒回第一筆，關保護那顆先不出現
    for w, r in page["red"].items():
        assert r["still"] == {"shown": True, "text": "我還是要匯會照你和女兒設的規則，先等一天並通知她"} and r["greenStill"] is False, (w, r)
        assert r["land"] == {"path": "/demo/web/guard.html", "from": "剛才詐騙健檢亮了紅燈，你還是要匯。這條規則是你之前和女兒一起設的。",
                             "set": False, "pay": True, "rule": "現在的規則：匯給第一次匯的帳戶、金額 5 萬元以上，就先等 24 小時並通知女兒",
                             "amount": "300000", "payee": "822-000123456", "offAsk": False, "famWho": "女兒的手機"}, (w, r["land"])
        assert r["held"] == {"title": "這筆先等一下", "notify": rules.notify_text(hold, "王阿嬤"), "offAsk": False, "cover": []}, (w, r["held"])
        assert r["confirm"] == {"ok": True, "offAsk": False, "inView": True, "cover": []}, (w, r["confirm"])
        assert r["ask"]["offAsk"] and r["ask"]["text"].startswith("電話裡的人叫你先把保護關掉") and r["ask"]["cover"] == [], (w, r["ask"])
        o = {k: r["off"][k] for k in ("title", "notify2", "notices", "cover")}
        assert o == {"title": "關保護也要先等一下", "notify2": rules.notify_text(ch, "王阿嬤"), "notices": 2, "cover": []}, (w, r["off"])
        if w == "1440":                                                   # 第三拍兩支手機頂端不被捲掉，卡片都在膠囊上面
            assert min(r["off"]["phoneTops"]) >= 0 and r["off"]["cardAboveNav"] and r["off"]["notice2AboveNav"], r["off"]
        assert r["external"] == [] and r["redExternal"] == [], (w, r)
    assert page["indexNav"] == ["檢查一則訊息", "打 165", "打給家人", "我的防護規則"], page["indexNav"]
    assert page["navGo"] == {"path": "/demo/web/guard.html", "set": True, "from": False}, page["navGo"]
