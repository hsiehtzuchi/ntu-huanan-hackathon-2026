"""luck_check 的測試：全部用合成資料，不連網路。"""
import math
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(__file__))
import luck_check as lc  # noqa: E402


def normal_returns(days=2000, vol=0.2, seed=0):
    return np.random.default_rng(seed).normal(0.0003, vol / math.sqrt(252), days)


# ---------- 1. 隱含夏普值 ----------
def test_log_growth_ratio_matches_hand_formula_on_normal_returns():
    returns = normal_returns()
    vol = lc.annual_vol(returns)
    assert vol == pytest.approx(np.std(returns, ddof=1) * math.sqrt(252))
    # 手算：60 天賺 50%，每年的對數報酬是 ln(1.5) × 252 / 60，再除以年化波動
    assert lc.log_growth_ratio(0.5, 60, vol) == pytest.approx(math.log(1.5) * 252 / 60 / vol)


def test_log_growth_ratio_rejects_bad_input():
    for args in ((-1.0, 60, 0.2), (0.5, 0, 0.2), (0.5, -3, 0.2), (0.5, 60, 0.0), (0.5, 60, math.nan),
                 (math.inf, 60, 0.2), (0.5, 1.5, 0.2), (0.5, True, 0.2)):
        with pytest.raises(ValueError):
            lc.log_growth_ratio(*args)


@pytest.mark.parametrize("sharpe,word", [(0.3, "不賺"), (0.8, "普通"), (1.5, "好"), (2.5, "頂尖基金"),
                                         (5.0, "事後挑")])
def test_sharpe_verdict_tiers(sharpe, word):
    assert word in lc.sharpe_verdict(sharpe)


# ---------- 2. 零本事的機率 ----------
def test_zero_skill_probability_falls_as_claim_rises():
    returns = normal_returns(seed=1)
    ps = [lc.zero_skill_probability(returns, r, 60, reps=2000, seed=0)["p"] for r in (0.0, 0.1, 0.3)]
    assert ps[0] > ps[1] > ps[2]
    assert 0.3 < ps[0] < 0.7  # 扣掉平均，賺不賺大約一半一半


def test_zero_skill_probability_is_reproducible_and_reports_block():
    returns = normal_returns(seed=2)
    a = lc.zero_skill_probability(returns, 0.1, 60, reps=500, seed=3)
    b = lc.zero_skill_probability(returns, 0.1, 60, reps=500, seed=3)
    assert a == b and a["block"] >= lc.MIN_BLOCK and a["reps"] == 500
    assert a["hits"] == round(a["p"] * 500)


def test_zero_skill_probability_needs_enough_history():
    with pytest.raises(ValueError, match="history"):
        lc.zero_skill_probability(normal_returns(days=50), 0.1, 60)


@pytest.mark.parametrize("n", [2, 3, 7, lc.MIN_HISTORY - 1])
def test_short_history_is_a_clear_error_even_for_one_day(n):
    # 回歸：2 到 7 筆以前會在區塊估計丟矩陣維度錯誤
    with pytest.raises(ValueError, match=f"need at least {lc.MIN_HISTORY}"):
        lc.zero_skill_probability(normal_returns(days=n), 0.0, 1, reps=10)


@pytest.mark.parametrize("kwargs,msg", [
    (dict(days=0), "days"), (dict(days=-5), "days"), (dict(reps=0), "reps"), (dict(reps=-1), "reps"),
    (dict(total_return=math.nan), "total_return"), (dict(total_return=-1.0), "total_return"),
])
def test_zero_skill_probability_validates_before_computing(kwargs, msg):
    args = dict(daily_returns=normal_returns(days=200), total_return=0.1, days=5, reps=10) | kwargs
    with pytest.raises(ValueError, match=msg):
        lc.zero_skill_probability(**args)


@pytest.mark.parametrize("bad", [np.array([]), np.r_[normal_returns(days=100), math.nan],
                                 np.r_[normal_returns(days=100), math.inf], np.zeros((40, 2))])
def test_zero_skill_probability_rejects_empty_nonfinite_or_2d(bad):
    with pytest.raises(ValueError, match="history"):
        lc.zero_skill_probability(bad, 0.1, 5, reps=10)


