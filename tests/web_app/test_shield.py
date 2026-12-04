"""3D 介面的檔：/vendor/、/fx/ 底下的 js、css 由本機送，../ 和別的副檔名送不出去。"""
import json
import shutil
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from line_bot import bot  # noqa: E402
from web_app import app  # noqa: E402


@pytest.fixture(scope="module")
def url():
    s = ThreadingHTTPServer(("127.0.0.1", 0), bot.handler("s3cret", bot.Api(token=None, base="http://127.0.0.1:9")))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}"
    s.shutdown()


def code(u):
    try:
        return urllib.request.urlopen(u, timeout=5).status
    except urllib.error.HTTPError as e:
        return e.code


def test_vendor_and_fx_served_as_javascript(url):
    for path in ("/vendor/three-0.185.1/three.module.min.js", "/vendor/three-0.185.1/three.core.min.js", "/fx/shield.js"):
        r = urllib.request.urlopen(url + path, timeout=5)
        assert r.status == 200 and r.headers["Content-Type"].startswith("text/javascript") and r.read(), path


def test_vendor_paths_cannot_escape_or_leak_other_files(url):
    for bad in ("/vendor/../app.py", "/vendor/%2e%2e/app.py", "/fx/../../web_app/app.py", "/fx/%2e%2e/home.html",
                "/vendor/three-0.185.1/LICENSE", "/vendor/three-0.185.1/", "/fx/", "/fx/nope.js", "/vendor/../kit/system.css"):
        assert code(url + bad) == 404, bad


def test_vendor_and_fx_cached_for_a_week_other_pages_still_no_store(url):
    for path in ("/vendor/three-0.185.1/three.module.min.js", "/fx/shield.js", "/fx/shield.js?v=1"):
        assert urllib.request.urlopen(url + path, timeout=5).headers["Cache-Control"] == "public, max-age=604800", path
    for path in ("/ask", "/", "/kit/system.css"):
        r = urllib.request.urlopen(url + path, timeout=5)
        assert r.status == 200 and r.headers["Cache-Control"] == "no-store", path


def test_cache_header_does_not_leak_to_next_request_on_same_connection():
    class Fake:  # 同一個 handler 物件連送兩個請求，像 keep-alive
        def __init__(self):
            self.heads, self.wfile = [], type("W", (), {"write": lambda self, b: None})()

        def send_response(self, code):
            self.heads.append({})

        def send_header(self, k, v):
            self.heads[-1][k] = v

        def end_headers(self):
            pass
    h = Fake()
    assert app.cached(h, "/fx/shield.js")
    app.send(h, 200, {"ok": 1})
    assert [x["Cache-Control"] for x in h.heads] == ["public, max-age=604800", "no-store"]


SPRING = """
globalThis.matchMedia = () => ({ matches: false, addEventListener() {} });
globalThis.document = { addEventListener() {}, querySelectorAll: () => [] };
const { spring, advance } = await import(process.argv[1]);
const out = {};
for (const fps of [30, 20]) {  // 紅燈收緊 + 打字鼓 + 琥珀晃，同一幀時間連跑 60 秒
  const size = spring(1), pulse = spring(0), sway = spring(0);
  Object.assign(size, { t: 0.88, response: 0.25 });
  Object.assign(pulse, { v: 0.5, response: 0.5, damping: 0.7 });
  Object.assign(sway, { v: 0.9, response: 0.9, damping: 0.3 });
  let lo = Infinity, hi = -Infinity, big = 0;
  for (let i = 0; i < fps * 60; i++) {
    advance([size, pulse, sway], 1 / fps);
    lo = Math.min(lo, size.x); hi = Math.max(hi, size.x);
    big = Math.max(big, Math.abs(pulse.x), Math.abs(sway.x));
  }
  out[fps] = { lo, hi, big, end: [size.x, pulse.x, sway.x] };
}
console.log(JSON.stringify(out));
"""


@pytest.mark.skipif(not shutil.which("node"), reason="沒有 node")
def test_springs_stay_bounded_and_settle_at_30_and_20_fps():
    shield = (app.STATIC / "fx" / "shield.js").as_uri()
    r = subprocess.run(["node", "--input-type=module", "-e", SPRING, shield], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    for fps, g in json.loads(r.stdout).items():
        assert 0.88 - 1e-6 <= g["lo"] and g["hi"] <= 1 + 1e-6, (fps, g)  # 臨界阻尼：不越過目標、不比起點大
        assert g["big"] < 0.2, (fps, g)
        assert abs(g["end"][0] - 0.88) < 1e-4 and abs(g["end"][1]) < 1e-4 and abs(g["end"][2]) < 1e-4, (fps, g)


def test_assets_only_registers_js_and_css(tmp_path, monkeypatch):
    (tmp_path / "fx" / "deep").mkdir(parents=True)
    for name in ("a.js", "b.css", "c.py", "d.html", "deep/e.js"):
        (tmp_path / "fx" / name).write_text("x")
    monkeypatch.setattr(app, "STATIC", tmp_path)
    assert sorted(app.assets("fx", "missing")) == ["/fx/a.js", "/fx/b.css", "/fx/deep/e.js"]


def test_three_license_ships_with_it():
    lic = (app.STATIC / "vendor" / "three-0.185.1" / "LICENSE").read_text()
    assert "MIT License" in lic and "three.js authors" in lic
