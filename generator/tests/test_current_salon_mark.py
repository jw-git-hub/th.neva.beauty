"""«Текущая страница» для программ чтения с экрана: у ссылки на свой салон — только на главной.

Ссылка своего салона в шапке (список под названием) и в подвале ведёт на главную.
На любой другой странице отметка aria-current="page" объявляла бы текущей страницей
главную, а не ту, где посетитель сейчас.
"""
from bs4 import BeautifulSoup

from test_english_build import build_both

import pytest

HOME_FILES = {"index.html", "en/index.html"}
OWN_SALON_LINKS = "a.loc__item.is-active, a.site-footer__place.is-current"
LINKS_PER_HOME_PAGE = 2


@pytest.fixture(scope="module")
def pages(tmp_path_factory):
    out = build_both(tmp_path_factory.mktemp("current-salon")).out
    return {path.relative_to(out).as_posix(): BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
            for path in out.rglob("*.html") if "assets" not in path.relative_to(out).parts}


def marked_links(soup):
    return [link for link in soup.select(OWN_SALON_LINKS) if link.get("aria-current") == "page"]


def test_site_has_pages_of_both_languages(pages):
    assert HOME_FILES <= set(pages) and len(pages) > len(HOME_FILES)


def test_every_page_shows_its_own_salon_in_header_and_footer(pages):
    missing = [name for name, soup in pages.items()
               if name != "404.html" and len(soup.select(OWN_SALON_LINKS)) != LINKS_PER_HOME_PAGE]
    assert missing == []


def test_aria_current_on_own_salon_only_on_home_pages(pages):
    marked = {name for name, soup in pages.items() if marked_links(soup)}
    assert marked == HOME_FILES


def test_home_pages_mark_both_header_and_footer_links(pages):
    assert {name: len(marked_links(pages[name])) for name in HOME_FILES} == dict.fromkeys(HOME_FILES, LINKS_PER_HOME_PAGE)
