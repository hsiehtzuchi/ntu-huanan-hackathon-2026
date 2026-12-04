"""端對端：bot.py 開在隨機空埠，無頭 Chrome 開 /photo，在 390 和 1280 寬的 iframe 裡真的選一張照片、等到結果。
讀圖引擎是本機的 photo_check，照片庫用測試自己的一筆；不連 AWS。截圖存 work/e2e/web_photo_*.png。"""
import base64
import json
import re
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests" / "e2e"))
sys.path.insert(0, str(ROOT / "tests" / "web_app"))
from test_elder_page import CHROME, SHOTS, chrome, pytestmark  # noqa: E402,F401
from test_photo import BANNED, png  # noqa: E402
from line_bot import bot  # noqa: E402
from photo_check import check as C  # noqa: E402
from web_app import app, photo  # noqa: E402

# 依序選三張：寫著 Midjourney 的、照片庫裡那張、沒有線索的；hash 是 #寬x高，最後一張的結果留在畫面上給截圖
CHECK = """<!doctype html><meta charset="utf-8"><body style="margin:0"><script>
const PICS = %s, wait = ms => new Promise(r => setTimeout(r, ms));
const [W, H] = (location.hash.slice(1) || '390x844').split('x');
const f = document.createElement('iframe'); Object.assign(f, {width: W, height: H, src: '/photo'}); f.style.border = 0;
document.body.append(f);
f.onload = async () => {
  const w = f.contentWindow, d = w.document, out = [], H0 = () => d.getElementById('shot').getBoundingClientRect().height;
  const start = H0();
  for (const [name, b64, type] of PICS) {
    const bytes = Uint8Array.from(atob(b64), c => c.charCodeAt(0)), dt = new DataTransfer();
    dt.items.add(new File([bytes], name, {type}));
    while (d.getElementById('pick').disabled) await wait(100);  // 送出後 3 秒按鈕才放開
    d.getElementById('out').hidden = true;
    const inp = d.getElementById('file'); inp.files = dt.files; inp.dispatchEvent(new Event('change'));
    for (let i = 0; i < 100 && d.getElementById('out').hidden; i++) await wait(100);
    out.push({name, label: d.getElementById('label').textContent, checks: d.querySelectorAll('#checks li').length,
      hits: [...d.querySelectorAll('#checks li.hit b')].map(b => b.textContent), text: d.body.innerText,
      wide: d.documentElement.scrollWidth, shot: d.getElementById('shot').naturalWidth, shotH: H0(), pick: d.querySelector('.again').textContent, hero: d.querySelector('.hero').offsetHeight, card: d.querySelector('.box').offsetHeight,
      rows: [...d.querySelectorAll('#checks li')].map(li => { const s = li.querySelector('small');  // 名稱一行加說明幾行
        return 1 + (s ? Math.round(s.getBoundingClientRect().height / parseFloat(w.getComputedStyle(s).lineHeight)) : 0); }),
      seen: ['label', 'reminder'].map(id => d.getElementById(id).getBoundingClientRect().bottom - d.getElementById('out').getBoundingClientRect().top),
      lines: (e => Math.round(e.getBoundingClientRect().height / parseFloat(w.getComputedStyle(e).lineHeight)))(d.getElementById('reminder')),
      small: [...d.querySelectorAll('.back, .pick')].filter(e => e.offsetParent && e.getBoundingClientRect().height < 44).length});
  }
  const pre = document.createElement('pre'); pre.id = 'e2e'; pre.hidden = true; pre.textContent = JSON.stringify({start, out}); document.body.append(pre);
};
</script>"""


