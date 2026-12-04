#!/usr/bin/env python3
"""運氣檢查：廣告宣稱的報酬合不合理、是不是靠運氣、策略回測扣掉多次挑選後還剩多少。

用法：
  uv run --no-project --python 3.12 --with numpy --with scipy --with arch==8.0.0 --with yfinance==1.7.0 \
    python luck/luck_check.py --return 0.5 --days 60 --ticker 0050 --advertisers 1000 --reps 10000 --seed 0

全部在本機算，不叫 Bedrock、不連 AWS。行情用 yfinance 抓台股公開日線，快取在 work/cache/（不進 git）。

1. 年化對數成長率除以波動：宣稱 days 天賺 R，每年對數報酬是 ln(1+R) × 252 / days，除以那支股票的實際年化波動。
   不扣無風險利率、不扣波動拖累，是對宣稱者寬鬆的代理指標，不是傳統夏普值，不能直接套夏普分級。
2. 零漂移下的達標機率：真實日對數報酬先扣掉平均（假設沒本事、也不吃大盤漲幅），用 arch 的平穩區塊重抽
   模擬 reps 個人，取每條的前 days 天加總，算期末達到或超過 ln(1+R) 的比例。這是零對數漂移情境，
   不是在檢驗對方有沒有本事。區塊平均長度照 world quant mc.py：報酬和報酬平方各估一次取長的，下限 5 天；
   理由見 DECISIONS.md D-001。歷史至少 MIN_HISTORY 天，太短區塊估計會出錯。
3. 倖存者偏差：N 個嘗試者（含沒打廣告的），至少一人達標 1 − (1 − p)^N，要 ceil(ln 0.05 / ln(1 − p)) 人
   才有 95% 機會至少一個。一次都沒抽中時估計值是 0，另報精確單側 95% 二項上限 1 − 0.05^(1/reps)，
   由它算出的人數是下限。
4. 策略回測：Bailey 和 López de Prado 2014 的扣除多次挑選夏普值。沒給有效獨立試驗數和跨版本夏普標準差時，
   把每個版本當獨立、標準差用 1/√T，結果標「近似」。

下面三個函式 probabilistic_sharpe_ratio、expected_maximum_sharpe、deflated_sharpe_ratio 和
DeflatedSharpeResult 照抄自 world quant 的 mc.py 第 120 到 185 行（2026-12-02 讀的版本），
那份又照搬 Vibe-Trading agent/src/quantlib/multipletesting.py，提交 ecfba0586d10061f8f30f253dc4469cc44151cb8。
Vibe-Trading 是 MIT 授權：Copyright (c) 2026 Vibe-Trading Contributors，授權全文和聲明見同資料夾 NOTICE。
算法一字不改；測試另外對了論文第 4 節的數值算例。
"""
import argparse
import math
import os
import re
import sys
import time
from dataclasses import dataclass

import numpy as np
from arch.bootstrap import StationaryBootstrap, optimal_block_length
from scipy.stats import kurtosis as scipy_kurtosis
from scipy.stats import norm, skew as scipy_skew

YEAR_DAYS = 252
MIN_BLOCK = 5.0
REPS = 10_000
CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "work", "cache")
CACHE_SECONDS = 86_400
TARGET = 0.95
ALPHA = 0.05  # 1 - TARGET，直接寫免得 1 - 0.95 的浮點誤差
MIN_HISTORY = 30
TICKER = re.compile(r"[A-Za-z0-9._-]+")

# ---------- 照抄 world quant mc.py（出處見檔頭） ----------
EULER_MASCHERONI: float = 0.5772156649015329
GAUSSIAN_KURTOSIS: float = 3.0
MIN_OBSERVATIONS: int = 30


@dataclass(frozen=True)
class DeflatedSharpeResult:
    observed_sharpe: float
    expected_maximum_sharpe: float
    deflated_sharpe_ratio: float
    n_trials: int
    n_observations: int
    trial_sharpe_std: float
    skew: float
    kurtosis: float
    survives: bool
    confidence: float


