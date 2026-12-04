"""LINE 裡看得到的線圖：報酬誇大、提到台股、假對帳單紅燈各一張 PNG。

圖只放記憶體 30 分鐘，由機器人出 GET /chart/<亂數>.png；guard.base 空的時候不送圖。
抓價只送股票代號給證交所 STOCK_DAY 和 Yahoo chart，不送訊息原文；3 秒逾時，抓不到就只回文字。
LINE_CHART=0 全關，測試用，免得連網。
"""
import glob
import io
import os
import re
import secrets
import time
import urllib.request
from datetime import date, datetime
from pathlib import Path

from statement_check import URL, _num
from line_bot.check_page import NAME, day, fmt

TTL, QUIET, WAIT = 1800, 600, 3  # 圖留 30 分鐘、同一群組同一檔 10 分鐘回一次、抓價 3 秒逾時
# ponytail: 常見的寫死，代號和名字都認，代號像年份的（2002 中鋼）只認名字；要更多改讀證交所全部上市清單
STOCKS = {**NAME, "0050": "元大台灣50", "0056": "元大高股息", "00878": "國泰永續高股息", "2303": "聯電", "2603": "長榮",
          "2382": "廣達", "3711": "日月光", "2881": "富邦金", "2882": "國泰金", "2884": "玉山金",
          "2886": "兆豐金", "2891": "中信金", "2880": "華南金", "2002": "中鋼", "1301": "台塑", "2357": "華碩"}
STOCK_RE = re.compile("|".join([*(re.escape(n) for n in STOCKS.values()), r"(?<![\d.,])(?:" + "|".join(c for c in STOCKS if not c.startswith(("19", "20"))) + r")(?![\d.,%])"]))
BY_NAME = {n: c for c, n in STOCKS.items()}
YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/{code}.TW?range=1y&interval=1d"
PERIODS = {"一天": 250, "一週": 52, "一個月": 12}  # 跟 bot.CLAIM_K 同一套
PNG, _cache, _said = {}, {}, {}  # 亂數 → (時間, 圖)；網址 → (時間, 資料)；(群組, 代號) → 上次回的時間
QUOTE = "證交所 {d} 收盤：{s} {c} 元，當天最高 {h}、最低 {lo}。只是查價，不是買賣建議。"
FONTS = [*glob.glob("/System/Library/AssetsV2/*/*/AssetData/PingFang.ttc"), "/System/Library/Fonts/STHeiti Medium.ttc",
         "/System/Library/Fonts/Hiragino Sans GB.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"]


def _json(url, ttl):
    """3 秒逾時、記憶體快取；壞了丟例外給呼叫的人。"""
    hit = _cache.get(url)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    import json
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=WAIT) as r:
        data = json.load(r)
    _cache[url] = (time.time(), data)
    return data


def daily(code, today=None):
    """證交所這個月和上個月的日行情，回 [(日期, 高, 低, 收)]，舊到新。"""
    t = today or date.today()
    out = []
    for y, m in ((t.year - (t.month == 1), t.month - 1 or 12), (t.year, t.month)):
        raw = _json(URL.format(ym=f"{y}{m:02d}", code=code), 600)
        for row in raw.get("data") or [] if raw.get("stat") == "OK" else []:
            ry, rm, rd = (int(x) for x in row[0].split("/"))
            try:
                out.append((date(ry + 1911, rm, rd), _num(row[4]), _num(row[5]), _num(row[6])))
            except ValueError:  # 停牌那天是 --
                pass
    return out


def year_0050():
    """Yahoo 的 0050 過去一年日收盤，回 [(日期, 收)]。"""
    r = _json(YAHOO.format(code="0050"), 6 * 3600)["chart"]["result"][0]
    return [(datetime.fromtimestamp(s).date(), c) for s, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]) if c]


def _plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager as fm
    f = next((p for p in FONTS if Path(p).is_file()), None)
    if f:
        fm.fontManager.addfont(f)
        plt.rcParams["font.family"] = fm.FontProperties(fname=f).get_name()
    plt.rcParams.update({"font.size": 20, "axes.unicode_minus": False})
    return plt, bool(f)


def _png(fig, plt):
    b = io.BytesIO()
    fig.savefig(b, format="png", dpi=100, bbox_inches="tight")
    plt.close(fig)
    return b.getvalue()


def claim_png(claim, real):
    """照他說的速度複利滾一年，和 0050 真實一年畫在同一條時間軸，100 萬起算。"""
    m = re.match(r"(一天|一週|一個月)賺 ([\d.]+)%", claim or "")
    if not m or len(real) < 20:
        return None
    n, r = PERIODS[m[1]], float(m[2]) / 100
    xs = [d for d, _ in real]
    fake = [100 * (1 + r) ** (n * i / (len(xs) - 1)) for i in range(len(xs))]
    true = [100 * c / real[0][1] for _, c in real]
    plt, zh = _plt()
    fig, ax = plt.subplots(figsize=(10, 7.5))
    ax.plot(xs, fake, color="#d62728", lw=5, label="照他說的速度" if zh else "His claim")
    ax.plot(xs, true, color="#1f77b4", lw=5, label="0050 真的走勢" if zh else "0050 actual")
    if fake[-1] > 1000:
        ax.set_yscale("log")
    w = lambda v: f"{v:,.0f} 萬" if v < 1e4 else f"{v / 1e4:,.0f} 億" if v < 1e8 else f"{v / 1e8:,.0f} 兆"  # 長輩看得懂的單位
    ax.set_title(f"100 萬照他說的一年變 {w(fake[-1])}\n0050 真的一年變 {w(true[-1])}" if zh else
                 f"$1 -> {fake[-1] / 100:,.0f}x claimed vs {true[-1] / 100:.2f}x 0050", fontsize=26, fontweight="bold")
    ax.set_ylabel("萬元" if zh else "x100")
    ax.legend(fontsize=22, loc="upper left")
    ax.grid(alpha=.3)
    fig.autofmt_xdate()
    return _png(fig, plt)


