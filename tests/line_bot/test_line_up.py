"""tools/line_up.sh：假 cloudflared 放進 PATH 前面、本機假 LINE API、隨機空埠，全程不連網。
另外鎖 bot.py 的 follow 事件編號開關：只在終端機印一次，不進 log。"""
import importlib.util
import json
import logging
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from line_bot import bot  # noqa: E402

SCRIPT = ROOT / "tools" / "line_up.sh"
FAKE_URL = "https://fake-demo-tunnel.trycloudflare.com"
SECRET = "0123456789abcdef0123456789abcdef"
TOKEN = "T" * 120  # 假權杖，格式像真的
FAKE_CF = f"""#!/bin/sh
touch "$(dirname "$0")/cf_ran"
echo "INF Requesting new quick Tunnel on trycloudflare.com..." >&2
echo "INF |  {FAKE_URL}  |" >&2
exec sleep 600
"""
# 假 uv：記下參數，再用本機 python3 開機器人，測試不必真的裝套件；問引擎時照 FAKE_ENGINE 回，預設裝好
FAKE_UV = """#!/bin/sh
echo "GM=${LINE_GROUP_MODE:-} $@" >> "$(dirname "$0")/uv_args"
case "$*" in *--engine*) echo "engine=${FAKE_ENGINE:-ok}"; [ "${FAKE_ENGINE:-ok}" = ok ]; exit $?;; esac
while [ "$1" != python ]; do shift; done
shift
exec python3 "$@"
"""