def probabilistic_sharpe_ratio(observed_sharpe: float, n_observations: int, benchmark_sharpe: float = 0.0,
                               skew: float = 0.0, kurtosis: float = GAUSSIAN_KURTOSIS) -> float:
    """真 Sharpe 超過 benchmark 的機率；Sharpe 要是每日的，峰態不扣 3。"""
    for name, value in (("observed_sharpe", observed_sharpe), ("n_observations", n_observations),
                        ("benchmark_sharpe", benchmark_sharpe), ("skew", skew), ("kurtosis", kurtosis)):
        if not np.isfinite(value):
            raise ValueError(f"{name} must be finite, got {value}")
    if n_observations < MIN_OBSERVATIONS:
        raise ValueError(f"need at least {MIN_OBSERVATIONS} observations, got {n_observations}")
    if kurtosis < 1.0:
        raise ValueError(f"kurtosis must be the non-excess fourth moment (>= 1, 3 for a "
                         f"Gaussian), got {kurtosis}. Excess kurtosis was probably passed.")
    variance_term = 1.0 - skew * observed_sharpe + (kurtosis - 1.0) / 4.0 * observed_sharpe**2
    if variance_term <= 0.0:
        raise ValueError(f"the Sharpe variance term is {variance_term:.4f}, which is not "
                         "positive; the supplied skew and kurtosis are mutually inconsistent "
                         "with this Sharpe")
    statistic = (observed_sharpe - benchmark_sharpe) * math.sqrt(n_observations - 1) / math.sqrt(variance_term)
    return float(norm.cdf(statistic))


def expected_maximum_sharpe(n_trials: int, trial_sharpe_std: float) -> float:
    """N 支都沒本事時，最好那支靠運氣會到的每日 Sharpe。"""
    if not np.isfinite(n_trials):
        raise ValueError(f"n_trials must be finite, got {n_trials}")
    if not np.isfinite(trial_sharpe_std):
        raise ValueError(f"trial_sharpe_std must be finite, got {trial_sharpe_std}")
    if n_trials < 1:
        raise ValueError(f"n_trials must be at least 1, got {n_trials}")
    if trial_sharpe_std < 0.0:
        raise ValueError(f"trial_sharpe_std must be >= 0, got {trial_sharpe_std}")
    if n_trials == 1 or trial_sharpe_std == 0.0:
        return 0.0
    quantile_a = norm.ppf(1.0 - 1.0 / n_trials)
    quantile_b = norm.ppf(1.0 - 1.0 / (n_trials * math.e))
    return float(trial_sharpe_std * ((1.0 - EULER_MASCHERONI) * quantile_a + EULER_MASCHERONI * quantile_b))


def deflated_sharpe_ratio(observed_sharpe: float, n_trials: int, n_observations: int, trial_sharpe_std: float,
                          skew: float = 0.0, kurtosis: float = GAUSSIAN_KURTOSIS,
                          confidence: float = 0.95) -> DeflatedSharpeResult:
    if not 0.0 < confidence < 1.0:
        raise ValueError(f"confidence must be in (0, 1), got {confidence}")
    bar = expected_maximum_sharpe(n_trials, trial_sharpe_std)
    dsr = probabilistic_sharpe_ratio(observed_sharpe=observed_sharpe, n_observations=n_observations,
                                     benchmark_sharpe=bar, skew=skew, kurtosis=kurtosis)
    return DeflatedSharpeResult(observed_sharpe=observed_sharpe, expected_maximum_sharpe=bar,
                                deflated_sharpe_ratio=dsr, n_trials=n_trials, n_observations=n_observations,
                                trial_sharpe_std=trial_sharpe_std, skew=skew, kurtosis=kurtosis,
                                survives=dsr > confidence, confidence=confidence)
# ---------- 照抄到這裡 ----------


# ---------- 0. 輸入檢查 ----------
def check_returns(daily_returns, min_len: int, name: str = "history") -> np.ndarray:
    """一維、全部有限、至少 min_len 筆，不然報錯。"""
    returns = np.asarray(daily_returns, dtype=float)
    if returns.ndim != 1 or len(returns) < min_len:
        raise ValueError(f"{name} has {returns.size} days, need at least {min_len}")
    if not np.all(np.isfinite(returns)):
        raise ValueError(f"{name} has non-finite returns")
    return returns


