"""端對端：本機 Chrome 無頭開 deck/deck.html（file://，不連網），按右鍵一路翻到最後一頁。

第 5 輪評審第 1 件的驗法：頁數 13、鍵盤翻得完、斷網能開；兩份講稿 3 分鐘 750 字、1 分鐘 250 字以內。
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DECK = ROOT / "deck"
CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

CHECK = """<!doctype html><meta charset="utf-8">
<iframe id="f" src="deck.html" width="1920" height="1080"></iframe>
<script>
document.getElementById('f').onload = async () => {
  const w = document.getElementById('f').contentWindow, d = w.document;
  const now = () => [...d.querySelectorAll('.slide')].findIndex(x => x.classList.contains('active'));
  const seen = [now()], fit = {};
  const measure = () => { const s = d.querySelectorAll('.slide')[now()];
    fit[s.id] = [...s.querySelectorAll('.shot')].map(f => { const im = f.querySelector('img');
      return {frame: f.clientHeight, top: im.offsetTop, img: im.offsetHeight, x: f.offsetLeft, y: f.offsetTop, w: f.offsetWidth}; });
    fit[s.id + ':mark'] = [...s.querySelectorAll('.arrow, .hit')].map(e => ({cls: e.className, x: e.offsetLeft, y: e.offsetTop,
      w: e.offsetWidth, h: e.offsetHeight, text: e.textContent, color: w.getComputedStyle(e).borderTopColor}));
    fit[s.id + ':cap'] = [...s.querySelectorAll('.cap')].map(e => ({cls: e.className, y: e.offsetTop, h: e.offsetHeight})); };
  measure();
  for (let i = 0; i < 80; i++) {
    w.dispatchEvent(new w.KeyboardEvent('keydown', {key: 'ArrowRight'}));
    if (now() !== seen[seen.length - 1]) { seen.push(now()); measure(); }
  }
  const out = {seen, fit, total: d.querySelectorAll('.slide').length,
    notes: [...d.querySelectorAll('.slide')].map(s => (s.querySelector('.notes') || {}).textContent || ''),
    broken: [...d.images].filter(x => !x.complete || !x.naturalWidth).map(x => x.alt),
    remote: [...d.querySelectorAll('[src]')].map(x => x.getAttribute('src')).filter(s => !s.startsWith('assets/'))};
  const pre = document.createElement('pre'); pre.id = 'e2e'; pre.textContent = JSON.stringify(out);
  document.body.append(pre);
};
</script>"""


SHEET = """<!doctype html><meta charset="utf-8">
<iframe id="f" src="deck.html?print=1" width="1920" height="1080"></iframe>
<script>
document.getElementById('f').onload = () => {
  const d = document.getElementById('f').contentWindow.document, sh = d.getElementById('sheet');
  const foot = d.querySelector('.sheet .bottom').getBoundingClientRect().top;
  const out = [...sh.querySelectorAll('img')].map(im => { const r = im.getBoundingClientRect(), box = im.parentElement.getBoundingClientRect();
    return {alt: im.alt, shown: Math.round(r.height), whole: Math.round(r.width * im.naturalHeight / im.naturalWidth),
            bottom: r.bottom, box: box.bottom, foot}; });
  const pre = document.createElement('pre'); pre.id = 'e2e'; pre.textContent = JSON.stringify(out);
  document.body.append(pre);
};
</script>"""


def run_chrome(tmp, page):
    (tmp / "check.html").write_text(page, encoding="utf-8")
    dom = subprocess.run([str(CHROME), "--headless=new", "--disable-gpu", "--no-sandbox", "--no-first-run",
                          "--window-size=1920,1080", "--virtual-time-budget=5000", "--allow-file-access-from-files",
                          "--dump-dom", (tmp / "check.html").as_uri()], capture_output=True, text=True, timeout=90).stdout
    m = re.search(r'<pre id="e2e">(.*?)</pre>', dom, re.S)
    assert m, dom[-2000:]
    return json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">"))


@pytest.fixture(scope="module")
def copy(tmp_path_factory):
    if not CHROME.exists():
        pytest.skip("沒有本機 Chrome")
    tmp = tmp_path_factory.mktemp("deck")
    (tmp / "deck.html").write_bytes((DECK / "deck.html").read_bytes())
    shutil.copytree(DECK / "assets", tmp / "assets")
    return tmp


@pytest.fixture(scope="module")
def deck(copy):
    return run_chrome(copy, CHECK)


@pytest.fixture(scope="module")
def sheet(copy):
    return run_chrome(copy, SHEET)


def test_arrow_key_walks_all_13_pages_in_order(deck):
    assert deck["total"] == 13
    assert deck["seen"] == list(range(13))


def test_every_page_has_notes_and_nothing_loads_from_outside(deck):
    assert all(n.strip() for n in deck["notes"])
    assert deck["remote"] == []
    assert deck["broken"] == []


def test_images_are_files_in_assets_not_inline():
    # 標準 v1.2、D-006：deck.html 加 deck/assets/ 整個資料夾交，圖不內嵌（base64 會碰巧拼出關卡禁字）
    html = (DECK / "deck.html").read_text(encoding="utf-8")
    assert "data:image" not in html
    refs = re.findall(r'src="([^"]+)"', html) + re.findall(r"url\(([^)]+)\)", html)
    assert refs and all(r.startswith("assets/") and (DECK / r).is_file() for r in refs), refs


def test_built_file_passes_deliver_gate():
    r = subprocess.run(["python3", "-I", str(ROOT / "tools/deliver_gate.py"), str(DECK / "deck.html")],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout[-1500:]


def test_built_file_has_no_leftover_placeholders():
    assert "{{" not in (DECK / "deck.html").read_text(encoding="utf-8")


def test_scripts_fit_three_and_one_minute():
    three = (DECK / "講稿_3分鐘.md").read_text(encoding="utf-8")
    one = (DECK / "講稿_1分鐘.md").read_text(encoding="utf-8")
    assert len(three) <= 750 and len(one) <= 250, (len(three), len(one))
    assert len(re.findall(r"^\d+ ", three, re.M)) == 13


CURVE = Path("/Volumes/X10 Pro/hackathon_華南2026/work/curve/curve.json")


def test_no_ceiling_claim_and_multiple_is_computed():
    # 第 6 輪評審第 2 件：最強基金有 70 週高過 39% 那條線，不能叫天花板；倍數由程式從 curve.json 算
    if not CURVE.exists():
        pytest.skip("沒有 curve.json")
    d = json.loads(CURVE.read_text(encoding="utf-8"))
    claim_year = (1 + d["claim_monthly"]) ** 12 - 1
    best = d["stats"]["期末仍存續基金第一名（事後挑選）"]["annual"]
    html = (DECK / "deck.html").read_text(encoding="utf-8")
    assert "天花板" not in html
    for s in (f"{claim_year * 100:.1f}%", f"{best * 100:.1f}%", f"{claim_year / best:.1f} 倍"):
        assert s in html, s
    for f in ("講稿_3分鐘.md", "講稿_1分鐘.md"):
        assert "天花板" not in (DECK / f).read_text(encoding="utf-8")


def test_every_shot_fits_its_frame(deck):
    """第 7、8 輪評審第 2 件：每頁截圖整張在外框裡，不切在字或按鈕中間。"""
    bad = {p: f for p, fs in deck["fit"].items() if ":" not in p for f in fs if not (f["top"] >= 0 and f["top"] + f["img"] <= f["frame"])}
    assert not bad, bad


def test_sheet_images_whole_and_above_footer(sheet):
    """第 8 輪評審第 2 件 d：一頁 PDF 的圖不被外框或 object-fit 切掉，也不壓到底下的出處列。"""
    bad = [im for im in sheet if abs(im["shown"] - im["whole"]) > 2 or im["bottom"] > im["box"] + 1 or im["bottom"] > im["foot"]]
    assert sheet and not bad, bad


def png_height(path):
    return int.from_bytes(path.read_bytes()[20:24], "big")


def test_cover_and_end_use_real_photo_or_product_not_ai():
    """第 8 輪評審第 1 件，A7：封面用有署名的真照片，結尾用產品畫面，兩頁都不用 AI 生成照片。"""
    html = (DECK / "deck.html").read_text(encoding="utf-8")
    assert html.count("照片：") >= 1
    for pid in ("p1", "p13"):
        sec = re.search(rf'<section class="[^"]*" id="{pid}">(.*?)</section>', html, re.S).group(1)
        assert "night.jpg" not in sec and "morning.jpg" not in sec and "AI 生成" not in sec, pid


def test_deck_statement_copy_drops_demo_bracket_line():
    """statement.png 最下面那行半形括號的 Demo 用虛構圖片只在簡報用的副本裁掉，demo/cases 原檔不動，Bedrock 快取鍵不變。"""
    html = (DECK / "deck.html").read_text(encoding="utf-8")
    assert "assets/statement.png" not in html and "assets/crop_statement.png" in html
    assert png_height(DECK / "assets/crop_statement.png") < png_height(ROOT / "demo/cases/fake_statement_01.png")


def test_p9_shows_human_review_before_after():
    """第 9 輪評審第 1 件：運氣規則改二項尾之後，第 9 頁放改價前後兩張，右邊是 1440 改 1460 重新判斷後的黃燈。"""
    html = (DECK / "deck.html").read_text(encoding="utf-8")
    sec = re.search(r'<section class="[^"]*" id="p9">(.*?)</section>', html, re.S).group(1)
    assert "assets/crop_fake_statement_01.png" in sec and "assets/crop_fake_statement_01_edit.png" in sec
    assert "1460" in sec and "黃燈" in sec
    exp = json.loads((ROOT / "demo/out/fake_statement_01.json").read_text(encoding="utf-8"))
    assert exp["light"] == "red"  # 左圖是原樣的紅燈


def test_p10_card_has_money_line_and_p12_url_breaks_at_amp():
    """第 9 輪評審第 3 件 b、c：圖卡放進換成你的錢那句；第 12 頁網址只在 & 前面斷，不斷在英文字中間。"""
    html = (DECK / "deck.html").read_text(encoding="utf-8")
    exp = json.loads((ROOT / "demo/out/fake_statement_01.json").read_text(encoding="utf-8"))
    sec = lambda pid: re.search(rf'<section class="[^"]*" id="{pid}">(.*?)</section>', html, re.S).group(1)
    assert exp["money_line"] in sec("p10")
    url = re.search(r'<span class="url">(.*?)</span>', sec("p12")).group(1)
    assert url.count("<wbr>") == url.count("&amp;") >= 1
    assert "word-break: break-all" not in html


def test_p3_shows_chat_red_light_and_eval_line_from_program():
    """第 10 輪評審第 1 件：群組對話紅燈回到簡報第 3 頁，下面那行評估數字和 src/eval.py 跑出來的逐字相同。"""
    import sys
    sys.path.insert(0, str(ROOT / "src"))
    import eval as ev
    html = (DECK / "deck.html").read_text(encoding="utf-8")
    sec = re.search(r'<section class="[^"]*" id="p3">(.*?)</section>', html, re.S).group(1)
    assert "assets/crop_scam_chat_01.png" in sec
    assert ev.run()["line"].replace("；", "<br>") in sec and ev.run()["demo_line"] in sec  # 示範的數字在講者備註
    assert json.loads((ROOT / "demo/eval.json").read_text(encoding="utf-8"))["line"] == ev.run()["line"]
    assert json.loads((ROOT / "demo/out/scam_chat_01.json").read_text(encoding="utf-8"))["light"] == "red"


def test_p3_chat_numbers_filled_from_demo_out():
    """第 11 輪評審第 1 件 c：第 3 頁標出幾句、第幾步由 build.py 從 demo/out/scam_chat_01.json 填，不手寫。"""
    src = (DECK / "deck.src.html").read_text(encoding="utf-8")
    assert "{{CHAT_HIGH}}" in src and "{{CHAT_STEP}}" in src
    case = json.loads((ROOT / "demo/out/scam_chat_01.json").read_text(encoding="utf-8"))
    high = sum(bool(f.get("high")) for f in case["flags"])
    sec = re.search(r'<section class="[^"]*" id="p3">(.*?)</section>', (DECK / "deck.html").read_text(encoding="utf-8"), re.S).group(1)
    assert f"標出 {high} 句常見話術" in sec and f"詐騙第 {case['stage']['step']} 步" in sec


FSC_URL = "https://www.fsc.gov.tw/ch/home.jsp?id=2&parentpath=0&mcustomize=news_view.jsp&dataserno=202603260002&dtable=News"


def test_p12_per_case_average_computed_from_fsc_numbers():
    """第 12 輪評審第 1 件：112 億除以 14,264 件，每件平均由 build.py 從新聞稿原數字算，第 12 頁、一頁 PDF、README、講稿都是同一個數；查不到華南占比，寫明沒有乘。"""
    import importlib.util
    spec = importlib.util.spec_from_file_location("deck_build", DECK / "build.py")
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    assert (b.FSC_CASES, b.FSC_YI) == (14264, 112)
    avg = f"{b.FSC_YI * 1e8 / b.FSC_CASES / 1e4:.1f}"
    assert avg == "78.5" and b.intercept()["{{FSC_AVG}}"] == avg
    src = (DECK / "deck.src.html").read_text(encoding="utf-8")
    assert "14,264" not in src and "{{FSC_AVG}}" in src  # 數字都從 build.py 填
    html = (DECK / "deck.html").read_text(encoding="utf-8")
    sec = lambda pid: re.search(rf'<section class="[^"]*" id="{pid}">(.*?)</section>', html, re.S).group(1)
    plain = lambda s: re.sub(r"<[^>]+>", "", s).replace("&amp;", "&")
    p12 = plain(sec("p12"))
    assert f"{avg} 萬元" in p12 and "112 億元 ÷ 14,264 件" in p12 and "沒有乘" in p12 and FSC_URL in p12
    sheet = plain(sec("sheet"))
    assert "112 億元 ÷ 14,264 件" in sheet and FSC_URL in sheet  # 第 16 輪評審第 3 件：右欄全國那句拿掉，算式留在底列
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"{avg} 萬元" in readme and "112 億元 ÷ 14,264 件" in readme and FSC_URL in readme and "沒有乘" in readme
    line12 = re.search(r"^12 (.+)$", (DECK / "講稿_3分鐘.md").read_text(encoding="utf-8"), re.M).group(1)
    assert f"{avg} 萬" in line12


def test_p3_p9_two_shots_same_top(deck):
    """第 13 輪評審第 2 件：第 3、9 頁左右兩張截圖頂端同高，差 2px 內。"""
    for pid in ("p3", "p9"):
        a, b = deck["fit"][pid][:2]  # 第 9 頁第 3 張是右圖下方的重新判斷按鈕
        assert abs(a["y"] - b["y"]) <= 2, (pid, a["y"], b["y"])


def test_p9_arrow_1440_to_1460_between_shots(deck):
    """第 13 輪評審第 2 件：第 9 頁兩張圖中間有 1,440 改 1,460 的箭頭。"""
    a, b = deck["fit"]["p9"][:2]
    (arr,) = deck["fit"]["p9:mark"]
    assert "1,440" in arr["text"] and "1,460" in arr["text"] and "→" in arr["text"]
    assert a["x"] + a["w"] <= arr["x"] and arr["x"] + arr["w"] <= b["x"]


def test_p1_statement_bigger_and_1440_row_marked_red(deck):
    """第 13 輪評審第 2 件：封面對帳單放大，1440 那列框紅。框的位置對到 crop_statement.png 第一筆資料列，文字在第 282 到 299 列。"""
    (card,) = deck["fit"]["p1"]
    assert card["w"] >= 780
    (hit,) = deck["fit"]["p1:mark"]
    scale = card["img"] / 670
    assert hit["y"] <= 282 * scale and hit["y"] + hit["h"] >= 299 * scale and hit["h"] <= 80 * scale
    assert hit["color"] == "rgb(179, 38, 30)"


def test_p3_eval_two_lines_and_baseline_four_lines_no_overlap(deck):
    """第 22 輪評審第 1 件：評估那行答案人工先標不再單獨掉到第三行；對照組多一行該綠的 2 張也不壓到圖說。"""
    ev, base = (next(c for c in deck["fit"]["p3:cap"] if c["cls"].startswith(k)) for k in ("cap eval", "cap base"))
    cap = [c for c in deck["fit"]["p3:cap"] if c["cls"] == "cap"][0]
    assert ev["h"] == 2 * 36 and base["h"] == 4 * 36
    assert ev["y"] + ev["h"] <= base["y"] and base["y"] + base["h"] <= cap["y"]


def test_p3_eval_line_breaks_between_two_clauses():
    """第 13 輪評審第 2 件：評估那行在分號斷成兩行，不斷在句子中間；正常對話寫清楚示範加留出。"""
    sec = re.search(r'<section class="[^"]*" id="p3">(.*?)</section>', (DECK / "deck.html").read_text(encoding="utf-8"), re.S).group(1)
    ev = re.search(r'<p class="cap eval[^"]*"[^>]*>(.*?)</p>', sec, re.S).group(1)
    first, second = ev.split("<br>")
    assert first.endswith("低風險") and second.startswith("正常對話示範")


def load_build():
    import importlib.util
    spec = importlib.util.spec_from_file_location("deck_build", DECK / "build.py")
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    return b


def test_p12_huanan_scenario_range_from_function():
    """第 14 輪評審第 1 件：華南情境估算＝全國件數 × 假設占比 × 每件平均 × 多攔下 p（1%、3%、5%），
    由 build.py 的 scenario 算；第 12 頁、一頁 PDF、README 都等於函式輸出，且寫明假設。"""
    b = load_build()
    s = b.scenario()
    n = b.FSC_CASES * b.HN_SHARE
    wan = [n * b.FSC_YI * 1e4 / b.FSC_CASES * p for p in b.LIFT]
    assert b.LIFT == (0.01, 0.03, 0.05)
    assert s["{{HN_N}}"] == f"{round(n):,}" and s["{{HN_RANGE}}"] == "、".join(f"{round(w):,} 萬" for w in wan)
    src = (DECK / "deck.src.html").read_text(encoding="utf-8")
    assert "{{HN_RANGE}}" in src and s["{{HN_RANGE}}"] not in src  # 範本沒手打
    html = (DECK / "deck.html").read_text(encoding="utf-8")
    sec = lambda pid: re.sub(r"<[^>]+>", "", re.search(rf'<section class="[^"]*" id="{pid}">(.*?)</section>', html, re.S).group(1))
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for text in (sec("p12"), readme):  # 一頁 PDF 右欄只寫區間兩端，見 test_huanan_share_from_branch_counts
        assert s["{{HN_RANGE}}"] in text and s["{{HN_N}}"] in text and "假設" in text and s["{{HN_SHARE}}"] in text


def test_p9_luck_line_from_bottom_luck():
    """第 14 輪評審第 2 件：第 9 頁寫出不到百分之一的算法，0.25% 和改價後 0.73% 由 build.py 呼叫 bottom_luck 算。"""
    import sys
    sys.path.insert(0, str(ROOT / "src"))
    from statement_check import bottom_luck
    case = json.loads((ROOT / "demo/out/fake_statement_01.json").read_text(encoding="utf-8"))
    pos = [t["position"] for t in case["trades"] if t["side"] == "buy" and t["ok"]]
    before = bottom_luck(pos)[1]
    assert abs(before - case["bottom_luck"]["p"]) < 1e-12
    b = load_build()
    s = b.luck(case)
    assert s["{{LUCK_BEFORE}}"] == f"{before * 100:.2f}%" == "0.25%"
    assert s["{{LUCK_AFTER}}"] == "0.73%"
    src = (DECK / "deck.src.html").read_text(encoding="utf-8")
    assert "0.25%" not in src and "{{LUCK_BEFORE}}" in src
    html = (DECK / "deck.html").read_text(encoding="utf-8")
    p9 = re.sub(r"<[^>]+>", "", re.search(r'<section class="[^"]*" id="p9">(.*?)</section>', html, re.S).group(1))
    assert "0.25%" in p9 and "0.73%" in p9 and "最低 5%" in p9


def test_p3_keyword_baseline_line_from_eval_json():
    """第 15 輪評審第 1 件：第 3 頁對照組那行由 build.py 從 eval.json 填，範本沒手打數字。"""
    src = (DECK / "deck.src.html").read_text(encoding="utf-8")
    assert "{{EVAL_BASE}}" in src and "只看關鍵字：" not in src
    sec = re.search(r'<section class="[^"]*" id="p3">(.*?)</section>', (DECK / "deck.html").read_text(encoding="utf-8"), re.S).group(1)
    b = json.loads((ROOT / "demo/eval.json").read_text(encoding="utf-8"))["baseline"]
    assert b["line"].replace("；", "<br>") in sec


def test_huanan_share_from_branch_counts_and_sheet_right_column_is_one_line():
    """第 16 輪評審第 3 件：HN_SHARE 改用銀行局分行數算，不再是 5%；一頁 PDF 右欄估算縮成一句，
    區間兩端等於 scenario 輸出，全國那句拿掉，紅燈圖回 300 寬，底列有銀行局網址。"""
    b = load_build()
    assert b.HN_BRANCH == 189 and b.NAT_BRANCH == 5793 and b.HN_SHARE == b.HN_BRANCH / b.NAT_BRANCH
    s = b.scenario()
    assert s["{{HN_SHARE}}"] == "3.26%" and s["{{HN_RANGE}}"].split("、")[0] == s["{{HN_LO}}"]
    assert s["{{HN_RANGE}}"].split("、")[-1] == s["{{HN_HI}}"]
    html = (DECK / "deck.html").read_text(encoding="utf-8")
    sheet = re.search(r'<section class="sheet" id="sheet">(.*?)</section>', html, re.S).group(1)
    right = re.sub(r"<[^>]+>", "", sheet.split("<h3>放在華南哪裡</h3>")[1].split('class="bottom"')[0])
    assert f"{s['{{HN_LO}}']}到 {s['{{HN_HI}}']}元" in right and s["{{HN_SHARE}}"] in right
    assert "14,264" not in right and "億元" not in right
    assert 'alt="長輩模式紅燈畫面" style="width:300px"' in sheet
    bottom = sheet.split('class="bottom"')[1]
    assert "banking.gov.tw" in bottom and "查不到" not in bottom


def test_tagline_does_not_claim_all_scam_money_passes_hua_nan():
    """詐騙的錢會經過每一家銀行，不只華南；作品路徑不能再寫最後都要經過華南。"""
    for f in ("deck/deck.src.html", "deck/deck.html", "docs/fraud-check/PRD.md", "docs/fraud-check/DECK.md"):
        assert "都要經過華南" not in (ROOT / f).read_text(encoding="utf-8"), f
    assert "要匯款就會經過銀行" in (DECK / "deck.src.html").read_text(encoding="utf-8")


def test_tagline_seconds_come_from_timing_json():
    """第 18 輪評審第 1 件：標題列的秒數等於 demo/out/timing.json 的總秒數無條件進位，範本沒手打三十秒。"""
    import math
    sec = math.ceil(json.loads((ROOT / "demo/out/timing.json").read_text(encoding="utf-8"))["total"])
    src = (DECK / "deck.src.html").read_text(encoding="utf-8")
    assert "三十秒" not in src and "{{STATEMENT_SEC}}" in src
    html = (DECK / "deck.html").read_text(encoding="utf-8")
    sheet = re.search(r'<section class="sheet" id="sheet">(.*?)</section>', html, re.S).group(1)
    top = re.search(r'<div class="top">(.*?)</div>', sheet, re.S).group(1)
    assert f"{sec} 秒" in top
    for f in ("docs/fraud-check/PRD.md", "docs/fraud-check/DECK.md", "README.md"):
        assert "三十秒" not in (ROOT / f).read_text(encoding="utf-8"), f
    assert f"{sec} 秒" in (ROOT / "docs/fraud-check/PRD.md").read_text(encoding="utf-8")


def test_branch_count_called_domestic_branch_units_not_branches():
    """第 18 輪評審第 2 件：189 筆裡有信託部、營運總部分行等不是櫃檯，第 12 頁和 README 改叫國內分支機構。"""
    for f in ("deck/deck.html", "README.md", "docs/fraud-check/DECK.md"):
        text = (ROOT / f).read_text(encoding="utf-8")
        assert "189 家" not in text and "189 個國內分支機構" in text, f


def test_sheet_bottom_explains_luck_and_no_conviction_wording():
    """第 19 輪評審第 1 件：作品路徑不再寫靠運氣的機會；一頁 PDF 底列補每筆 5%、2 筆都中 0.25%，由 bottom_luck 填。"""
    case = json.loads((ROOT / "demo/out/fake_statement_01.json").read_text(encoding="utf-8"))
    html = (DECK / "deck.html").read_text(encoding="utf-8")
    assert "靠運氣的機會" not in html
    for f in (ROOT / "demo/out").rglob("*.js*"):
        assert "靠運氣的機會" not in f.read_text(encoding="utf-8"), f.name
    sheet = re.search(r'<section class="sheet" id="sheet">(.*?)</section>', html, re.S).group(1)
    bottom = re.sub(r"<[^>]+>", "", sheet.split('class="bottom"')[1])
    assert f"2 筆都中 {case['bottom_luck']['p'] * 100:.2f}%" in bottom and "每筆落在當天最低 5% 內的機會 5%" in bottom
    src = (DECK / "deck.src.html").read_text(encoding="utf-8")
    assert "2 筆都中 0.25%" not in src


def test_share_times_cases_equals_shown_count_and_no_branch_wording():
    """第 19 輪評審第 3 件：畫面上的占比乘 14,264 四捨五入等於畫面上的件數；大字不再叫華南分行。"""
    s = load_build().scenario()
    assert s["{{HN_SHARE}}"] == "3.26%"
    assert round(14264 * float(s["{{HN_SHARE}}"][:-1]) / 100) == int(s["{{HN_N}}"].replace(",", ""))
    assert "華南分行占" not in (DECK / "deck.html").read_text(encoding="utf-8")


def test_reasons_and_sheet_labels_do_not_break_inside_words():
    """第 19 輪評審第 1 件：一頁 PDF 中欄標籤只在空白和標點斷行。
    紅燈三句第 29 輪改成各行平均、數字連量詞不斷，keep-all 會把長句硬切出單字一行；實際斷行由 test_dock 在 320、390 寬量。"""
    page = (ROOT / "demo/web/index.html").read_text(encoding="utf-8")
    assert re.search(r"#reasons li \{[^}]*text-wrap: balance", page) and re.search(r"#reasons \.num \{[^}]*nowrap", page)
    assert re.search(r"\.sheet \.nums span \{[^}]*word-break: keep-all", (DECK / "deck.src.html").read_text(encoding="utf-8"))


def test_p9_edit_crop_keeps_whole_price_box_and_prices_have_commas():
    """第 21 輪評審第 1 件：第 9 頁右圖裁切要留下成交價輸入框的下框線；同頁說明、箭頭、圖說的 1440、1460 都加千分位。"""
    from PIL import Image
    im = Image.open(DECK / "assets/crop_fake_statement_01_edit.png").convert("L")
    w, h = im.size
    # 輸入框上下框線是整排深色列，下框線要落在裁切圖最下面 40 列內，不能被切掉
    full = [y for y in range(h - 40, h) if sum(im.getpixel((x, y)) < 120 for x in range(w)) > 100]
    assert full, "裁切圖最下面 40 列找不到輸入框下框線"
    html = (DECK / "deck.html").read_text(encoding="utf-8")
    sec = re.search(r'<section class="[^"]*" id="p9">(.*?)<aside', html, re.S).group(1)
    assert not re.findall(r"(?<![,\d])14[46]0(?!px)", sec), "第 9 頁還有沒加千分位的 1440 或 1460"
    assert "1,440" in sec and "1,460" in sec


def test_readme_has_ai_guideline_table_pointing_to_real_code():
    """第 21 輪評審第 3 件，F4：README 有法規對照表，每列寫金融業運用 AI 指引第幾章、指到的程式檔真的存在，附金管會原文網址。"""
    md = (ROOT / "README.md").read_text(encoding="utf-8")
    sec = md.split("## 對到金融業運用 AI 指引", 1)[1].split("\n## ", 1)[0]
    rows = [r for r in sec.splitlines() if r.startswith("| ") and "---" not in r][1:]
    assert len(rows) == 3
    for r in rows:
        assert re.search(r"第[二三五]章", r), r
        for p in re.findall(r"(?:src|demo)/[\w/]+\.(?:py|html)", r):
            assert (ROOT / p).exists(), p
    assert "dataserno=202406200001" in sec
    # 第 22 輪評審第 2 件：第二章那列寫清楚臨櫃是行員改、長輩自己用是使用者校正；一頁 PDF 照實寫圖片還沒遮
    ch2 = next(r for r in rows if "第二章" in r)
    assert "行員" in ch2 and "使用者校正" in ch2
    src = (DECK / "deck.src.html").read_text(encoding="utf-8")
    assert "送 AWS Bedrock 前先遮個資" not in src and "圖片還沒遮" in src


def test_p9_shows_rejudge_button_under_edit_crop():
    """第 23 輪評審第 1 件：第 9 頁右圖正下方補重新判斷按鈕和沒有再送 AI 那句，看得出是人按了才重算。"""
    from PIL import Image
    im = Image.open(DECK / "assets/crop_fake_statement_01_rejudge.png").convert("L")
    w, h = im.size
    # 第 24 輪評審第 1 件：按過的按鈕變淡、不能再按，框線不再是深色；改看字列
    text = [y for y in range(h) if sum(im.getpixel((x, y)) < 120 for x in range(w)) > 20]
    assert text and text[0] < 40, "按鈕字不在裁切圖上方"
    assert text[-1] > 120 and text[-1] < h - 8, "按鈕下面那句說明被切掉，或切進了下一塊"
    assert not any(im.getpixel((x, y)) < 120 for y in range(h - 8, h) for x in range(w)), "最下面切到錢那行的框"
    html = (DECK / "deck.html").read_text(encoding="utf-8")
    sec = re.search(r'<section class="[^"]*" id="p9">(.*?)<aside', html, re.S).group(1)
    assert "assets/crop_fake_statement_01_rejudge.png" in sec
    # 第 24 輪評審第 1 件：按鈕圖接在右圖正下方、同一個外框，看起來是同一個畫面
    assert re.search(r'<div class="shot b"><img src="assets/crop_fake_statement_01_edit.png"[^>]*><img src="assets/crop_fake_statement_01_rejudge.png"', sec)
    css = (DECK / "deck.src.html").read_text(encoding="utf-8")
    px = lambda sel, k: int(re.search(rf"#p9 {sel} \{{[^}}]*{k}: (\d+)px", css).group(1))
    bottom = px(r"\.b", "top") + (png_height(DECK / "assets/crop_fake_statement_01_edit.png") + h) * px(r"\.b", "width") / w
    assert bottom + 2 < px(r"\.cap", "top")


def test_readme_first_paragraph_opens_product_page_offline():
    """標準 A11：README 第一段就寫一行指令，在本機斷網打開產品頁。"""
    first = (ROOT / "README.md").read_text(encoding="utf-8").split("\n## ", 1)[0]
    assert "open demo/web/index.html" in first and "斷網" in first
