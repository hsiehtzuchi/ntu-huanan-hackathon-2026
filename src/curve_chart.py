"""主視覺賺錢曲線：同一天 100 萬起跑，真實基金、0050、大盤、天花板、宣稱紅線。

曲線用「淨值變動率%-日」連乘（0050 在 2025-06-11 一拆四，淨值相除會掉）；只有缺報缺口才拿淨值相除對帳。
終端機和錯誤訊息只印形狀、欄名、筆數和彙總，不印原始列或原始欄位值（TEJ 授權資料）。
"""
import argparse
import json
import math
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

TEJ = Path("/Volumes/X10 Pro/hackathon_華南2026/work/tej")
FUND_CSV = TEJ / "fund_nav_domestic_equity_2016_2026.csv"
MARKET_CSV = TEJ / "market_0050_y9997_y9999_2016_2026.csv"
OUT = Path("/Volumes/X10 Pro/hackathon_華南2026/work/curve")
START_CASH = 1_000_000
DAYS_PER_YEAR = 252
CEILING_DEFAULT = 0.39
CEILING_SOURCE = ("歷史紀錄參考：Zuckerman (2019) The Man Who Solved the Market，Medallion 基金 1988 到 2018 年"
                  "扣費後平均年報酬約 39%（算術平均，不是複利；這裡當複利用，對宣稱者寬鬆）")
CEILING_CUSTOM = "使用者自訂"
BEST = "期末仍存續基金第一名（事後挑選）"
BEST_NOTE = ("這檔是看完整段走勢之後，從期末還活著的基金裡回頭挑出最會漲的一檔；"
             "事後挑冠軍本身就是詐騙截圖的同一招，只秀贏的那張。")
GAP_TOL = 0.005  # 缺口後變動率和淨值相除差不到 0.5 個百分點，算變動率已涵蓋缺口
GAP_MAX = 0.30   # 淨值相除超過 ±30%，可能是拆分或配息，不拿來補
LABEL_GAP = 0.09  # 對數刻度上兩個期末標籤最少差多少
RATE, NAV, CODE, DATE = "淨值變動率%-日", "淨值(元)", "基金碼", "年月日"
NOT_BEATEN = "區間內未持續超越"


def parse_num(raw):
    """回傳數值（解析不了是 NaN）、空白筆數、解析錯誤筆數。"""
    num = pd.to_numeric(raw, errors="coerce")
    blank = raw.isna() | raw.str.strip().eq("")
    return num, int(blank.sum()), int((num.isna() & ~blank).sum())


def load(path):
    path = Path(path)
    d = pd.read_csv(path, encoding="utf-8-sig", dtype=str)
    lack = {CODE, "名稱", DATE, NAV, RATE} - set(d.columns)
    if lack:
        raise ValueError(f"{path.name} 缺欄位 {sorted(lack)}")
    date = pd.to_datetime(d[DATE], format="%Y%m%d", errors="coerce")
    if date.isna().any():
        raise ValueError(f"{path.name} 欄 {DATE}：日期解析失敗（ValueError）{int(date.isna().sum())} 筆")
    r, r_blank, r_bad = parse_num(d[RATE])
    q, q_blank, q_bad = parse_num(d[NAV])
    out = pd.DataFrame({CODE: d[CODE], "名稱": d["名稱"], "date": date, "r": r / 100, "q": q.where(q > 0)})
    out = out.drop_duplicates([CODE, "date"], keep="last")
    counts = {"rows": len(d), "rate_blank": r_blank, "rate_unparsable": r_bad,
              "nav_blank": q_blank, "nav_unparsable": q_bad, "nav_nonpositive": int((q <= 0).sum())}
    return out, counts


def wide(d, col, cal):
    return d.pivot(index="date", columns=CODE, values=col).reindex(cal)


def fill_gaps(r, q, last):
    """r、q 從起跑日（索引 0）到 last。缺報的每一段拿缺口前後淨值相除對帳：
    差不到 GAP_TOL 照原本（缺口 0%、下一筆用變動率）；差更多且在 ±GAP_MAX 內用淨值相除補；
    其他（含缺淨值無法對帳）保留原做法、記成有疑慮。"""
    r = r[:last + 1].copy()
    r[0] = 0.0  # 起跑日收盤進場，當天報酬不算
    n = {"covered": 0, "nav_filled": 0, "doubtful": 0}
    miss = np.isnan(r)
    i = 1
    while i <= last:
        if not miss[i]:
            i += 1
            continue
        j = i
        while j <= last and miss[j]:
            j += 1
        k = min(j, last)  # 缺口後第一筆；缺口一路到最後一天就用最後一天
        rk = 0.0 if miss[k] else r[k]
        nav = q[k] / q[i - 1] - 1
        r[i:j] = 0.0
        if abs(rk - nav) < GAP_TOL:
            n["covered"] += 1
        elif abs(nav) <= GAP_MAX:
            r[k] = nav
            n["nav_filled"] += 1
        else:
            r[k] = rk
            n["doubtful"] += 1
        i = j
    return r, n


