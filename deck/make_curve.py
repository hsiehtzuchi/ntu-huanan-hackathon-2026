"""簡報第 5 到 8 頁的曲線靜態圖（曲線動畫 M6 做好前先用，頁面標示意）。

讀主資料夾 work/curve/curve.json（TEJ 衍生的週點），只輸出圖，不輸出數字檔。
  uv run --no-project --with-requirements requirements.txt python -I deck/make_curve.py [curve.json]
"""
import json
import sys
from datetime import date
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

HERE = Path(__file__).resolve().parent
SRC = Path("/Volumes/X10 Pro/hackathon_華南2026/work/curve/curve.json")
PAPER, INK, DIM, RULE, RED, GREY, GOLD = "#f7f3ec", "#1f1b16", "#6b6257", "#d9d1c4", "#b3261e", "#9a8f80", "#b8892c"
BEST = "期末仍存續基金第一名（事後挑選）"


def font() -> None:
    for name in ("PingFang TC", "Heiti TC", "Arial Unicode MS"):
        if any(f.name == name for f in font_manager.fontManager.ttflist):
            plt.rcParams["font.family"] = name
            return


def money(v: float, _=None) -> str:
    return f"{v / 1e8:,.0f} 億" if v >= 1e8 else f"{v / 1e4:,.0f} 萬"


def axes(d: dict, top: float):
    fig, ax = plt.subplots(figsize=(17.2, 7.2), dpi=100)
    fig.patch.set_facecolor(PAPER)
    ax.set_facecolor(PAPER)
    ax.set_yscale("log")
    ax.set_ylim(6e5, top)
    ax.set_xlim(DATES[0], DATES[-1])
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(money))
    ax.yaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    ax.tick_params(which="both", colors=DIM, labelsize=17, length=0)
    ax.grid(axis="y", color=RULE, lw=1)
    for s in ax.spines.values():
        s.set_visible(False)
    return fig, ax


def grey(ax, d: dict, alpha: float) -> None:
    for v in d["funds"].values():
        ax.plot(DATES, v, color=GREY, lw=0.6, alpha=alpha)


def end_label(ax, key: str, d: dict, color: str, dy: float = 1.0, weight: str = "normal") -> None:
    v = d["lines"][key][-1]
    ax.annotate(f"{v:,.0f}", (DATES[-1], v * dy), xytext=(8, 0), textcoords="offset points",
                color=color, fontsize=17, va="center", weight=weight, annotation_clip=False)


def save(fig, name: str) -> None:
    fig.subplots_adjust(left=0.07, right=0.9, top=0.97, bottom=0.07)
    fig.savefig(HERE / "assets" / name, facecolor=PAPER)
    plt.close(fig)


def all_funds(d: dict) -> None:
    fig, ax = axes(d, 6e7)
    grey(ax, d, 0.35)
    ax.plot(DATES, d["lines"]["0050"], color=GOLD, lw=2.4)
    ax.plot(DATES, d["lines"]["大盤報酬指數"], color=INK, lw=2.4)
    end_label(ax, "0050", d, GOLD, 1.12)
    end_label(ax, "大盤報酬指數", d, INK, 0.9)
    ax.annotate("0050", (DATES[300], d["lines"]["0050"][300]), xytext=(0, 30), textcoords="offset points", color=GOLD, fontsize=19)
    ax.annotate("大盤", (DATES[200], d["lines"]["大盤報酬指數"][200]), xytext=(10, -36), textcoords="offset points", color=INK, fontsize=19)
    save(fig, "curve_5.png")


def best_fund(d: dict) -> None:
    fig, ax = axes(d, 6e7)
    grey(ax, d, 0.12)
    v = d["lines"][BEST]
    ax.plot(DATES, v, color=INK, lw=2.6)
    end_label(ax, BEST, d, INK, 1.0, "bold")
    st = d["stats"][BEST]
    y, m = st["worst_month_at"].split("-")
    i = max(k for k, x in enumerate(DATES) if (x.year, x.month) == (int(y), int(m)))  # 那個月最後一週
    ax.annotate(f"{y} 年 {int(m)} 月\n單月 {st['worst_month'] * 100:.1f}%", (DATES[i], v[i]), xytext=(-330, -20), textcoords="offset points",
                color=RED, fontsize=19, arrowprops={"arrowstyle": "-", "color": RED, "lw": 1.4})
    save(fig, "curve_6.png")


def claim(d: dict) -> None:
    fig, ax = axes(d, 6e11)
    grey(ax, d, 0.12)
    ax.plot(DATES, d["lines"][BEST], color=INK, lw=2)
    ax.plot(DATES, d["lines"]["天花板"], color=DIM, lw=2, ls=(0, (6, 4)))
    ax.plot(DATES, d["lines"]["宣稱紅線"], color=RED, lw=3.2, drawstyle="steps-post")
    ax.annotate("宣稱每月 10%", (DATES[330], d["lines"]["宣稱紅線"][330]), xytext=(-30, 30), textcoords="offset points",
                color=RED, fontsize=20, ha="right", weight="bold")
    ax.annotate("大獎章基金 平均每年 39%", (DATES[300], d["lines"]["天花板"][300]), xytext=(-6, 12), textcoords="offset points", color=DIM, fontsize=18, ha="right")
    since = d["claim_beats_ceiling"]["since"]
    k = next(i for i, x in enumerate(DATES) if x >= date.fromisoformat(since))
    ax.plot([DATES[k]], [d["lines"]["宣稱紅線"][k]], "o", color=RED, ms=11)
    ax.annotate(f"{since} 起超過大獎章基金", (DATES[k], d["lines"]["宣稱紅線"][k]), xytext=(20, 200), textcoords="offset points",
                color=RED, fontsize=19, arrowprops={"arrowstyle": "-", "color": RED, "lw": 1.4})
    save(fig, "curve_7.png")


def hindsight(d: dict) -> None:
    fig, ax = axes(d, 6e7)
    grey(ax, d, 0.45)
    v = d["lines"][BEST]
    ax.plot(DATES, v, color=RED, lw=2.4)
    x0, x1 = DATES[-60], DATES[-1]
    ax.add_patch(plt.Rectangle((matplotlib.dates.date2num(x0), v[-1] / 1.6), matplotlib.dates.date2num(x1) - matplotlib.dates.date2num(x0),
                               v[-1] * 1.6 - v[-1] / 1.6, fill=False, ec=RED, lw=1.8))
    ax.annotate("事後挑選", (x0, v[-1] * 1.6), xytext=(-8, 6), textcoords="offset points", color=RED, fontsize=20, ha="right")
    save(fig, "curve_8.png")


if __name__ == "__main__":
    data = json.loads(Path(sys.argv[1] if len(sys.argv) > 1 else SRC).read_text(encoding="utf-8"))
    DATES = [date.fromisoformat(x) for x in data["dates"]]
    font()
    (HERE / "assets").mkdir(exist_ok=True)
    for f in (all_funds, best_fund, claim, hindsight):
        f(data)
    print("曲線圖 4 張", data["fund_total"], "檔基金", len(DATES), "週")
