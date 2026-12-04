import os
from pathlib import Path

import pytest

# main 同時放著舊的防詐專案，它的測試要另外裝 PIL / numpy / pandas、會開 Chrome，跑一次要三分鐘。
# 平常只跑《財務平行宇宙》的測試；要跑舊專案的設 OLD_TESTS=1。
HERE = Path(__file__).parent
KEEP = {"test_server.py", "test_story.py"}


def pytest_ignore_collect(collection_path, config):
    if os.environ.get("OLD_TESTS") == "1" or collection_path.parent != HERE:
        return None
    if collection_path.is_dir() or (collection_path.name.startswith("test_") and collection_path.name not in KEEP):
        return True
    return None


@pytest.fixture(autouse=True, scope="session")
def _group_mode_on():
    """舊測試全是群組模式開著、一對一不接大腦寫的；session 層開，模組層開的 e2e 伺服器也吃得到。要測沒設，在測試裡 delenv（tests/line_bot/test_group_mode.py）。"""
    with pytest.MonkeyPatch.context() as m:
        m.setenv("LINE_GROUP_MODE", "1")
        m.setenv("LINE_BRAIN", "0")  # 第 42 輪：舊測試鎖的是沒中那句 PRIVATE_MISS；接大腦的在 test_brain_reply.py delenv
        m.setenv("LINE_CHART", "0")  # 線圖和股價會連證交所、Yahoo；測試在 tests/line_bot/test_chart.py delenv 再換假資料
        m.setenv("BRAIN_CHAT", "0")  # 舊測試鎖的是閒聊回固定句；閒聊送模型在 tests/cs_brain/test_chat_model.py delenv
        m.setenv("LINE_SASS", "0")  # 舊測試鎖的是固定打臉句；陰陽版在 tests/line_bot/test_sass.py delenv
        yield
