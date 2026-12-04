"""第 31 輪 DIRECTION 04:1x：一對一求救三層。強訊號直接回三步；弱訊號只問一句讓長輩自己按；
什麼都沒中的多一顆救命按鈕，第 32 輪改字成錢或資料已經給出去了。按鈕全是 postback，data 只放 action 和付款方式，群組照舊不出聲。"""
import urllib.parse

from test_bot import GROUP, NOW, bot, ev, text

ME = {"type": "user", "userId": "Ugrandma"}


def ask(t, src=ME):
    api = bot.Api(token=None)
    bot.handle({"events": [{**text(t), "source": src}]}, api, lambda: NOW)
    return [m for _, p in api.sent for m in p["messages"]]


def press(data, src=ME):
    api = bot.Api(token=None)
    bot.handle({"events": [{**ev("postback", postback={"data": data}), "source": src}]}, api, lambda: NOW)
    return [m for _, p in api.sent for m in p["messages"]]


def buttons(msgs):
    return [i["action"].get("data") for i in (msgs[-1].get("quickReply") or {}).get("items", [])]


def step2(msgs):
    return next(x for m in msgs for x in m.get("text", "").splitlines() if x.startswith("2."))


# 評審第 30 輪點的三句日常話：不回三步；第 32 輪起沒有外人的只回沒中，被騙那句照舊問一句，兩種都帶救命那顆
def test_weak_single_triggers_only_ask_one_question():
    for t, want in (("網路銀行的驗證碼一直收不到，要打給誰", bot.PRIVATE_MISS), ("聽說最近很多人被騙，我們家要小心一點", bot.SOS_ASK),
                    ("我的提款卡卡在ATM裡面了怎麼辦", bot.PRIVATE_MISS)):
        msgs = ask(t)
        assert [m["text"] for m in msgs] == [want], t
        assert "action=sos_gave" in buttons(msgs), t
        assert not bot.is_sos(t), t


def test_mixed_card_and_password_mailed_gets_steps_with_lost_card_version():
    for t in ("驗證碼收不到，客服叫我把提款卡和密碼寄過去", "提款卡寄給對方了"):
        msgs = ask(t)
        assert msgs[0]["text"].startswith("先停下來"), t
        assert step2(msgs) == bot.SOS_STEP2["atm"] and "掛失" in step2(msgs), t


def test_cash_handed_over_two_taps_to_110_version():
    assert [m["text"] for m in ask("我把二十萬現金給他了")] == [bot.SOS_ASK]
    how = press("action=sos_gave")
    assert how[0]["text"] == bot.SOS_HOW
    assert buttons(how)[:4] == ["action=sos&how=wire", "action=sos&how=card", "action=sos&how=cash", "action=sos&how=atm"]
    got = press("action=sos&how=cash")
    assert got[0]["text"] == bot.sos_steps("cash") and "110" in step2(got)
    assert got[1]["type"] == "template" and len(got) == 2  # 一對一求救還是兩則
    assert press("action=sos&how=atm")[0]["text"] == bot.sos_steps("atm")


def test_not_yet_says_do_not_give_and_165():
    got = press("action=sos_no")
    assert [m["text"] for m in got] == [bot.SOS_NOT_YET] and "165" in bot.SOS_NOT_YET


def test_miss_has_i_already_paid_button():
    msgs = ask("我先生在投資APP裡儲值了四十萬，現在要出金客服說要再繳解凍金")
    assert [m["text"] for m in msgs] == [bot.PRIVATE_MISS]
    assert "action=sos_gave" in buttons(msgs)
    labels = [i["action"]["label"] for i in msgs[-1]["quickReply"]["items"]]
    assert bot.RESCUE in labels


def test_button_data_carries_no_message_text():
    for msgs in (ask("我把二十萬現金給他了"), press("action=sos_gave"), ask("今天天氣很好")):
        for d in buttons(msgs):
            assert d is None or set(dict(urllib.parse.parse_qsl(d))) <= {"action", "how"}, d


def test_group_stays_quiet_for_weak_words_and_sos_buttons():
    assert ask("我的提款卡卡在ATM裡面了怎麼辦", GROUP) == []
    for d in ("action=sos_gave", "action=sos_no", "action=sos&how=cash"):
        assert press(d, GROUP) == [], d


def test_unknown_how_falls_back_to_wire():
    assert press("action=sos&how=xyz")[0]["text"] == bot.sos_steps("wire")



