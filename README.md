# 人生模擬器

文字人生模擬器。從出生開始，每過一年，Bedrock 寫一件這個年紀會遇到的事，給兩到三個選項。選了之後健康、快樂、智力、存款會跟著變，紀錄會留在畫面下方，直到這一世結束。

## 怎麼跑

```
python3 server.py                  # 開 http://127.0.0.1:8790/ ，事件由 Bedrock 寫
LIFE_OFFLINE=1 python3 server.py   # 斷網，只用 life/events.py 裡的內建事件
uv run --no-project --with pytest python -m pytest -q
```

伺服器只用 Python 標準庫。叫 Bedrock 用 `aws` 指令，沒裝 `aws` 的機器要另外 `pip install boto3`。

## 檔案

| 檔案               | 做什麼                                                                           |
| ------------------ | -------------------------------------------------------------------------------- |
| `life/engine.py`   | 角色狀態和規則：套用選項、每年老化、65 歲以後的過世機率，全部在本機算            |
| `life/events.py`   | 給模型的提示詞、檢查模型回的 JSON（數字超過上限會壓回上限）、斷網用的內建事件    |
| `life/bedrock.py`  | 叫 Bedrock converse，和這台機器上其他程式共用節流鎖檔                            |
| `server.py`        | 本機網頁伺服器和三個 API：`/api/new`、`/api/event`、`/api/choose`，狀態存在記憶體 |
| `web/`             | 網頁，模型寫的字一律當純文字顯示                                                  |
| `deploy/deploy.sh` | 部署到 us-west-2 的 EC2，見下面「部署」                                           |

選項的效果在選之前不會送到網頁，選了才看得到。

## Bedrock

- 金鑰不在這個 repo。照 AWS 預設的順序找：環境變數 → `~/.aws`（要指定 profile 就設 `AWS_PROFILE`）→ EC2 的 IAM role。本機開發把 Workshop Studio 給的那幾行 `export` 貼進終端機就好，那組幾個小時後會過期，過期再去複製新的。
- 區域固定 us-west-2（`LIFE_AWS_REGION`），這個帳號只開放 us-east-1 和 us-west-2。
- 預設模型 `us.anthropic.claude-sonnet-5-5`，寫一年大約 4～5 秒；選完選項伺服器就先寫下一年，玩家看結果的時候同時在寫，按「過一年」通常只要再等 1～2 秒。換模型設 `LIFE_MODEL`，要用 `us.` 或 `global.` 開頭的 ID，直接 `anthropic.` 開頭的叫不動。
- 全隊每秒不超過 1 次請求：每次叫之前先排 `/tmp/hackathon_bedrock_slot.lock` 的名額，兩次至少隔 2 秒（`BEDROCK_SLOT_GAP`，最少 1.2）。
- Bedrock 失敗或回的格式不對，那一年改用內建事件，畫面會標「這一年用的是內建事件」，原因印在伺服器的終端機。
- 送出去的只有角色名字、年紀、四個數值和最近 12 年的紀錄，都是遊戲裡編的。

## 部署

```
./deploy/deploy.sh
```

需要 docker、`aws` 指令和有效的 AWS 憑證。第一次跑會建 ECR、IAM role、security group，開一台 t3.small（Amazon Linux 2023）；之後再跑只會推新的映像檔，用 SSM 重開容器。最後印出網址，對外只開 80 埠。

- 機器用 IAM role `life-sim-ec2` 叫 Bedrock，上面不放金鑰，所以不會因為 Workshop Studio 的憑證過期而斷掉。
- 遊戲狀態存在容器的記憶體，重新部署就清空。
- 要進機器看 log：`aws ssm start-session --target <instance id>`，再 `sudo docker logs life-sim`。
