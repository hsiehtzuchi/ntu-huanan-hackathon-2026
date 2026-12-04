"""簡報建置：deck.src.html → deck.html，圖讀旁邊的 deck/assets/，交件時整個 deck/ 資料夾一起交。改內容改 deck.src.html 或講稿再跑這支。
  python3 -I deck/build.py
圖在 deck/assets/（曲線四張由 make_curve.py 產生）；講稿第 N 行塞進第 N 頁的講稿面板；
K 線用證交所快取，對帳單成交價和三句取自 demo/out/fake_statement_01.json；第 3 頁評估那行取自 demo/eval.json，先跑 src/eval.py；標題列秒數取自 demo/out/timing.json；句數和步數取自 demo/out/scam_chat_01.json。
"""
import json
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))  # -I 不會自動加，bottom_luck 要和網頁、demo/out 同一支
from statement_check import bottom_luck  # noqa: E402
SIDE = {"buy": "買", "sell": "賣"}
SRC = Path("/Volumes/X10 Pro/hackathon_華南2026/work/curve/curve.json")  # 和 make_curve.py 同一份；-I 跑不能互相 import
BEST = "期末仍存續基金第一名（事後挑選）"
# 金管會 2026-03-26 新聞稿：114 年臨櫃關懷攔阻 14,264 件、112 億元。每件平均是全國的，不乘華南占比。
FSC_CASES, FSC_YI = 14264, 112
# 華南占比用分行數算（2026-12-02 抓）：銀行局金融機構基本資料查詢，華南 008 國內分支機構 190 筆扣掉國際金融業務分行＝189；
# 全國能臨櫃匯款的據點，銀行局基本金融資料 115 年第 3 季表二：本國銀行、外銀、陸銀、信合社、農會、漁會、郵局。
HN_BRANCH, NAT_BRANCH = 189, 3351 + 37 + 3 + 292 + 791 + 42 + 1277
# 兩個假設：攔阻件數和分行數成正比；導入後多攔下 1%、3%、5%。
HN_SHARE, LIFT = HN_BRANCH / NAT_BRANCH, (0.01, 0.03, 0.05)
EDIT = ("2025-11-05", 1460.0)  # 第 9 頁右圖：11/5 那筆改成 1460，和 deck/edit_shot.html 同一個改法


def bars() -> list:
    rows = json.loads((ROOT / "demo/fixtures/twse/2330_202511.json").read_text(encoding="utf-8"))["data"]
    num = lambda s: float(s.replace(",", ""))  # noqa: E731
    return [{"d": r[0][4:], "hi": num(r[4]), "lo": num(r[5])} for r in rows]


def trades(case: dict) -> list:
    """只畫 2330；買不到的第 1 拍出現，其他第 2 拍。賣的標籤左右交錯避免疊在一起。"""
    out, flip = [], False
    for t in sorted((t for t in case["trades"] if t["code"] == "2330"), key=lambda t: t["date"]):
        al = "left"
        if t["side"] == "sell":
            al, flip = ("right" if not flip else "left"), not flip
        out.append({"d": t["date"][5:].replace("-", "/"), "p": t["price"], "side": SIDE[t["side"]],
                    "ok": t["ok"], "beat": 2 if t["ok"] else 1, "al": al})
    return out


def notes() -> dict:
    text = (HERE / "講稿_3分鐘.md").read_text(encoding="utf-8")
    return {f"{{{{NOTE_{n}}}}}": line for n, line in re.findall(r"^(\d+) (.+)$", text, re.M)}


def multiple() -> dict:
    """第 7 頁的倍數：每月宣稱換成一年，對 148 檔裡事後挑出的最強基金年化。"""
    d = json.loads(SRC.read_text(encoding="utf-8"))
    claim, best = (1 + d["claim_monthly"]) ** 12 - 1, d["stats"][BEST]["annual"]
    return {"{{CLAIM_YEAR}}": f"{claim * 100:.1f}%", "{{BEST_YEAR}}": f"{best * 100:.1f}%", "{{MULT}}": f"{claim / best:.1f} 倍"}