def test_one_day_matches_hand_count():
    # 手算：10 天 +3%、20 天 0%，平均 1%，扣掉後 10 天 +2%、20 天 −1%。
    # 只看 1 天，每條的第一天是均勻抽的一天，期末達到或超過 1.5% 的機率是 10 / 30
    returns = np.r_[np.full(10, 0.03), np.zeros(20)]
    out = lc.zero_skill_probability(returns, math.expm1(0.015), 1, reps=20000, seed=1)
    assert out["p"] == pytest.approx(1 / 3, abs=0.015)


def test_contiguous_block_matches_hand_count(monkeypatch):
    # 手算：前 20 天 +1%、後 20 天 −1%，區塊拉到極長，每條就是從均勻起點、環狀連續的 2 天。
    # 40 個起點裡和是 +2% 的有 19 個，達到 1.5% 的機率是 19 / 40；如果逐日獨立亂抽會是 1 / 4
    monkeypatch.setattr(lc, "block_length", lambda x: 1e9)
    returns = np.r_[np.full(20, 0.01), np.full(20, -0.01)]
    out = lc.zero_skill_probability(returns, math.expm1(0.015), 2, reps=20000, seed=2)
    assert out["p"] == pytest.approx(19 / 40, abs=0.015)


def test_mean_is_removed_before_resampling():
    # 每天都賺 1%，沒扣平均的話 60 天一定賺 80%；扣掉以後全是 0，一個都做不到
    out = lc.zero_skill_probability(np.full(100, 0.01), 0.01, 60, reps=50)
    assert out["hits"] == 0


def test_constant_series_hits_exactly_at_zero_threshold():
    # 回歸：三筆 0.1 扣平均留下負的浮點殘差，門檻 0 以前會變成零命中
    returns = np.full(lc.MIN_HISTORY, 0.1)
    assert lc.zero_skill_probability(returns, 0.0, 3, reps=50)["hits"] == 50
    assert lc.zero_skill_probability(returns, 1e-9, 3, reps=50)["hits"] == 0


def test_block_length_floor_and_flat_series():
    assert lc.block_length(np.zeros(300)) == 1.0
    assert lc.block_length(normal_returns(seed=4)) >= lc.MIN_BLOCK


# ---------- 3. 倖存者偏差 ----------
def test_survivorship_expected_winners_is_n_times_p():
    out = lc.survivorship(0.002, 1000)
    assert out["expected_winners"] == pytest.approx(2.0)
    assert out["at_least_one"] == pytest.approx(1 - 0.998**1000)
    need = out["needed_for_95"]
    assert 1 - 0.998**need >= 0.95 > 1 - 0.998**(need - 1)


def test_survivorship_zero_and_certain():
    zero = lc.survivorship(0.0, 1000)
    assert zero["needed_for_95"] == math.inf and zero["at_least_one"] == 0.0
    one = lc.survivorship(1.0, 10)
    assert one["needed_for_95"] == 1 and one["at_least_one"] == 1.0
    for bad in ((0.1, 0), (0.1, -1), (-0.1, 10), (1.1, 10), (math.nan, 10)):
        with pytest.raises(ValueError):
            lc.survivorship(*bad)


def test_survivorship_tiny_p_does_not_cancel_to_zero():
    # 回歸：1 − (1 − p)^N 在 p 極小時會算成 0
    out = lc.survivorship(1e-18, 1000)
    assert out["at_least_one"] == pytest.approx(1e-15, rel=1e-6)


def test_p_upper_is_exact_binomial_bound_and_never_above_one():
    assert lc.p_upper(0, 10000) == pytest.approx(1 - 0.05 ** (1 / 10000), rel=1e-12)
    assert lc.p_upper(0, 1) == pytest.approx(0.95)
    assert lc.p_upper(0, 2) == pytest.approx(1 - math.sqrt(0.05)) and lc.p_upper(0, 2) < 1  # 以前是 1.5
    assert (1 - lc.p_upper(0, 300)) ** 300 == pytest.approx(0.05)
    assert lc.p_upper(100, 10000) == 0.01
    with pytest.raises(ValueError, match="reps"):
        lc.p_upper(0, 0)


# ---------- 4. 扣除多次挑選的夏普值：數字照 world quant mc.py 同一組輸入算出來寫死 ----------
@pytest.mark.parametrize("args,bar,dsr,survives", [
    ((0.18, 9, 1500, 0.0085, -0.3, 5.2), 0.01292661462097381, 0.9999999997201822, True),
    ((0.08, 50, 500, 0.04, 0.1, 4.0), 0.09105212373681393, 0.4023451060144696, False),
])
def test_deflated_sharpe_matches_world_quant_mc(args, bar, dsr, survives):
    result = lc.deflated_sharpe_ratio(*args)
    assert result.expected_maximum_sharpe == pytest.approx(bar, rel=1e-12)
    assert result.deflated_sharpe_ratio == pytest.approx(dsr, rel=1e-12)
    assert result.survives is survives