def grow(R, Q):
    """起跑日（第 0 列）有有效報價的代號才算；最後一筆有效報價以後是空的。"""
    keep = Q.columns[Q.iloc[0].notna()]
    vals, gaps, hit = {}, {"covered": 0, "nav_filled": 0, "doubtful": 0}, {}
    for c in keep:
        q = Q[c].to_numpy(dtype=float)
        last = int(np.flatnonzero(~np.isnan(q))[-1])
        r, n = fill_gaps(R[c].to_numpy(dtype=float), q, last)
        v = np.full(len(q), np.nan)
        v[:last + 1] = START_CASH * np.cumprod(1 + r)
        vals[c] = v
        for k, x in n.items():
            gaps[k] += x
            if x:
                hit.setdefault(k, set()).add(c)
    funds = pd.DataFrame(vals, index=Q.index, columns=keep)
    gaps["funds_affected"] = {k: len(hit.get(k, ())) for k in ("covered", "nav_filled", "doubtful")}
    return funds, gaps, sorted(hit.get("doubtful", ()))


def exclusions(d, start, keep):
    """沒進來的基金分三種：起跑後才成立、起跑日缺報、起跑前已退場。"""
    first = d.groupby(CODE)["date"].min()  # 第一筆列（不管有沒有有效報價）
    last = d[d["q"].notna()].groupby(CODE)["date"].max()  # 最後一筆有效報價
    out = {"起跑後才成立": 0, "起跑日缺報": 0, "起跑前已退場": 0}
    for c in pd.Index(first.index).difference(keep):
        if first[c] > start:
            out["起跑後才成立"] += 1
        elif c in last.index and last[c] < start:
            out["起跑前已退場"] += 1
        else:
            out["起跑日缺報"] += 1
    return out


def month_ends(cal):
    """日曆裡每個月最後一個交易日；資料最後一個月沒走完就不算月底。"""
    me = pd.DatetimeIndex(pd.Series(cal, index=cal).groupby(cal.to_period("M")).last().values)
    if (cal[-1] + pd.offsets.BDay(1)).month == cal[-1].month:
        me = me[:-1]
    return me


def ceiling_line(cal, annual):
    return pd.Series(START_CASH * (1 + annual) ** (pd.RangeIndex(len(cal)) / DAYS_PER_YEAR), index=cal)


def claim_line(cal, monthly):
    """從起跑日算滿一個月才第一次入帳，之後每滿一個月一次；入帳日是滿月那天或之後第一個交易日。
    ponytail: 每月跳一次比每天平均複利簡單，也最貼近「每月穩賺」的話術；圖上畫成階梯。"""
    n_months = (cal[-1].year - cal[0].year) * 12 + cal[-1].month - cal[0].month + 2
    anchors = pd.DatetimeIndex([cal[0] + pd.DateOffset(months=k) for k in range(n_months)])
    full = np.searchsorted(anchors, cal, side="right") - 1
    line = pd.Series(START_CASH * (1 + monthly) ** full, index=cal)
    credits = [str(d.date()) for d in cal[1:][np.diff(full) > 0]]
    return line, credits


def partial(s, a, b):
    return {"from": str(a.date()), "to": str(b.date()), "return": float(s[b] / s[a] - 1)}


def stats(s, ends):
    """賠錢月份、最慘月份只用完整月份（前後都是日曆月底）；首尾不完整的另列區間報酬。"""
    s = s.dropna()
    years = (len(s) - 1) / DAYS_PER_YEAR
    me = s[s.index.isin(ends)]
    mret = me.pct_change().dropna()
    first, last = s.index[0], s.index[-1]
    if len(me):
        head = partial(s, first, me.index[0]) if me.index[0] != first else None
        tail = partial(s, me.index[-1], last) if me.index[-1] != last else None
    else:
        head, tail = (partial(s, first, last) if last != first else None), None
    return {
        "final": round(float(s.iloc[-1])),
        "annual": float((s.iloc[-1] / s.iloc[0]) ** (1 / years) - 1) if years > 0 else None,
        "max_drawdown": float((s / s.cummax() - 1).min()),
        "full_months": len(mret),
        "losing_months": int((mret < -1e-12).sum()),
        "worst_month": float(mret.min()) if len(mret) else None,
        "worst_month_at": mret.idxmin().strftime("%Y-%m") if len(mret) else None,
        "partial_head": head,
        "partial_tail": tail,
        "start": str(first.date()),
        "end": str(last.date()),
    }


