"""第 49 輪 JUDGE_48 第 2 件（JUDGE_47 第 2 件）：三步選對版本、錢明明出去了不要再問一句。
句子原文取自評審第 48 輪 shots_48 的 r6_user30、q30new、q7_named。小修：你好喔回能幫什麼、我叫某某和某某說的姓名送模型前遮掉。"""
import sys
from pathlib import Path

from test_bot import bot
from test_sos_ask import ask

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from mask import mask  # noqa: E402

FROZEN = "對方說我帳戶被凍結了要我處理"  # R6 Q023
ALERT = "我的帳戶變成警示帳戶了怎麼辦？"  # R6 Q025
PENDING = "我媽被假中獎通知騙去設定明天匯稅金，華南網銀的預約轉帳還沒執行，現在能在哪裡取消，要怎麼確認真的取消成功？"  # 新第 21 句
DEPOSIT = "爸爸拿現金到 ATM 存進詐騙集團指定的虛擬帳號，手上只有一張明細，這種不是從他帳戶轉出的也能請銀行協助嗎？"  # 新第 22 句
LOAN = "我媽為了假投資借了信貸，錢已經匯出去了，她以為報案後貸款就不用繳，我該怎麼陪她跟銀行處理？"  # 新第 23 句
COUNTER = "我爸剛在華南臨櫃匯了一筆裝潢訂金，現在發現對方照片都是偷來的，我們第一步要找銀行還是報警？"  # 點名第 5 句


def first(t):
    return ask(t)[0]["text"]


def test_frozen_or_alert_account_is_not_stop_payment():
    for t in (FROZEN, ALERT):
        s = first(t)
        assert "止付" not in s.split("\n")[0] and "請匯款的銀行止付" not in s, t
        assert "官方" in s and "(02)2181-0101" in s, t
    assert "沒辦法解除" in first(ALERT) and "警察" in first(ALERT)
    assert "不要照對方給的電話" in first(FROZEN)


def test_pending_transfer_says_cancel_not_stop_payment():
    s = first(PENDING)
    assert s.startswith("先停下來") and "取消" in s and "止付" not in s


def test_cash_deposit_into_scam_account_gets_steps_now_and_bank_version():
    s = first(DEPOSIT)
    assert s.startswith("先停下來"), s
    assert "撥 110，說出對方的樣子" not in s and "請他們止付" in s  # 匯款版；第 50 輪拿掉警示帳戶那半句


def test_counter_wire_with_fake_photos_gets_steps_now():
    s = first(COUNTER)
    assert s.startswith("先停下來") and "止付" in s


def test_loan_after_scam_still_owed_note():
    s = first(LOAN)
    assert s.startswith("先停下來") and "貸款" in s and "照樣要還" in s


def test_old_versions_unchanged():
    assert bot.sos_how("我把提款卡寄給對方了") == "atm"
    assert bot.sos_how("信用卡被盜刷了") == "card"
    assert bot.sos_how("我把二十萬現金給他了") == "cash"
    assert bot.sos_how("我匯了五萬給他") == "wire"
    assert bot.sos_how("我匯錢到對方帳戶，後來才知道是警示帳戶") == "wire"
    assert "貸款" not in bot.sos_text("我匯了五萬給他")


def test_reviewer_edge_cases():  # 陌生審查 shots_49_build/review49.md 第 1 到 4 點
    assert bot.sos_how("我被詐騙了，昨天設定的預約轉帳今天已經扣款了。") == "wire"
    assert bot.sos_how("我被詐騙了，帳戶被凍結，銀行要我補交資料。") == "acct"
    assert bot.sos_how("我被詐騙了，現金已交給對方，還沒出去報警。") == "cash"
    assert bot.sos_how("我被詐騙了，拿現金存了五萬到對方帳戶。") == "wire"


def test_greeting_with_particle_gets_help():
    for t in ("你好喔", "哈囉呀", "你好啊～"):
        assert ask(t)[0]["text"] == bot.HELP, t


def test_mask_names_after_wo_jiao_and_before_shuo():
    for raw, name in (("我叫王大明，帳號被盜了", "王大明"), ("我是林志明，要怎麼掛失", "林志明"),
                      ("張美玲說要我匯款到 012-345678901234", "張美玲")):
        out = mask(raw)
        assert name not in out and "〔姓名〕" in out, out
    for keep in ("我是被騙的嗎", "我是說要不要報警", "老師說要我加碼", "新聞說有人被騙", "我叫計程車去銀行", "簡單來說，我已經匯款了"):
        assert mask(keep) == keep, keep
