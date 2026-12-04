"""全站一致（產品標準 P9）：六頁都照 docs/web/設計系統.md 載同一組 kit 樣式、同一條導覽列，頁面不自己定顏色和字。"""
import re
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[2] / "src" / "web_app" / "static"
PAGES = {"home": None, "ask": "/ask", "check": "/check", "statement": "/statement", "photo": "/photo", "bank": "/bank"}
KIT = ['href="/kit/system.css"', 'href="/kit/ui/cards.css"', 'href="/kit/motion/motion.css"',
       'href="/kit/layout/layout.css"', 'href="/kit/site.css"']


def nav(page):
    """導覽列去掉本頁標記後的樣子，六頁要一模一樣。"""
    m = re.search(r'<header class="nav">.*?</header>', page, re.S)
    assert m, "沒有 header.nav"
    return m.group(0).replace(' aria-current="page"', "")


@pytest.mark.parametrize("name", PAGES)
def test_page_loads_kit_in_order_and_has_no_own_root(name):
    page = (STATIC / f"{name}.html").read_text(encoding="utf-8")
    at = [page.find(k) for k in KIT]
    assert -1 not in at and at == sorted(at), at
    assert 'src="/kit/system.js"' in page and 'data-radius="round"' in page
    assert ":root" not in page and 'class="back"' not in page


@pytest.mark.parametrize("name", PAGES)
def test_page_shares_home_nav_and_marks_itself(name):
    page = (STATIC / f"{name}.html").read_text(encoding="utf-8")
    assert nav(page) == nav((STATIC / "home.html").read_text(encoding="utf-8"))
    if PAGES[name]:
        assert f'href="{PAGES[name]}" aria-current="page"' in page
