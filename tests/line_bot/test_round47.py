"""第 47 輪 JUDGE_46 第 1 件：單純發問不准回三步。全程離線，不准叫 Bedrock。
新聞說、電視講、只是想問、如果、要按哪，或結尾是嗎、ㄇ、呢、啊、問號，又沒講錢或卡已經出去，就交給大腦。"""
import pytest
from test_bot import bot
from test_sos_ask import ask

from cs_brain import brain

ASKS = (  # 評審 shots_46 點名：上輪 4 句、點名 4 句、新 5 句
    "有人用視訊給我看一張法院的紙，說我不能跟兒女講，不然一起抓，這種也是假檢警ㄇ？",
    "我捐香油錢以後有人打來，說不去提款機設定就會每個月一直捐，這也是那個解除分期的騙法嗎？",
    "你下面好多小格子，我怕按錯把錢轉走，查詐騙到底要按哪一格啊？",
    "如果這個帳號說要先輸入網銀密碼或簡訊驗證碼才能啟用家人防護，是不是就該停下來，不管它有沒有華南標誌？",
    "你好喔，我女兒叫我加這個，請問這裡是專門幫我們看有沒有被騙的嗎？",
    "電視講的假檢警是怎樣，真的警察會叫人把定存領出來，交給他們保管ㄇ？",
    "我想買一台便宜的電鍋，賣的人說先匯款到私人戶頭才出貨，這種是假網拍嗎？",
    "買按摩椅那間打來，說店員弄錯變成每個月都要扣錢，要我去提款機取消，提款機真的能取消分期喔？",
    "我爸不太會設定手機，我可以在自己的手機幫他完成家人綁定嗎，怎麼做才不會變成冒用他的身分？",
    "人家傳一段錄音叫我去匯款，我不會把聲音變成字，可以直接轉傳來給你聽嗎？",
    "新聞說有人領錢時被教要跟行員說是修房子，其實是要交給辦案的人，這種假檢警為啥還要教人說謊啊？",
    "我跟團買水果，團主說退款要先填提款卡密碼，不是只要知道我的戶頭就能退錢了嗎？",
    "我只是想問清楚，ATM 要是真的能解除分期，選單裡應該會有那個按鈕吧，還是根本沒這項功能？",
    "我住的附近那間華南搬走了，提款卡要重設密碼，可以找別間分行辦嗎，要帶印章嗎？",
)
GONE = (  # 問號結尾但錢或卡已經出去，照舊第一則三步
    "媽媽昨天分三次匯錢給假投資平台，現在才願意讓我幫忙，報案時要把每筆收據跟聊天紀錄怎麼整理才完整？",
    "爸爸被騙匯款後，又有人說付手續費就能幫他追回來，還傳了追回成功的證明，這時候我們該怎麼處理？",
    "我媽為了假投資借了信貸，錢已經匯出去了，她以為報案後貸款就不用繳，我該怎麼陪她跟銀行處理？",
    "媽媽在假的華南登入頁輸入網銀密碼和驗證碼，現在還沒看到扣款，是先改密碼就夠了，還是要請銀行暫停哪些功能？",
    "我爸把提款卡交給說要幫忙領補助的人，連密碼都講了，他本人又不在我旁邊，我能先替他通報嗎，後續要怎麼查有沒有被拿去做別的交易？",
    "我被騙了怎麼辦？",
)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.delenv("LINE_BRAIN", raising=False)
    monkeypatch.setenv("OFFLINE", "1")

    def boom(*a, **k):
        raise AssertionError("測試不准送 Bedrock")
    monkeypatch.setattr(brain, "bedrock", boom)
    monkeypatch.setattr(bot, "_brain_last", {})


def _three(msgs):
    return any(m.get("text", "").startswith("先停下來") for m in msgs)


@pytest.mark.parametrize("t", ASKS)
def test_plain_question_no_three_steps_no_ask(t):
    msgs = ask(t)
    assert not _three(msgs), t
    assert all(m.get("text") != bot.SOS_ASK for m in msgs), t
    items = (msgs[-1].get("quickReply") or {}).get("items", [])
    assert any(i["action"].get("data") == "action=sos_gave" for i in items), t  # 猜錯的人照樣一按就到


@pytest.mark.parametrize("t", GONE)
def test_question_with_loss_still_three_steps(t):
    assert _three(ask(t)), t


def test_deposit_to_scammer_question_gets_steps():  # 第 49 輪 JUDGE_48 第 2 件：錢已經存進詐騙帳號，不再問一句，直接三步
    assert _three(ask("爸爸拿現金到 ATM 存進詐騙集團指定的虛擬帳號，手上只有一張明細，這種不是從他帳戶轉出的也能請銀行協助嗎？"))


def test_kidnap_says_call_the_child_first():
    msgs = ask("有人說兒子被綁架要我匯錢怎麼辦")
    assert _three(msgs)
    assert "打給" in msgs[0]["text"] and "本人" in msgs[0]["text"]