def intercept() -> dict:
    """第 12 頁和一頁 PDF：全國臨櫃攔阻每件平均幾萬元，112 億除以 14,264 件。"""
    return {"{{FSC_CASES}}": f"{FSC_CASES:,}", "{{FSC_YI}}": str(FSC_YI),
            "{{FSC_AVG}}": f"{FSC_YI * 1e8 / FSC_CASES / 1e4:.1f}"}


def scenario() -> dict:
    """第 12 頁和一頁 PDF：華南一年 N 件 × 每件平均 × 多攔下 p，N＝全國件數 × 分行數占比。"""
    n, avg = FSC_CASES * HN_SHARE, FSC_YI * 1e4 / FSC_CASES
    wan = [f"{round(n * avg * p):,} 萬" for p in LIFT]
    return {"{{HN_SHARE}}": f"{HN_SHARE:.2%}", "{{HN_N}}": f"{round(n):,}",
            "{{HN_BRANCH}}": f"{HN_BRANCH:,}", "{{NAT_BRANCH}}": f"{NAT_BRANCH:,}",
            "{{HN_LIFT}}": "、".join(f"{p:.0%}" for p in LIFT), "{{HN_RANGE}}": "、".join(wan),
            "{{HN_LO}}": wan[0], "{{HN_HI}}": wan[-1], "{{HN_LIFT_SPAN}}": f"{LIFT[0]:.0%} 到 {LIFT[-1]:.0%}"}


def luck(case: dict) -> dict:
    """第 9 頁：不到百分之一怎麼算，原樣和 11/5 改價後各算一次二項尾。"""
    def p(trades):
        return bottom_luck([t["position"] for t in trades if t["side"] == "buy" and t["ok"]])[1]

    d, price = EDIT
    edited = [{**t, "ok": True, "position": round((price - t["low"]) / (t["high"] - t["low"]), 3)}
              if t["date"] == d and t["side"] == "buy" else t for t in case["trades"]]
    return {"{{LUCK_BEFORE}}": f"{p(case['trades']) * 100:.2f}%", "{{LUCK_AFTER}}": f"{p(edited) * 100:.2f}%"}


def main() -> None:
    case = json.loads((ROOT / "demo/out/fake_statement_01.json").read_text(encoding="utf-8"))
    html = (HERE / "deck.src.html").read_text(encoding="utf-8")
    subs = {f"{{{{IMG_{p.stem}}}}}": f"assets/{p.name}" for p in (HERE / "assets").iterdir() if p.suffix in (".png", ".jpg")}
    subs |= notes() | multiple() | intercept() | scenario() | luck(case)
    subs |= {"{{BARS}}": json.dumps(bars()), "{{TRADES}}": json.dumps(trades(case), ensure_ascii=False),
             "{{CARD_REASONS}}": "".join(f"<li>{r}</li>" for r in case["reasons"]),
             "{{CARD_MONEY}}": case["money_line"],
             "{{EVAL_LINE}}": (ev := json.loads((ROOT / "demo/eval.json").read_text(encoding="utf-8")))["line"].replace("；", "<br>"),
             "{{EVAL_DEMO}}": ev["demo_line"], "{{EVAL_BASE}}": ev["baseline"]["line"].replace("；", "<br>"),
             "{{EVAL_MISSED}}": "、".join(ev["baseline"]["missed"]),
             # 標題列秒數：demo/time_statement.py 實測一次從丟圖到出燈號，無條件進位
             "{{STATEMENT_SEC}}": str(math.ceil(json.loads((ROOT / "demo/out/timing.json").read_text(encoding="utf-8"))["total"]))}
    chat = json.loads((ROOT / "demo/out/scam_chat_01.json").read_text(encoding="utf-8"))
    subs |= {"{{CHAT_HIGH}}": str(sum(bool(f.get("high")) for f in chat["flags"])), "{{CHAT_STEP}}": str(chat["stage"]["step"])}
    for key, val in subs.items():
        html = html.replace(key, val)
    left = sorted(set(re.findall(r"\{\{[A-Za-z0-9_]+\}\}", html)))
    assert not left, f"沒填到：{left}"
    (HERE / "deck.html").write_text(html, encoding="utf-8")
    print("deck.html", round(len(html) / 1e6, 1), "MB，", html.count('<section class="slide'), "頁")


if __name__ == "__main__":
    main()