def test_dsr_pieces_match_world_quant_numbers():
    assert lc.expected_maximum_sharpe(10, 0.01) == pytest.approx(0.0157459830134575, rel=1e-12)
    assert lc.expected_maximum_sharpe(1, 0.5) == 0.0
    assert lc.probabilistic_sharpe_ratio(0.1, 252, 0.02, 0.5, 4.0) == pytest.approx(0.9023849819436025, rel=1e-12)


def test_dsr_matches_paper_numerical_example():
    # Bailey 和 López de Prado 2014 第 4 節：N = 100、年化 SR 2.5、T = 1250、偏態 −3、峰態 10、
    # 年化跨版本夏普變異數 1/2、一年 250 天；論文算出 SR0 ≈ 0.1132（每日）、DSR ≈ 0.9004
    result = lc.deflated_sharpe_ratio(2.5 / math.sqrt(250), 100, 1250, math.sqrt(0.5 / 250), -3.0, 10.0)
    assert result.expected_maximum_sharpe == pytest.approx(0.1132, abs=1e-4)
    assert result.deflated_sharpe_ratio == pytest.approx(0.9004, abs=1e-3)
    assert not result.survives


@pytest.mark.parametrize("call,msg", [
    (lambda: lc.probabilistic_sharpe_ratio(math.nan, 100), "must be finite"),
    (lambda: lc.probabilistic_sharpe_ratio(0.1, 10), "at least 30"),
    (lambda: lc.probabilistic_sharpe_ratio(0.1, 100, kurtosis=0.5), "non-excess"),
    (lambda: lc.probabilistic_sharpe_ratio(2.0, 100, skew=5.0), "not positive"),
    (lambda: lc.expected_maximum_sharpe(math.inf, 0.1), "n_trials must be finite"),
    (lambda: lc.expected_maximum_sharpe(3, math.nan), "trial_sharpe_std must be finite"),
    (lambda: lc.expected_maximum_sharpe(0, 0.1), "at least 1"),
    (lambda: lc.expected_maximum_sharpe(3, -0.1), ">= 0"),
    (lambda: lc.deflated_sharpe_ratio(0.1, 3, 100, 0.01, confidence=1.0), "confidence"),
])
def test_dsr_input_errors(call, msg):
    with pytest.raises(ValueError, match=msg):
        call()


def test_strategy_luck_more_trials_deflate_more():
    returns = np.random.default_rng(5).normal(0.0008, 0.01, 750)  # 年化約 1.27
    one = lc.strategy_luck(returns, 1)
    many = lc.strategy_luck(returns, 200)
    assert one["sharpe"] == pytest.approx(np.mean(returns) / np.std(returns, ddof=1) * math.sqrt(252))
    assert one["edge"] == pytest.approx(one["sharpe"])
    assert many["edge"] < one["edge"] and many["dsr"] < one["dsr"]
    assert one["approximate"] and many["approximate"]


def test_strategy_luck_custom_std_and_verdicts():
    good = lc.strategy_luck(np.random.default_rng(6).normal(0.002, 0.01, 1000), 5, trial_sharpe_std=0.01)
    assert good["survives"] and "站得住" in good["verdict"] and good["approximate"]
    bad = lc.strategy_luck(np.random.default_rng(7).normal(0.0, 0.01, 300), 100)
    assert not bad["survives"] and "證據不足" in bad["verdict"] and "很可能" not in bad["verdict"]


def test_strategy_luck_effective_trials_and_std_drop_approximate_flag():
    returns = np.random.default_rng(5).normal(0.0008, 0.01, 750)
    exact = lc.strategy_luck(returns, 200, trial_sharpe_std=0.02, effective_trials=10)
    assert not exact["approximate"] and exact["n_trials"] == 200
    bar = lc.expected_maximum_sharpe(10, 0.02) * math.sqrt(252)
    assert exact["luck_sharpe"] == pytest.approx(bar)
    assert exact["edge"] == pytest.approx(exact["sharpe"] - bar)
    # 有效試驗數少於版本數，門檻較低
    assert exact["luck_sharpe"] < lc.strategy_luck(returns, 200, trial_sharpe_std=0.02)["luck_sharpe"]


