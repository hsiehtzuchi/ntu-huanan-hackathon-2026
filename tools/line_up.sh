#!/bin/bash
# 讓 LINE 機器人上線：讀金鑰檔、開 bot.py、開 cloudflared 臨時通道、填 webhook 網址、用 LINE 的測試按鈕驗一次。
# 用法：bash tools/line_up.sh [埠，預設 8774] [--show-follow] [--url https://固定網址]
#   --url：已經有固定的 https 網址轉到這個埠（例如桌機的 Tailscale Funnel），就不開 cloudflared，直接用它填 webhook 再測。
#   --show-follow：下一個把官方帳號加好友的人，LINE 編號在這個終端機印一次，不寫檔、不進 log，抄給 LINE_FAMILY_USER_ID。
# 金鑰檔預設 ~/.config/line/hackathon.env，只讀不寫、不印；權杖只放在 Authorization 標頭，從標準輸入交給 curl，不出現在指令列。
# 測試用 LINE_ENV_FILE 換金鑰檔、LINE_API_BASE 換成本機假 LINE API、PATH 前面放假 cloudflared。
# 按 Ctrl-C 關掉伺服器和通道；臨時通道每次網址都不同，所以每次上線都要重跑這支。
set -u
ROOT=$(cd "$(dirname "$0")/.." && pwd)
PORT=8774
SHOW=0
FIXED=; HAS_URL=0
USAGE="用法：line_up.sh [埠] [--show-follow] [--url https://固定網址]"
while [ $# -gt 0 ]; do
  case $1 in
    --show-follow) SHOW=1 ;;
    --url) HAS_URL=1; FIXED=${2:-}; [ $# -gt 1 ] && shift ;;
    *[!0-9]*|'') echo "$USAGE"; exit 2 ;;
    *) PORT=$1 ;;
  esac
  shift
done
# 網址會塞進給 LINE 的 JSON，只收 https 加主機名、埠、簡單路徑，引號和空白一律不收
if [ "$HAS_URL" = 1 ]; then
  echo "$FIXED" | grep -Eq '^https://[A-Za-z0-9.-]+(:[0-9]+)?(/[A-Za-z0-9._~/-]*)?$' \
    || { echo "--url 要給 https 開頭的網址，例如 https://desk.tail1234.ts.net，沒開通道，上線失敗"; exit 2; }
  FIXED=${FIXED%/}