def quote_png(code, rows):
    plt, zh = _plt()
    fig, ax = plt.subplots(figsize=(10, 7))
    xs, cs = [d for d, *_ in rows], [c for *_, c in rows]
    ax.plot(xs, cs, color="#1f77b4", lw=5, marker="o", ms=7)
    ax.annotate(f"{fmt(cs[-1])}", (xs[-1], cs[-1]), textcoords="offset points", xytext=(-10, 14), ha="right", fontsize=24, fontweight="bold")
    ax.set_title(f"{code} {STOCKS[code]} 最近一個月收盤" if zh else f"{code} daily close, last month", fontsize=26, fontweight="bold")
    ax.grid(alpha=.3)
    from matplotlib.dates import DateFormatter
    ax.xaxis.set_major_formatter(DateFormatter("%m/%d"))  # 手機上年份擠在一起看不清
    return _png(fig, plt)


def range_png(trades):
    """每筆一根直條是那天最低到最高，點是對帳單宣稱價；落在條外就是紅點。"""
    ts = [t for t in trades if t.get("ok") is not None][:6]
    if not ts:
        return None
    plt, zh = _plt()
    fig, ax = plt.subplots(figsize=(10, 7.5))
    for i, t in enumerate(ts):
        ax.vlines(i, t["low"], t["high"], color="#7f7f7f", lw=28)
        ax.scatter([i], [t["price"]], s=500, zorder=3, color="#2ca02c" if t["ok"] else "#d62728", edgecolors="black")
        ax.annotate(fmt(t["price"]), (i, t["price"]), textcoords="offset points", xytext=(22, -8), fontsize=22, fontweight="bold")
    ax.set_xticks(range(len(ts)), [f"{day(t['date'])}\n{t['code']} {'買' if t['side'] == 'buy' else '賣'}" if zh else
                                   f"{t['date'][5:]}\n{t['code']} {t['side']}" for t in ts])
    ax.set_xlim(-.8, len(ts) - .2)
    bad = next((t for t in ts if not t["ok"]), None)
    low = bad and bad["price"] < bad["low"]
    ax.set_title((f"對帳單寫 {fmt(bad['price'])}，那天最{'低' if low else '高'}才 {fmt(bad['low'] if low else bad['high'])}"
                  if bad else "對帳單價格都在當天高低之間") if zh else "grey = day low-high, dot = statement price",
                 fontsize=26, fontweight="bold")
    ax.set_ylabel("灰條是當天最低到最高" if zh else "price")
    ax.grid(axis="y", alpha=.3)
    return _png(fig, plt)


def keep(png, base, now):
    """存起來回 LINE 圖片訊息；沒有對外網址或沒圖回 None。"""
    if not (png and base):
        return None
    for k in [k for k, v in PNG.items() if now - v[0] > TTL]:
        del PNG[k]
    tok = secrets.token_urlsafe(16)
    PNG[tok] = (now, png)
    url = f"{base}/chart/{tok}.png"
    return {"type": "image", "originalContentUrl": url, "previewImageUrl": url}


def get(path):
    v = PNG.get(path.removeprefix("/chart/").removesuffix(".png"))  # ponytail: 過期的等下一次 keep 才清，Demo 量很小
    return v[1] if v else None


def quote(text, target, group, base, now):
    """提到台股回 [收盤文字, 線圖]；群組同一檔 10 分鐘一次。抓不到回 []。"""
    m = STOCK_RE.search(text or "")
    if not m:
        return []
    code = BY_NAME.get(m[0], m[0])
    if group and now - _said.get((target, code), -QUIET) < QUIET:
        return []
    try:
        rows = daily(code)
    except (OSError, ValueError, KeyError):
        return []
    if not rows:
        return []
    _said[(target, code)] = now
    d, h, lo, c = rows[-1]
    out = [{"type": "text", "text": QUOTE.format(d=day(d.isoformat()), s=f"{code} {STOCKS[code]}", c=fmt(c), h=fmt(h), lo=fmt(lo))}]
    return out + [x for x in [keep(quote_png(code, rows[-23:]), base, now)] if x]


def extras(text, claim, case, target, group, base, now):
    """附在這則回覆後面的：紅燈對帳單區間圖、報酬誇大對 0050 圖、提到台股的收盤和線圖。"""
    if os.environ.get("LINE_CHART") == "0":
        return []
    out = []
    try:
        if case and case.get("light") == "red" and case.get("trades"):
            out.append(keep(range_png(case["trades"]), base, now))
        if claim and base:
            out.append(keep(claim_png(claim, year_0050()), base, now))
        out += quote(text, target, group, base, now) if text else []
    except Exception:  # noqa: BLE001 抓不到、資料怪、畫圖套件壞了都不附圖，警告文字照回（12/04 審查第 3 條）
        pass
    return [x for x in out if x]