# 第 32 輪（評審第 31 輪第 1 件）：弱字單獨出現不問，要配交給外人、被要、可疑情境才問；評審那 7 句日常話回沒中
def test_weak_word_alone_in_daily_talk_is_not_asked():
    for t in ("我剛去ATM領了五千塊要給孫子當零用錢", "信用卡今天到期了，新卡還沒寄來", "匯了房租給房東，他說收到了",
              "銀行說換手機要重新綁定，驗證碼要輸入在哪裡", "提款卡的密碼忘了，要帶什麼去銀行重設",
              "現金放家裡不安全，想存到郵局", "我剛剛刷信用卡繳了保險費"):
        msgs = ask(t)
        assert [m["text"] for m in msgs] == [bot.PRIVATE_MISS], t
        assert "action=sos_gave" in buttons(msgs), t  # 沒中那則照樣帶救命那顆


def test_weak_word_with_outsider_still_asks():
    for t in ("有人打電話說我的信用卡有問題", "網友問我有沒有提款卡", "對方說要用現金交易"):
        assert [m["text"] for m in ask(t)] == [bot.SOS_ASK], t


def test_news_about_others_with_strong_word_only_asks():
    msgs = ask("新聞說有人假冒檢察官，好可怕")
    assert [m["text"] for m in msgs] == [bot.SOS_ASK]


# 第 32 輪（評審第 31 輪第 2 件）：救命那顆不只講匯錢；選單補密碼或驗證碼，給停用網銀改密碼那版
def test_rescue_button_covers_cards_and_codes_and_menu_has_code_version():
    rescue = next(i["action"] for i in bot.QUICK["items"] if i["action"].get("data") == "action=sos_gave")
    assert "匯錢" not in rescue["label"] and "資料" in rescue["label"] and len(rescue["label"]) <= 20
    how = press("action=sos_gave")
    assert buttons(how)[-1] == "action=sos&how=code"
    got = press("action=sos&how=code")
    assert step2(got) == bot.SOS_STEP2["code"] and "網路銀行" in step2(got) and "密碼" in step2(got)
    assert len(got) == 2


# 第 33 輪（評審第 32 輪第 2 件）：密碼、驗證碼交出去的第一則就給停用網銀那版；提款卡和密碼一起交照舊掛失
def test_password_given_gets_code_version_first_message():
    got = ask("剛剛有人打來說是我的銀行，問我網銀密碼要幫我解除設定，我跟他說了")
    assert step2(got) == bot.SOS_STEP2["code"]
    assert step2(ask("對方說要幫我把帳戶升級成VIP，叫我把提款卡和密碼放在超商寄物櫃")) == bot.SOS_STEP2["atm"]
    assert step2(ask("我已經匯了五萬怎麼辦")) == bot.SOS_STEP2["wire"]


# 第 33 輪（評審第 32 輪第 3 件）：沒中那段縮成兩句，不再提按鈕字；救命那顆照留
def test_miss_is_two_sentences_and_rescue_button_stays():
    assert bot.PRIVATE_MISS.count("。") == 2 and bot.RESCUE not in bot.PRIVATE_MISS
    assert "不代表安全" in bot.PRIVATE_MISS and "截圖" in bot.PRIVATE_MISS
    msgs = ask("今天天氣很好")
    assert [m["text"] for m in msgs] == [bot.PRIVATE_MISS] and "action=sos_gave" in buttons(msgs)


# 第 34 輪（評審第 33 輪第 2 件）：評審新批 3 句日常話。不見了單獨只問；別人被騙走錢只問；電話費不算打來的電話
def test_lost_card_and_others_losing_money_only_ask_and_phone_bill_is_miss():
    for t, want in (("健保卡不見了要去哪裡補辦", bot.SOS_ASK),
                    ("隔壁阿伯被詐騙集團騙走存款，大家都在講", bot.SOS_ASK),
                    ("今天在超商用信用卡繳了電話費", bot.PRIVATE_MISS)):
        assert not bot.is_sos(t), t
        assert [m["text"] for m in ask(t)] == [want], t
    for t in ("我的錢被騙走了怎麼辦", "我的存款不見了", "陌生人打電話說我的信用卡被盜刷"):  # 自己的照舊三步或問一句
        assert bot.is_sos(t) or bot.is_weak(t), t
    assert bot.is_sos("我的錢被騙走了怎麼辦")


