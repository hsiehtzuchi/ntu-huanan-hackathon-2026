import pytest


@pytest.fixture(autouse=True, scope="session")
def _group_mode_on():
    """舊測試全是群組模式開著、一對一不接大腦寫的；session 層開，模組層開的 e2e 伺服器也吃得到。要測沒設，在測試裡 delenv（tests/line_bot/test_group_mode.py）。"""
    with pytest.MonkeyPatch.context() as m:
        m.setenv("LINE_GROUP_MODE", "1")
        m.setenv("LINE_BRAIN", "0")  # 第 42 輪：舊測試鎖的是沒中那句 PRIVATE_MISS；接大腦的在 test_brain_reply.py delenv
        m.setenv("LINE_CHART", "0")  # 線圖和股價會連證交所、Yahoo；測試在 tests/line_bot/test_chart.py delenv 再換假資料
        m.setenv("LINE_SASS", "0")  # 舊測試鎖的是固定打臉句；陰陽版在 tests/line_bot/test_sass.py delenv
        yield
