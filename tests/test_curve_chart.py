import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))
import curve_chart as cc

DAYS = pd.bdate_range("2020-01-01", periods=80)  # 2020-01-01 ~ 2020-04-21
N = len(DAYS)
COLS = ["基金碼", "名稱", "年月日", "淨值(元)", "淨值變動率%-日"]
GAP = [10, 11, 12]


def rows(code, name, days, pct, nav=None):
    nav = nav if nav is not None else list(100 * np.cumprod([1 + p / 100 for p in pct]))
    return [[code, name, d.strftime("%Y%m%d"), n, p] for d, n, p in zip(days, nav, pct)]


def gapped(code, name, pct, after_gap, nav_scale=1.0):
    """全段每天 pct%，刪掉 GAP 三天；缺口後第一天的變動率寫 after_gap，缺口後淨值乘 nav_scale。"""
    nav = 100 * (1 + pct / 100) ** np.arange(1, N + 1)
    nav[GAP[-1] + 1:] *= nav_scale
    out = [[code, name, d.strftime("%Y%m%d"), nav[i], after_gap if i == GAP[-1] + 1 else pct]
           for i, d in enumerate(DAYS) if i not in GAP]
    return out


def write(path, data):
    pd.DataFrame(data, columns=COLS).to_csv(path, index=False, encoding="utf-8-sig")
    return path


def market_rows(days=DAYS):
    n = len(days)
    split_nav = [188.8] * 40 + [47.2] * (n - 40)  # 一拆四：淨值掉，變動率照常
    return (rows("0050", "元大台灣50", days, [0.1] * n, split_nav)
            + rows("Y9997", "報酬指數", days, [0.2] * n)
            + rows("Y9999", "加權指數", days, [0.0] * n))


@pytest.fixture
def csvs(tmp_path):
    cover = (1.005 ** 4 - 1) * 100  # 缺口後那筆已涵蓋整段缺口
    g = rows("G", "空白報酬基金", DAYS, [1.0] * N)
    g[20][4], g[21][4] = "", "abc"  # 一筆空白、一筆解析不了，淨值照常
    h = rows("H", "起跑日沒淨值", DAYS, [1.0] * N)
    h[0][3], h[0][4] = "", ""
    fund = (rows("A", "退場前很高", DAYS[:31], [8.0] * 31)
            + rows("B", "下市基金", DAYS[:31], [2.0] * 31)
            + rows("C", "晚到基金", DAYS[5:], [5.0] * (N - 5))
            + gapped("D", "缺日已涵蓋", 0.5, cover)
            + gapped("E", "缺日要補", 0.5, 0.5)
            + gapped("F", "缺日拆分", 3.0, 3.0, nav_scale=0.25)
            + g + h
            + [r for i, r in enumerate(rows("K", "起跑後缺一天", DAYS, [1.0] * N)) if i != 40]
            + rows("Z", "強基金", DAYS, [1.5] * N))
    return write(tmp_path / "fund.csv", fund), write(tmp_path / "market.csv", market_rows())


def run_main(csvs, out, *extra):
    return cc.main(["--fund-csv", str(csvs[0]), "--market-csv", str(csvs[1]), "--out", str(out), *extra])


def test_split_does_not_break_chain(csvs):
    _, lines, _, _ = cc.build(*csvs)
    s = lines["0050"]
    assert s.iloc[-1] == pytest.approx(1e6 * 1.001 ** (N - 1))
    assert (s.diff().dropna() > 0).all()


def test_exclusions_split_into_three_kinds(csvs):
    _, _, funds, s = cc.build(*csvs)
    assert set(funds.columns) == {"A", "B", "D", "E", "F", "G", "K", "Z"}
    assert s["fund_excluded"] == {"起跑後才成立": 1, "起跑日缺報": 1, "起跑前已退場": 0}
    _, _, funds, s = cc.build(*csvs, start=str(DAYS[40].date()))
    assert s["fund_excluded"] == {"起跑後才成立": 0, "起跑日缺報": 1, "起跑前已退場": 2}
    assert "C" in funds.columns and "K" not in funds.columns