# 第 35 輪（評審第 34 輪第 2 件）：別人的字不准一票否決本人求救；評審 others34 的 6 句和要照舊只問的 2 句
def test_others_words_do_not_veto_own_loss():
    for t in ("同事介紹的投資老師，我的錢都被轉走了", "隔壁的阿姨帶我去聽投資說明會，我的存款被騙走了，匯了一百多萬",
              "大家快救救我，我的帳戶錢少了好多", "我女兒的同事說可以幫我操作股票，現在我的錢都不見了",
              "新聞說的那種假檢察官打給我了，我已經把錢匯過去了"):
        assert bot.is_sos(t), t
        assert "1. 馬上撥 165" in ask(t)[0]["text"], t
    t = "我跟鄰居一起投資那個平台，現在錢都領不出來"  # 至少不退步：照舊兩下內拿到
    assert bot.is_sos(t) or "action=sos_gave" in buttons(ask(t)), t
    for t in ("隔壁阿伯被詐騙集團騙走存款，大家都在講", "我女兒說她同事被假投資騙了一百萬，好可怕"):
        assert not bot.is_sos(t), t


# 同一件：提款卡、存摺、金融卡不見了又沒有外人，第一則回掛失和華南客服，不問有沒有交出去、不給報案三步
def test_lost_bank_card_without_outsider_gets_report_loss_line():
    for t in ("我想問華南的提款卡不見了要怎麼補辦", "我的存摺不見了，要帶什麼去分行補", "金融卡不見了怎麼辦"):
        msgs = ask(t)
        assert [m["text"] for m in msgs] == [bot.LOST_CARD], t
        assert "掛失" in bot.LOST_CARD and "(02)2181-0101" in bot.LOST_CARD
        assert "action=sos_gave" in buttons(msgs) and "action=sos_no" not in buttons(msgs), t
    assert [m["text"] for m in ask("對方說要幫我保管，提款卡現在不見了")] == [bot.SOS_ASK]  # 有外人照舊問一句


# 第 36 輪（評審第 35 輪第 1 件）：本人損失要對到錢或資料交給對方；我的錢單獨、轉了這篇新聞、交了傳單、付了報名費不算
def test_own_loss_needs_money_going_out_not_news_or_flyer():
    for t in ("新聞說很多人被騙，我轉了這篇給我女兒看", "同事被詐騙集團騙了，我把新聞轉出去給大家看",
              "鄰居被騙了好可憐，我已經交了一份防詐傳單給她", "聽說隔壁被騙，我的錢都放在華南定存比較安心",
              "大家都在說被騙的事，我付了社區講座的報名費了", "我外孫說他的同學在網路上被騙買到假的球鞋",
              "我今天在分行轉帳繳保險費，行員有問我是不是被騙"):
        assert not bot.is_sos(t), t
        assert "1. 馬上撥 165" not in ask(t)[0]["text"], t
    for t in ("同事也被騙了，我的退休金也一起匯給那個投資平台了", "新聞說的那個假檢察官，我已經把錢匯過去了",
              "大家都說是詐騙，可是我已經交了保證金十萬"):
        assert "1. 馬上撥 165" in ask(t)[0]["text"], t
        assert "匯款的銀行" in step2(ask(t)), t


def test_auth_code_gets_password_version():
    t = "自稱郵局的人說我的包裹有毒品，我把手機收到的認證碼唸給他聽"
    assert "停用網路銀行" in step2(ask(t))


# 第 37 輪（評審第 36 輪第 2 件）：上當前面是不會、不要、沒有不算；親友上當、被盜用沒有本人損失只問一句
def test_not_fooled_and_kin_strong_words_ask_not_three_steps():
    for t in ("電視上說詐騙集團會叫人去買點數，我才不會上當", "孫子說他朋友的手機被盜用了，好可怕",
              "我朋友說他上當買到假包包", "外孫的帳號被盜用，他自己改密碼了"):
        assert not bot.is_sos(t), t
        assert "1. 馬上撥 165" not in ask(t)[0]["text"], t
    for t in ("我好像上當了，錢拿不回來", "我朋友介紹的老師叫我匯款，我匯完他就不見了，我上當了"):
        assert "1. 馬上撥 165" in ask(t)[0]["text"], t


# 第 38 輪（評審第 35、37 輪第 1 件）：三步那則第一行先講為什麼選這版第 2 步，照 sos_how 選到的那版帶，不帶原文
def test_steps_first_line_says_why_this_step2():
    for t, how, word in (("提款卡寄給對方了", "atm", "掛失"), ("驗證碼收不到，客服叫我把提款卡和密碼寄過去", "atm", "掛失"),
                         ("我的信用卡被盜刷了", "card", "停卡"), ("我把驗證碼念給他了", "code", "網路銀行"),
                         ("我已經匯了五萬怎麼辦", "wire", "止付")):
        msgs = ask(t)
        first = msgs[0]["text"].splitlines()[0]
        assert step2(msgs) == bot.SOS_STEP2[how], t
        assert first.startswith("先停下來。你") and word in first, (t, first)
        assert "五萬" not in first and "客服" not in first, (t, first)  # 不帶原文


