"""誤報量：模擬王阿嬤一個月的正常轉帳，跑 Demo 那條規則，數被擋幾筆、平均每筆多等幾小時（DIRECTION 14:0x 第 1 條）。

全是模擬資料，帳號和金額自己編的，固定種子，每次跑結果一樣。多等的時數用上限算：被擋的那筆整整等 hold_hours，
家人提早按放行會更短。跑：python3 src/guard/month_eval.py，印一行、寫 demo/out/guard_eval.js 給 guard.html 讀。
"""
import json
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from guard import rules  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "demo" / "out" / "guard_eval.js"
SEED = 20261204
START = datetime(2026, 11, 1, 9, 0)
RULE = {"new_payee_only": True, "min_amount": 50000, "hold_hours": 24, "contact": "女兒"}  # Demo 第一句示範翻出來的
# (用途, 是不是常匯的帳戶, 一個月幾筆, 金額下限, 上限)；常匯的帳戶第一次匯款在一年前
MONTH = [
    ("給女兒", True, 3, 3000, 20000), ("給兒子", True, 1, 60000, 120000), ("孫子學費", True, 1, 25000, 25000),
    ("電費", True, 1, 1500, 3500), ("水費", True, 1, 300, 800), ("電信費", True, 1, 599, 599),
    ("瓦斯費", True, 1, 400, 900), ("管理費", True, 1, 2000, 2000), ("定期定額", True, 1, 10000, 10000),
    ("醫院自費", True, 2, 1000, 8000), ("網購", False, 6, 300, 3000), ("市場攤商", False, 10, 200, 1500),
    ("寺廟點燈", False, 1, 1200, 3600), ("換冷氣", False, 1, 52000, 78000),
]


def month(seed=SEED):
    rnd, known, txs = random.Random(seed), {}, []
    for i, (what, regular, times, lo, hi) in enumerate(MONTH):
        for j in range(times):
            payee = f"000-{i:03d}{0 if regular else j:03d}"  # 常匯的同一個帳戶，新的每筆都不同
            if regular:
                known[payee] = START - timedelta(days=365)
            when = START + timedelta(days=rnd.randrange(30), hours=rnd.randrange(9))
            txs.append({"what": what, "amount": rnd.randrange(lo, hi + 1), "payee": payee, "when": when})
    return known, sorted(txs, key=lambda t: t["when"])


def run(seed=SEED):
    known, txs = month(seed)
    held = [t for t in txs if rules.check(RULE, known, {"amount": t["amount"], "payee": t["payee"]}, t["when"])["hold"]]
    return {"n": len(txs), "held": len(held), "held_what": [t["what"] for t in held],
            "avg_wait_hours": round(len(held) * RULE["hold_hours"] / len(txs), 2), "hold_hours": RULE["hold_hours"], "seed": seed}


def line(e):
    return (f"模擬王阿嬤一個月 {e['n']} 筆正常轉帳，這條規則擋下 {e['held']} 筆，"
            f"平均每筆最多多等 {e['avg_wait_hours']} 小時")


def write(path=OUT):
    e = run()
    path.write_text("// 由 src/guard/month_eval.py 產生，不要手改\nconst GUARD_EVAL = "
                    + json.dumps({**e, "line": line(e)}, ensure_ascii=False) + ";\n", encoding="utf-8")
    return e


if __name__ == "__main__":
    print(line(write()))
