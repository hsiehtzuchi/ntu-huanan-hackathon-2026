"""只有宣稱報酬時（F4）：每月 X% 換成一年，跟天花板比；宣稱從不賠就記 0 個賠錢月。

天花板 39%、最強基金賠錢月數、紅線哪天起超過最強基金，都讀 TEJ 本機算好的 curve.json（D-002）；
讀不到就只報天花板，數字照舊 39%，其他欄位 None。
ponytail: 只認每月 X%；X 天賺 Y% 和 luck_check 零漂移機率沒接，luck_check 要 yfinance 抓 0050 日線，
斷網演練跑不了，要接先把日線快取進 demo/fixtures。
"""
import json
import re
from pathlib import Path

CURVE = Path("/Volumes/X10 Pro/hackathon_華南2026/work/curve/curve.json")  # 和 deck/build.py 同一份
CEILING_PCT = 39
MONTHLY = re.compile(r"每(?:個)?月[^\d%]{0,8}?(\d+(?:\.\d+)?)\s*[%％]")
NO_LOSS = ("穩賺", "不賠", "沒有一個月虧", "沒虧過", "從不虧", "保本")


def curve() -> dict:
    try:
        d = json.loads(CURVE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"ceiling_pct": CEILING_PCT, "best_fund_losing_months": None, "best_fund_months": None,
                "fund_total": None, "beats_best_since": None}
    best = d["stats"][d["best_fund"]["label"]]
    return {"ceiling_pct": round(d["ceiling_annual"] * 100), "best_fund_losing_months": best["losing_months"],
            "best_fund_months": best["full_months"], "fund_total": d["fund_total"],
            "beats_best_since": d["claim_beats_best"]["since"]}


def check(text):
    m = MONTHLY.search(text)
    if not m:
        return None
    monthly = float(m.group(1))
    annual = round(((1 + monthly / 100) ** 12 - 1) * 100, 1)
    c = curve()
    return {"text": m.group(0), "monthly_pct": monthly, "annual_pct": annual, **c,
            "beats_ceiling": annual > c["ceiling_pct"],
            "claim_losing_months": 0 if any(w in text for w in NO_LOSS) else None}
