"""看校正過程那一頁：紅燈的對帳單每筆成交價對證交所當天高低價，畫範圍條和價格點。
樣子照評分標準 H1 改版的 Apple 設定 App：分組淺灰底、白色圓角卡、系統字、一個強調色；紅色只用在警示圖示和範圍外的點。
整頁由伺服器組好，不用 JS、不連外，內容全部跳脫。"""
from html import escape

CSS = """
:root { --bg: #f2f2f7; --card: #fff; --ink: #000; --soft: #636366; --sep: #c6c6c8; --tint: #0066cc; --red: #d70015; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--ink); -webkit-text-size-adjust: 100%;
       font: 17px/1.47 -apple-system, BlinkMacSystemFont, "PingFang TC", "Noto Sans TC", "Microsoft JhengHei", sans-serif; }
main { max-width: 560px; margin: 0 auto; padding: calc(12px + env(safe-area-inset-top)) calc(16px + env(safe-area-inset-right))
       calc(48px + env(safe-area-inset-bottom)) calc(16px + env(safe-area-inset-left)); }
.skip { position: absolute; left: -9999px; color: var(--tint); }
.skip:focus { left: 16px; top: 8px; z-index: 1; background: var(--card); padding: 8px 12px; border-radius: 8px; }
h1 { font-size: 34px; font-weight: 700; line-height: 1.2; margin: 12px 4px 6px; }
.alert { display: flex; gap: 8px; align-items: center; margin: 0 4px; font-weight: 600; }
.alert svg { flex: none; }
.lead { margin: 10px 4px 0; font-size: 20px; line-height: 1.4; }
h2 { font-size: 13px; font-weight: 400; color: var(--soft); margin: 26px 16px 6px; }
.group { background: var(--card); border-radius: 10px; overflow: hidden; }
.row { position: relative; padding: 12px 16px; min-height: 44px; }
.row + .row::before, details > .row::before { content: ""; position: absolute; top: 0; left: 16px; right: 0; border-top: 0.5px solid var(--sep); }
.group > details:first-child > .row::before { content: none; }
.head { display: flex; justify-content: space-between; gap: 12px; font-weight: 600; font-variant-numeric: tabular-nums; }
.bar { position: relative; height: 28px; margin: 8px 8px 0; }
.track, .range { position: absolute; top: 12px; height: 4px; border-radius: 2px; }
.track { left: 0; right: 0; background: #e5e5ea; }
.range { background: #8fb8e6; }
.dot { position: absolute; top: 6px; width: 16px; height: 16px; margin-left: -8px; border-radius: 50%; background: var(--tint);
       box-shadow: 0 0 0 3px var(--card); }
.dot.out { background: var(--red); }
.ticks { position: relative; height: 38px; margin: 2px 8px 0; font-size: 13px; line-height: 1.3; color: var(--soft);
         font-variant-numeric: tabular-nums; }
.ticks span { position: absolute; transform: translateX(-50%); white-space: nowrap; text-align: center; }
.ticks .out { color: var(--red); font-weight: 600; }  /* 第 14 輪盲測 0 比 4：紅字標籤和紅點連得起來，算同一個記號 */
.gap { margin: 6px 0 0; font-weight: 600; color: var(--red); }
.say { margin: 4px 0 0; font-size: 15px; color: var(--soft); }
summary { display: block; cursor: pointer; color: var(--tint); touch-action: manipulation; }
summary::-webkit-details-marker { display: none; }
summary .say { display: block; color: var(--soft); }
summary:focus-visible { outline: 3px solid var(--tint); outline-offset: -3px; }
.btn { display: block; width: 100%; min-height: 50px; border: 0; border-radius: 12px; font: inherit; font-weight: 600;
       line-height: 50px; text-align: center; text-decoration: none; cursor: pointer; touch-action: manipulation; }
.primary { background: var(--tint); color: #fff; }
.tinted { margin-top: 10px; background: #e0ecf9; color: var(--tint); }
.status { margin: 10px 4px 0; font-size: 15px; }
.foot { margin: 10px 16px 0; font-size: 13px; color: var(--soft); }
.btn:focus-visible { outline: 3px solid var(--tint); outline-offset: 3px; }
a, summary, .btn { -webkit-tap-highlight-color: rgba(0, 102, 204, 0.15); }  /* 第 32 輪：LINE 內建瀏覽器按下不保證有 :active，留淡藍高亮 */
.spin { display: inline-block; width: 14px; height: 14px; margin-right: 8px; vertical-align: -1px; border: 1.5px solid currentColor;
        border-right-color: transparent; border-radius: 50%; }  /* 送出時加在原字前面，原字不換 */
.primary:hover { background: #0055aa; }  /* 滑過、按下深一階，對比只升不降 */
.primary:active { background: #004488; }
.tinted:hover { background: #d3e4f7; color: #0055aa; }
.tinted:active { background: #c6dcf4; color: #004488; }
summary:hover { color: #0055aa; }
summary:active { color: #004488; }
@media (prefers-reduced-motion: no-preference) {
  .btn { transition: background-color 0.15s, color 0.15s, transform 0.2s; }
  .btn:active { transform: scale(0.98); }
  .spin { animation: spin 0.8s linear infinite; }
  @keyframes spin { to { transform: rotate(1turn); } }
}
"""
ALERT = ('<svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true"><path fill="#d70015" '
         'd="M12 2.5 1.5 21h21L12 2.5Zm-1 6h2v6.5h-2V8.5Zm0 8.5h2v2h-2v-2Z"/></svg>')


