"""第 50 輪小修：JUDGE_49 第 3 件，匯款版第 2 步不要叫長輩請銀行把對方帳戶通報成警示帳戶（R6 使用者第 19 題被判混淆止付和警示通報）。"""
from test_bot import bot


def test_wire_step2_stop_payment_without_alert_account_mixup():
    s = bot.SOS_STEP2["wire"]
    assert "止付" in s and "配合警方" in s
    assert "通報成警示帳戶" not in s
