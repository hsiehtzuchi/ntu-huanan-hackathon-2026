"""計時一次：fake_statement_01 從丟圖到出燈號要幾秒 → demo/out/timing.json，標題列的秒數由 deck/build.py 從這裡填。

真的叫 Bedrock 一次（經 bedrock_client 和全機節流），快取寫進暫存資料夾、不碰 demo/cache，所以一定是現叫的。
讀圖秒數含節流排隊和 aws CLI 啟動；查行情用本機證交所日行情快取。
  python3 -I demo/time_statement.py
"""
import json
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import bedrock_client  # noqa: E402
import read_statement  # noqa: E402
import statement_check  # noqa: E402

PNG = ROOT / "demo" / "cases" / "fake_statement_01.png"


def measure(png=PNG, ask=None, fetch=statement_check.fetch_month, clock=time.perf_counter):
    spent = {"read": 0.0, "price": 0.0}

    def timed(key, f):
        def g(*a, **k):
            t = clock()
            try:
                return f(*a, **k)
            finally:
                spent[key] += clock() - t
        return g

    start = clock()
    with tempfile.TemporaryDirectory() as tmp:
        case = read_statement.run(png, fetch=timed("price", fetch),
                                  ask=timed("read", ask or (lambda p, f: bedrock_client.ask(p, f, cache_dir=tmp))))
    total = clock() - start
    r = lambda x: round(x, 2)  # noqa: E731
    return {"file": Path(png).name, "read": r(spent["read"]), "price": r(spent["price"]),
            "verdict": r(total - spent["read"] - spent["price"]), "total": r(total), "light": case["light"],
            "cached": False, "model": bedrock_client.MODEL, "time": datetime.now().isoformat(timespec="seconds")}


if __name__ == "__main__":
    t = measure()
    (ROOT / "demo/out/timing.json").write_text(json.dumps(t, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(t)
