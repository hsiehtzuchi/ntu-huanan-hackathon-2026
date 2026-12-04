"""做法二：Community Forensics 偵測模型，CVPR 2025，MIT 權重 OwensLab/commfor-model-384，本機 CPU 跑。

score(image_bytes) -> 0 到 1，越大越像 AI 生成。要 torch 和 timm，沒裝時 check() 自動跳過；權重放 work/photo_models/
底下被忽略的資料夾，不進 git；工作樹或別台機器用環境變數 PHOTO_MODEL_WEIGHTS 指到權重檔。照片不送任何網路服務。評測過門檻才接進 check()，見 docs/photo/評測.md。
"""
from __future__ import annotations

import importlib.util
import io
import logging
import os
import threading
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageOps

WEIGHTS = Path(__file__).resolve().parents[2] / "work/photo_models/commfor-model-384/model.safetensors"
RESIZE, CROP = 440, 384  # 原作 test 模式：短邊縮到 440、中央裁 384、ImageNet 正規化
MEAN, STD = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)
THRESHOLD = 0.5  # 原作的切點；不拿評測集調，調了數字就不準


def weights_path() -> Path:
    """環境變數 PHOTO_MODEL_WEIGHTS 優先，沒設就用主資料夾的 work/photo_models/。"""
    return Path(os.environ.get("PHOTO_MODEL_WEIGHTS") or WEIGHTS)


def _libs_missing() -> bool:
    return not all(importlib.util.find_spec(m) for m in ("torch", "timm", "safetensors"))


OFF = "這台電腦沒裝偵測模型，這項沒檢查。"
WARMING = "偵測模型剛開機還在準備，這張先只查了事實三項；等一下再傳一次，就會連模型一起查。"
_started, _ready, _failed = threading.Event(), threading.Event(), threading.Event()


def why_missing(weights: Path | None = None) -> str:
    """模型跑不起來回 OFF，跑得起來回空字串；畫面只給這一句，路徑和環境變數印到伺服器終端機給開發的人看。"""
    w = weights or weights_path()
    if not w.exists():
        _warn_once(f"找不到偵測模型的權重檔 {w}；可用環境變數 PHOTO_MODEL_WEIGHTS 指定。")
        return OFF
    if _libs_missing():
        _warn_once("沒裝 torch、timm 或 safetensors，偵測模型沒跑。")
        return OFF
    return ""


@lru_cache(maxsize=8)  # ponytail: 同一句只印一次，每張照片都印會洗掉終端機
def _warn_once(msg: str) -> None:
    logging.getLogger(__name__).warning(msg)


def available(weights: Path | None = None) -> bool:
    """權重在、torch 和 timm 也裝了才算有模型；LINE 機器人那台沒裝就只跑做法一。"""
    return not why_missing(weights)


def pixels(image_bytes: bytes) -> bytes:
    """照原作 torchvision 的 Resize(440) 加 CenterCrop(384) 做，回 384×384 的 RGB 位元組。"""
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(image_bytes))).convert("RGB")
    w, h = im.size
    if w <= h:
        size = (RESIZE, int(RESIZE * h / w))
    else:
        size = (int(RESIZE * w / h), RESIZE)
    im = im.resize(size, Image.Resampling.BILINEAR)
    left, top = round((im.width - CROP) / 2), round((im.height - CROP) / 2)
    return im.crop((left, top, left + CROP, top + CROP)).tobytes()


@lru_cache(maxsize=2)
def _net(path: str):
    import timm
    from safetensors.torch import load_file

    net = timm.create_model("vit_small_patch16_384", pretrained=False, num_classes=1)
    net.load_state_dict({k.removeprefix("vit."): v for k, v in load_file(path).items()})
    return net.eval()


def score(image_bytes: bytes, weights: Path | None = None) -> float:
    import torch

    weights = weights or weights_path()
    x = torch.frombuffer(bytearray(pixels(image_bytes)), dtype=torch.uint8).view(CROP, CROP, 3)
    x = x.permute(2, 0, 1).float() / 255
    x = (x - torch.tensor(MEAN).view(3, 1, 1)) / torch.tensor(STD).view(3, 1, 1)
    with torch.no_grad():
        return torch.sigmoid(_net(str(weights))(x[None])).item()


def warm_in_background() -> threading.Thread | None:
    """伺服器一開就在背景載入模型、空跑一張，第一張照片不用等冷啟動；沒裝模型就什麼都不做。"""
    if _started.is_set() or not available():  # ponytail: 同一行程只暖一次；不加鎖，只有開機時叫
        return None
    _started.set()
    t = threading.Thread(target=_warm, daemon=True)
    t.start()
    return t


def _warm() -> None:
    try:
        score(_BLANK)
    except Exception as e:  # noqa: BLE001 暖機失敗不擋頁面，之後的照片照常試
        logging.getLogger(__name__).warning("偵測模型暖機沒成功：%s", e)
        _failed.set()  # 之後每張不再重載，直接回沒跑成
    finally:
        _ready.set()


def warming() -> bool:
    """背景載入開始了、還沒好；這段時間 check() 不等模型。"""
    return _started.is_set() and not _ready.is_set()


def state() -> str:
    """off 是沒裝或還沒叫暖機，warming 載入中，ready 暖好了，failed 暖機失敗。"""
    if warming():
        return "warming"
    return "failed" if _failed.is_set() else "ready" if _ready.is_set() else "off"


def _blank() -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (CROP, CROP), "gray").save(b, "PNG")
    return b.getvalue()


_BLANK = _blank()