@pytest.fixture(scope="module")
def site():
    known = png(seed=7)
    files = (("ai.png", png("Midjourney 6"), "image/png"), ("known.png", known, "image/png"),
             ("note.txt", "這不是照片".encode(), "text/plain"), ("plain.png", png(), "image/png"))
    pics = [[n, base64.b64encode(b).decode(), t] for n, b, t in files]
    page = Path(tempfile.mkdtemp()) / "photo_e2e.html"
    page.write_text(CHECK % json.dumps(pics), encoding="utf-8")
    with pytest.MonkeyPatch.context() as m:
        m.setattr(C, "load_library", lambda: [{"hash": C.dhash(known), "vhash": C.vhash(known), "accounts": ["林老師", "陳分析師"]}])
        m.setattr(app, "GAP", 0)  # 一頁連選三張，限速另有單元測試
        m.setitem(app.PAGES, "/photo_e2e.html", page)
        s = ThreadingHTTPServer(("127.0.0.1", 0), bot.handler("s3cret", bot.Api(token="fake-token", base="http://127.0.0.1:9")))
        threading.Thread(target=s.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{s.server_address[1]}"
        s.shutdown()


def run(site, w, h):
    SHOTS.mkdir(parents=True, exist_ok=True)
    shot = SHOTS / f"web_photo_{w}.png"
    url = f"{site}/photo_e2e.html#{w}x{h}"
    size = f"--window-size={max(w, 600)},{h}"
    dom = chrome("--dump-dom", size, "--virtual-time-budget=30000", url).stdout
    chrome(f"--screenshot={shot}", size, "--virtual-time-budget=30000", url)
    m = re.search(r'<pre id="e2e" hidden="">(.*?)</pre>', dom, re.S)
    assert m, dom[-2000:]
    return json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")), shot


@pytest.mark.parametrize("w,h", [(390, 844), (1280, 900)])
def test_pick_photo_shows_result_in_browser(site, w, h):
    got, shot = run(site, w, h)
    ai, known, note, plain = got["out"]
    assert got["start"] == 0  # 開頁還沒選照片，不能露出破圖
    assert note["label"] == "沒檢查" and note["shotH"] == 0 and note["pick"] == "重新選一張照片"
    assert note["card"] == 0 and note["lines"] <= 2  # 讀不出時提醒句兩行內  # 沒檢查時不留一張只有標題的空卡
    assert ai["label"] == "找到線索" and ai["hits"] == ["圖檔資訊"] and "Midjourney" in ai["text"]
    assert known["label"] == "找到線索" and known["hits"] == ["詐騙照片庫"] and "林老師" in known["text"]
    assert plain["label"] == "看不出來" and plain["hits"] == [] and plain["checks"] == 3
    assert ai["text"].count("Midjourney") == 1  # 同一個發現只講一次
    for r in (ai, known, plain):
        assert r["shot"] > 0 and max(r["rows"]) <= 3 and max(r["seen"]) <= h  # 明細每列最多 3 行；燈號和提醒句在一屏內
    for r in got["out"]:
        assert r["hero"] == 0  # 有結果就收起開頁段，兩段之間不留一大片空白
        assert r["wide"] <= w and r["small"] == 0 and not BANNED.search(r["text"])
    assert shot.stat().st_size > 5000


@pytest.fixture
def page(site):
    sync_playwright = pytest.importorskip("playwright.sync_api").sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=str(CHROME))
        pg = b.new_page(viewport={"width": 390, "height": 844})
        pg.goto(site + "/photo")
        yield pg
        b.close()


def pick(pg, data, name="a.png"):
    pg.set_input_files("#file", files=[{"name": name, "mimeType": "image/png", "buffer": data}])


def test_server_hangs_page_gives_up_and_lets_you_pick_again(page, monkeypatch):
    """評審第 3 輪第 1 件：伺服器卡 40 秒，第 25 秒不能還在檢查中，按鈕要能按。"""
    gate, orig = threading.Event(), photo.result
    monkeypatch.setattr(photo, "result", lambda d: (gate.wait(40), orig(d))[1])
    try:
        pick(page, png())
        page.wait_for_timeout(25000)
        state, off = page.text_content("#state"), page.is_disabled("#pick")
    finally:
        gate.set()
    assert state != "檢查中…" and "等太久" in state and not off


def test_quick_second_pick_keeps_old_result(page, monkeypatch):
    """有結果後馬上又選一張：舊結果不能被收掉換成送太快了；等一下就能再選。"""
    monkeypatch.setattr(app, "GAP", 3)
    monkeypatch.setattr(app, "_last", {})
    pick(page, png("Midjourney 6"))
    page.wait_for_function("!document.getElementById('out').hidden")
    pick(page, png())
    page.wait_for_timeout(1000)
    assert page.text_content("#label") == "找到線索" and not page.is_hidden("#out")
    assert "送太快" not in page.inner_text("body")
    page.wait_for_function("!document.querySelector('.again').disabled", timeout=6000)
    pick(page, png())
    page.wait_for_function("document.getElementById('label').textContent === '看不出來'", timeout=10000)


def test_empty_file_says_empty_not_pick_one(page):
    pick(page, b"", "empty.jpg")
    page.wait_for_function("!document.getElementById('state').hidden")
    state = page.text_content("#state")
    assert "空的" in state and "請先選" not in state
