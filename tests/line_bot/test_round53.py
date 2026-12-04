"""第 53 輪 JUDGE_52 第 2 件加第 3 件：現金存進對方給的帳號、提款卡被人拿走直接三步；姓名遮罩補三種、兩句不誤遮；
一對一按通知家人的推播寫一對一，不寫群組。全程不叫 Bedrock、不連 LINE。"""
import sys
from pathlib import Path

import pytest

from test_bot import bot

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from mask import mask  # noqa: E402

from test_round52 import ELDER, GROUP, run, to_kid  # noqa: E402


@pytest.mark.parametrize("t,step2", [
    ("阿公拿二十萬現金去超商 ATM 存到對方給的帳號了", "止付"),
    ("剛剛有人來收我的提款卡，卡拿走了", "掛失停用"),
])
def test_money_or_card_already_gone_gets_three_steps(t, step2):
    assert bot.is_sos(t), t
    s = bot.sos_text(t)
    assert s.startswith("先停下來") and step2 in s, s


@pytest.mark.parametrize("t", ["提款卡不見了", "我把提款卡拿去銀行換新的", "我去ATM存錢到自己的帳戶"])
def test_everyday_card_and_deposit_not_three_steps(t):
    assert not bot.is_sos(t), t


@pytest.mark.parametrize("t,name", [
    ("我叫王大明想問，有人說我中獎", "王大明"),
    ("王芳說要我匯款", "王芳"),
    ("我叫陳美華想問一下", "陳美華"),
])
def test_mask_names(t, name):
    out = mask(t)
    assert name not in out and "〔姓名〕" in out, out


@pytest.mark.parametrize("t", ["黃昏時說好的", "游泳池說要漲價", "何時說好的", "曾經說過", "不能跟任何人說", "收到簡訊說包裹地址有誤", "賣我茶葉的人說要扣款"])
def test_mask_leaves_words(t):
    assert mask(t) == t


def test_private_notify_says_private_not_group():
    g, api, ev, say, _ = run()
    say(ELDER, "這個網站可以投資嗎 https://web.hanlve-touzi.tw/vip")
    ev(ELDER, type="postback", postback={"data": "action=notify_family"})
    (p,) = to_kid(api.sent)
    assert "一對一" in p and "群組" not in p, p


def test_group_notify_still_says_group():
    g, api, ev, say, _ = run()
    say(GROUP, "這個網站可以投資嗎 https://web.hanlve-touzi.tw/vip")
    ev(GROUP, type="postback", postback={"data": "action=notify_family"})
    (p,) = to_kid(api.sent)
    assert "群組" in p, p


# 陌生審查 review53：5 點都成立
@pytest.mark.parametrize("t", ["提款卡沒有被人拿走，只是我放在抽屜裡", "我太太說她拿走我的提款卡，幫我去領生活費"])
def test_review53_card_not_taken_by_stranger(t):
    assert not bot.is_sos(t), t


@pytest.mark.parametrize("t,want", [
    ("我是周末想去銀行，不是今天", "我是周末想去銀行，不是今天"),
    ("他拿黃金跟我換現金", "他拿黃金跟我換現金"),
    ("我叫王芳想要問一下投資的事", "我叫〔姓名〕想要問一下投資的事"),
])
def test_review53_mask(t, want):
    assert mask(t) == want
