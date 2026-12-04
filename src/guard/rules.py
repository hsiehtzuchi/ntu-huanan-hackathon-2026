"""帳戶防護規則：純程式判斷，不叫 AI，同一筆匯款永遠同一個結果。

規則只有四個欄位（PRD 第 3 段）：
| 欄位 | 型別 | 意思 |
|---|---|---|
| new_payee_only | bool | True 只管第一次匯的帳戶；False 任何帳戶都管 |
| min_amount | int 1 到 1 億 | 金額到這個數就擋，含這個數 |
| hold_hours | int 1 到 168 | 擋下後等幾小時 |
| contact | str 1 到 20 字 | 通知誰 |

AI 翻出來的規則一律先過 parse_rule，格式不對就拒收；反問句由 confirm_text 從規則產生，不用 AI 寫的句子。
"""
import json
from datetime import timedelta

COOLDOWN = timedelta(hours=24)        # 關保護、放寬規則的冷靜期
NEW_PAYEE_DAYS = 30                   # 第一次匯款未滿 30 天的帳戶仍算新帳戶
NEW_REASON = "這個帳戶第一次匯"
# 可切換的設定（DIRECTION 14:0x 第 2 條，使用者還沒定，先照總管建議），只管匯款，不管關保護和放寬
SETTINGS = {"no_reply": "counter",    # 家人到期沒回：counter 要到分行臨櫃辦；auto 時間到自動放行
            "owner_confirm": True}    # 家人按放行之後，本人要再按一次確認才送出
FIELDS = {"new_payee_only": bool, "min_amount": int, "hold_hours": int, "contact": str}


class RuleError(ValueError):
    pass


def parse_rule(raw):
    """AI 回的字串或 dict → 合格規則；不合格就丟 RuleError。"""
    try:
        rule = json.loads(raw) if isinstance(raw, str) else raw
    except json.JSONDecodeError as e:
        raise RuleError(f"不是 JSON：{e}") from e
    if not isinstance(rule, dict) or set(rule) != set(FIELDS):
        raise RuleError(f"欄位要剛好是 {sorted(FIELDS)}")
    for k, t in FIELDS.items():
        # bool 是 int 的子類別，要分開擋
        if type(rule[k]) is not t:
            raise RuleError(f"{k} 型別要是 {t.__name__}")
    if not 1 <= rule["min_amount"] <= 100_000_000:
        raise RuleError("min_amount 要在 1 到 1 億")
    if not 1 <= rule["hold_hours"] <= 168:
        raise RuleError("hold_hours 要在 1 到 168")
    contact = rule["contact"].strip()  # 前後空白不算，免得同一個人被當成換聯絡人
    if not 1 <= len(contact) <= 20:
        raise RuleError("contact 要 1 到 20 字")
    return {**rule, "contact": contact}


def money(n):
    return f"{n // 10000} 萬元" if n % 10000 == 0 else f"{n:,} 元"


def confirm_text(rule):
    who = "第一次匯的帳戶" if rule["new_payee_only"] else "任何帳戶"
    return (f"所以是匯給{who}、金額 {money(rule['min_amount'])}以上，"
            f"就先等 {rule['hold_hours']} 小時並通知{rule['contact']}，對嗎")


def is_new_payee(known, payee, now):
    first = known.get(payee)
    return first is None or now - first < timedelta(days=NEW_PAYEE_DAYS)


def check(rule, known, transfer, now):
    """rule 是 None 代表沒開保護。known 是 {帳號: 第一次匯款時間}。"""
    amount, payee = transfer.get("amount"), transfer.get("payee")
    if type(amount) is not int or amount <= 0 or not payee:
        raise RuleError("匯款要有正整數金額和收款帳號")
    no = {"hold": False, "reasons": [], "until": None, "notify": None}
    if rule is None or amount < rule["min_amount"]:
        return no
    reasons = []
    if rule["new_payee_only"]:
        if not is_new_payee(known, payee, now):
            return no
        reasons.append(NEW_REASON)
    reasons.append(f"金額 {money(amount)}，到了你設的 {money(rule['min_amount'])}")
    return _hold("transfer", transfer, reasons, now + timedelta(hours=rule["hold_hours"]), rule["contact"])


def _hold(kind, payload, reasons, until, notify):
    return {"hold": True, "kind": kind, "payload": payload, "reasons": reasons,
            "until": until, "notify": notify, "family": None}


def stricter_or_same(new, old):
    """new 擋得到的匯款是不是至少包含 old 擋得到的。換聯絡人算放寬。"""
    if new is None:
        return old is None
    if old is None:
        return True
    return (new["min_amount"] <= old["min_amount"]
            and new["hold_hours"] >= old["hold_hours"]
            and (old["new_payee_only"] or not new["new_payee_only"])
            and new["contact"] == old["contact"])


def request_change(old, new, now):
    """收緊立刻生效；關保護或放寬要等冷靜期，通知舊聯絡人。new 是 None 代表關保護。"""
    if stricter_or_same(new, old):
        return {"apply_now": True, "hold": None}
    why = "要關掉帳戶防護" if new is None else "要放寬帳戶防護規則"
    return {"apply_now": False, "hold": _hold("change", new, [why], now + COOLDOWN, old["contact"])}


def family(hold, choice, now):
    """家人按 release 我問過了放行，或 stop 先擋著改臨櫃。時間到以後按的不算。"""
    if choice not in ("release", "stop"):
        raise RuleError("家人只能按 release 或 stop")
    if status(hold, now) != "waiting":
        return hold
    return {**hold, "family": choice}


def status(hold, now, cfg=SETTINGS):
    """waiting 還在等；confirm 家人放行了、等本人再按一次；done 放行或生效；counter 要到分行臨櫃辦。
    兩個設定只管匯款；關保護和放寬是本人自己要的，家人放行或冷靜期到就生效。"""
    pay = hold["kind"] == "transfer"
    if hold["family"] == "stop":
        return "counter"
    if hold["family"] == "release":
        return "confirm" if pay and cfg["owner_confirm"] and not hold.get("owner_ok") else "done"
    if now >= hold["until"]:
        return "counter" if pay and cfg["no_reply"] != "auto" else "done"
    return "waiting"


def owner_confirm(hold, now, cfg=SETTINGS):
    """家人放行之後本人再按一次確認；不是在等本人確認的時候按，不算。"""
    if status(hold, now, cfg) != "confirm":
        return hold
    return {**hold, "owner_ok": True}


def notify_text(hold, owner):
    """通知家人的那一則，固定格式。帳號只露尾號 4 碼。"""
    when = hold["until"].strftime("%m/%d %H:%M")
    # 關保護的按鈕叫同意關掉保護，免得家人以為又在放行一筆匯款
    yes = "我問過了放行" if hold["kind"] == "transfer" else "同意關掉保護" if hold["payload"] is None else "同意放寬規則"
    ask = f"請先打給{owner}問清楚，再按{yes}或先擋著"
    if hold["kind"] == "change":
        return f"{owner}{hold['reasons'][0]}，冷靜期到 {when} 才生效。{ask}"
    t = hold["payload"]
    why = f"，{NEW_REASON}" if NEW_REASON in hold["reasons"] else ""
    return f"{owner}要匯 {money(t['amount'])}到尾號 {t['payee'][-4:]} 的帳戶{why}，先等到 {when}。{ask}"
