"""《財務平行宇宙》本機伺服器：靜態檔（web/）加 LLM API（旁白、診斷書、日常事件和關鍵卡文案）。

  python3 server.py                 有快取讀快取，沒有就叫 Bedrock
  LIFE_OFFLINE=1 python3 server.py  只讀 cache/llm/ 的快取
  LIFE_HOST / LIFE_PORT             預設 127.0.0.1 / 8790
"""
import json
import mimetypes
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)  # 讓 python3 -I server.py 也找得到 life

from life import story  # noqa: E402

ROUTES = {"/api/narration": "narration", "/api/diagnosis": "diagnosis", "/api/events": "events", "/api/cards": "cards",
          "/api/personas": "personas"}
LISTS = {"events": story.generate_events, "cards": story.generate_cards, "personas": story.generate_personas}  # 回 {items} 的 API
MAX_BODY = 64 * 1024


def make_handler(web_dir, model=None, offline=False, cache_dir=None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, code, body, ctype="application/json; charset=utf-8"):
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def do_GET(self):
            path = unquote(urlsplit(self.path).path)
            if path.endswith("/"):
                path += "index.html"
            full = os.path.realpath(os.path.join(web_dir, path.lstrip("/")))
            base = os.path.realpath(web_dir)
            if not (full == base or full.startswith(base + os.sep)) or not os.path.isfile(full):
                return self._send(404, {"error": "not found"})
            ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype in ("application/json", "application/javascript"):
                ctype += "; charset=utf-8"
            with open(full, "rb") as f:
                self._send(200, f.read(), ctype)

        do_HEAD = do_GET

        def do_POST(self):
            kind = ROUTES.get(urlsplit(self.path).path)
            if not kind:
                return self._send(404, {"error": "not found"})
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if not 0 < n <= MAX_BODY:
                    raise ValueError
                data = json.loads(self.rfile.read(n).decode("utf-8"))
                if not isinstance(data, dict):
                    raise ValueError
            except (ValueError, UnicodeDecodeError):
                return self._send(400, {"error": "bad json"})
            try:
                if kind in LISTS:
                    items, source = LISTS[kind](data, model=model, offline=offline, cache_dir=cache_dir)
                    return self._send(200, {"items": items, "source": source})
                text, source = story.generate(kind, data, model=model, offline=offline, cache_dir=cache_dir)
            except story.StoryError as e:
                return self._send(503, {"error": str(e)})
            self._send(200, {"text": text, "source": source})

    return Handler


def main():
    host = os.environ.get("LIFE_HOST", "127.0.0.1")
    port = int(os.environ.get("LIFE_PORT", "8790"))
    offline = os.environ.get("LIFE_OFFLINE") == "1"
    httpd = ThreadingHTTPServer((host, port), make_handler(os.path.join(ROOT, "web"), offline=offline))
    httpd.daemon_threads = True
    print(f"http://{host}:{httpd.server_address[1]}/  ({'offline, cache only' if offline else 'live Bedrock + cache'})", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