@pytest.mark.parametrize("bad,msg", [(np.array([]), "strategy"), (np.zeros(100), "constant"),
                                     (np.r_[np.ones(50), math.nan], "non-finite"), (np.ones(10), "strategy")])
def test_strategy_luck_rejects_bad_series(bad, msg):
    with pytest.raises(ValueError, match=msg):
        lc.strategy_luck(bad, 5)


# ---------- 5. 白話 ----------
def plain_inputs(p=0.001, hits=10, total_return=0.5):
    luck = {"p": p, "p_upper": lc.p_upper(hits, 10000), "hits": hits, "reps": 10000, "block": 6.0}
    return dict(total_return=total_return, days=60, ticker="0050", ratio=8.5, luck=luck,
                survivor=lc.survivorship(p, 1000), advertisers=1000)


def test_plain_text_three_to_five_sentences_no_quotes_or_brackets():
    for kwargs in (plain_inputs(), plain_inputs(p=0.0, hits=0)):
        text = lc.plain_text(**kwargs)
        sentences = [s for s in text.split("。") if s.strip()]
        assert 3 <= len(sentences) <= 5
        for bad in "「」『』\"“”（）()[]":
            assert bad not in text
        assert not any(c.isascii() and c.isalpha() for c in text)
        for word in ("做到的那一個", "期末達到或超過", "零漂移下的達標機率", "不是在證明對方有沒有本事",
                     "年化對數成長率除以波動", "代理指標", "不能直接套傳統夏普分級", "沒打廣告"):
            assert word in text
        assert "幾天內" not in text and "夏普值是" not in text


def test_plain_text_zero_hits_separates_estimate_and_upper_bound():
    text = lc.plain_text(**plain_inputs(p=0.0, hits=0))
    upper = lc.survivorship(lc.p_upper(0, 10000), 1000)
    assert "一個都沒" in text and "估計值是 0" in text and f"95% 上限 {lc.p_upper(0, 10000):.2%}" in text
    assert f"95% 上限 {upper['expected_winners']:.2f} 個" in text
    assert f"人數至少要 {upper['needed_for_95']:,} 個" in text


def test_plain_text_nonpositive_threshold_has_no_winner():
    assert "贏家" in lc.plain_text(**plain_inputs())
    for r in (0.0, -0.2):
        assert "贏家" not in lc.plain_text(**plain_inputs(total_return=r))


def test_plain_text_with_strategy_sentence():
    strategy = lc.strategy_luck(np.random.default_rng(5).normal(0.0008, 0.01, 750), 200)
    text = lc.plain_text(**plain_inputs(), strategy=strategy)
    assert "200 個版本" in text and len([s for s in text.split("。") if s.strip()]) <= 5
    assert f"{strategy['dsr']:.2%}" in text and f"高於門檻的夏普差 {strategy['edge']:.2f}" in text
    assert "證據不足" in text and "近似值" in text and "互相獨立" in text and "很可能是" not in text
    exact = lc.strategy_luck(np.random.default_rng(5).normal(0.0008, 0.01, 750), 200, 0.02, 10)
    assert "近似值" not in lc.plain_text(**plain_inputs(), strategy=exact)


# ---------- 6. 行情快取和命令列 ----------
class FakeTicker:
    calls = []

    def __init__(self, symbol):
        self.symbol = symbol

    def history(self, period, auto_adjust):
        FakeTicker.calls.append(self.symbol)
        import pandas as pd
        if self.symbol.endswith(".TW") and self.symbol.startswith("9999"):
            return pd.DataFrame({"Close": []})
        prices = 100 * np.exp(np.cumsum(normal_returns(days=600, seed=8)))
        return pd.DataFrame({"Close": prices}, index=pd.bdate_range("2020-01-01", periods=600))


@pytest.fixture
def fake_yf(monkeypatch, tmp_path):
    FakeTicker.calls = []
    monkeypatch.setattr(lc, "CACHE", str(tmp_path))
    monkeypatch.setitem(sys.modules, "yfinance", type(sys)("yfinance"))
    sys.modules["yfinance"].Ticker = FakeTicker
    return tmp_path


