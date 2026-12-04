"""端對端：guard.html?bot=1 由機器人同源出，按轉出真的打 POST /bank，女兒收到 LINE 卡片（假 API 記在記憶體），
假的 postback 進來後頁面每 2 秒問一次就跟著變；關保護也一樣。無頭 Chrome 斷網跑。"""
import json
import re
import sys
import threading
import urllib.parse
from http.server import ThreadingHTTPServer

import pytest

from test_elder_page import ROOT, chrome, pytestmark  # noqa: F401  共用 Chrome 設定和沒有 Chrome 就跳過
from test_guard_page import OFFLINE

sys.path.insert(0, str(ROOT / "src"))
from line_bot import bot  # noqa: E402

DAUGHTER = "Udaughter"
CHECK = """<!doctype html><meta charset="utf-8"><body><script>
const wait = ms => new Promise(r => setTimeout(r, ms));
const until = async (f, n = 60) => { for (let i = 0; i < n && !f(); i++) await wait(100); };
const j = async u => (await fetch(u)).json();
(async () => {
  const f = document.createElement('iframe'); f.width = 1100; f.height = 1400;
  f.src = 'guard.html?bot=1&key=KEY'; document.body.append(f);
  await new Promise(r => f.onload = r); await wait(200);
  const d = f.contentDocument, $ = id => d.getElementById(id), out = {};
  out.note = [...d.querySelectorAll('header .note')].pop().textContent;
  d.querySelector('#picks button').click(); $('translate').click(); $('yes').click(); $('go').click();
  await until(() => false, 5);
  let holds; for (let i = 0; i < 30 && !(holds = await j('holds.json')).length; i++) await wait(100);
  out.pushed = await j('pushed.json');
  out.waitingTitle = $('heldTitle').textContent;
  await until(() => false, 3);
  out.pageTimes = [$('until').textContent, $('notify').textContent];
  out.clock = [...d.querySelectorAll('.now')].map(e => e.textContent);
  await fetch('press?act=release&hold=' + holds[0]);
  await until(() => !$('ok').hidden, 60);
  out.afterRelease = {title: $('heldTitle').textContent, ok: !$('ok').hidden, fam: $('famSay').textContent};
  $('ok').click(); $('off').click();
  let holds2; for (let i = 0; i < 30 && (holds2 = await j('holds.json')).length < 2; i++) await wait(100);
  await until(() => false, 3);
  out.offTimes = [$('offUntil').textContent, $('notify2').textContent];
  out.cards = await j('cards.json');
  await fetch('press?act=stop&hold=' + holds2[1]);
  await until(() => $('offTitle').textContent !== '關保護也要先等一下', 60);
  out.afterStop = {title: $('offTitle').textContent, fam: $('famSay2').textContent};
  out.pushedEnd = await j('pushed.json');
  const pre = document.createElement('pre'); pre.id = 'e2e'; pre.textContent = JSON.stringify(out); document.body.append(pre);
})();
</script>"""


class MemApi(bot.Api):
    def post(self, path, payload):  # 有權杖的上線模式，但推播只記在記憶體，不連 LINE
        self.sent.append((path, payload))


@pytest.fixture(scope="module")
def page():
    api, guard = MemApi(token="fake-token"), bot.Guard(family=DAUGHTER)
    Hook = bot.handler("s3cret", api, guard)

    class Test(Hook):
        def do_GET(self):
            u = urllib.parse.urlsplit(self.path)
            if u.path == "/e2e.html":
                body, kind = CHECK.replace("KEY", guard.key).encode(), "text/html; charset=utf-8"
            elif u.path == "/holds.json":
                body, kind = json.dumps(list(guard.holds)).encode(), "application/json"
            elif u.path == "/pushed.json":  # 推給女兒的卡片數
                body = json.dumps(sum(1 for p, m in api.sent if m.get("to") == DAUGHTER
                                      and any(x["type"] == "template" for x in m["messages"]))).encode()
                kind = "application/json"
            elif u.path == "/cards.json":  # 推給女兒的卡片文字，對網銀頁上的時間
                body = json.dumps([m["messages"][0]["text"] for p, m in api.sent if m.get("to") == DAUGHTER
                                   and any(x["type"] == "template" for x in m["messages"])], ensure_ascii=False).encode()
                kind = "application/json"
            elif u.path == "/press":  # 女兒在 LINE 按了卡片上的鈕：照 LINE 送來的 postback 事件走同一支 handle
                q = dict(urllib.parse.parse_qsl(u.query))
                e = {"type": "postback", "replyToken": "r", "timestamp": int(bot.now() * 1000),
                     "source": {"type": "user", "userId": DAUGHTER},
                     "postback": {"data": f"action={q['act']}&hold={q['hold']}"}}
                bot.handle({"events": [e]}, api, guard=guard)
                body, kind = b"{}", "application/json"
            else:
                return super().do_GET()
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.end_headers()
            self.wfile.write(body)

    s = ThreadingHTTPServer(("127.0.0.1", 0), Test)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        dom = chrome("--dump-dom", "--window-size=1100,1500", "--virtual-time-budget=30000", OFFLINE,
                     f"http://127.0.0.1:{s.server_address[1]}/e2e.html").stdout
    finally:
        s.shutdown()
    m = re.search(r'<pre id="e2e">(.*?)</pre>', dom, re.S)
    assert m, dom[-2000:]
    return json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&"))


def test_transfer_hits_bot_and_follows_daughter(page):
    assert "真的機器人" in page["note"]
    assert page["pushed"] == 1  # 女兒收到一張 LINE 卡片
    assert page["waitingTitle"] == "這筆先等一下"
    assert page["afterRelease"]["ok"] and "放行" in page["afterRelease"]["title"]  # 女兒按放行，網銀頁跳出我確定


def test_turn_off_hits_bot_and_follows_stop(page):
    assert page["pushedEnd"] == 2
    assert page["afterStop"]["title"] == "保護還開著" and "先擋著" in page["afterStop"]["fam"]


def test_page_times_match_daughter_cards(page):
    stamp = re.compile(r"\d\d/\d\d \d\d:\d\d")
    cards = [stamp.findall(c) for c in page["cards"]]
    assert len(cards) == 2 and all(len(c) == 1 for c in cards)
    for shown, card in ((page["pageTimes"], cards[0]), (page["offTimes"], cards[1])):
        for line in shown:  # 網銀頁的到期時間和女兒那欄，和推出去的卡片同一個月日時分
            assert stamp.findall(line) == card, (line, card)


def test_demo_clock_is_bot_time(page):
    """評審第 17 輪第 2 件：同一畫面示範時間 12/04 10:00、到期 12/03 22:07 對不起來；示範時間改用機器人的現在。"""
    from datetime import datetime, timedelta
    stamp = re.compile(r"\d\d/\d\d \d\d:\d\d")
    clocks = {stamp.search(c).group() for c in page["clock"]}
    assert len(page["clock"]) == 2 and len(clocks) == 1, page["clock"]
    shown = datetime.strptime("2026/" + clocks.pop(), "%Y/%m/%d %H:%M")
    due = datetime.strptime("2026/" + stamp.search(page["pageTimes"][0]).group(), "%Y/%m/%d %H:%M")
    assert due - shown == timedelta(hours=bot.DEMO_RULE["hold_hours"])