def test_delisted_line_stops_and_counts(csvs):
    _, _, funds, s = cc.build(*csvs)
    assert s["fund_total"] == 8 and s["fund_delisted"] == 2
    assert funds["B"].iloc[30] == pytest.approx(1e6 * 1.02 ** 30)
    assert funds["B"].iloc[31:].isna().all()


def test_gap_three_kinds(csvs):
    _, _, funds, s = cc.build(*csvs)
    assert s["gaps"] == {"covered": 1, "nav_filled": 3, "doubtful": 1,  # 補的是 E、G、K
                         "funds_affected": {"covered": 1, "nav_filled": 3, "doubtful": 1}}
    d, e, f = funds["D"], funds["E"], funds["F"]
    assert d.iloc[9] == d.iloc[12] and d.iloc[-1] == pytest.approx(1e6 * 1.005 ** (N - 1))
    assert e.iloc[-1] == pytest.approx(1e6 * 1.005 ** (N - 1))  # 用淨值相除補回缺口
    assert f.iloc[-1] == pytest.approx(1e6 * 1.03 ** (N - 1 - 3))  # 拆分疑慮：照原做法
    assert s["fund_doubtful"] == 1


def test_blank_and_bad_returns_kept_missing(csvs):
    _, _, funds, s = cc.build(*csvs)
    assert funds["G"].iloc[-1] == pytest.approx(1e6 * 1.01 ** (N - 1))  # 不是當 0%
    assert s["parse"]["fund"]["rate_blank"] == 2
    assert s["parse"]["fund"]["rate_unparsable"] == 1
    assert s["parse"]["fund"]["nav_blank"] == 1
    assert "H" not in funds.columns  # 起跑日只有空白，不算有效報價


def test_ranking_survivor_not_doubtful_and_exited_reported(csvs):
    _, _, funds, s = cc.build(*csvs)
    assert s["best_fund"]["code"] == "Z" and s["best_fund"]["label"] == cc.BEST
    assert funds["F"].iloc[-1] > funds["Z"].iloc[-1]  # 有疑慮的更高，但不參加排名
    e = s["exited_funds"]
    assert e["max_code"] == "A" and e["max_value"] == round(1e6 * 1.08 ** 30)
    assert e["max_date"] == str(DAYS[30].date())
    assert e["best_still_higher"] is False


def test_claim_credits_after_full_month(csvs):
    _, lines, _, s = cc.build(*csvs)
    assert s["claim_credit_dates"] == ["2020-02-03", "2020-03-02", "2020-04-01"]
    claim = lines["宣稱紅線"]
    assert claim[:"2020-01-31"].eq(1e6).all() and claim["2020-02-03"] == pytest.approx(1.1e6)
    _, lines, _, s = cc.build(*csvs, start="2020-01-31")  # 月底起跑不能隔天就入帳
    assert s["claim_credit_dates"][0] == "2020-03-02"
    assert lines["宣稱紅線"]["2020-02-28"] == 1e6


def test_claim_stats_and_beats(csvs):
    _, _, _, s = cc.build(*csvs)
    claim = s["stats"]["宣稱紅線"]
    assert claim["losing_months"] == 0 and claim["full_months"] == 2
    assert claim["final"] == round(1e6 * 1.1 ** 3)
    assert claim["partial_head"]["to"] == "2020-01-31" and claim["partial_tail"]["from"] == "2020-03-31"
    assert s["claim_beats_ceiling"] == {"since": "2020-02-03", "text": "從 2020-02-03 起一直高於天花板"}
    assert s["claim_beats_best"] == {"since": None, "text": cc.NOT_BEATEN + cc.BEST}
    assert s["stats"]["天花板"]["annual"] == pytest.approx(0.39)
    assert s["ceiling_source"] == cc.CEILING_SOURCE
    _, _, _, s2 = cc.build(*csvs, ceiling_annual=1e6)
    assert s2["claim_beats_ceiling"]["since"] is None and s2["ceiling_source"] == cc.CEILING_CUSTOM


