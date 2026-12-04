"""網頁對話框的伺服器：GET / 給 demo/web/chat.html，POST /api/chat 叫 brain.answer。

  python3 -I src/cs_brain/web.py [埠，預設 8781]     OFFLINE=1 就完全不連 AWS
每個來源每 5 秒最多送一次模型，太快的那幾則照樣回，只是用檢索段落回答。只聽 127.0.0.1。
"""
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cs_brain import brain  # noqa: E402

PAGE = brain.ROOT / "demo" / "web" / "chat.html"
PER_SOURCE = 5.0
MAX_BODY = 8000
PORT = 8781  # LINE 模擬頁 src/line_bot/bot.py 用 8774，兩個要能同時開


def handler(call=None, clock=time.monotonic):
    last = {}  # 來源 IP → 上次送模型的時間；ponytail: 只放記憶體，重開歸零

    class H(BaseHTTPRequestHandler):
        def _send(self, code, body, kind="application/json; charset=utf-8"):
            data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path.split("?")[0] in ("/", "/chat.html"):
                return self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            self._send(404, {"error": "沒有這頁"})

        def do_POST(self):
            if self.path != "/api/chat":
                return self._send(404, {"error": "沒有這支端點"})
            n = int(self.headers.get("Content-Length") or 0)
            if not 0 < n <= MAX_BODY:
                return self._send(400, {"error": "訊息太長或是空的"})
            try:
                d = json.loads(self.rfile.read(n))
                text, uid = str(d["text"]), "web:" + str(d.get("uid", ""))[:40]
            except (ValueError, KeyError, TypeError):
                return self._send(400, {"error": "格式不對，要 {text, uid}"})
            if not text.strip():
                return self._send(400, {"error": "訊息是空的"})
            ip, now = self.client_address[0], clock()
            allow = now - last.get(ip, -PER_SOURCE) >= PER_SOURCE
            if allow:
                last[ip] = now
            self._send(200, brain.answer(text, uid=uid, private=True, allow_model=allow, call=call))

        def log_message(self, *a):  # 不記訊息內容
            pass

    return H


def serve(port=PORT, call=None):
    return ThreadingHTTPServer(("127.0.0.1", port), handler(call))


if __name__ == "__main__":
    s = serve(int(sys.argv[1]) if len(sys.argv) > 1 else PORT)
    print(f"開好了 http://127.0.0.1:{s.server_address[1]}/")
    s.serve_forever()
