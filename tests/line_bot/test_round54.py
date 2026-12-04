"""第 54 輪 JUDGE_53 第 1 件：講明錢或東西已經交給對方的，第一則就三步，不再反問；講明不是有人叫的交給大腦。全程不叫 Bedrock、不連 LINE。"""
import pytest

from test_bot import bot


@pytest.mark.parametrize("t,step2", [
    ("糟糕了我買便宜金條，照他說的去超商買點數，號碼照片都給他了，現在叫我再買一張才出貨，這是不是沒了。", "110"),
    ("爸爸照假客服說的在 ATM 操作退款，結果轉了兩筆出去，他還留在機器前等對方回電，我現在要叫他先做哪件事？", "止付"),
    ("有人假扮我用新號碼向爸爸借急用，他已經把現金交給來拿的人，我剛跟他碰面才發現，對方還約明早再拿一次。", "110"),
    ("我拿現金去 ATM 存給對方", "止付"),
    ("我把現金存進他給我的帳戶了", "止付"),
    ("我把現金存給那個專員了", "止付"),  # 陌生審查 review54 第 3 點
    ("我想先了解，客服叫我去 ATM 操作解除分期付款，說要先轉帳驗證。", "先停下來"),  # 第 4、5 點：想先了解、不是有人叫不准蓋掉
    ("不是有人叫我轉帳，是客服叫我去 ATM 操作解除分期付款。", "先停下來"),
])
def test_said_already_gave_gets_three_steps_first(t, step2):
    assert bot.is_sos(t), t
    s = bot.sos_text(t)
    assert s.startswith("先停下來") and step2 in s, s


def test_just_wants_to_understand_goes_to_brain():
    t = "新聞一直講把錢轉到安全帳戶，我爸問銀行到底有沒有這種服務，我想先弄懂再跟他解釋，不是有人正在叫他匯。"
    assert not bot.is_sos(t) and not bot.is_weak(t), t


@pytest.mark.parametrize("t", ["我在ATM匯了房租給房東", "我去超商買點數給孫子玩遊戲", "我買了醬油，媽媽叫我再買一瓶",
                               "我兒子幫我把現金存進我自己的帳戶", "去ATM領錢給孫子",
                               "我買了點數給孫子玩遊戲。", "我把房租存進他給我的帳戶了，他是我的房東。",  # review54 第 1、2 點
                               "我買了點數給他玩遊戲，他是我孫子。", "我把現金存給他了，他是我老公。",  # review54b 四點
                               "我把現金存進他的帳戶了，他是我的房東。", "我買了萬聖節服裝，準備假扮吸血鬼。"])
def test_everyday_not_three_steps(t):
    assert not bot.is_sos(t), t
