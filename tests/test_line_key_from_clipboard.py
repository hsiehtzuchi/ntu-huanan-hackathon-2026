import importlib.util, pathlib

spec = importlib.util.spec_from_file_location("lk", pathlib.Path(__file__).parents[1] / "tools/line_key_from_clipboard.py")
lk = importlib.util.module_from_spec(spec); spec.loader.exec_module(lk)


def test_update_replaces_only_same_var():
    old = "LINE_CHANNEL_SECRET=old\nLINE_CHANNEL_ACCESS_TOKEN=tok\n"
    new = lk.update(old, "LINE_CHANNEL_SECRET", "a" * 32)
    assert new == "LINE_CHANNEL_ACCESS_TOKEN=tok\nLINE_CHANNEL_SECRET=" + "a" * 32 + "\n"
    assert lk.update("", "X", "1") == "X=1\n"