def fake_bin(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for name, body in (("cloudflared", FAKE_CF), ("uv", FAKE_UV)):
        (bindir / name).write_text(body)
        (bindir / name).chmod(0o755)
    return bindir


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def fake_line(active, put_status=200):
    got = []

    class H(BaseHTTPRequestHandler):
        def reply(self, out, code=200):
            got.append({"method": self.command, "path": self.path, "headers": dict(self.headers),
                        "body": self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()})
            data = json.dumps(out).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(data)

        def do_PUT(self):  # 12/02 上線實測：trycloudflare 網址 LINE 回 400
            self.reply({"message": "Invalid webhook endpoint URL"} if put_status == 400 else {}, put_status)

        def do_GET(self):
            self.reply({"endpoint": FAKE_URL + "/webhook", "active": active})

        def do_POST(self):
            self.reply({"success": True, "timestamp": "2026-12-02T08:00:00Z", "statusCode": 200,
                        "reason": "OK", "detail": "200"})

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, got


def run_up(tmp_path, active=True, extra=(), put_status=200, env_extra=None):
    bindir = fake_bin(tmp_path)
    envf = tmp_path / "line.env"
    envf.write_text(f"LINE_CHANNEL_SECRET={SECRET}\nLINE_CHANNEL_ACCESS_TOKEN={TOKEN}\n")
    envf.chmod(0o600)
    srv, got = fake_line(active, put_status)
    port = free_port()
    env = {k: v for k, v in os.environ.items() if not k.startswith("LINE_")}
    env |= {"PATH": f"{bindir}:{env['PATH']}", "LINE_ENV_FILE": str(envf),
            "LINE_API_BASE": f"http://127.0.0.1:{srv.server_port}"} | (env_extra or {})
    p = subprocess.Popen(["bash", str(SCRIPT), str(port), *extra], env=env, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, start_new_session=True)
    lines, alive = [], None
    try:
        end = time.time() + 30
        while time.time() < end:
            line = p.stdout.readline()
            if not line:
                break
            lines.append(line)
            if "上線好了" in line or "失敗" in line:
                break
        try:  # 腳本開著的時候，機器人在那個埠上：有權杖，群組模擬頁是 404（/ 是網站首頁，上線照樣開）
            urllib.request.urlopen(f"http://127.0.0.1:{port}/line_group.html", timeout=3)
        except urllib.error.HTTPError as e:
            alive = e.code
        except OSError:  # 腳本失敗已經自己關了機器人，連不上或連到一半被切斷
            pass
    finally:
        p.terminate()
        rest, _ = p.communicate(timeout=10)
        srv.shutdown()
    return "".join(lines) + rest, got, port, alive


def test_line_up_sets_and_tests_webhook(tmp_path):
    out, got, port, alive = run_up(tmp_path)
    assert "上線好了" in out, out
    assert alive == 404
    put = [g for g in got if g["method"] == "PUT"]
    assert put and put[0]["path"] == "/v2/bot/channel/webhook/endpoint"
    assert json.loads(put[0]["body"]) == {"endpoint": FAKE_URL + "/webhook"}
    test = [g for g in got if g["method"] == "POST"]
    assert test and test[0]["path"] == "/v2/bot/channel/webhook/test"
    for g in got:  # 權杖只出現在 Authorization 標頭
        assert g["headers"]["Authorization"] == f"Bearer {TOKEN}"
        assert TOKEN not in g["path"] + g["body"] and SECRET not in g["path"] + g["body"]
        assert all(TOKEN not in v for k, v in g["headers"].items() if k != "Authorization")
    assert TOKEN not in out and SECRET not in out
    with socket.socket() as s:  # 結束後機器人也關了
        assert s.connect_ex(("127.0.0.1", port)) != 0
    uv = (tmp_path / "bin" / "uv_args").read_text()  # 和 requirements.txt 同一個 Python 開，讀圖引擎才在
    assert "--python 3.12" in uv and "--with-requirements" in uv and "requirements.txt" in uv and "bot.py" in uv
    assert "GM=1 " in uv  # 上線腳本開群組模式，Demo 要群組出聲（第 37 輪）


def test_line_up_says_use_webhook_when_inactive(tmp_path):
    out, _, _, _ = run_up(tmp_path, active=False)
    assert "Use webhook" in out and "上線好了" in out


def test_line_up_refuses_without_env_file(tmp_path):
    env = {k: v for k, v in os.environ.items() if not k.startswith("LINE_")}
    env["LINE_ENV_FILE"] = str(tmp_path / "none.env")
    r = subprocess.run(["bash", str(SCRIPT), str(free_port())], env=env, capture_output=True, text=True, timeout=10)
    assert r.returncode != 0 and "找不到" in r.stdout + r.stderr


def test_follow_id_shown_once_on_terminal_not_log(capsys, caplog):
    caplog.set_level(logging.INFO, logger="line_bot")
    api, guard = bot.Api(), bot.Guard(show_follow=True)
    e = {"type": "follow", "replyToken": "r", "timestamp": 0, "source": {"type": "user", "userId": "Udaughter123"}}
    bot.handle({"events": [e, {**e, "source": {"type": "user", "userId": "Uother456"}}]}, api, guard=guard)
    shown = capsys.readouterr().out
    assert shown.count("Udaughter123") == 1 and "Uother456" not in shown
    assert any("event=follow" in r.getMessage() for r in caplog.records)
    assert all("Udaughter123" not in r.getMessage() for r in caplog.records)


def test_follow_id_hidden_by_default(capsys):
    e = {"type": "follow", "replyToken": "r", "timestamp": 0, "source": {"type": "user", "userId": "Udaughter123"}}
    bot.handle({"events": [e]}, bot.Api(), guard=bot.Guard())
    assert "Udaughter123" not in capsys.readouterr().out


def test_line_up_stops_when_port_taken(tmp_path):
    """埠被別的伺服器佔走（例如開著的乾跑展示頁）：自己開的 bot.py 當掉，就不准開通道、不准打 LINE。"""
    taken = ThreadingHTTPServer(("127.0.0.1", 0), bot.handler(bot.DRY_SECRET, bot.Api()))
    threading.Thread(target=taken.serve_forever, daemon=True).start()
    bindir = fake_bin(tmp_path)
    envf = tmp_path / "line.env"
    envf.write_text(f"LINE_CHANNEL_SECRET={SECRET}\nLINE_CHANNEL_ACCESS_TOKEN={TOKEN}\n")
    srv, got = fake_line(True)
    env = {k: v for k, v in os.environ.items() if not k.startswith("LINE_")}
    env |= {"PATH": f"{bindir}:{env['PATH']}", "LINE_ENV_FILE": str(envf),
            "LINE_API_BASE": f"http://127.0.0.1:{srv.server_port}"}
    try:
        r = subprocess.run(["bash", str(SCRIPT), str(taken.server_port)], env=env, capture_output=True,
                           text=True, timeout=30)
    finally:
        taken.shutdown()
        srv.shutdown()
    assert r.returncode != 0
    assert "機器人沒開起來" in r.stdout + r.stderr
    assert [g for g in got if g["method"] == "PUT"] == [] and got == []


def test_line_up_prints_line_error_when_webhook_rejected(tmp_path):
    out, got, _, _ = run_up(tmp_path, put_status=400)
    assert "Invalid webhook endpoint URL" in out and "主控台" in out, out  # LINE 回的錯誤原文要印出來
    assert TOKEN not in out and SECRET not in out
    assert not [g for g in got if g["method"] == "POST"]  # 填不進去就不測


def test_line_up_waits_90_seconds_for_tunnel():
    s = SCRIPT.read_text()
    assert "seq 180" in s and "90 秒內" in s  # 12/02 實測 30 秒三次有兩次不夠


def test_line_up_stops_before_tunnel_without_engine(tmp_path):
    """讀圖引擎沒裝好：在開 cloudflared 之前就停，印原因，不打 LINE。"""
    out, got, port, _ = run_up(tmp_path, env_extra={"FAKE_ENGINE": "missing"})
    assert "讀圖引擎沒裝好" in out and "上線好了" not in out, out
    assert not (tmp_path / "bin" / "cf_ran").exists() and got == []
    uv = (tmp_path / "bin" / "uv_args").read_text().splitlines()
    assert len(uv) == 1 and "--engine" in uv[0] and "--python 3.12" in uv[0] and "requirements.txt" in uv[0]
    with socket.socket() as s:  # 機器人也沒開
        assert s.connect_ex(("127.0.0.1", port)) != 0


def test_bot_engine_flag_says_ok_or_missing():
    r = subprocess.run([sys.executable, "-I", str(ROOT / "src/line_bot/bot.py"), "--engine"],
                       capture_output=True, text=True, timeout=120)
    have = importlib.util.find_spec("rapidocr_onnxruntime") is not None
    assert r.stdout.strip() == ("engine=ok" if have else "engine=missing") and (r.returncode == 0) == have


def test_bot_startup_log_says_engine():
    env = {k: v for k, v in os.environ.items() if not k.startswith("LINE_")}
    p = subprocess.Popen([sys.executable, "-I", str(ROOT / "src/line_bot/bot.py"), str(free_port())], env=env,
                         stderr=subprocess.PIPE, text=True)
    try:
        first = p.stderr.readline()
    finally:
        p.terminate()
        p.communicate(timeout=10)
    assert "listen=" in first and ("engine=ok" in first or "engine=missing" in first), first