def test_stats_only_full_months():
    idx = pd.to_datetime(["2020-01-02", "2020-01-15", "2020-01-31", "2020-02-28", "2020-03-10"])
    s = pd.Series([100, 80, 110, 99, 90], index=idx, dtype=float)
    st = cc.stats(s, pd.to_datetime(["2020-01-31", "2020-02-28"]))
    assert st["max_drawdown"] == pytest.approx(-0.2)
    assert st["full_months"] == 1 and st["losing_months"] == 1
    assert st["worst_month"] == pytest.approx(-0.1) and st["worst_month_at"] == "2020-02"
    assert st["partial_head"] == {"from": "2020-01-02", "to": "2020-01-31", "return": pytest.approx(0.1)}
    assert st["partial_tail"]["return"] == pytest.approx(90 / 99 - 1)  # 不完整的 3 月不算賠錢月
    short = cc.stats(s[:2], pd.DatetimeIndex([]))
    assert short["full_months"] == 0 and short["worst_month"] is None and short["partial_tail"] is None
    assert cc.stats(s[:1], pd.DatetimeIndex([]))["annual"] is None


def test_beats_definition():
    idx = pd.to_datetime(["2020-01-31", "2020-02-03", "2020-03-02", "2020-04-01"])
    three = pd.Series([3] * 4, idx)
    assert cc.beats(pd.Series([1, 5, 2, 5], idx), three, "X")["since"] == "2020-04-01"  # 中途跌回
    assert cc.beats(pd.Series([5, 5, 5, 1], idx), three, "X")["text"] == cc.NOT_BEATEN + "X"
    assert cc.beats(pd.Series([5] * 4, idx), three, "X")["since"] == "2020-01-31"
    assert cc.beats(three, None, "X")["since"] is None


def test_health_uses_market_calendar(tmp_path):
    a = [r for i, r in enumerate(rows("A", "a", DAYS, [1.0] * N)) if i not in (50, 60)]
    b = [r for i, r in enumerate(rows("B", "b", DAYS, [1.0] * N)) if i != 50]
    fund = write(tmp_path / "f.csv", a + b)
    _, _, _, s = cc.build(fund, write(tmp_path / "m.csv", market_rows()))
    h = s["health"]
    assert h["whole_day_missing"] == 1  # 第 50 天全體缺報
    assert h["single_fund_missing_days"]["max"] == 1 and h["single_fund_missing_days"]["min"] == 0
    assert h["rows_off_calendar"] == 0


def test_bad_inputs_fail_clearly(csvs, tmp_path):
    with pytest.raises(ValueError, match="超出市場資料區間"):
        cc.build(*csvs, start="2030-01-01")
    late = write(tmp_path / "m2.csv", [r for r in market_rows() if not (r[0] == "0050" and r[2] == "20200101")])
    with pytest.raises(ValueError, match="0050 起跑日 2020-01-01 沒有有效報價"):
        cc.build(csvs[0], late)
    with pytest.raises(ValueError, match="找不到"):
        cc.build(csvs[0], write(tmp_path / "m3.csv", rows("Y9999", "x", DAYS, [0.0] * N)))
    pd.DataFrame({"x": [1]}).to_csv(tmp_path / "bad.csv", index=False)
    with pytest.raises(ValueError, match="缺欄位"):
        cc.load(tmp_path / "bad.csv")