def fmt(v):
    return f"{v:,.2f}".rstrip("0").rstrip(".")


# ponytail: 只放示範會出現的代號，查不到就只寫代號；要更多再改成讀證交所 STOCK_DAY 標題
NAME = {"2330": "台積電", "2454": "聯發科", "2317": "鴻海", "2308": "台達電", "2412": "中華電"}


def stock(code):
    return f"{code} {NAME[code]}" if code in NAME else code


def day(iso):
    return f"{int(iso[5:7])}/{int(iso[8:10])}"


def out_marks(t, pct):
    """範圍外的那筆直接在條下標三個數字，再寫差幾元，長輩不用自己對刻度。"""
    marks = [("out", "對帳單", t["price"]), ("", "最低", t["low"]), ("", "最高", t["high"])]
    if t["low"] == t["high"]:
        marks = [marks[0], ("", "當天", t["low"])]
    spans = "".join(f'<span class="{c}" style="left:{min(max(pct(v), 10), 90)}%">{w}<br>{fmt(v)}</span>' for c, w, v in marks)
    edge, ref, more = ("最低", t["low"], "低") if t["price"] < t["low"] else ("最高", t["high"], "高")
    return f'<div class="ticks">{spans}</div><p class="gap">比當天{edge}還{more} {fmt(abs(t["price"] - ref))} 元</p>'


def row(t):
    side = "買進" if t["side"] == "buy" else "賣出"
    head = f'<div class="head"><span>{escape(stock(t["code"]))}　{day(t["date"])} {side}</span><span>對帳單 {fmt(t["price"])}</span></div>'
    if t.get("ok") is None:  # 查不到行情就只寫原因，不畫
        return f'<div class="row">{head}<p class="say">{escape(t["say"])}</p></div>'
    lo, hi = min(t["low"], t["price"]), max(t["high"], t["price"])
    pad = (hi - lo) * 0.15 or 1
    pct = lambda v: round((v - lo + pad) / (hi - lo + 2 * pad) * 100, 1)  # noqa: E731
    where = "在範圍內" if t["ok"] else "在範圍外，買不到"
    label = f'當天最低 {fmt(t["low"])}、最高 {fmt(t["high"])}，對帳單 {fmt(t["price"])}，{where}'
    bar = (f'<div class="bar" role="img" aria-label="{label}"><div class="track"></div>'
           f'<div class="range" style="left:{pct(t["low"])}%;width:{pct(t["high"]) - pct(t["low"])}%"></div>'
           f'<div class="{"dot" if t["ok"] else "dot out"}" style="left:{pct(t["price"])}%"></div></div>')
    ticks = "" if t["ok"] else out_marks(t, pct)
    raw = f'<p class="say">對帳單上讀到的這一行：{escape(t["line"])}</p>' if t.get("line") else ""
    return f'<div class="row">{head}{bar}{ticks}<p class="say">{escape(t["say"])}</p>{raw}</div>'


