"""讀對帳單截圖（經 bedrock_client，有快取、可離線）→ 每筆交易對證交所當天行情 → case JSON。

只送 demo/cases 裡的虛構截圖；真實截圖正式版放華南自己的環境。
用法：python3 src/read_statement.py demo/cases/fake_statement_01.png
     FRAUD_OFFLINE=1 斷網用快取；FRAUD_OFFLINE=refresh 換提示詞後重叫
"""
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bedrock_client
import statement_check as sc
import verdict

ASK = """這是一張股票對帳單或帶單廣告截圖。把每一筆交易抽成 JSON 陣列，只輸出 JSON：
[{"code": "四位數代號", "buy_date": "YYYY-MM-DD", "buy_price": 數字, "sell_date": "YYYY-MM-DD 或 null", "sell_price": 數字或 null}]
年份看圖上寫的，沒寫就用 null。另外如果圖上有宣稱的總報酬，加一筆 {"claimed_total_pct": 數字}。"""


def extract(png_path, ask=bedrock_client.ask):
    """回傳（交易清單, 快取鍵）。"""
    r = ask(ASK, [png_path])
    text = r["text"]
    return json.loads(text[text.index("["): text.rindex("]") + 1]), r["key"]


def check(items, fetch=sc.fetch_month):
    """每筆買賣對當天高低價；回傳（case 的 trades 欄, bottom_luck 欄）。"""
    trades, positions = [], []
    for t in (t for t in items if "code" in t):
        for side in ("buy", "sell"):
            d, price = t.get(f"{side}_date"), t.get(f"{side}_price")
            if not d or price is None:
                continue
            row = {"code": t["code"], "date": d, "side": side, "price": float(price)}
            try:
                r = sc.check_trade(t["code"], date.fromisoformat(d), float(price), fetch)
            except ValueError as e:  # 不是交易日、查無代號、上櫃：白話訊息，不整個掛掉
                trades.append({**row, "ok": None, "say": str(e)})
                continue
            trades.append({**row, "low": r["low"], "high": r["high"], "ok": r["ok"],
                           "position": r["position"], "say": r["say"]})
            if side == "buy" and r["ok"]:
                positions.append(r["position"])
    hits, p = sc.bottom_luck(positions) if positions else (0, None)
    return trades, ({"hits": hits, "n": len(positions), "p": p} if p is not None else None)


def run(png_path, fetch=sc.fetch_month, ask=bedrock_client.ask):
    items, key = extract(png_path, ask)
    trades, bottom = check(items, fetch)
    return verdict.build_case(trades=trades, bottom=bottom, cache=[key], sources={
        "trades": "Bedrock Sonnet 5.5 讀截圖，人可手改",
        "price": "證交所 STOCK_DAY 當天最高最低價",
        "bottom_luck": "假設成交價在當天高低之間平均分布，算買進裡至少這麼多筆剛好落在最低 5% 以內的機率"})


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1]), ensure_ascii=False, indent=1))
