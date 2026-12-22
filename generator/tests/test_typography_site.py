"""Переносы на собранном сайте (задача 153): диапазон «3–5» и «о. Самуи» на всех 50 страницах.

Читается опубликованный сайт th.neva.beauty/ — тест его не меняет. Обёртка диапазона —
разметка, а не невидимый символ, поэтому проверяется и то, чего она не должна трогать:
атрибуты, <head>, JSON-LD и llms.txt.
"""
import re
import sys
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build

PUBLISHED = build.OUT
PAGES = sorted(path for path in PUBLISHED.rglob("*.html") if "assets" not in path.parts)
NBSP = "\u00a0"
INVISIBLE = ("\u2060", "\u200b", "\u200c", "\u200d", "\ufeff", "\u00ad")
NON_TEXT_PARENTS = {"script", "style", "title", "head", "noscript", "template"}
# Короткое тире между числами, у каждого может стоять знак валюты.
NUMBER_RANGE = re.compile(r"[฿$€£₽¥]?\d[\d.,:]*–[฿$€£₽¥]?\d[\d.,:]*")


def page_soup(path):
    return BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")


def visible_strings(soup):
    return [text for text in soup.find_all(string=True)
            if not any(parent.name in NON_TEXT_PARENTS for parent in text.parents)]


def inside_nowrap(text):
    return any("nw" in (parent.get("class") or []) for parent in text.parents)


def test_there_are_fifty_pages():
    assert len(PAGES) == 50


@pytest.mark.parametrize("path", PAGES, ids=lambda path: path.relative_to(PUBLISHED).as_posix())
def test_number_range_in_visible_text_sits_in_a_nowrap_wrapper(path):
    loose = [text.strip()[:80] for text in visible_strings(page_soup(path))
             if NUMBER_RANGE.search(text) and not inside_nowrap(text)]
    assert not loose


@pytest.mark.parametrize("path", PAGES, ids=lambda path: path.relative_to(PUBLISHED).as_posix())
def test_wrapper_holds_only_the_range_and_no_hidden_character(path):
    soup = page_soup(path)
    for wrapper in soup.select("span.nw"):
        assert NUMBER_RANGE.fullmatch(wrapper.get_text()), wrapper
    text = soup.get_text()
    assert not [mark for mark in INVISIBLE if mark in text]


@pytest.mark.parametrize("path", PAGES, ids=lambda path: path.relative_to(PUBLISHED).as_posix())
def test_wrapper_is_not_in_attributes_head_or_json_ld(path):
    soup = page_soup(path)
    assert "nw" not in str(soup.head)
    for tag in soup.find_all(True):
        for value in tag.attrs.values():
            assert "<span" not in str(value)
    for script in soup.find_all("script"):
        assert "<span" not in (script.string or "") and "\u2060" not in (script.string or "")


def test_llms_txt_has_no_wrapper_and_no_hidden_character():
    text = (PUBLISHED / "llms.txt").read_text(encoding="utf-8")
    assert "<span" not in text and 'class="nw"' not in text
    assert not [mark for mark in INVISIBLE if mark in text]


@pytest.mark.parametrize("path", [path for path in PAGES if "en" not in path.relative_to(PUBLISHED).parts[:1]],
                         ids=lambda path: path.relative_to(PUBLISHED).as_posix())
def test_island_abbreviation_in_russian_text_holds_the_name(path):
    broken = [text.strip()[:80] for text in visible_strings(page_soup(path))
              if re.search(r"(?<![\w-])о\. (?=[А-ЯЁ])", str(text))]
    assert not broken
