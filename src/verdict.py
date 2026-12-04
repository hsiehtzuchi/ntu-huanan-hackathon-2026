"""合併對帳單（F1）、宣稱報酬（F4）、話術（F6）→ 燈號、三句白話、換成你的錢那句（F2）。

燈號規則（有紅就紅，沒紅有黃就黃，都沒有才綠）：
| 燈 | 規則 |
|---|---|
| 紅 | 任何一筆成交價在那天買不到 |
| 紅 | 文字裡的網址在 165 遭停止解析的涉詐網站名單（site_check） |
| 紅 | 宣稱報酬高於天花板，而且宣稱沒有賠錢的月份 |
| 紅 | 高風險紅旗 2 句以上，或劇本走到第 5 步要求下載 APP 或加碼匯款 |
| 黃 | 買得到的 2 筆以上剛好買在當天最低附近（二項尾低於 1%），或沒本事的人做到這成績的機會低於 1% |
| 綠 | 其他；文字固定 沒發現明顯問題，仍要小心，任何地方都不寫安全 |

金額只從案例原文讀（amount_in），讀不到就寫這筆錢，不編數字。
"""
import re

FORBIDDEN = ("夏普", "蒙地卡羅", "回檔", "年化", "K 線", "K線", "區間", "安全")
MAX_LEN = 40
GREEN_FIRST = "沒發現明顯問題，仍要小心"
CASE_KEYS = ["light", "reasons", "money_line", "trades", "bottom_luck", "claim",
             "flags", "stage", "sources", "cache", "evidence", "sites"]
# ponytail: 只認 匯／放／入金／投入 後面緊接的 N 萬；X 元、N 萬 8 這類寫法讀不到就當沒提金額
ASK_AMOUNT = re.compile(r"(?:匯|放|入金|投入)\s*(\d+(?:\.\d+)?)\s*萬")
FILLER = {
    "red": ["先停下來，不要急著匯款", "打 165 或問家人再決定"],  # 補句只講行動，不講沒證據的事
    "yellow": ["數字太漂亮，可能是事後挑出來的", "匯錢前先打 165 問一下"],
    "green": ["有人催你快點匯款，就先停下來", "不確定時打 165 問一下"],
}


def chance(p):
    """機率講成長輩聽得懂的話。"""
    for limit, word in ((1e-4, "不到萬分之一"), (1e-3, "不到千分之一"), (1e-2, "不到百分之一")):
        if p < limit:
            return word
    return f"大約 {p:.0%}"


def _md(iso):
    return f"{int(iso[5:7])}/{int(iso[8:10])}"


def _red(trades, claim, flags, stage, sites=None):
    # 政府名單是事實，排最前面；寫名單裡對到的那個網域，太長放不進 40 字就不寫網址
    out = [s for s in (f"{sites['listed'][0]} 被 165 列為涉詐網站", "網址被 165 列為涉詐網站")
           if len(s) <= MAX_LEN][:1] if sites and sites["hits"] else []
    for t in trades:
        if t.get("ok") is False:
            out.append(f"{t['code']} 在 {_md(t['date'])} 最低 {t['low']:,g}、最高 {t['high']:,g}，"
                       f"{t['price']:,g} 買不到")
    if claim and claim.get("beats_ceiling") and claim.get("claim_losing_months") == 0:
        out.append(f"每月穩賺 {claim['monthly_pct']:g}%，比全世界最會賺的基金還多")
        if claim.get("best_fund_losing_months"):
            out.append(f"國內股票基金第一名也有 {claim['best_fund_losing_months']} 個月賠錢")
    high = [f for f in flags if f.get("high")]
    if len(high) >= 2:
        out.append(f"對話裡有 {len(high)} 句常見詐騙話術，例如{high[0]['category']}")
    if stage and stage.get("step", 0) >= 5:
        out.append(f"已經走到詐騙第 {stage['step']} 步：{stage.get('name', '')}")
        out.append(f"下一步他可能會{stage.get('next', '')}")  # 模型推測，不寫成事實
    return out


def _yellow(bottom, claim):
    out = []
    if bottom and bottom.get("p") is not None and bottom["p"] < 0.01:
        n, k = bottom["n"], bottom["hits"]
        # 逗號讓手機在這裡換行，不把 2 和筆拆開；寫明買進，對得上證據裡買賣合計的筆數
        out.append(f"{n} 筆都買在當天低點，值得查證" if k == n else f"買進 {n} 筆裡 {k} 筆，落在當天低點，值得查證")  # 機率只放看證據和第 9 頁，不在三句裡下定論
    if claim and claim.get("p_zero_skill") is not None and claim["p_zero_skill"] < 0.01:
        out.append(f"沒本事的人要做到這種成績，機會{chance(claim['p_zero_skill'])}")
    return out