def test_bad_date_error_hides_raw_value(csvs, tmp_path, capsys):
    bad = rows("A", "a", DAYS[:3], [1.0] * 3)
    bad[1][2] = "SECRET987"
    fund = write(tmp_path / "bad_date.csv", bad)
    with pytest.raises(SystemExit) as e:
        run_main((fund, csvs[1]), tmp_path / "o")
    assert e.value.code == 2
    err = capsys.readouterr().err
    assert "年月日" in err and "ValueError" in err and "1 筆" in err
    assert "SECRET987" not in err


def test_out_inside_repo_refused(csvs, tmp_path, capsys):
    with pytest.raises(ValueError, match="repo"):
        cc.check_out(REPO / "src" / "curve_out")
    assert cc.check_out(REPO / "work" / "curve_out") == (REPO / "work" / "curve_out").resolve()  # git 忽略
    assert cc.check_out(tmp_path) == tmp_path.resolve()
    with pytest.raises(SystemExit):
        run_main(csvs, REPO / "src" / "curve_out")
    assert not (REPO / "src" / "curve_out").exists()
    assert "repo" in capsys.readouterr().err


def no_nan(c):
    raise AssertionError(f"JSON 裡有 {c}")


def test_main_writes_json_and_png(csvs, tmp_path, capsys):
    out = tmp_path / "out"
    run_main(csvs, out, "--start", "2020-01-01", "--claim-monthly", "0.1", "--ceiling-annual", "0.39")
    j = json.loads((out / "curve.json").read_text(), parse_constant=no_nan)
    assert set(j["lines"]) == {"0050", "大盤報酬指數", cc.BEST, "天花板", "宣稱紅線"}
    assert set(j["funds"]) == {"A", "B", "D", "E", "F", "G", "K", "Z"}
    for k in ["stats", "range", "fund_total", "fund_excluded", "ceiling_source", "best_fund", "exited_funds",
              "claim_beats_ceiling", "claim_beats_best", "claim_credit_dates", "gaps", "health", "parse"]:
        assert k in j
    assert len(j["dates"]) == len(j["funds"]["A"]) == 18  # 17 週 + 起跑日
    assert j["dates"][0] == str(DAYS[0].date()) and j["dates"][-1] == str(DAYS[-1].date())
    i = j["dates"].index("2020-01-31")
    pos = DAYS.get_loc(pd.Timestamp("2020-01-31"))
    assert j["lines"]["0050"][i] == round(1e6 * 1.001 ** pos)
    assert j["lines"]["宣稱紅線"][i] == 1_000_000 and j["lines"]["宣稱紅線"][i + 1] == 1_100_000
    assert j["claim_credit_dates"][0] == "2020-02-03"
    assert j["funds"]["B"][-1] is None
    assert all(isinstance(v, int) for v in j["lines"]["0050"])
    assert (out / "curve.png").stat().st_size > 10_000
    printed = capsys.readouterr().out
    assert "從 2020-02-03 起一直高於天花板" in printed and "資料有疑慮 1 段" in printed


def test_single_fund_json_has_no_nan(tmp_path):
    fund = write(tmp_path / "f.csv", rows("A", "a", DAYS, [1.0] * N))
    out = tmp_path / "o"
    s = run_main((fund, write(tmp_path / "m.csv", market_rows())), out)
    assert s["health"]["single_fund_missing_days"]["std"] is None
    json.loads((out / "curve.json").read_text(), parse_constant=no_nan)


def test_no_fund_qualifies(tmp_path):
    fund = write(tmp_path / "f.csv", rows("A", "a", DAYS[5:], [1.0] * (N - 5)))
    out = tmp_path / "o"
    s = run_main((fund, write(tmp_path / "m.csv", market_rows())), out)
    assert s["fund_total"] == 0 and s["best_fund"] is None
    assert s["claim_beats_best"]["since"] is None
    j = json.loads((out / "curve.json").read_text(), parse_constant=no_nan)
    assert j["funds"] == {} and cc.BEST not in j["lines"]


def test_money_axis_label():
    assert cc.money(1e6) == "100 萬" and cc.money(2.5e9) == "25 億"
