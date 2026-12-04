"""人生模擬器的本機伺服器：網頁放在 web/，遊戲狀態存在記憶體，重開伺服器就清空。

  python3 server.py                 事件由 Bedrock 寫，失敗時那一年改用內建事件
  LIFE_OFFLINE=1 python3 server.py  斷網，只用內建事件
  LIFE_PORT=8790                    換埠號
  LIFE_HOST=0.0.0.0                 讓別台機器連得進來（Docker 裡用）
"""
import json
import os
import random
import secrets
import sys
import threading
from dataclasses import dataclass, field
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)  # 讓 python3 -I server.py 也找得到 life

from life.bedrock import MODEL, converse  # noqa: E402
from life.engine import Life, choose, new_life  # noqa: E402
from life.events import SYSTEM, build_prompt, offline_event, parse_event  # noqa: E402

WEB = os.path.join(ROOT, "web")
OFFLINE = os.environ.get("LIFE_OFFLINE") == "1"
MAX_GAMES = 500  # 記憶體裡最多留幾局，超過就丟掉最早開的
GAMES = {}
GAMES_LOCK = threading.Lock()


@dataclass
class Game:
    life: Life
    rng: random.Random
    pending: dict | None = None  # 這一年還沒選的事件，含每個選項的效果
    source: str = ""  # pending 是 bedrock 寫的還是 offline 內建的
    busy: threading.Lock = field(default_factory=threading.Lock)  # 同一局一次只處理一個請求


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def next_event(life, rng, ask=converse):
    """回傳（事件, 來源），來源是 "bedrock" 或 "offline"。Bedrock 失敗不丟錯，改用內建事件。"""
    if OFFLINE:
        return offline_event(life, rng), "offline"
    try:
        return parse_event(ask(SYSTEM, build_prompt(life))), "bedrock"
    except (RuntimeError, ValueError, KeyError, TypeError) as e:
        print(f"Bedrock 失敗，這一年改用內建事件：{str(e)[:300]}", file=sys.stderr)
        return offline_event(life, rng), "offline"


def new_game(body):
    name = str(body.get("name") or "").strip()[:20] or "無名氏"
    rng = random.Random()
    game = Game(life=new_life(name, rng), rng=rng)
    game_id = secrets.token_hex(8)
    with GAMES_LOCK:
        if len(GAMES) >= MAX_GAMES:
            GAMES.pop(next(iter(GAMES)))  # dict 照加入順序，第一個就是最早開的
        GAMES[game_id] = game
    return {"id": game_id, "life": game.life.to_dict()}


def find_game(body):
    with GAMES_LOCK:
        game = GAMES.get(str(body.get("id")))
    if game is None:
        raise ApiError(404, "找不到這一局，請重新開始")
    return game


def get_event(body):
    """回傳這一年的事件，只給選項文字，效果等選了才給。還沒選之前重問是同一件事。"""
    game = find_game(body)
    with game.busy:  # 叫模型要幾秒，連按兩次的第二個請求會等第一個寫完，拿到同一件事
        if not game.life.alive:
            raise ApiError(409, "這一世已經結束了")
        if game.pending is None:
            game.pending, game.source = next_event(game.life, game.rng)
        labels = [c["label"] for c in game.pending["choices"]]
        return {"life": game.life.to_dict(), "source": game.source,
                "event": {"event": game.pending["event"], "choices": labels}}


def prepare_next(game):
    """選完就先寫下一年，玩家看結果的時候模型同時在寫；按「過一年」的請求會等這裡寫完。"""
    with game.busy:
        if game.pending is None and game.life.alive:
            game.pending, game.source = next_event(game.life, game.rng)


def choose_option(body):
    game = find_game(body)
    with game.busy:
        if game.pending is None:
            raise ApiError(409, "現在沒有要選的事件")
        index = body.get("choice")
        if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(game.pending["choices"]):
            raise ApiError(400, "沒有這個選項")
        picked = choose(game.life, game.pending, index, game.rng)
        game.pending = None
        threading.Thread(target=prepare_next, args=(game,), daemon=True).start()
        return {"life": game.life.to_dict(), "result": picked["result"], "effects": picked["effects"]}


ROUTES = {"/api/new": new_game, "/api/event": get_event, "/api/choose": choose_option}


class Handler(SimpleHTTPRequestHandler):
    """GET 給 web/ 裡的檔案，POST 給 ROUTES 裡的 API。"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=WEB, **kwargs)

    def do_POST(self):
        route = ROUTES.get(self.path)
        if route is None:
            return self.send_error(404)
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return self.reply(400, {"error": "格式不對"})
        try:
            self.reply(200, route(body))
        except ApiError as e:
            self.reply(e.status, {"error": str(e)})

    def reply(self, status, payload):
        data = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):  # 不印每一個請求
        pass


def main():
    port = int(os.environ.get("LIFE_PORT", "8790"))
    host = os.environ.get("LIFE_HOST", "127.0.0.1")
    server = ThreadingHTTPServer((host, port), Handler)
    mode = "斷網，只用內建事件" if OFFLINE else f"事件由 Bedrock {MODEL} 寫"
    print(f"人生模擬器：http://{host}:{port}/ （{mode}）", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