def beats(a, b, what):
    """a 從哪一天起一直嚴格高於 b 到區間結束；期末沒高於就是區間內未持續超越。"""
    if b is None:
        return {"since": None, "text": f"沒有{what}可比"}
    above = (a > b).to_numpy()
    if not above[-1]:
        return {"since": None, "text": f"{NOT_BEATEN}{what}"}
    i = len(above) - int(np.argmax(~above[::-1])) if (~above).any() else 0
    day = str(a.index[i].date())
    return {"since": day, "text": f"從 {day} 起一直高於{what}"}


def health(f, cal, R, funds):
    """單日大漲跌、不在市場日曆的列、整日全體缺報和單檔缺報（用 0050／Y9997 的交易日當日曆）。"""
    alive = funds.notna()
    miss = R.reindex(columns=funds.columns).isna() & alive
    miss.iloc[0] = False
    whole = miss.sum(axis=1).eq(alive.sum(axis=1)) & alive.any(axis=1)
    whole.iloc[0] = False
    single = (miss & ~whole.to_numpy()[:, None]).sum().astype(float)
    inside = f["date"].between(cal[0], cal[-1])
    return {
        "abs_daily_over_15pct": int((f["r"].abs() > 0.15).sum()),
        "rows_off_calendar": int((inside & ~f["date"].isin(cal)).sum()),
        "whole_day_missing": int(whole.sum()),
        "single_fund_missing_days": {k: float(v) for k, v in single.describe().items()},
    }


def pick_best(funds, doubtful):
    """期末仍存續、資料沒疑慮的基金裡期末最高；另算中途退場基金退場那天的金額。"""
    end = funds.iloc[-1]
    alive = [c for c in funds.columns[end.notna()] if c not in doubtful]
    best = end[alive].idxmax() if alive else None
    gone = funds.columns[end.isna()]
    exit_val = funds[gone].ffill().iloc[-1] if len(gone) else pd.Series(dtype=float)
    top = exit_val.idxmax() if len(exit_val) else None
    has = top is not None
    exited = {"count": len(gone), "max_value": round(float(exit_val[top])) if has else None,
              "max_code": top, "max_date": str(funds[top].last_valid_index().date()) if has else None}
    exited["best_still_higher"] = bool(best is None or top is None or end[best] > exit_val[top])
    return best, exited


def market(m, start, codes):
    mm = m[m[CODE].isin(codes)]
    if mm.empty:
        raise ValueError(f"市場資料找不到 {'、'.join(codes)}")
    cal = pd.DatetimeIndex(sorted(mm["date"].unique()))
    rng = f"{cal[0].date()} ~ {cal[-1].date()}"
    cal = cal[cal >= pd.Timestamp(start)]
    if not len(cal):
        raise ValueError(f"起跑日 {start} 超出市場資料區間 {rng}")
    Q = wide(mm, "q", cal)
    for c in codes:
        if c not in Q.columns or pd.isna(Q[c].iloc[0]):
            raise ValueError(f"{c} 起跑日 {cal[0].date()} 沒有有效報價")
    mk, gaps, _ = grow(wide(mm, "r", cal), Q)
    return cal, mk, gaps


