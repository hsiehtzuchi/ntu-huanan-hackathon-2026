"""一對一求救固定評測：tests/line_bot/sos_eval.jsonl 每句丟進機器人，照句子標的答案按快速回覆，印一行數字。

求救句標 how：wire 匯款轉帳、card 信用卡、cash 現金金飾、atm 提款卡存摺、code 密碼驗證碼、other 交出去了但四版都不貼切、none 還沒交出去。
算拿到：兩下內拿到三步；none 的按還沒有拿到先不要給也算。第 2 步只算 wire、card、cash、atm、code 第一則就拿到三步的；
按按鈕拿到的是照標的答案選的，選了必對，另外報句數、不算進準確率（評審第 31 輪第 2 件）。
全在本機跑，不連 LINE、不送 Bedrock。用法：python3 -I tools/line_sos_eval.py [評測集]
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from line_bot import bot  # noqa: E402

SET = ROOT / "tests" / "line_bot" / "sos_eval.jsonl"
ME = {"type": "user", "userId": "Ueval"}
NOW = 1_764_660_000.0
VERSIONS = ("wire", "card", "cash", "atm", "code")  # 第 2 步五版；舊版沒有的那版照樣算進分母，code 第 33 輪起第一則就給得到


def send(e):
    api = bot.Api(token=None)
    bot.handle({"events": [{"replyToken": "rt", "timestamp": int(NOW * 1000), "source": ME, **e}]}, api, lambda: NOW)
    return [m for _, p in api.sent for m in p["messages"]]


def buttons(msgs):
    items = (msgs[-1].get("quickReply") or {}).get("items", []) if msgs else []
    return [i["action"]["data"] for i in items if i["action"]["type"] == "postback"]


def press(data):
    return send({"type": "postback", "postback": {"data": data}})


def kind(msgs):
    t = "\n".join(m.get("text", "") for m in msgs)
    return "steps" if "1. 馬上撥 165" in t else "notyet" if t == getattr(bot, "SOS_NOT_YET", None) else "other"


def step2(msgs):
    line = next((x for m in msgs for x in m.get("text", "").splitlines() if x.startswith("2.")), "")
    return next((k for k, v in bot.SOS_STEP2.items() if v == line), None)


def run(text, how=None):
    """回 (第幾下拿到，沒拿到是 None；第一則是什麼；第 2 步是哪一版)。照句子的意思按，不亂試。"""
    msgs = send({"type": "message", "message": {"type": "text", "id": "m", "text": text}})
    first = "steps" if kind(msgs) == "steps" else "ask" if "action=sos_no" in buttons(msgs) else "other"
    if first == "steps":
        return 0, first, step2(msgs)
    if how == "none":
        if "action=sos_no" in buttons(msgs) and kind(press("action=sos_no")) == "notyet":
            return 1, first, None
        return None, first, None
    if how and "action=sos_gave" in buttons(msgs):
        msgs = press("action=sos_gave")
        pick = f"action=sos&how={'wire' if how == 'other' else how}"
        if pick in buttons(msgs):
            msgs = press(pick)
            if kind(msgs) == "steps":
                return 2, first, step2(msgs)
    return None, first, None


def evaluate(rows):
    sos = [r for r in rows if r["kind"] == "sos"]
    daily = [r for r in rows if r["kind"] == "daily"]
    got = [(r, *run(r["text"], r["how"])) for r in sos]
    hit = [g for g in got if g[1] is not None]
    judged = [g for g in hit if g[0]["how"] in VERSIONS and g[1] == 0]
    firsts = [run(r["text"])[1] for r in daily]
    return {"sos": len(sos), "hit": len(hit), "hit_now": sum(g[1] == 0 for g in hit),
            "daily": len(daily), "daily_steps": firsts.count("steps"), "daily_ask": firsts.count("ask"),
            "step2_n": len(judged), "step2_ok": sum(g[3] == g[0]["how"] for g in judged), "pressed": sum(g[1] == 2 for g in hit),
            "miss": [g[0]["text"] for g in got if g[1] is None],
            "step2_wrong": [g[0]["text"] for g in judged if g[3] != g[0]["how"]],
            "daily_hit": [r["text"] for r, f in zip(daily, firsts) if f == "steps"]}


def upper(k, n):
    return f"（0 件，95% 上限 3/{n}＝{3 / n:.1%}）" if k == 0 else ""


def line(s):
    return (f"求救 {s['sos']} 句 {s['hit']} 句兩下內拿到三步或先不要給，其中 {s['hit_now']} 句第一則就是三步{upper(s['sos'] - s['hit'], s['sos'])}；"
            f"日常 {s['daily']} 句 {s['daily_steps']} 句第一則就回三步{upper(s['daily_steps'], s['daily'])}、{s['daily_ask']} 句被問一句；"
            f"第一則就三步的第 2 步對 {s['step2_ok']}/{s['step2_n']}，按按鈕拿到的 {s['pressed']} 句是自己選的、不算")


def short(s):
    """怎麼用頁那行，長輩看得懂的寫法；數字全從 evaluate 來。"""
    return (f"用 {s['sos'] + s['daily']} 句固定的話測過：求救 {s['sos']} 句有 {s['hit']} 句按兩下內拿到該做的事，"
            f"日常話 {s['daily']} 句有 {s['daily_steps']} 句被當成求救、{s['daily_ask']} 句被多問一句。")


def main(argv):
    path = Path(argv[1]) if len(argv) > 1 else SET
    s = evaluate([json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()])
    print(line(s))
    print(short(s))
    for k in ("miss", "step2_wrong", "daily_hit"):
        for t in s[k]:
            print(f"  {k}: {t}")
    return s


if __name__ == "__main__":
    main(sys.argv)