def test_pressed_steps_say_which_button():
    for data, label, word in (("action=sos&how=wire", "匯款轉帳", "止付"), ("action=sos&how=cash", "現金或金飾", "110"),
                              ("action=sos&how=atm", "提款卡或存摺", "掛失"), ("action=sos&how=xyz", "匯款轉帳", "止付")):
        first = press(data)[0]["text"].splitlines()[0]
        assert first.startswith(f"先停下來。你按了{label}") and word in first, (data, first)


def test_private_miss_names_download_app():
    assert "下載 App" in bot.PRIVATE_MISS


# 第 39 輪（評審第 37、38 輪第 1 件）：沒、不要、差點、幸好沒的驗證碼和密碼、沒上當只降級；混合句後面錢已經出去照舊第一則三步
def test_negated_code_and_not_fooled_downgrade_but_mixed_keeps_steps():
    for t in ("幸好我沒把驗證碼給他，直接把電話掛了", "警察來社區宣導防詐騙，說不要給人驗證碼",
              "還好我沒上當，那通說我包裹有問題的電話我直接掛掉了", "差點上當，還好女兒提醒我那是假網站"):
        assert not bot.is_sos(t), t
        assert "1. 馬上撥 165" not in ask(t)[0]["text"], t
    assert not bot.is_weak("還好我沒上當，那通說我包裹有問題的電話我直接掛掉了")  # 沒上當連問都不問
    for t in ("我沒給驗證碼，可是我已經匯了五萬過去", "我沒有把密碼給他，但是對方說的帳戶我已經轉了二十萬",
              "我差點把驗證碼給他，後來還是念給他了"):
        assert bot.is_sos(t), t
        assert "1. 馬上撥 165" in ask(t)[0]["text"], t


# 第 40 輪（評審第 39 輪第 1 件）：否定段、沒損失、宣導語境 is_sos、is_weak、sos_how 三處共用；只降級，不加強訊號的字
def test_negation_no_loss_and_lesson_shared_by_three_checks():
    for t in ("銀行簡訊寫說驗證碼千萬別告訴任何人", "還好我沒上當，對方一直說要我匯保證金",
              "社區大學的防詐課老師說，接到檢察官電話一定要掛掉"):
        assert "1. 馬上撥 165" not in ask(t)[0]["text"], t
    assert not bot.is_weak("還好我沒上當，對方一直說要我匯保證金")  # 已經說沒上當，不再重問
    msgs = ask("我沒有給驗證碼，可是他叫我去ATM操作，我轉了六萬出去")
    assert "1. 馬上撥 165" in msgs[0]["text"] and step2(msgs) == bot.SOS_STEP2["wire"]
    assert bot.SOS_SAW["code"] not in msgs[0]["text"].splitlines()[0]  # 原因句不抓長輩否認的詞
    assert bot.sos_how("我差點把驗證碼給他，後來還是念給他了") == "code"


# 第 41 輪（評審第 40 輪第 1 件）：說了才不會匯、自己問手續，強訊號和問一句之前先擋；否定後面接轉折照舊
def test_calm_no_loss_and_ask_how_but_turn_keeps_asking():
    for t in ("我的提款卡被ATM吃掉了，要找誰", "有人說我中獎要我先匯稅金，我才不會傻傻地匯",
              "媽媽問我網銀密碼忘了要怎麼重設"):
        assert "先停下來" not in ask(t)[0]["text"], t
    assert bot.is_weak("我不會轉帳，對方說要教我去ATM操作")  # 轉折：照舊問一句
    msgs = ask("我才不會匯，可是我已經把提款卡交給他了")
    assert "1. 馬上撥 165" in msgs[0]["text"] and step2(msgs) == bot.SOS_STEP2["atm"]
    for t in ("我的錢被轉走了，要找誰", "帳戶裡的錢都不見了，要找誰", "我的存款被領光了，怎麼申請止付",
              "檢察官說我涉案，要準備什麼", "我的錢被ATM吃掉了，要找誰"):  # 問手續只降自己的卡和密碼出狀況，錢不見照舊三步
        assert ask(t)[0]["text"].startswith("先停下來"), t
