"""假對帳單比對：拿宣稱的買賣價和報酬，對證交所當天真實行情。

只用證交所公開日行情（上市股票），在本機算，不送 AWS。
用法：
  python3 -I src/statement_check.py trade 2330 2025-11-03 1480
  python3 -I src/statement_check.py ret 2330 2025-11-03 2025-11-07 30
"""
import json
import os
import sys
import urllib.request
from datetime import date
from math import comb
from pathlib import Path

CACHE = Path(__file__).resolve().parent.parent / "work" / "twse_cache"
FIXTURES = Path(__file__).resolve().parent.parent / "demo" / "fixtures" / "twse"  # Demo 案例要的月份，公開資料進 git
URL = "https://www.twse.com.tw/rwd/zh/afterTrading/STOCK_DAY?date={ym}01&stockNo={code}&response=json"


def _num(s):
    return float(s.replace(",", ""))


def fetch_month(code, y, m):
    """回傳 {date: (開, 高, 低, 收)}，先查 work 快取再查 demo/fixtures；FRAUD_OFFLINE=1 時不下載。"""
    name = f"{code}_{y}{m:02d}.json"
    f = CACHE / name
    hit = next((p for p in (f, FIXTURES / name) if p.exists()), None)
    if hit:
        raw = json.loads(hit.read_text())
    elif os.environ.get("FRAUD_OFFLINE") == "1":
        raise ValueError(f"離線模式沒有 {code} {y}-{m:02d} 的行情，先放進 demo/fixtures/twse")
    else:
        req = urllib.request.Request(URL.format(ym=f"{y}{m:02d}", code=code),
                                     headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as r:
            raw = json.load(r)
        if raw.get("stat") != "OK":
            raise ValueError(f"證交所查無 {code} {y}-{m:02d}：{raw.get('stat')}")
        CACHE.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(raw, ensure_ascii=False))
    out = {}
    for row in raw["data"]:
        ry, rm, rd = (int(x) for x in row[0].split("/"))
        out[date(ry + 1911, rm, rd)] = tuple(_num(row[i]) for i in (3, 4, 5, 6))
    return out


def day_bar(code, d, fetch=fetch_month):
    bars = fetch(code, d.year, d.month)
    if d not in bars:
        raise ValueError(f"{d} 不是 {code} 的交易日")
    return bars[d]


def check_trade(code, d, price, fetch=fetch_month):
    """宣稱某天用某價成交：價格不在當天最低到最高之間就買不到。"""
    _, hi, lo, _ = day_bar(code, d, fetch)
    ok = lo <= price <= hi
    pos = (price - lo) / (hi - lo) if hi > lo else 0.5
    return {"ok": ok, "low": lo, "high": hi, "position": round(pos, 3),
            # 在範圍內只代表買得到，不代表真的成交過，所以只說落在範圍內
            "say": (f"那天價格在 {lo:,g} 到 {hi:,g} 之間，{price:,g} 落在範圍內" if ok
                    else f"那天最便宜 {lo:,g}、最貴 {hi:,g}，{price:,g} 根本成交不了")}


def bottom_luck(positions, band=0.05):
    """n 筆裡至少 k 筆買在當天最低的 band 以內，靠運氣的機率（二項尾）；只中 0 或 1 筆回 None。
    粗估：假設成交價在當天區間平均分布、每筆互相獨立。"""
    n, hits = len(positions), sum(p <= band for p in positions)
    if hits < 2:
        return hits, None
    return hits, sum(comb(n, i) * band ** i * (1 - band) ** (n - i) for i in range(hits, n + 1))


def check_return(code, d0, d1, claimed_pct, fetch=fetch_month):
    """宣稱 d0 到 d1 賺 claimed_pct%：用 d0 收盤買、d1 收盤賣的實際漲跌比。"""
    c0 = day_bar(code, d0, fetch)[3]
    c1 = day_bar(code, d1, fetch)[3]
    real = (c1 / c0 - 1) * 100
    return {"real_pct": round(real, 2), "claimed_pct": claimed_pct,
            "say": f"那段期間實際{'漲' if real >= 0 else '跌'} {abs(real):.1f}%，他說賺 {claimed_pct:g}%"}


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["trade"]:
        print(check_trade(a[1], date.fromisoformat(a[2]), float(a[3]))["say"])
    elif a[:1] == ["ret"]:
        print(check_return(a[1], date.fromisoformat(a[2]), date.fromisoformat(a[3]), float(a[4]))["say"])
    else:
        print(__doc__)