fi
ENV_FILE=${LINE_ENV_FILE:-$HOME/.config/line/hackathon.env}
BASE=${LINE_API_BASE:-https://api.line.me}

[ -r "${ENV_FILE}" ] || { echo "找不到 ${ENV_FILE}，先跑 tools/line_key_from_clipboard.py secret 和 token"; exit 1; }
while IFS= read -r line || [ -n "$line" ]; do  # ponytail: 只認這六個名字，不用 source，金鑰檔裡的別的東西不會被執行
  k=${line%%=*}; v=${line#*=}
  case $k in LINE_CHANNEL_SECRET|LINE_CHANNEL_ACCESS_TOKEN|LINE_FAMILY_USER_ID|LINE_OWNER_USER_ID|LINE_OWNER_NAME|LINE_BIND_FILE|LINE_MEME_APNG) export "$k=$v" ;; esac
done < "$ENV_FILE"
[ -n "${LINE_CHANNEL_SECRET:-}" ] && [ -n "${LINE_CHANNEL_ACCESS_TOKEN:-}" ] \
  || { echo "金鑰檔少了 LINE_CHANNEL_SECRET 或 LINE_CHANNEL_ACCESS_TOKEN"; exit 1; }
[ "$SHOW" = 1 ] && export LINE_SHOW_FOLLOW_ID=1
# 群組模式：bot.py 沒設就不看群組；Demo 要群組出聲，這裡開。上線給真長輩用前要華南法遵確認合法依據，見 docs/line/法規對照.md
export LINE_GROUP_MODE=${LINE_GROUP_MODE:-1}

api() {  # $1 方法 $2 路徑 $3 本文；權杖從標準輸入當標頭；失敗時 LINE 回的本文照樣印到標準輸出，不含權杖
  printf 'Authorization: Bearer %s\n' "$LINE_CHANNEL_ACCESS_TOKEN" \
    | curl --fail-with-body -sS -m 20 -X "$1" -H @- -H 'Content-Type: application/json' ${3:+--data "$3"} "$BASE$2"
}

CF=$(command -v cloudflared || echo /opt/homebrew/bin/cloudflared)
CFLOG=$(mktemp -t line_up)  # 通道的輸出只用來抓網址，結束就刪
BOT=; TUN=
trap 'kill $BOT $TUN 2>/dev/null; rm -f "$CFLOG"' EXIT
trap 'exit 0' INT TERM

# 埠上已經有別的伺服器（例如開著的乾跑展示頁）就停，免得通道接到它
curl -s -o /dev/null "http://127.0.0.1:${PORT}/" && { echo "機器人沒開起來，埠 ${PORT} 被占用，先關掉占用的程式"; exit 1; }
# 讀圖引擎 RapidOCR 只裝得上 Python 3.12，機器人用和 requirements.txt 同一個環境開；第一次要下載套件，等久一點
RUN=(uv run --no-project --python 3.12 --with-requirements "$ROOT/requirements.txt" python -I "$ROOT/src/line_bot/bot.py")
# 引擎沒裝好，別人貼的對帳單機器人讀不了，在開通道之前就停
"${RUN[@]}" --engine >/dev/null 2>&1 \
  || { echo "讀圖引擎沒裝好，沒開通道，上線失敗。跑 ${RUN[*]} --engine 看原因，照 docs/line/上線步驟.md 讀圖引擎那段裝"; exit 1; }
"${RUN[@]}" "$PORT" &
BOT=$!
for _ in $(seq 300); do  # 等它開好；自己開的 bot.py 死了就不等
  kill -0 "$BOT" 2>/dev/null || break
  curl -s -o /dev/null "http://127.0.0.1:$PORT/" && break
  sleep 0.2
done
kill -0 "$BOT" 2>/dev/null && curl -s -o /dev/null "http://127.0.0.1:${PORT}/" \
  || { echo "機器人沒開起來，埠 ${PORT} 可能被占用"; exit 1; }

if [ -n "$FIXED" ]; then  # 固定網址：通道由別人開好了，這裡不開 cloudflared
  URL=$FIXED
  echo "用固定網址：${URL}/webhook"
else
  "$CF" tunnel --url "http://127.0.0.1:$PORT" >"$CFLOG" 2>&1 &
  TUN=$!
  URL=
  for _ in $(seq 180); do  # 12/02 實測 30 秒三次有兩次不夠
    URL=$(grep -Eo 'https://[a-z0-9-]+\.trycloudflare\.com' "$CFLOG" | grep -v '//api\.' | head -1)
    [ -n "$URL" ] && break
    sleep 0.5
  done
  [ -n "$URL" ] || { echo "90 秒內沒拿到 trycloudflare 網址，通道開啟失敗"; exit 1; }
  echo "通道開好了：${URL}/webhook"
fi
HOOK="$URL/webhook"

if ! said=$(api PUT /v2/bot/channel/webhook/endpoint "{\"endpoint\":\"$HOOK\"}" 2>/dev/null); then
  echo "填 webhook 網址失敗，LINE 回：${said}。權杖過期就重抄；回 Invalid webhook endpoint URL 的話，到 developers.line.biz 主控台 Messaging API 分頁手動貼 ${HOOK}，或改用別的通道"
  exit 1
fi
echo "webhook 網址已經填進 LINE"
api GET /v2/bot/channel/webhook/endpoint | grep -Eq '"active" *: *true' \
  || echo "Use webhook 還沒開：到 developers.line.biz 這個頻道的 Messaging API 分頁，把 Use webhook 打開"

ok=0
for _ in 1 2 3; do  # 臨時通道剛開時 LINE 可能還連不到，等一下再試
  api POST /v2/bot/channel/webhook/test "{\"endpoint\":\"$HOOK\"}" | grep -Eq '"success" *: *true' && { ok=1; break; }
  sleep 3
done
[ "$ok" = 1 ] || { echo "Test webhook 三次都沒過，通道或機器人有問題，失敗"; exit 1; }
echo "上線好了：LINE 測試打得到 ${HOOK}，按 Ctrl-C 關掉"
[ "$SHOW" = 1 ] && echo "等女兒把官方帳號加好友，她的編號會印在下面一次"
wait $BOT