def _fits(s):
    return len(s) <= MAX_LEN and not any(w in s for w in FORBIDDEN)


def amount_in(text):
    """案例原文裡叫你匯或放的最大一筆（元）；沒提就 None。"""
    got = [float(m) * 10000 for m in ASK_AMOUNT.findall(text)]
    return int(max(got)) if got else None


def _money(light, amount):
    if amount is None:
        return {"red": "這筆錢匯過去，很可能拿不回來",
                "yellow": "要匯錢的話，先打 165 確認再說",
                "green": "匯錢之前，也先跟家人說一聲"}[light]
    x = f"{amount // 10000} 萬" if amount % 10000 == 0 else f"{amount:,} 元"
    return {"red": f"你匯 {x}過去，很可能拿不回來",
            "yellow": f"你要匯的 {x}，先打 165 確認再說",
            "green": f"就算只是 {x}，匯之前也先跟家人說一聲"}[light]


def evidence(trades=(), claim=None, flags=(), sites=None):
    """三句背後的原句和數字，給結果頁可收起的看證據。"""
    checked, hit = (sites or {}).get("checked", []), (sites or {}).get("hits", [])

    def row(d):
        return (f"網址 {d} " + ("在 165 停止解析的涉詐網站名單裡" if d in hit else "不在 165 涉詐網站名單裡，沒查到不代表沒問題")
                + f"；名單 {sites['months']}，共 {sites['domains']:,} 個網域")
    out = [row(d) for d in checked if d in hit]  # 命中的網址排第一，和三句的第一句對上；沒查到的放最後
    out += [f"{t['code']} 在 {_md(t['date'])}：{t['say']}" for t in trades if t.get("say")]
    if claim and claim.get("annual_pct") is not None:
        out.append(f"宣稱每月 {claim['monthly_pct']:g}%，換成一年是 {claim['annual_pct']:g}%；"
                   f"全世界最會賺的基金一年平均 {claim['ceiling_pct']:g}%")
    if claim and claim.get("beats_best_since"):  # 只有讀到 curve.json 才有
        out.append(f"{claim['fund_total']} 檔國內股票型基金裡最強的那檔，{claim['best_fund_months']} 個月有 "
                   f"{claim['best_fund_losing_months']} 個月賠錢；照每月 {claim['monthly_pct']:g}% 算，從 "
                   f"{claim['beats_best_since']} 起就一直比它高")
    out += [f"{f['category']}：{f['text']}" for f in flags if f.get("high")]
    out += [row(d) for d in checked if d not in hit]
    return out


def decide(trades=(), bottom=None, claim=None, flags=(), stage=None, amount=None, sites=None):
    red, yellow = _red(trades, claim, flags, stage, sites), _yellow(bottom, claim)
    light = "red" if red else "yellow" if yellow else "green"
    pool = red + yellow if red else yellow if yellow else [GREEN_FIRST]
    # ponytail: 超過 40 字或含禁字的句子（多半是模型回的文字）直接丟掉，用固定提醒補滿三句
    reasons = list(dict.fromkeys(s for s in pool + FILLER[light] if _fits(s)))[:3]
    return {"light": light, "reasons": reasons, "money_line": _money(light, amount)}


def build_case(trades=(), bottom=None, claim=None, flags=(), stage=None, sources=None, cache=(), amount=None, sites=None):
    """case_N.json 的唯一格式（欄位只加不改）。trades 照日期排，證據跟著排。"""
    trades = sorted(trades, key=lambda t: t["date"])
    d = decide(trades, bottom, claim, flags, stage, amount, sites)
    if sites:
        sources = {**(sources or {}), "sites": f"網址比對 165 遭停止解析涉詐網站名單，政府資料開放平臺公開資料，"
                                              f"{sites['months']}，{sites['downloaded']} 下載的離線快照"}
    return {**d, "trades": list(trades), "bottom_luck": bottom, "claim": claim, "flags": list(flags),
            "stage": stage, "sources": sources or {}, "cache": list(cache),
            "evidence": evidence(trades, claim, flags, sites), "sites": sites}
