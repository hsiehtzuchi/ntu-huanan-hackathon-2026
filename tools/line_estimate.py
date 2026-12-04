"""B1 估算：只用有出處的數字算，只做量級比較，不叫回本。印幾行給 docs/line/PRD.md，最後一行給 demo/web/how.html；兩邊由 tests/line_bot/test_estimate.py 鎖住等於這裡印的。
研究檔路徑是主資料夾 hackathon_華南2026 的相對路徑。用法：python3 -I tools/line_estimate.py"""
import math

CNA = "https://www.cna.com.tw/news/afe/202602140052.aspx，work/研究/R2_甲.md"
FSC = "https://www.fsc.gov.tw/ch/home.jsp?id=2&parentpath=0&mcustomize=news_view.jsp&dataserno=202603260002&dtable=News，work/研究/R2_甲.md 第 37 行"
D165 = "https://165dashboard.tw/ 2026-12-03 抓，work/研究/R6_kb_raw/k_dashboard.md"
LINEOA = "https://tw.linebiz.com/column/LINEOA-2026-Price-Plan/，work/研究/R4_LINE機器人.md 第 22 行"

# 名稱: (數字, 出處)。沒有出處的比例不准放進來。
INPUTS = {
    "hn_cases": (390, CNA + " 第 42 行，華南 114 年攔阻約 390 件"),
    "hn_amount": (3_4000_0000, CNA + " 第 42 行，逾 3 億 4,000 萬元"),
    "hn_budget": (2400_0000, CNA + " 第 43 行，115 年防詐預算約 2,400 萬元"),
    "nat_cases": (14264, FSC + "，114 年臨櫃關懷攔阻 14,264 件"),
    "nat_amount": (112_0000_0000, FSC + "，攔阻金額 112 億元"),
    "tel_cases": (10955, D165 + " 第 464 行，115 年 10 月電信網路詐騙受理 10,955 件"),
    "tel_amount": (54_9266_9000, D165 + " 第 468 行，財損 54 億 9,266.9 萬元"),
    "inv_cases": (1273, D165 + " 第 498 行，同月假投資受理 1,273 件"),
    "inv_amount": (24_5029_8000, D165 + " 第 502 行，財損 24 億 5,029.8 萬元"),
    "oa_push": (200, LINEOA + "，輕用量每月 0 元、主動推播 200 則，回覆不算則數"),
}


def estimate() -> dict:
    v = {k: x for k, (x, _) in INPUTS.items()}
    per_case = v["inv_amount"] / v["inv_cases"]
    return {
        "hn_share": v["hn_cases"] / v["nat_cases"],
        "hn_avg": v["hn_amount"] / v["hn_cases"],
        "inv_case_share": v["inv_cases"] / v["tel_cases"],
        "inv_amount_share": v["inv_amount"] / v["tel_amount"],
        "per_case": per_case,
        # 第 35 輪（評審第 34 輪第 1 件）：量級比較改用華南自己的每件金額，不叫回本
        "hn_scale": math.ceil(v["hn_budget"] / (v["hn_amount"] / v["hn_cases"])),
        "hn_scale_vs_hn": math.ceil(v["hn_budget"] / (v["hn_amount"] / v["hn_cases"])) / v["hn_cases"],
    }


def wan(x: float) -> str:
    return f"{x / 1_0000:,.0f} 萬元"


def short(r: dict) -> str:
    return (f"華南 114 年每件平均攔下約 {wan(r['hn_avg'])}，多擋 {r['hn_scale']} 件，客戶少損失的錢約和華南一年防詐預算 2,400 萬元同一個量級；"
            f"這不是銀行的收入，也不是成效預測，這個小幫手能多擋幾件還沒有資料。")


def main() -> dict:
    r = estimate()
    print(f"1. 華南 114 年攔下的件數占全國臨櫃關懷攔阻 {r['hn_share']:.1%}，每件平均攔下約 {wan(r['hn_avg'])}。")
    print(f"2. 115 年 10 月電信網路詐騙裡，假投資件數占 {r['inv_case_share']:.1%}、財損占 {r['inv_amount_share']:.1%}，只有這一個月的數字。")
    print(f"3. 同月假投資每件平均財損約 {wan(r['per_case'])}，假交友投資詐財另列一類，沒算進來。")
    print(f"4. 量級比較：預算 2,400 萬元除以華南每件 {wan(r['hn_avg'])}，進位是 {r['hn_scale']} 件，"
          f"等於華南 114 年攔下件數的 {r['hn_scale_vs_hn']:.1%}；客戶少損失的錢不是銀行收入，預算也不是這個小幫手的成本。")
    print(f"5. 小幫手自己的成本：LINE 官方帳號輕用量每月 0 元、主動推播 {INPUTS['oa_push'][0]} 則，回覆不算則數；"
          f"程式跑在一台電腦上，主線不叫雲端模型。")
    print("6. 沒估的：網銀匯款前和 LINE 官方帳號真的能多擋幾成，沒有公開資料，等試辦量了再填。")
    for k, (x, src) in INPUTS.items():
        print(f"出處 {k}：{src}")
    print(short(r))
    return r


if __name__ == "__main__":
    main()