def build(fund_csv=FUND_CSV, market_csv=MARKET_CSV, start="2016-01-04",
          claim_monthly=0.10, ceiling_annual=CEILING_DEFAULT, market_codes=("0050", "Y9997")):
    f, f_counts = load(fund_csv)
    m, m_counts = load(market_csv)
    cal, mk, m_gaps = market(m, start, market_codes)
    R = wide(f, "r", cal)
    funds, gaps, doubtful = grow(R, wide(f, "q", cal))
    best, exited = pick_best(funds, doubtful)
    claim, credits = claim_line(cal, claim_monthly)
    lines = {"0050": mk[market_codes[0]], "大盤報酬指數": mk[market_codes[1]],
             "天花板": ceiling_line(cal, ceiling_annual), "宣稱紅線": claim}
    if best is not None:
        lines[BEST] = funds[best]
    names = f.drop_duplicates(CODE, keep="last").set_index(CODE)["名稱"]
    ends = month_ends(cal)
    summary = {
        "stats": {k: stats(v, ends) for k, v in lines.items()},
        "claim_beats_ceiling": beats(claim, lines["天花板"], "天花板"),
        "claim_beats_best": beats(claim, lines.get(BEST), BEST),
        "claim_credit_dates": credits,
        "best_fund": ({"code": best, "name": str(names.get(best, "")), "label": BEST, "note": BEST_NOTE}
                      if best is not None else None),
        "exited_funds": exited,
        "range": [str(cal[0].date()), str(cal[-1].date())],
        "fund_total": int(funds.shape[1]),
        "fund_excluded": exclusions(f, cal[0], funds.columns),
        "fund_delisted": exited["count"],
        "fund_doubtful": len(doubtful),
        "gaps": gaps,
        "market_gaps": m_gaps,
        "ceiling_annual": ceiling_annual,
        "ceiling_source": CEILING_SOURCE if ceiling_annual == CEILING_DEFAULT else CEILING_CUSTOM,
        "claim_monthly": claim_monthly,
        "parse": {"fund": f_counts, "market": m_counts},
        "health": health(f, cal, R, funds),
    }
    return cal, lines, funds, clean(summary)


def clean(x):
    """無定義的數字（NaN、無限大）轉 null，瀏覽器的 JSON.parse 才吃得下。"""
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return x


def weekly(cal):
    """每週最後一個交易日，再補上起跑日（100 萬起點）。"""
    wk = pd.Series(cal, index=cal).groupby(cal.to_period("W")).last().values
    return pd.DatetimeIndex(wk).union(cal[:1])


def to_json(cal, lines, funds, summary):
    wk = weekly(cal)
    ints = lambda s: [None if pd.isna(x) else int(round(x)) for x in s.reindex(wk)]
    return {
        "dates": [str(d.date()) for d in wk],
        "lines": {k: ints(v) for k, v in lines.items()},
        "funds": {c: ints(funds[c]) for c in funds.columns},
        **summary,
    }


def check_out(out):
    """逐檔灰線是授權資料的衍生序列，只准寫到 repo 外（或 repo 裡被 git 忽略、不會進版本的資料夾）。"""
    out = Path(out).resolve()
    for cwd in {Path(__file__).resolve().parent, Path.cwd()}:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=cwd, capture_output=True, text=True)
        if top.returncode:
            continue
        top = Path(top.stdout.strip()).resolve()
        if not out.is_relative_to(top):
            continue
        ignored = subprocess.run(["git", "-C", str(top), "check-ignore", "-q", str(out / "curve.json")])
        if ignored.returncode:
            raise ValueError(f"--out 在 repo {top} 裡面，逐檔資料只能寫到 repo 外")
    return out


def money(x, _=None):
    return f"{x / 1e8:,.0f} 億" if x >= 1e8 else f"{x / 1e4:,.0f} 萬"


def pick_font():
    from matplotlib import font_manager
    have = {f.name for f in font_manager.fontManager.ttflist}
    return next((n for n in ("PingFang TC", "Heiti TC", "Arial Unicode MS") if n in have), None)


def styles(summary):
    return {
        BEST: dict(color="#2a9d8f", lw=2, label=f"{BEST} {summary['best_fund']['name'] if summary['best_fund'] else ''}"),
        "0050": dict(color="#e9c46a", lw=2, label="0050"),
        "大盤報酬指數": dict(color="#264653", lw=2, label="大盤報酬指數"),
        "天花板": dict(color="#6a4c93", lw=2, ls="--",
                    label=f"天花板（{'歷史紀錄參考' if summary['ceiling_source'] != CEILING_CUSTOM else CEILING_CUSTOM}）"
                          f"年化 {summary['ceiling_annual']:.0%}"),
        "宣稱紅線": dict(color="#d62828", lw=4, drawstyle="steps-post",
                     label=f"宣稱 每月穩賺 {summary['claim_monthly']:.0%}（每滿一個月入帳）"),
    }


