"""Повторы заголовков в check_content: один и тот же h2 или h3 содержания на нескольких
страницах одного языка или дважды на одной — находка, перевод на другом языке — нет.
h3 карточек-ссылок («Что выбирают вместе…», разделы на главной) и подвала — навигация,
в счёт не идут. Образец — tests/test_check_headings.py сайта vn (коммит 95a2556)."""
import sys
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import check_content

SHARED_TITLE = "Безопасность и комфорт"
LPG_PAGE = "th.neva.beauty/lpg-massazh/index.html"
ENDOSPHERE_PAGE = "th.neva.beauty/endosfera-terapiya/index.html"


@pytest.fixture(autouse=True)
def clear_problems():
    check_content.problems.clear()
    yield
    check_content.problems.clear()


def soup_of(main_html):
    """Страница с <main> из main_html и h3 в подвале, который в счёт не идёт."""
    html = (f'<html lang="ru"><body><main>{main_html}</main>'
            "<footer><h3>Контакты</h3></footer></body></html>")
    return BeautifulSoup(html, "html.parser")


def test_same_h3_on_two_pages_of_one_language_is_one_error():
    found = [(LPG_PAGE, "ru", [SHARED_TITLE]), (ENDOSPHERE_PAGE, "ru", [SHARED_TITLE])]
    assert check_content.repeated_headings("h3", found) == [
        f"один и тот же h3 на 2 страницах [ru] ({LPG_PAGE}, {ENDOSPHERE_PAGE}): «{SHARED_TITLE}»"]


def test_translation_on_another_language_is_not_a_repeat():
    found = [("a", "ru", [SHARED_TITLE]), ("b", "en", [SHARED_TITLE])]
    assert check_content.repeated_headings("h3", found) == []


def test_same_h3_twice_on_one_page_is_an_error():
    found = [("a", "ru", [SHARED_TITLE, SHARED_TITLE])]
    assert check_content.repeated_headings("h3", found) == [
        f"a: h3 «{SHARED_TITLE}» повторяется на одной странице [ru]"]


def test_many_pages_show_the_first_three():
    found = [(f"p{number}", "ru", [SHARED_TITLE]) for number in range(1, 6)]
    assert check_content.repeated_headings("h3", found) == [
        f"один и тот же h3 на 5 страницах [ru] (p1, p2, p3…): «{SHARED_TITLE}»"]


def test_tag_is_taken_from_the_argument():
    found = [("a", "ru", ["Цены"]), ("b", "ru", ["Цены"])]
    errors = check_content.repeated_headings("h2", found)
    assert len(errors) == 1
    assert errors[0].startswith("один и тот же h2 на 2 страницах [ru]")


def test_different_texts_are_not_a_repeat():
    found = [("a", "ru", ["Цены"]), ("b", "ru", [SHARED_TITLE])]
    assert check_content.repeated_headings("h3", found) == []


def test_link_card_and_footer_titles_are_left_out():
    soup = soup_of(
        '<div class="svc-benefit"><h3>Кому подходит LPG-массаж?</h3></div>'
        '<a class="related-card card" href="/endosfera-terapiya/">'
        '<div class="related-card__body"><h3>Эндосфера-терапия</h3></div></a>')
    assert check_content.content_h3(soup) == ["Кому подходит LPG-массаж?"]


def test_whitespace_is_squeezed():
    soup = soup_of('<div class="benefit"><h3>Кому подходит\n  LPG?</h3></div>')
    assert check_content.content_h3(soup) == ["Кому подходит LPG?"]


def test_language_duplicates_report_h3_of_a_language():
    headings = {"h2": [], "h3": [("a", "en", ["Deep"]), ("b", "en", ["Deep"])]}
    languages = check_content.language_groups()
    check_content.check_language_duplicates(languages, languages, headings)
    assert check_content.problems == ["один и тот же h3 на 2 страницах [en] (a, b): «Deep»"]
