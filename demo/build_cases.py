"""跑 demo/cases 全部案例 → demo/out/<案例名>.json，再合成 demo/out/cases.js 給 demo/web 讀。

cases.js 用 script 標籤載入，file:// 斷網也開得起來（瀏覽器擋 file:// 的 fetch）。

斷網演練：FRAUD_OFFLINE=1 python3 -I demo/build_cases.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import chat_flags  # noqa: E402
import claim_check  # noqa: E402
import read_statement  # noqa: E402
import site_check  # noqa: E402
import verdict  # noqa: E402

CASES = ROOT / "demo" / "cases"
OUT = ROOT / "demo" / "out"
CHAT_SRC = {"flags": "Bedrock Sonnet 5.5 讀對話標紅旗句", "stage": "詐騙劇本六步，照 165 常見手法整理"}


def chat(path):
    r, text = chat_flags.read(path), path.read_text(encoding="utf-8")
    return verdict.build_case(flags=r["flags"], stage=r["stage"], sources=CHAT_SRC, cache=[r["key"]],
                              amount=verdict.amount_in(text), sites=site_check.check(text))


def claim(path):
    text = path.read_text(encoding="utf-8")
    return verdict.build_case(claim=claim_check.check(text), sites=site_check.check(text), sources={
        "claim": f"每月報酬複利換成一年，天花板 {claim_check.CEILING_PCT}% 是 Medallion 扣費後平均（Zuckerman 2019）"})


RUN = {"fake_statement_01.png": read_statement.run, "scam_chat_01.txt": chat, "scam_chat_02.txt": chat,
       "claim_monthly_01.txt": claim, "normal_chat_01.txt": chat}
# 網頁上每個案例按鈕的字；新案例加進 RUN 也要加一行
TITLE = {"fake_statement_01.png": "老師傳來的對帳單截圖", "scam_chat_01.txt": "LINE 群組老師帶單",
         "scam_chat_02.txt": "要先繳錢才能出金", "claim_monthly_01.txt": "每月穩賺 10% 的廣告",
         "normal_chat_01.txt": "和理專的一般對話"}


def main(out=OUT):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    web = []
    for name, run in RUN.items():
        case = run(CASES / name)
        (out / f"{Path(name).stem}.json").write_text(json.dumps(case, ensure_ascii=False, indent=1), encoding="utf-8")
        web.append({"id": Path(name).stem, "title": TITLE[name], "case": case})
        print(f"{name}: {case['light']}  {' / '.join(case['reasons'])}")
    (out / "cases.js").write_text("window.CASES = " + json.dumps(web, ensure_ascii=False, indent=1) + ";\n",
                                  encoding="utf-8")
    # 只留成交表格的對帳單：真的送 read_statement 一次，給 src/eval.py 只看關鍵字的對照組；不進網頁
    case = read_statement.run(CASES / "fake_statement_table_01.png")
    (out / "fake_statement_table_01.json").write_text(json.dumps(case, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"fake_statement_table_01.png: {case['light']}")
    # 該綠的對帳單：每筆都在當天高低之間，也真的送 read_statement 一次，給 src/eval.py 量誤判；不進網頁
    for name in ("fake_statement_ok_01", "fake_statement_ok_02"):
        case = read_statement.run(CASES / f"{name}.png")
        (out / f"{name}.json").write_text(json.dumps(case, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{name}.png: {case['light']}")
    # 留出案例：答案先提交、之後才送模型，給 src/eval.py 分開報；不進網頁
    (out / "holdout").mkdir(exist_ok=True)
    for path in sorted((CASES / "holdout").glob("*.txt")):
        case = chat(path)
        (out / "holdout" / f"{path.stem}.json").write_text(json.dumps(case, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"holdout/{path.name}: {case['light']}")


if __name__ == "__main__":
    main()
