"""把剪貼簿裡的 LINE 頻道密鑰或存取權杖寫進 ~/.config/line/hackathon.env，不印出值，寫完清空剪貼簿。

用法：在 LINE Developers 後台按複製鈕，再跑
    python3 -I tools/line_key_from_clipboard.py secret   # Basic settings 的 Channel secret
    python3 -I tools/line_key_from_clipboard.py token    # Messaging API 的 Channel access token
"""
import os
import re
import subprocess
import sys

PATH = os.path.expanduser("~/.config/line/hackathon.env")
KINDS = {  # 名字 → (環境變數, 格式)
    "secret": ("LINE_CHANNEL_SECRET", r"[0-9a-f]{32}"),
    "token": ("LINE_CHANNEL_ACCESS_TOKEN", r"[A-Za-z0-9+/=._-]{100,}"),
}


def update(text, var, value):
    lines = [x for x in text.splitlines() if x and not x.startswith(var + "=")]
    return "\n".join(lines + [f"{var}={value}"]) + "\n"


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in KINDS:
        sys.exit("用法：line_key_from_clipboard.py secret|token")
    var, pattern = KINDS[sys.argv[1]]
    value = subprocess.run(["pbpaste"], capture_output=True, text=True).stdout.strip()
    if not re.fullmatch(pattern, value):
        sys.exit(f"剪貼簿不像 {var}，沒寫入")
    os.makedirs(os.path.dirname(PATH), mode=0o700, exist_ok=True)
    old = open(PATH).read() if os.path.exists(PATH) else ""
    fd = os.open(PATH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(update(old, var, value))
    subprocess.run(["pbcopy"], input="", text=True)
    print(f"已寫入 {var}，剪貼簿已清空")


if __name__ == "__main__":
    main()
