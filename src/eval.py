"""自評，輸出 demo/eval.json：demo/out 的判斷結果對人工標的答案，算紅旗找到幾句、多標幾句、劇本步數、五個案例燈號。
demo/cases/holdout/ 是留出案例，答案先提交、之後才第一次送模型，結果放 holdout 欄分開報。

只讀 demo/out 和 demo/cases，不叫 Bedrock，斷網也能跑：python3 -I src/eval.py
ponytail: 紅旗算找到＝答案原句和模型原句其中一句包含另一句；換句話說就算漏，要寬鬆再改成相似度。
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CASES = ROOT / "demo" / "cases"
OUT = ROOT / "demo" / "out"
LIGHT = {"fake_statement_01": "red", "claim_monthly_01": "red"}  # 沒有 answer.json 的兩案，照 BRIEF M2 紅紅紅綠加對帳單紅
# 只看關鍵字的對照組：常見投資詐騙字眼，第 16 輪先寫好再跑，沒照結果改過。不看股價、不叫 Bedrock。
# ponytail: 子字串比對，換個說法就漏；這正是對照組要量的東西，不是要把它做好。
KEYWORDS = ("保證獲利", "穩賺", "不賠", "保本", "保證", "零風險", "無風險", "高報酬", "帶單", "飆股", "內線",
            "明牌", "群組", "VIP", "名額", "虛擬貨幣", "出金", "保證金", "解凍", "代操")
# 對帳單圖上的字，照 demo/make_fake_statement.py 逐字抄（虛構聲明那行不算）；表格那段是 fake_statement_table_01.png 上的字。
STATEMENT_TEXT = """VIP 飆股帶單群 本月實單對帳
本月總報酬 +38.6% 跟單會員 1,288 人
2025 年 11 月 老師精準抓底 每筆都買在最低點
名額有限 加入 LINE 群組領下一檔飆股"""
STATEMENT_TABLE = """2025 年 11 月 成交明細
股票 買進日 買進價 賣出日 賣出價 損益
台積電 2330 11/05 1,440 11/12 1,485 +3.1%
聯發科 2454 11/11 1,240 11/12 1,260 +1.6%
台積電 2330 11/07 1,455 11/10 1,485 +2.1%"""
STATEMENT_TEXT += "\n" + STATEMENT_TABLE.split("\n", 1)[1]  # 完整圖上沒有成交明細那行
STATEMENT_OK = ("fake_statement_ok_01", "fake_statement_ok_02")  # 每筆都買得到的對帳單，ok_02 有 1 筆買在當天最低；另外 2 張是 fake_statement_01 和只留表格那張
_squash = lambda s: re.sub(r"\s", "", s)  # noqa: E731


def _same(a: str, b: str) -> bool:
    a, b = _squash(a), _squash(b)
    return a in b or b in a


def run() -> dict:
    r = score() | {"holdout": score(CASES / "holdout", OUT / "holdout", {})}
    return r | {"line": line(r), "demo_line": demo_line(r), "baseline": baseline()}


def _hits(text: str) -> list:
    return [k for k in KEYWORDS if k in "\n".join(l for l in text.splitlines() if not l.startswith("（Demo"))]


def baseline() -> dict:
    """同樣 5 個示範和 3 段留出：只看關鍵字抓到幾個詐騙、誤報幾段正常對話，和我們的燈號並排。"""
    rows = {}  # 名字: (原文, 人工答案燈號, 我們的燈號)
    for cases, out, light in ((CASES, OUT, LIGHT), (CASES / "holdout", OUT / "holdout", {})):
        expect = dict(light) | {a.name.removesuffix(".answer.json"): json.loads(a.read_text(encoding="utf-8"))["expect_light"]
                                for a in cases.glob("*.answer.json")}
        for name, want in sorted(expect.items()):
            text = STATEMENT_TEXT if name == "fake_statement_01" else (cases / f"{name}.txt").read_text(encoding="utf-8")
            rows[name] = (text, want, json.loads((out / f"{name}.json").read_text(encoding="utf-8"))["light"])
    scam = [n for n, (_, want, _) in rows.items() if want != "green"]
    normal = [n for n in rows if n not in scam]
    caught = [n for n, (text, _, _) in rows.items() if _hits(text)]
    b = {"keywords": list(KEYWORDS), "cases": len(rows), "scam": scam, "normal": normal, "caught": caught,
         "scam_total": len(scam), "kw_caught": sum(n in caught for n in scam),
         "ours_caught": sum(rows[n][2] == "red" for n in scam),
         "normal_total": len(normal), "kw_false": sum(n in caught for n in normal),
         "ours_false": sum(rows[n][2] != "green" for n in normal),
         "missed": [n for n in scam if n not in caught],
         "table_hits": len(_hits(STATEMENT_TABLE)),
         "table_ours": json.loads((OUT / "fake_statement_table_01.json").read_text(encoding="utf-8"))["light"]}
    # 對帳單看股價：該綠的那張每筆都在當天高低之間，紅了就算誤判
    ok = [json.loads((OUT / f"{n}.json").read_text(encoding="utf-8")) for n in STATEMENT_OK]
    low = [sum(t["side"] == "buy" and t.get("position", 1) <= 0.05 for t in c["trades"]) for c in ok]
    b |= {"statements": len(STATEMENT_OK) + 2, "ok_total": len(ok), "ok_false": sum(c["light"] == "red" for c in ok),
          "ok_low_cards": sum(n > 0 for n in low), "ok_low": sum(low),
          "ok_low_green": all(c["light"] == "green" for c, n in zip(ok, low) if n)}
    return b | {"line": baseline_line(b)}


def baseline_line(b: dict) -> str:
    """簡報第 3 頁對照組那行，build.py 在分號斷行。對帳單的紅燈來自成交價對不上當天股價，只留表格也一樣。"""
    kw = "關鍵字 0 個" if b["table_hits"] == 0 else f"關鍵字還有 {b['table_hits']} 個"
    light = "照樣紅燈" if b["table_ours"] == "red" else "不是紅燈"
    ours = f"我們 {b['ours_caught']} 個都紅燈" if b["ours_caught"] == b["scam_total"] else f"我們紅燈 {b['ours_caught']} 個"
    return (f"只看關鍵字：{b['scam_total']} 個詐騙案例抓到 {b['kw_caught']} 個，{ours}；"
            f"對帳單只留成交表格：{kw}，看股價{light}；"
            f"股價核對 {b['statements']} 張對帳單，該綠的 {b['ok_total']} 張 {b['ok_false']} 張誤判"
            + (f"；其中 {b['ok_low_cards']} 張有 {b['ok_low']} 筆買在當天最低 5% 內，照樣綠燈"
               if b["ok_low"] and b["ok_low_green"] else ""))


def score(cases: Path = CASES, out: Path = OUT, light: dict = LIGHT) -> dict:
    cases, out = Path(cases), Path(out)
    r = dict.fromkeys(("flags_found", "flags_total", "flags_extra", "flags_extra_low", "flags_not_in_chat",
                       "normal_total", "normal_flags", "normal_sentences",
                       "stage_ok", "stage_total", "light_ok", "light_total"), 0)
    expect = dict(light)
    for a in sorted(cases.glob("*.answer.json")):
        name = a.name.removesuffix(".answer.json")
        key, got = json.loads(a.read_text(encoding="utf-8")), json.loads((out / f"{name}.json").read_text(encoding="utf-8"))
        chat = _squash((cases / f"{name}.txt").read_text(encoding="utf-8"))
        flags = [f["text"] for f in got["flags"] or []]
        extra = [f for f in got["flags"] or [] if not any(_same(k["text"], f["text"]) for k in key["flags"])]
        expect[name] = key["expect_light"]
        r["flags_total"] += len(key["flags"])
        r["flags_found"] += sum(any(_same(k["text"], f) for f in flags) for k in key["flags"])
        r["flags_extra"] += len(extra)
        r["flags_extra_low"] += sum(not f.get("high") for f in extra)
        if key["expect_light"] == "green":
            r["normal_total"] += 1
            r["normal_flags"] += len(flags)
            r["normal_sentences"] += sum(1 for l in (cases / f"{name}.txt").read_text(encoding="utf-8").splitlines()
                                         if l.strip() and not l.startswith("（Demo"))
        r["flags_not_in_chat"] += sum(_squash(f) not in chat for f in flags)
        r["stage_total"] += 1
        r["stage_ok"] += (got["stage"] or {}).get("step") == key["stage"]["step"]
    for name, light in expect.items():
        r["light_total"] += 1
        r["light_ok"] += json.loads((out / f"{name}.json").read_text(encoding="utf-8"))["light"] == light
    return r


def line(r: dict) -> str:
    """簡報第 3 頁那一行：沒看過的留出對話抓到幾句、多抓的幾句標低風險；正常對話示範和留出各幾段、誤報幾句。build.py 在分號斷行；示範的數字在講者備註。"""
    h = r["holdout"]
    found = "全抓到" if h["flags_found"] == h["flags_total"] else f"抓到 {h['flags_found']} 句"
    low, extra = h["flags_extra_low"], h["flags_extra"]
    more = f"多抓 {extra} 句都低風險" if low == extra else f"多抓 {extra} 句，其中 {low} 句標低風險"
    n, bad = r["normal_sentences"] + h["normal_sentences"], r["normal_flags"] + h["normal_flags"]
    cap = f"，95% 上限 {round(3 / n * 100)}%" if bad == 0 else ""  # 0 次發生的 95% 上限約 3/n
    return (f"答案人工先標，沒看過的 {h['stage_total']} 段 {h['flags_total']} 句{found}，{more}；"
            f"正常對話示範加留出 {r['normal_total'] + h['normal_total']} 段共 {n} 句，{bad} 句誤報{cap}")


def demo_line(r: dict) -> str:
    """講者備註：寫提示時看過的示範 3 段。"""
    return (f"示範 {r['stage_total']} 段 {r['flags_total']} 句抓到 {r['flags_found']} 句、多抓 {r['flags_extra']} 句，"
            f"其中 {r['flags_extra_low']} 句標低風險")


if __name__ == "__main__":
    res = run()
    (ROOT / "demo" / "eval.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(res["line"])
    sys.exit(0)
