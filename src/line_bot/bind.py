"""家人綁定碼：阿嬤一對一打綁定家人拿 6 碼，10 分鐘內家人加好友打這 6 碼就綁好。
一位阿嬤先綁一位家人，重綁換掉舊的。綁定檔只存兩個 LINE 編號和時間，不存訊息；碼只放記憶體。"""
import json
import os
import secrets
import unicodedata

ASK = "綁定家人"
TTL = 600  # 綁定碼 10 分鐘有效
MAX_BAD = 5  # 同一個人 10 分鐘內打錯這麼多次就不再收他的碼，別人手上的碼照樣能用
GIVE = "綁定碼 {c}，10 分鐘內有效。請家人把我加好友，在跟我的聊天室打這 6 個數字。一次綁一位家人，重綁會換掉舊的。"
DONE_FAMILY = ("綁好了。{o}的群組裡有人講詐騙話術、有人按了紅燈卡上的通知家人、{o}跟我求救說錢或資料已經給出去、"
               "或有人把我踢出群組，我都會通知你。我不會擋匯款，也看不到銀行帳戶。")
DONE_OWNER = "家人綁好了。之後有可疑的事，我會通知這位家人。"
WRONG = "這組綁定碼不對。請{o}重新打綁定家人，拿新的碼。"
EXPIRED = "這組綁定碼過期了。請{o}重新打綁定家人，拿新的碼。"
SELF = "這組碼要給家人打，不是你自己打。請把這 6 個數字傳給家人。"
VOID = "綁定碼打錯太多次，先停 10 分鐘。請{o}重新打綁定家人，拿新的碼。"
OWNED = "這個小幫手已經有主人了，只有主人本人能換家人。"
OLD_FAMILY = "{o}換了一位家人，之後的通知不會再傳給你。如果不是{o}自己換的，請打電話問{o}。"


def words(t):
    return unicodedata.normalize("NFKC", t).strip()


def is_code(t):
    w = words(t)
    return len(w) == 6 and w.isascii() and w.isdigit()


def give(codes, owner, t):
    """發一組新碼；同一位阿嬤舊的碼作廢。"""
    for c in [c for c, v in codes.items() if v[0] == owner]:
        del codes[c]
    while (c := f"{secrets.randbelow(1_000_000):06d}") in codes:
        pass
    codes[c] = (owner, t)
    return c


def redeem(guard, text, who, t):
    """家人打碼。回 (要回打碼的人的話, 綁好時的阿嬤編號或 None)。"""
    # ponytail: 按 LINE 編號算，開很多個帳號一起猜擋不住；6 碼 10 分鐘有效，要擋再加全機上限
    miss = guard.bad[who] = [m for m in guard.bad.get(who, []) if t - m < TTL]
    if len(miss) >= MAX_BAD:
        return VOID, None
    hit = guard.codes.get(words(text))
    if hit is None:
        miss.append(t)
        return (VOID if len(miss) >= MAX_BAD else WRONG), None
    owner, at = hit
    if t - at > TTL:
        del guard.codes[words(text)]
        return EXPIRED, None
    if who == owner:
        return SELF, None
    del guard.codes[words(text)]
    guard.bad.pop(who, None)
    return DONE_FAMILY, owner


def load(path):
    """回綁定檔裡的 (阿嬤, 家人)；沒有或壞掉回 (None, None)。"""
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return d.get("owner"), d.get("family")
    except (OSError, ValueError, AttributeError):
        return None, None


def save(path, owner, family, t):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"owner": owner, "family": family, "at": t}, f)
    os.replace(tmp, path)