def check_count(value, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or value < 1:
        raise ValueError(f"{name} must be an integer >= 1, got {value}")
    return int(value)


# ---------- 1. 年化對數成長率除以波動 ----------
def annual_vol(daily_returns: np.ndarray) -> float:
    return float(np.std(daily_returns, ddof=1) * math.sqrt(YEAR_DAYS))


def log_growth_ratio(total_return: float, days: int, vol: float) -> float:
    """days 天賺 total_return 換成年化對數成長率，再除以年化波動 vol；寬鬆的代理指標，不是傳統夏普值。"""
    if not (np.isfinite(total_return) and total_return > -1.0) or not (np.isfinite(vol) and vol > 0):
        raise ValueError(f"need finite total_return > -1 and vol > 0; got {total_return}, {vol}")
    return math.log1p(total_return) * YEAR_DAYS / check_count(days, "days") / vol


def sharpe_verdict(ratio: float) -> str:
    if ratio < 0.5:
        return "0.5 以下算不賺"
    if ratio < 1:
        return "還不到 1，普通"
    if ratio < 2:
        return "1 以上算好"
    if ratio < 3:
        return "2 以上連頂尖基金都少見"
    return "3 以上幾乎都是事後挑的"


# ---------- 2. 零漂移下的達標機率 ----------
def block_length(daily_returns: np.ndarray) -> float:
    """報酬和報酬平方各估一次平穩區塊長度取長的，下限 5 天；每天一樣或估不出來給 1 天。"""
    if np.ptp(daily_returns) == 0:
        return 1.0
    estimates = [float(optimal_block_length(x)["stationary"].iloc[0]) for x in (daily_returns, daily_returns**2)]
    finite = [e for e in estimates if np.isfinite(e)]
    return max(max(finite), MIN_BLOCK) if finite else 1.0


def p_upper(hits: int, reps: int) -> float:
    """點估計；一次都沒抽中時改報精確單側 95% 二項上限 1 − 0.05^(1/reps)。"""
    reps = check_count(reps, "reps")
    return -math.expm1(math.log(ALPHA) / reps) if hits == 0 else hits / reps


def zero_skill_probability(daily_returns: np.ndarray, total_return: float, days: int,
                           reps: int = REPS, seed: int = 0) -> dict:
    """扣掉平均的日對數報酬做平穩區塊重抽，期末（第 days 天）累積報酬達到或超過 total_return 的比例。"""
    days, reps = check_count(days, "days"), check_count(reps, "reps")
    if not (np.isfinite(total_return) and total_return > -1.0):
        raise ValueError(f"total_return must be finite and > -1, got {total_return}")
    returns = check_returns(daily_returns, max(MIN_HISTORY, days + 1))
    block = block_length(returns)
    # 每天一樣就直接是 0，避免扣平均留下負的浮點殘差讓「等於門檻」變成沒達標
    centered = np.zeros_like(returns) if np.ptp(returns) == 0 else returns - returns.mean()
    bootstrap = StationaryBootstrap(block, centered, seed=np.random.default_rng(seed))
    totals = bootstrap.apply(lambda x: x[:days].sum(), reps)[:, 0]
    hits = int(np.sum(totals >= math.log1p(total_return)))
    return {"p": hits / reps, "p_upper": p_upper(hits, reps), "hits": hits, "reps": reps, "block": block}


# ---------- 3. 倖存者偏差 ----------
def survivorship(p: float, advertisers: int) -> dict:
    """advertisers 是所有嘗試的人，含沒打廣告的；假設每人獨立、機率都是 p。"""
    advertisers = check_count(advertisers, "advertisers")
    if not 0 <= p <= 1:
        raise ValueError(f"need 0 <= p <= 1, got {p}")
    if p == 0:
        needed, at_least_one = math.inf, 0.0
    elif p == 1:
        needed, at_least_one = 1, 1.0
    else:
        needed = math.ceil(math.log(ALPHA) / math.log1p(-p))
        at_least_one = -math.expm1(advertisers * math.log1p(-p))
    return {"expected_winners": advertisers * p, "at_least_one": at_least_one, "needed_for_95": needed}


# ---------- 4. 策略回測的運氣檢查 ----------
def strategy_luck(daily_returns: np.ndarray, n_trials: int, trial_sharpe_std: float | None = None,
                  effective_trials: float | None = None) -> dict:
    """扣除多次挑選的夏普值。

    effective_trials 是有效獨立試驗數，沒給就把 n_trials 個版本當獨立；trial_sharpe_std 是跨版本每日夏普值的
    標準差，沒給就用全都沒本事下每日夏普值估計的標準差 1/√T。兩個少一個，結果就標 approximate。
    """
    returns = check_returns(daily_returns, MIN_OBSERVATIONS, "strategy")
    n = len(returns)
    sd = returns.std(ddof=1)
    if sd == 0:
        raise ValueError("strategy returns are constant, Sharpe is undefined")
    daily_sharpe = float(returns.mean() / sd)
    std = 1 / math.sqrt(n) if trial_sharpe_std is None else trial_sharpe_std
    trials = n_trials if effective_trials is None else effective_trials
    result = deflated_sharpe_ratio(daily_sharpe, trials, n, std, float(scipy_skew(returns)),
                                   float(scipy_kurtosis(returns, fisher=False)))
    verdict = ("扣掉挑選的運氣以後還站得住" if result.survives
               else "證據不足，說不上扣掉挑選的運氣以後還有本事")
    root = math.sqrt(YEAR_DAYS)
    return {"sharpe": daily_sharpe * root, "luck_sharpe": result.expected_maximum_sharpe * root,
            "edge": (daily_sharpe - result.expected_maximum_sharpe) * root,
            "dsr": result.deflated_sharpe_ratio, "survives": result.survives, "n_trials": n_trials,
            "approximate": trial_sharpe_std is None or effective_trials is None, "verdict": verdict}


# ---------- 5. 白話 ----------
def plain_text(total_return: float, days: int, ticker: str, ratio: float, luck: dict, survivor: dict,
               advertisers: int, strategy: dict | None = None) -> str:
    """三到五句給一般人看的話；本機範本，不叫 Bedrock。survivor 用點估計 luck['p'] 算。"""
    winner = "贏家" if total_return > 0 else "達標的人"
    who = f"{advertisers:,} 個人同時嘗試，人數要算進沒打廣告的人"
    if luck["hits"] == 0:
        upper = survivorship(luck["p_upper"], advertisers)
        hit = f"一個都沒在期末達到或超過 {total_return:.0%}，估計值是 0，95% 上限 {luck['p_upper']:.2%}"
        crowd = (f"如果有 {who}，光靠運氣做到的人估計 0 個，95% 上限 {upper['expected_winners']:.2f} 個，"
                 f"要有九成五的機會冒出一個{winner}，人數至少要 {upper['needed_for_95']:,} 個")
    else:
        hit = f"只有 {luck['p']:.2%} 的人期末達到或超過 {total_return:.0%}"
        crowd = (f"如果有 {who}，光靠運氣預計就有 {survivor['expected_winners']:.2f} 個人做到，"
                 f"只要 {survivor['needed_for_95']:,} 個人亂做，就有九成五的機會冒出一個{winner}")
    lines = [
        f"{days} 個交易日賺 {total_return:.0%}，換成年化對數成長率除以波動是 {ratio:.1f}，"
        f"這只是對宣稱者寬鬆的代理指標，不能直接套傳統夏普分級，粗看是 {sharpe_verdict(ratio)}",
        f"拿 {ticker} 過去的真實漲跌扣掉平均再亂抽，模擬 {luck['reps']:,} 個沒本事、也不吃大盤漲幅的人，{hit}，"
        "這是零漂移下的達標機率，不是在證明對方有沒有本事",
        crowd,
        "廣告只會給你看做到的那一個，就像一千個人擲硬幣，很可能有人連續猜中十次，那是運氣不是本事",
    ]
    if strategy:
        line = (f"這個策略試了 {strategy['n_trials']} 個版本才挑出來，真本事高過運氣門檻的機率是 {strategy['dsr']:.2%}，"
                f"高於門檻的夏普差 {strategy['edge']:.2f}，{strategy['verdict']}")
        if strategy["approximate"]:
            line += "，這是近似值，預設把每個版本當成互相獨立"
        lines.append(line)
    return "。".join(lines) + "。"


# ---------- 6. 行情和命令列 ----------
def cache_path(symbol: str) -> str:
    """快取檔路徑；代號只准英數字、點、底線、連字號，解析後還要在 CACHE 裡。"""
    if not TICKER.fullmatch(symbol):
        raise ValueError(f"代號只能有英數字、點、底線、連字號：{symbol!r}")
    cache = os.path.realpath(CACHE)
    path = os.path.realpath(os.path.join(cache, f"{symbol}.txt"))
    if os.path.dirname(path) != cache:
        raise ValueError(f"快取路徑跑出 {cache}：{symbol!r}")
    return path


def load_returns(ticker: str) -> np.ndarray:
    """台股日對數報酬；純數字代號先試上市 .TW 再試上櫃 .TWO，收盤價快取一天。"""
    if not TICKER.fullmatch(ticker):
        raise ValueError(f"代號只能有英數字、點、底線、連字號：{ticker!r}")
    symbols = [ticker] if "." in ticker else [f"{ticker}.TW", f"{ticker}.TWO"]
    paths = [cache_path(s) for s in symbols]
    os.makedirs(CACHE, exist_ok=True)
    for symbol, path in zip(symbols, paths):
        if os.path.exists(path) and time.time() - os.path.getmtime(path) < CACHE_SECONDS:
            closes = np.loadtxt(path, ndmin=1)
        else:
            import yfinance
            closes = yfinance.Ticker(symbol).history(period="10y", auto_adjust=True)["Close"].dropna().to_numpy()
            if len(closes) < 2:
                continue
            np.savetxt(path, closes)
        if not np.all(np.isfinite(closes) & (closes > 0)):
            raise ValueError(f"{symbol} 的收盤價有非正數或非有限值")
        return np.diff(np.log(closes))
    raise ValueError(f"抓不到 {ticker} 的日線：試過 {', '.join(symbols)}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="廣告報酬的運氣檢查")
    parser.add_argument("--return", dest="total_return", type=float, required=True, help="宣稱總報酬，0.5 是 50%%")
    parser.add_argument("--days", type=int, required=True, help="幾個交易日")
    parser.add_argument("--ticker", default="0050")
    parser.add_argument("--advertisers", type=int, default=1000, help="嘗試的人數，含沒打廣告的")
    parser.add_argument("--reps", type=int, default=REPS)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args(argv)
    if not (math.isfinite(args.total_return) and args.total_return > -1):
        parser.error("--return 要是大於 -1 的有限數")
    for name in ("days", "advertisers", "reps"):
        if getattr(args, name) < 1:
            parser.error(f"--{name} 要至少 1")
    if not TICKER.fullmatch(args.ticker):
        parser.error("--ticker 只能有英數字、點、底線、連字號")

    returns = load_returns(args.ticker)
    luck = zero_skill_probability(returns, args.total_return, args.days, args.reps, args.seed)
    vol = annual_vol(returns)
    ratio = log_growth_ratio(args.total_return, args.days, vol)
    survivor = survivorship(luck["p"], args.advertisers)
    n = args.advertisers
    print(f"{args.ticker}：{len(returns)} 個交易日，年化波動 {vol:.2%}，區塊平均 {luck['block']:.1f} 天")
    print(f"年化對數成長率除以波動 {ratio:.2f}（寬鬆代理指標，不能直接套傳統夏普分級；粗看 {sharpe_verdict(ratio)}）")
    if luck["hits"]:
        print(f"零漂移下的達標機率 p = {luck['p']:.4%}（{luck['hits']} / {luck['reps']}，期末達到或超過門檻）")
        print(f"{n} 人嘗試，預期靠運氣做到 {survivor['expected_winners']:.3f} 人，"
              f"至少一人做到的機率 {survivor['at_least_one']:.2%}；95% 至少一人要 {survivor['needed_for_95']:,} 人")
    else:
        upper = survivorship(luck["p_upper"], n)
        print(f"零漂移下的達標機率 p：估計 0（0 / {luck['reps']}，期末達到或超過門檻），"
              f"精確單側 95% 上限 {luck['p_upper']:.4%}")
        print(f"{n} 人嘗試，預期靠運氣做到：估計 0 人、95% 上限 {upper['expected_winners']:.3f} 人；"
              f"至少一人做到的機率：估計 0%、95% 上限 {upper['at_least_one']:.2%}；"
              f"95% 至少一人要的人數下限 {upper['needed_for_95']:,} 人")
    print("白話：" + plain_text(args.total_return, args.days, args.ticker, ratio, luck, survivor, n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
