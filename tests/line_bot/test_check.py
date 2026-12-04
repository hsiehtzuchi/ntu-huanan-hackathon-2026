"""LINE 機器人第 11 輪：紅燈卡加看校正過程，/check/<亂數> 畫當天高低價範圍和對帳單價格，30 分鐘後 404、不寫檔；第 26 輪一對一求救回三步、判不出來不給燈號；
一對一看不出問題回使用說明。"""
import json
import re
import urllib.error
import urllib.request

import pytest

from test_bot import NOW, ROOT, SCAM, _serve, bot, ev, image, sign, text
from test_family import DAUGHTER, pushes_to

DEMO_PNG = (ROOT / "demo/cases/fake_statement_01.png").read_bytes()
ME = {"type": "user", "userId": "Ugrandma"}


def red_card(api):
    return next(m for _, p in api.sent for m in p["messages"] if m["type"] == "template")


def check_link(api):
    return next(a["uri"] for a in red_card(api)["template"]["actions"] if a["label"] == "看校正過程")


def statement_red(api, guard, clock=lambda: NOW):
    api.contents["img1"] = DEMO_PNG
    bot.handle({"events": [image()]}, api, clock, guard)
    return check_link(api)


def get(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, ""


@pytest.fixture
def served(monkeypatch):
    monkeypatch.setattr(bot, "now", lambda: NOW)
    api, guard = bot.Api(token=None), bot.Guard(family=DAUGHTER)
    s, url = _serve(bot.handler(bot.DRY_SECRET, api, guard))
    yield api, guard, url
    s.shutdown()


def test_statement_red_card_has_check_button_site_red_does_not():
    api, guard = bot.Api(token=None), bot.Guard(family=DAUGHTER)
    link = statement_red(api, guard)
    assert link.startswith("/check/") and len(link.split("/")[-1]) >= 16  # 亂數猜不到
    acts = red_card(api)["template"]["actions"]
    assert [a["label"] for a in acts] == ["撥 165", "通知家人", "看校正過程"]
    api2 = bot.Api(token=None)
    bot.handle({"events": [text(SCAM)]}, api2, lambda: NOW, bot.Guard())
    assert "看校正過程" not in [a["label"] for a in red_card(api2)["template"]["actions"]]  # 網址紅燈沒有成交價可畫


def test_check_page_draws_range_and_red_dot(served):
    api, guard, url = served
    status, page = get(url + statement_red(api, guard))
    assert status == 200
    for w in ("1,455", "1,485", "1,440", "2330", "11/5", "tel:165", "通知家人", "證交所"):
        assert w in page, w
    assert page.count('class="dot out"') == 1 and page.count('class="dot"') == 5  # 只有 1,440 在範圍外
    low = page.lower()
    assert "serif" not in low.replace("sans-serif", "") and not re.search(r"border(-top|-bottom|-left|-right)?:[^;]*(?<![\d.])([2-9]|\d\d)px", low)


def test_check_page_gone_after_30_minutes(served, monkeypatch):
    api, guard, url = served
    link = statement_red(api, guard)
    monkeypatch.setattr(bot, "now", lambda: NOW + bot.CHECK_TTL - 1)
    assert get(url + link)[0] == 200
    monkeypatch.setattr(bot, "now", lambda: NOW + bot.CHECK_TTL + 1)
    assert get(url + link)[0] == 404
    assert guard.checks == {}  # 過期就從記憶體清掉
    assert get(url + "/check/nope")[0] == 404


def test_check_page_served_live_but_demo_page_is_not(monkeypatch):
    monkeypatch.setattr(bot, "now", lambda: NOW)
    api, guard = bot.Api(token="fake-token"), bot.Guard(family=DAUGHTER)
    guard.checks["abc"] = (NOW, json.loads((ROOT / "demo/out/fake_statement_01.json").read_text(encoding="utf-8")), "Cg")
    s, url = _serve(bot.handler("s3cret", api, guard))
    try:
        assert get(url + "/check/abc")[0] == 200
        assert get(url + "/line_group.html")[0] == 404
    finally:
        s.shutdown()


def test_check_link_uses_public_host_from_webhook(monkeypatch):
    """LINE 打進來的 Host 是通道的網址；按鈕要給完整的 https 網址，LINE 才收。"""
    monkeypatch.setattr(bot, "now", lambda: NOW)
    api, guard = bot.Api(token=None), bot.Guard(family=DAUGHTER)
    api.contents["img1"] = DEMO_PNG
    s, url = _serve(bot.handler(bot.DRY_SECRET, api, guard))
    body = json.dumps({"events": [image()]}).encode()
    req = urllib.request.Request(url + "/webhook", body, {"X-Line-Signature": sign(body), "Host": "abc.trycloudflare.com"})
    try:
        urllib.request.urlopen(req, timeout=10).read()
    finally:
        s.shutdown()
    assert check_link(api).startswith("https://abc.trycloudflare.com/check/")


def test_check_page_notify_family_once(served):
    api, guard, url = served
    link = statement_red(api, guard)
    for _ in range(3):
        with urllib.request.urlopen(urllib.request.Request(url + link, b"", method="POST"), timeout=5) as r:
            assert r.status == 200 and "通知" in r.read().decode()
    assert len(pushes_to(api, DAUGHTER)) == 1  # 狂按只推一次
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(urllib.request.Request(url + "/check/nope", b"", method="POST"), timeout=5)


# 方向 12/02 18:3x：一對一打一般文字機器人完全不回，使用者以為斷線
def private(e):
    return {**e, "source": ME}


def said(api):
    return [m["text"] for _, p in api.sent for m in p["messages"] if m["type"] == "text"]


def test_private_hello_and_follow_get_help_group_stays_quiet():
    api = bot.Api(token=None)
    bot.handle({"events": [text("你好")]}, api, lambda: NOW)
    assert api.sent == []
    bot.handle({"events": [private(text("你好")), private(ev("follow")),
                           private(ev("message", message={"type": "sticker", "id": "s1"}))]}, api, lambda: NOW)
    assert said(api) == [bot.HELP, bot.WELCOME, bot.HELP]


def quick(payload):
    return [a["action"] for a in payload["messages"][-1].get("quickReply", {}).get("items", [])]


def test_private_miss_says_what_was_checked_in_two_to_four_sentences():
    """R5 第 1 條本機版：一對一沒中規則不只回一句固定的話，講查了什麼、為什麼綠燈、下一步做什麼。"""
    for chatty in (False, True):
        api = bot.Api(token=None)
        bot.handle({"events": [private(text("今天天氣好嗎"))]}, api, lambda: NOW, bot.Guard(chatty=chatty))
        t, = said(api)
        assert t == bot.PRIVATE_MISS != bot.CHATTY_GREEN
        assert 2 <= t.count("。") <= 4 and "165" in t and "話術" in t
        assert "綠燈" not in t and "不代表安全" in t  # 判不出來不給燈號（評審第 25 輪第 2 件）


def test_private_replies_carry_three_quick_replies_group_does_not():
    """R5 第 6 條：一對一回覆帶快速回覆，再查一則、傳截圖、打 165；第 31 輪加救命那顆、第 32 輪改字，漏網的人一按就走求救；群組不帶。"""
    api = bot.Api(token=None)
    bot.handle({"events": [private(text("你好")), private(text(SCAM)), private(ev("follow"))]}, api, lambda: NOW)
    for _, p in api.sent:
        acts = quick(p)
        assert [a["label"] for a in acts] == ["再查一則", "傳截圖", "打 165", "錢或資料已經給出去了"]
        assert acts[1]["type"] == "cameraRoll" and acts[2]["uri"] == "tel:165" and acts[3]["data"] == "action=sos_gave"
    grp = bot.Api(token=None)
    bot.handle({"events": [text(SCAM), text("晚餐要吃什麼？")]}, grp, lambda: NOW, bot.Guard(chatty=True))
    assert grp.sent and all(quick(p) == [] for _, p in grp.sent)


def test_again_button_asks_for_next_message():
    api = bot.Api(token=None)
    bot.handle({"events": [private(ev("postback", postback={"data": "action=again"}))]}, api, lambda: NOW)
    assert said(api) == [bot.AGAIN]


def test_follow_welcome_has_privacy_line():
    """R5 第 8 條：加好友歡迎詞含隱私那一句。"""
    assert bot.PRIVACY in bot.WELCOME and "不存原文" in bot.PRIVACY and "不送雲端" in bot.PRIVACY


def test_private_red_has_no_extra_help():
    api = bot.Api(token=None)
    bot.handle({"events": [private(text(SCAM))]}, api, lambda: NOW)
    assert bot.HELP not in said(api) and said(api)[0].startswith("紅燈")


def test_private_unreadable_image_says_unclear(monkeypatch):
    """很糊的圖讀不出任何字：一對一回看不清楚，群組照舊安靜。"""
    from line_bot import statement
    monkeypatch.setattr(statement, "ocr", lambda data: [])
    api = bot.Api(token=None)
    api.contents["img1"] = b"gray"
    bot.handle({"events": [image()]}, api, lambda: NOW)
    assert api.sent == []
    bot.handle({"events": [private(image())]}, api, lambda: NOW)
    assert said(api) == [bot.UNCLEAR]


# 評審第 11 輪第 1 件：校正頁要讓不懂股票的人一眼看懂
def test_check_page_leads_with_plain_conclusion(served):
    api, guard, url = served
    page = get(url + statement_red(api, guard))[1]
    lead = page.split("</h1>", 1)[1].split("<h2", 1)[0]  # 標題下、第一個清單前
    for w in ("11/5", "1,455", "1,440", "買不到", "不要匯款"):
        assert w in lead, w


def test_check_page_folds_in_range_trades(served):
    api, guard, url = served
    page = get(url + statement_red(api, guard))[1]
    shown, folded = page.split("<details", 1)
    assert shown.count('class="dot out"') == 1 and 'class="dot"' not in shown  # 範圍內的不先攤開
    assert folded.split("</details>")[0].count('class="dot"') == 5 and "範圍內不代表" in folded


def test_check_page_source_is_honest(served):
    api, guard, url = served
    page = get(url + statement_red(api, guard))[1]
    assert "Bedrock" not in page and "Sonnet" not in page and "事先讀好" in page  # 群組訊息不送 AWS，頁尾不准寫模型
    assert "safe-area-inset" in page and 'href="#main"' in page


def test_check_page_shows_raw_line():
    from line_bot.check_page import check_page
    t = {"code": "2330", "date": "2025-11-05", "side": "buy", "price": 1440.0, "low": 1455.0, "high": 1485.0,
         "ok": False, "say": "買不到", "line": "台積電 2330 11/05 現股買進 1,440 <b>"}
    page = check_page({"trades": [t], "sources": {"trades": "本機讀"}})
    assert "對帳單上讀到的這一行" in page and "11/05 現股買進 1,440 &lt;b&gt;" in page


def test_local_read_keeps_raw_line(monkeypatch):
    from line_bot import statement
    cells = [("2025年11月 對帳單", 0, 0, 300, 20), ("代號", 0, 40, 40, 60), ("日期", 60, 40, 120, 60),
             ("買賣", 140, 40, 180, 60), ("成交價", 200, 40, 260, 60),
             ("2330", 0, 80, 40, 100), ("11/05", 60, 80, 120, 100), ("買進", 140, 80, 180, 100), ("1,440", 200, 80, 260, 100)]
    assert "line" not in statement.parse(cells)[0]  # 原本的比對照舊
    got = statement.parse(cells, lines=True)
    assert got[0]["line"] == "2330 11/05 買進 1,440"
    monkeypatch.setattr(statement.sc, "check_trade", lambda *a: {"low": 1455.0, "high": 1485.0, "ok": False, "position": -0.5, "say": "x"})
    assert statement.check(got)[0][0]["line"] == "2330 11/05 買進 1,440"


# 評審第 12 輪第 2 件：長輩看得懂要到 7
def _text(html):
    return re.sub(r"<[^>]+>", " ", re.sub(r"<style>.*?</style>", "", html, flags=re.S))


def test_check_page_bar_is_labelled_with_numbers(served):
    api, guard, url = served
    page = get(url + statement_red(api, guard))[1]
    shown = page.split("<details", 1)[0]
    ticks = shown.split('class="ticks"', 1)[1].split("</div>", 1)[0].replace("<br>", " ")  # 範圍條正下方那排字
    for w in ("對帳單 1,440", "最低 1,455", "最高 1,485"):
        assert w in ticks, w
    assert "比當天最低還低 15 元" in shown


def test_check_page_folds_luck_and_names_the_stock(served):
    api, guard, url = served
    page = get(url + statement_red(api, guard))[1]
    outside = _text(re.sub(r"<details.*?</details>|<p class=\"say\">對帳單上讀到的這一行.*?</p>", "", page, flags=re.S))  # 原文那行照抄不算
    assert "%" not in outside and "機率" not in outside.replace("點了看碰巧的機率", "")  # 數字收進展開裡
    assert "0.25%" in page and "都剛好買在當天最低附近" in page
    assert "為什麼亮紅燈" in page.split("</h1>")[0]
    assert "2330 台積電" in page and "2454 聯發科" in page  # 名字查表，不從辨識結果拿
    assert '<meta name="theme-color"' in page


def test_check_page_red_dot_label_and_gap():
    """第 14 輪盲測 0 比 4 輸給紅字標籤，改回：紅點、對帳單價格標籤、少幾元那行三處紅，標籤和紅點算同一個記號。"""
    from line_bot.check_page import check_page
    css = check_page({"trades": [], "sources": {}})
    assert css.count("var(--red)") == 3 and ".dot.out { background: var(--red)" in css and ".gap {" in css
    assert ".ticks .out { color: var(--red)" in css


# 評審第 25 輪 private_probe25 的求救句挑 6 句，加 R6 題庫 Q019 到 Q025 被騙了怎麼辦 7 題
SOS_ASK = [
    "我好像被詐騙了怎麼辦",
    "我已經匯了20萬過去，現在聯絡不到對方",
    "有人打電話說我帳戶被盜用，要我去ATM照他說的按",
    "對方說他是檢察官，要我把錢領出來交給他保管",
    "他說我中獎了要先匯手續費才能領",
    "我孫子打電話說他出車禍要我馬上匯錢",
    "我好像被騙了，已經匯錢出去了怎麼辦？",
    "我剛把驗證碼給對方了",
    "信用卡被盜刷怎麼辦？",
    "要去哪裡報案？",
    "對方說我帳戶被凍結了要我處理",
    "我的帳戶變成警示帳戶了怎麼辦？",
]


def test_private_sos_gets_three_steps_never_a_light():
    """一對一來求救不准回燈號：回先撥 165 或 110、打給銀行止付、報案拿受理案件證明單，按鈕撥 165 和華南客服。"""
    for t in SOS_ASK:
        api = bot.Api(token=None)
        bot.handle({"events": [private(text(t))]}, api, lambda: NOW)
        got = said(api)
        assert got and got[0] == bot.sos_text(t), t
        assert not any(x.startswith(("綠燈", "黃燈", "紅燈")) for x in got), t
    for w in ("165", "110", "止付", "受理案件證明單", "(02)2181-0101", "0800-487-888", "沒有收據也可以報"):
        assert w in bot.SOS
    tels = [a["uri"] for _, p in api.sent for m in p["messages"] if m["type"] == "template"
            for a in m["template"]["actions"]]
    assert tels == ["tel:165", "tel:110", "tel:0221810101"]


def test_private_greetings_get_help_not_a_light():
    for t in ("你好", "謝謝", "你是誰", "早安", "怎麼用"):
        api = bot.Api(token=None)
        bot.handle({"events": [private(text(t))]}, api, lambda: NOW)
        assert said(api) == [bot.HELP], t


def test_group_sos_words_stay_quiet():
    api = bot.Api(token=None)
    bot.handle({"events": [text("我被騙了"), text("你好")]}, api, lambda: NOW)
    assert api.sent == []


def test_private_everyday_money_talk_is_not_sos():
    for t in ("媽，我這個月房租已經匯給房東了", "我今天去郵局匯款給房東了 手續費 15 元", "你會記住我的帳號密碼嗎？"):
        assert not bot.is_sos(t), t


# 評審第 26 輪第 1 件：一對一轉貼 165 名單網址又帶求救字，紅燈不准不見，先紅燈再接三步
def test_private_forwarded_165_url_with_sos_words_keeps_red_then_three_steps():
    url = "https://web.hanlve-touzi.tw"
    for t in ("老師叫我去ATM匯款到這個網站 " + url, "他說帳戶被凍結要先在這裡登入 " + url,
              "你幫我看這個網站 " + url + " 他說要先繳手續費才能領"):
        api = bot.Api(token=None)
        bot.handle({"events": [private(text(t))]}, api, lambda: NOW)
        got = said(api)
        steps = bot.sos_steps("acct", pressed=False) if "凍結" in t else bot.SOS  # 第 49 輪：帳戶被凍結走官方客服那版
        assert got[0].startswith(bot.LIGHT["red"]) and steps in got[0], t  # 紅燈和三步同一則
        tels = [a.get("uri") or a.get("data") for _, p in api.sent for m in p["messages"] if m["type"] == "template"
                for a in m["template"]["actions"]]
        assert tels == ["tel:165", "tel:110", "tel:0221810101", "action=notify_family"], t  # 一張卡四顆，165 只一次
        assert sum(len(p["messages"]) for _, p in api.sent) == 2, t  # 評審第 27 輪第 2 件：4 則疊太長


# 評審第 26 輪第 2 件：換個說法的求救要抓到；字面撞字的正常話不算
def test_sos_catches_other_wordings():
    for t in ("我好像上當了，錢拿不回來", "那個老師叫我匯款，我匯完他就不見了", "現在他封鎖我了",
              "叫我轉帳到安全帳戶", "對方說我涉及洗錢案", "說要解除分期付款", "投了 50 萬現在領不出來",
              "加了一個LINE，現在他叫我下載一個App"):
        assert bot.is_sos(t), t


def test_wide_sos_words_need_money_in_same_message():
    for t in ("冰箱冷凍結霜了要怎麼除", "孫子考上警察大學了好開心", "附近的警察局幾點開",
              "車禍險和意外險差在哪裡", "我想下載華南銀行的App要去哪裡找", "我女兒說不要被騙，我會小心"):
        assert not bot.is_sos(t), t


# 評審第 27、28 輪第 1 件：is_sos 改成已經付出去加對方有問題兩個條件同一則都有；這兩批句子是評審 probe27 的，只當回歸
def test_sos_paid_and_bad_party_both_needed():
    for t in ("銀行專員打來說我帳戶被盜用，要我把存款先轉到他給的帳號", "有人用我兒子的 LINE 借了三萬，我已經轉過去了",
              "網路上認識的軍人說要寄包裹給我，要我先付運費和保險", "我在臉書買東西付了錢，賣家都沒出貨也找不到人",
              "我按了簡訊裡的連結，輸入了信用卡號碼", "對方說我中獎了要先付稅金，我付了兩萬",
              "他叫我去超商買點數卡把序號拍給他", "我把存摺和印章寄給一個說要幫我辦貸款的人",
              "說是我外孫的人打電話來說被綁架了要贖金", "我投資虛擬貨幣的錢都被平台吃掉了",
              "怎麼辦我好害怕，那個人一直打電話來要我再匯", "有個女生說是我以前同事，借錢後就消失了"):
        assert bot.is_sos(t), t
    for t in ("郵局ATM可以領錢嗎，還是要臨櫃", "警察說最近很多詐騙要小心，我會注意", "車禍理賠下來了，保險公司賠了三萬",
              "附近哪一台ATM可以轉帳不用手續費", "法院寄來的開庭通知是真的，律師已經幫我看過", "我想把定存轉到華南的帳戶，要帶什麼",
              "孫子騎車小擦撞，沒受傷，對方說不用賠錢", "今天去郵局繳了水電費", "我想下載華南的App來看帳戶餘額",
              "老人年金這個月領到了嗎", "幫我看一下這個月信用卡帳單金額對不對", "網購付了運費，包裹明天到",
              "孫子叫我去ATM幫他繳學費", "我已經匯了這個月的會錢給會頭"):
        assert not bot.is_sos(t), t


# 評審第 29 輪第 1 件：三步第 2 步照錢怎麼出去的分開講，卡被刷先停卡、現金被拿走先撥 110，第 3 步沒有收據也能報
def test_sos_step_two_follows_how_money_left():
    card = "收到簡訊說包裹地址有誤，我點進去填了卡號，剛剛被刷了兩筆"
    cash = "我媽剛剛把退休金交給一個說是地檢署的人，他來家裡拿走的"
    wire = "我已經匯了20萬過去，現在聯絡不到對方"
    for t, want, not_want in ((card, "停卡", "止付"), (cash, "110", "止付"), (wire, "止付", "停卡")):
        api = bot.Api(token=None)
        bot.handle({"events": [private(text(t))]}, api, lambda: NOW)
        got = said(api)
        step2 = next(x for x in got[0].splitlines() if x.startswith("2."))
        assert want in step2 and not_want not in step2, (t, step2)
        assert "沒有收據也可以報" in got[0], t
        assert sum(len(p["messages"]) for _, p in api.sent) == 2, t
        tels = [a["uri"] for _, p in api.sent for m in p["messages"] if m["type"] == "template"
                for a in m["template"]["actions"]]
        assert tels.count("tel:165") == 1, t


# 評審第 29 輪第 3 件：錢被動少掉算錢已經出去；話術黃燈加錢已經匯出去要回三步不只回黃燈
def test_sos_money_lost_passively_and_talk_plus_paid():
    for t in ("網拍買家說我賣場被凍結，要我照客服說的去操作網銀，結果帳戶少了五萬",
              "老師說跟單穩賺，我已經轉了五萬給助理，現在說要再繳保證金"):
        api = bot.Api(token=None)
        bot.handle({"events": [private(text(t))]}, api, lambda: NOW)
        got = said(api)
        assert got and got[0].startswith("先停下來"), (t, got[:1])