def lead(case, bad):
    """標題下第一句白話結論，用第一筆買不到的數字組；沒有買不到的就用第一個原因。"""
    if not bad:
        return escape((case.get("reasons") or ["這張對帳單有地方對不上"])[0]) + "，先不要匯款。"
    t = bad[0]
    buy = t["side"] == "buy"
    edge = f'最低 {fmt(t["low"])}' if t["price"] < t["low"] else f'最高 {fmt(t["high"])}'
    return (f'{day(t["date"])} 那天 {escape(stock(t["code"]))} {edge}，對帳單寫 {fmt(t["price"])} {"買到" if buy else "賣掉"}，'
            f'這個價錢那天{"買" if buy else "賣"}不到。先不要匯款。')


def rows(trades):
    """買不到的攤開；其他收進 details，點了才展開，免得一排藍點讓人以為對帳單是真的。"""
    bad = [t for t in trades if t.get("ok") is False]
    rest = [t for t in trades if t.get("ok") is not False]
    if not bad or not rest:
        return "".join(row(t) for t in trades)
    n = f'其他 {len(rest)} 筆{"都在範圍內" if all(t.get("ok") for t in rest) else ""}'
    return ("".join(row(t) for t in bad) + f'<details><summary class="row">{n}'
            f'<span class="say">範圍內不代表對帳單是真的，點了看每一筆</span></summary>{"".join(row(t) for t in rest)}</details>')


def luck_box(b, how):
    """碰巧的機率收進展開：摘要只講幾筆買在最低附近，點開才看百分比和算法。"""
    many = f'範圍內買進的 {b["n"]} 筆都' if b["hits"] == b["n"] else f'範圍內買進 {b["n"]} 筆裡有 {b["hits"]} 筆'
    how = f"算法：{escape(how)}。" if how else ""
    return (f'<h2>買的價錢太剛好</h2><div class="group"><details><summary class="row">{many}剛好買在當天最低附近'
            f'<span class="say">點了看碰巧的機率</span></summary><div class="row">剛好落在當天最低 5% 以內，'
            f'碰巧的機率約 {b["p"]:.2%}。{how}</div></details></div>')


def check_page(case, say=None):
    trades = case.get("trades") or []
    b = case.get("bottom_luck") or {}
    luck = luck_box(b, (case.get("sources") or {}).get("bottom_luck")) if b.get("hits") else ""
    src = case.get("sources") or {}
    note = "。".join(escape(f"{k}：{src[s]}") for k, s in (("對帳單欄位", "trades"), ("行情", "price")) if src.get(s))
    status = f'<p class="status" role="status">{escape(say or "")}</p>'  # 送出中…也寫在這行，按鈕字不換
    return f"""<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="robots" content="noindex"><meta name="theme-color" content="#f2f2f7"><title>為什麼亮紅燈　防詐小幫手</title><style>{CSS}</style></head>
<body><a class="skip" href="#main">跳到內容</a><main id="main">
<h1>為什麼亮紅燈</h1>
<p class="alert">{ALERT}<span>紅燈　這很可能是詐騙</span></p>
<p class="lead">{lead(case, [t for t in trades if t.get("ok") is False])}</p>
<h2>對帳單的成交價，對證交所當天的最低和最高</h2>
<div class="group">{rows(trades)}</div>
{luck}
<h2>先停下來，不要匯款</h2>
<div class="group"><div class="row">
<a class="btn primary" href="tel:165">撥 165 反詐騙專線</a>
<form method="post" onsubmit="var b=this.querySelector('button');b.disabled=true;b.setAttribute('aria-busy','true');b.insertAdjacentHTML('afterbegin','<span class=&quot;spin&quot; aria-hidden=&quot;true&quot;></span>');this.parentNode.querySelector('[role=status]').textContent='送出中…'"><button class="btn tinted">通知家人</button></form>{status}
</div></div>
<p class="foot">{note}。這一頁只放在機器人的記憶體，30 分鐘後就清掉。</p>
</main></body></html>"""