def plot(cal, lines, funds, summary, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.ticker
    font = pick_font()
    if font:
        plt.rcParams["font.family"] = font
    plt.rcParams["axes.unicode_minus"] = False
    fig, ax = plt.subplots(figsize=(14, 8), dpi=120)
    if funds.shape[1]:
        ax.plot(funds.index, funds.values, color="0.6", lw=0.5, alpha=0.15)
    style = styles(summary)
    for k, s in lines.items():
        ax.plot(s.index, s.values, **style[k])
    # 期末標籤由低到高排，太近就往上推，避免疊字
    y_prev = 0
    for v, k in sorted((s.dropna().iloc[-1], k) for k, s in lines.items()):
        y_prev = max(np.log10(v), y_prev + LABEL_GAP)
        ax.annotate(f"{v:,.0f}", (cal[-1], 10 ** y_prev), xytext=(6, 0), textcoords="offset points",
                    va="center", color=style[k]["color"], fontsize=10)
    ax.plot([], [], color="0.6", lw=1, label=f"起跑日可比較基金 {summary['fund_total']} 檔國內股票基金")
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(money))
    ax.set_xlim(cal[0], cal[-1] + (cal[-1] - cal[0]) * 0.12)
    ax.set_title(f"同一天放 100 萬：{summary['range'][0]} 到 {summary['range'][1]}", fontsize=16)
    ax.set_ylabel("金額（元，對數刻度）")
    ax.legend(loc="upper left")
    ax.text(0.99, 0.02, f"宣稱紅線：{summary['claim_beats_ceiling']['text']}\n宣稱紅線：{summary['claim_beats_best']['text']}",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=10, color="#d62828")
    ax.grid(alpha=0.3, which="both")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def pct(x):
    return "—" if x is None else f"{x:.1%}"


def print_summary(s):
    ex, g, e = s["fund_excluded"], s["gaps"], s["exited_funds"]
    print(f"區間 {s['range'][0]} ~ {s['range'][1]}；起跑日可比較基金 {s['fund_total']} 檔（中途退場 {s['fund_delisted']}、"
          f"資料有疑慮 {s['fund_doubtful']}）；沒進來：" + "、".join(f"{k} {v}" for k, v in ex.items()))
    print(f"{BEST}：{s['best_fund']}")
    print(f"退場基金 {e['count']} 檔，退場當天最高 {e['max_value']}（{e['max_date']}）；冠軍仍較高：{e['best_still_higher']}")
    print(f"{'線':<18}{'期末':>18}{'年化':>9}{'最大回檔':>9}{'完整月':>7}{'賠錢月':>7}{'最慘月':>9}")
    for k, v in s["stats"].items():
        print(f"{k:<18}{v['final']:>18,}{pct(v['annual']):>9}{pct(v['max_drawdown']):>9}"
              f"{v['full_months']:>7}{v['losing_months']:>7}{pct(v['worst_month']):>9}")
    print(f"宣稱紅線：{s['claim_beats_ceiling']['text']}；{s['claim_beats_best']['text']}（第一次入帳 "
          f"{s['claim_credit_dates'][0] if s['claim_credit_dates'] else '無'}）")
    print(f"缺口：變動率已涵蓋 {g['covered']} 段、淨值相除補 {g['nav_filled']} 段、資料有疑慮 {g['doubtful']} 段；"
          f"受影響基金 {g['funds_affected']}；市場線缺口 {s['market_gaps']}")
    h, pf = s["health"], s["parse"]["fund"]
    print(f"健全檢查：單日 |變動率|>15% 共 {h['abs_daily_over_15pct']} 筆；不在市場日曆 {h['rows_off_calendar']} 筆；"
          f"整日全體缺報 {h['whole_day_missing']} 天；單檔缺報天數 "
          + "、".join(f"{k} {'—' if v is None else f'{v:.1f}'}" for k, v in h["single_fund_missing_days"].items()))
    print(f"解析：基金變動率空白 {pf['rate_blank']}、解析錯誤 {pf['rate_unparsable']}；淨值空白 {pf['nav_blank']}、"
          f"解析錯誤 {pf['nav_unparsable']}、非正 {pf['nav_nonpositive']}")


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--start", default="2016-01-04")
    p.add_argument("--claim-monthly", type=float, default=0.10)
    p.add_argument("--ceiling-annual", type=float, default=CEILING_DEFAULT)
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--fund-csv", type=Path, default=FUND_CSV)
    p.add_argument("--market-csv", type=Path, default=MARKET_CSV)
    a = p.parse_args(argv)
    try:
        out = check_out(a.out)
        cal, lines, funds, summary = build(a.fund_csv, a.market_csv, a.start, a.claim_monthly, a.ceiling_annual)
    except ValueError as e:
        p.exit(2, f"錯誤：{e}\n")
    out.mkdir(parents=True, exist_ok=True)
    (out / "curve.json").write_text(json.dumps(to_json(cal, lines, funds, summary), ensure_ascii=False,
                                               allow_nan=False))
    plot(cal, lines, funds, summary, out / "curve.png")
    print_summary(summary)
    return summary


if __name__ == "__main__":
    main()
