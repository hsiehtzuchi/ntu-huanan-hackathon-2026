import os
from pathlib import Path

import pytest

# 只收這個目錄下列在 KEEP 的後端測試。
HERE = Path(__file__).parent
KEEP = {"test_server.py", "test_story.py"}


def pytest_ignore_collect(collection_path, config):
    if os.environ.get("OLD_TESTS") == "1" or collection_path.parent != HERE:
        return None
    if collection_path.is_dir() or (collection_path.name.startswith("test_") and collection_path.name not in KEEP):
        return True
    return None
