"""端對端：本機 Chrome 無頭開 demo/web/index.html（file://，不連網），真的點過每個案例。

外層頁面用 390px 寬的 iframe 開真的頁面（無頭 Chrome 視窗最窄 500，iframe 才量得到 390），
逐一點案例、量燈號字級、數按鈕、按朗讀、量有沒有橫向捲軸，結果寫進 DOM 再 dump 出來。
截圖存 work/e2e/ 給人看。
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
SHOTS = ROOT / "work" / "e2e"
pytestmark = pytest.mark.skipif(not CHROME.exists(), reason="沒有本機 Chrome")

CHECK = """<!doctype html><meta charset="utf-8">
<iframe id="f" src="demo/web/index.html" width="390" height="844"></iframe>
<script>
document.getElementById('f').onload = async () => {
  const w = document.getElementById('f').contentWindow, d = w.document, $ = id => d.getElementById(id);
  const px = el => parseFloat(w.getComputedStyle(el).fontSize), said = [], out = [];
  w.speechSynthesis.speak = u => said.push(u.text);
  for (const btn of [...d.querySelectorAll('#list button')]) {
    btn.click();
    await new Promise(r => setTimeout(r, 50));
    said.length = 0;
    $('speak').click();
    const lis = [...d.querySelectorAll('#reasons li')];
    out.push({id: btn.dataset.id, light: $('light').dataset.light, word: $('light').textContent.trim(),
      px: px($('light')), reasonPx: Math.min(...lis.map(px)), reasons: lis.map(li => li.textContent.trim()),
      calls: [...d.querySelectorAll('#calls button')].filter(b => b.offsetParent).map(b => b.textContent.trim()),
      by: $('by') ? $('by').textContent.trim() : '', byShown: !!($('by') && $('by').offsetParent),
      evidence: [...d.querySelectorAll('#evidence li')].map(li => [li.querySelector('.head') ? li.querySelector('.head').textContent : '', li.querySelector('.say').textContent.trim()]),
      proofShown: !!$('proof').offsetParent, text: $('result').textContent,
      callTop: Math.round(d.querySelector('#calls button').getBoundingClientRect().top),
      demo: $('demo').textContent.trim(), demoShown: !!$('demo').offsetParent,
      said: said.join(' '), wide: d.documentElement.scrollWidth, view: w.innerWidth, homeHidden: $('home').hidden});
    $('back').click();
  }
  const pre = document.createElement('pre'); pre.id = 'e2e'; pre.textContent = JSON.stringify(out);
  document.body.append(pre);
};
</script>"""


def chrome(*args):
    # ponytail: --no-sandbox 讓斷網演練的 sandbox-exec 裡也開得起來；只開本機自己的檔
    return subprocess.run([str(CHROME), "--headless=new", "--disable-gpu", "--no-sandbox", "--no-first-run",
                           "--window-size=390,844", "--virtual-time-budget=5000", "--allow-file-access-from-files", *args],
                          capture_output=True, text=True, timeout=60)


@pytest.fixture(scope="module")
def page(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("site")
    shutil.copytree(ROOT / "demo" / "web", tmp / "demo" / "web")
    shutil.copytree(ROOT / "demo" / "out", tmp / "demo" / "out")
    html = tmp / "e2e.html"
    html.write_text(CHECK, encoding="utf-8")
    dom = chrome("--dump-dom", html.as_uri()).stdout
    m = re.search(r'<pre id="e2e">(.*?)</pre>', dom, re.S)
    assert m, dom[-2000:]
    return json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">"))


def expected():
    # 只留成交表格那份是 eval 對照組、timing 是計時紀錄，都不進網頁
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "demo" / "out").glob("*.json")
            if p.stem not in ("fake_statement_table_01", "fake_statement_ok_01", "fake_statement_ok_02", "timing")}


def test_every_case_shows_its_light_and_three_reasons(page):
    exp = expected()
    assert sorted(r["id"] for r in page) == sorted(exp)
    for r in page:
        c = exp[r["id"]]
        assert r["light"] == c["light"] and r["reasons"] == c["reasons"], r["id"]
        assert r["px"] >= 64 and r["reasonPx"] >= 28, r
        assert r["homeHidden"], r["id"]


def test_red_has_three_big_call_buttons_green_has_none(page):
    for r in page:
        if r["light"] == "red":
            assert len(r["calls"]) == 3 and "165" in r["calls"][0], r
        else:
            assert r["calls"] == [], r


def test_read_aloud_says_light_and_reasons(page):
    for r in page:
        assert r["word"] in r["said"] and all(x in r["said"] for x in r["reasons"]), r


def test_each_result_says_demo_and_who_read_it(page):
    """A8 每個假案例畫面都標示範；A10 第 6 條沒點開就看得到 AWS Bedrock 在讀。"""
    exp = expected()
    for r in page:
        assert r["byShown"] and r["demoShown"] and "示範" in r["demo"], r
        assert ("AWS Bedrock" in r["by"]) == bool(exp[r["id"]]["cache"]), r
        # 第 31 輪評審第 1 件：網址是名單裡真的網域，不能說內容全是虛構
        hit = bool((exp[r["id"]].get("sites") or {}).get("hits"))
        assert ("情境虛構，網址取自 165 公開名單" in r["by"]) == hit and ("內容是虛構的" in r["by"]) != hit, r


def test_evidence_shows_quotes_and_numbers(page):
    """第 4 輪評審第 1 件：紅旗原句、213.8 對 39、1440 對 1455 到 1485 放上結果頁。"""
    exp, by = expected(), {r["id"]: r for r in page}
    for r in page:
        # 成交那幾行的 2330 在 11/5 移到卡片第一行，第二行是冒號後面那句；其他行原樣
        e = exp[r["id"]]["evidence"]
        assert len(r["evidence"]) == len(e) and r["proofShown"] == bool(e), r["id"]
        for (head, say), want in zip(r["evidence"], e):
            if head.startswith("網址 "):  # 網址卡第一行是網址，第二行接後面那句
                assert want == head + " " + say, (head, say, want)
                continue
            assert want == (want.split("：")[0] + "：" + say if head else say), (head, say, want)
            assert not head or all(w in head for w in want.split("：")[0].split(" 在 ")), (head, want)
    for f in exp["scam_chat_01"]["flags"]:
        if f["high"]:
            assert f["text"] in by["scam_chat_01"]["text"], f
    assert "213.8" in by["claim_monthly_01"]["text"] and "39" in by["claim_monthly_01"]["text"]
    # 165 涉詐網站名單：命中那行和名單月份、網域數都在畫面上
    assert all(w in by["claim_monthly_01"]["text"] for w in ("web.hanlve-touzi.tw", "115 年 11 月", "105,869"))
    assert all(n in by["fake_statement_01"]["text"] for n in ("1,440", "1,455", "1,485"))


def test_only_case_that_mentions_50_wan_shows_it(page):
    assert [r["id"] for r in page if "50 萬" in r["text"]] == ["scam_chat_01"]


def test_call_button_not_pushed_down(page):
    """old_4 的打 165 頂端約 787px，加了證據區也不能往下超過 20px。"""
    assert next(r for r in page if r["id"] == "scam_chat_01")["callTop"] <= 807


def test_no_horizontal_scroll_at_390(page):
    for r in page:
        assert r["view"] == 390 and r["wide"] <= 390, r


def test_never_says_safe(page):
    assert all("安全" not in json.dumps(r, ensure_ascii=False) for r in page)


def test_screenshots_each_case(tmp_path):
    """390 寬 iframe 裡截整頁（直接截會照 500 寬排版再切掉右邊）。"""
    SHOTS.mkdir(parents=True, exist_ok=True)
    src = (ROOT / "demo" / "web" / "index.html").as_uri()
    for name in ["home", *sorted(expected())]:
        shot, frame = SHOTS / f"{name}.png", tmp_path / f"{name}.html"
        frame.write_text(f'<body style="margin:0"><iframe src="{src}#{"" if name == "home" else name}" '
                         'width="390" height="1400" style="border:0"></iframe>', encoding="utf-8")
        shot.unlink(missing_ok=True)
        chrome(f"--screenshot={shot}", "--window-size=390,1400", frame.as_uri())
        assert shot.stat().st_size > 5000, name