def test_load_returns_caches_and_falls_back_to_otc(fake_yf):
    returns = lc.load_returns("0050")
    assert len(returns) == 599 and FakeTicker.calls == ["0050.TW"]
    assert np.allclose(lc.load_returns("0050"), returns) and FakeTicker.calls == ["0050.TW"]  # 第二次讀快取
    lc.load_returns("9999")
    assert FakeTicker.calls[-2:] == ["9999.TW", "9999.TWO"]


def test_load_returns_unknown_symbol(fake_yf, monkeypatch):
    import pandas as pd
    monkeypatch.setattr(FakeTicker, "history", lambda self, period, auto_adjust: pd.DataFrame({"Close": []}))
    with pytest.raises(ValueError, match="抓不到"):
        lc.load_returns("XXXX")


@pytest.mark.parametrize("ticker", ["../etc/passwd", "a/b", "0050;rm", "", "0 050"])
def test_load_returns_rejects_tickers_outside_cache(fake_yf, ticker):
    with pytest.raises(ValueError, match="代號"):
        lc.load_returns(ticker)
    assert FakeTicker.calls == []


def test_cache_path_must_stay_in_cache(fake_yf):
    assert lc.cache_path("0050.TW") == os.path.join(os.path.realpath(fake_yf), "0050.TW.txt")
    with pytest.raises(ValueError, match="代號"):
        lc.cache_path("a/b")
    (fake_yf / "x.TW.txt").symlink_to("/tmp/elsewhere.txt")
    with pytest.raises(ValueError, match="快取路徑"):
        lc.cache_path("x.TW")


def test_load_returns_rejects_bad_cached_prices(fake_yf):
    np.savetxt(fake_yf / "0050.TW.txt", [100.0, 0.0, 101.0])
    with pytest.raises(ValueError, match="非正數"):
        lc.load_returns("0050")


def expected_main(total_return, days, reps, advertisers=1000):
    returns = np.diff(np.log(100 * np.exp(np.cumsum(normal_returns(days=600, seed=8)))))
    luck = lc.zero_skill_probability(returns, total_return, days, reps, 0)
    return returns, luck, lc.log_growth_ratio(total_return, days, lc.annual_vol(returns))


def test_main_prints_numbers_and_plain_text(fake_yf, capsys):
    assert lc.main(["--return", "0.05", "--days", "20", "--advertisers", "1000", "--reps", "300"]) == 0
    out = capsys.readouterr().out
    returns, luck, ratio = expected_main(0.05, 20, 300)
    survivor = lc.survivorship(luck["p"], 1000)
    assert luck["hits"] > 0
    assert f"0050：{len(returns)} 個交易日" in out
    assert f"年化對數成長率除以波動 {ratio:.2f}" in out
    assert f"零漂移下的達標機率 p = {luck['p']:.4%}（{luck['hits']} / 300，期末達到或超過門檻）" in out
    assert f"預期靠運氣做到 {survivor['expected_winners']:.3f} 人" in out
    assert f"至少一人做到的機率 {survivor['at_least_one']:.2%}" in out
    assert f"95% 至少一人要 {survivor['needed_for_95']:,} 人" in out
    assert "白話：" in out and "隱含夏普" not in out and "零本事做到的比例" not in out


def test_main_zero_hits_prints_estimate_upper_and_lower_bound(fake_yf, capsys):
    assert lc.main(["--return", "5", "--days", "60", "--reps", "300"]) == 0
    out = capsys.readouterr().out
    upper = lc.survivorship(1 - 0.05 ** (1 / 300), 1000)
    assert "估計 0（0 / 300" in out and f"精確單側 95% 上限 {1 - 0.05 ** (1 / 300):.4%}" in out
    assert f"估計 0 人、95% 上限 {upper['expected_winners']:.3f} 人" in out
    assert f"估計 0%、95% 上限 {upper['at_least_one']:.2%}" in out
    assert f"人數下限 {upper['needed_for_95']:,} 人" in out


@pytest.mark.parametrize("argv", [["--days", "0"], ["--days", "-3"], ["--reps", "0"], ["--advertisers", "0"],
                                  ["--return", "nan"], ["--return", "-1"], ["--ticker", "../x"]])
def test_main_rejects_bad_arguments_before_loading(fake_yf, argv):
    base = {"--return": "0.5", "--days": "60"}
    base.update(dict(zip(argv[::2], argv[1::2])))
    with pytest.raises(SystemExit) as err:
        lc.main([x for kv in base.items() for x in kv])
    assert err.value.code == 2 and FakeTicker.calls == []
