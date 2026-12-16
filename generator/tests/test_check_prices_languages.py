"""check_prices по языкам: цена строки переводной страницы равна цене той же строки русской.

Сверяются числа, а не строки: «от 4 000 ฿» и «from 4,000 ฿» — одна цена, а «бесплатно»
и «free» — две строки без чисел. Адреса страниц и карточек берутся из таблицы маршрутов:
у английских страниц свои слаги.
"""
import re
import shutil
import sys
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build
import check_prices
from checked_site import copy_site, edit_file, english_page, use_pseudo_english
from locales import parse_locale
from routes import Routes
from tests.pseudo_translation import ENGLISH_MONEY, ENGLISH_MONTHS

NBSP = "\u00a0"
NARROW_NBSP = "\u202f"
PAGE_WITH_WORD_PRICES = "elektroepilyaciya"
PAGE_WITH_OPEN_PRICES = "tokio-inkarami"


@pytest.fixture(autouse=True)
def clear_problems():
    check_prices.problems.clear()
    yield
    check_prices.problems.clear()


@pytest.fixture
def english_site(built, monkeypatch):
    use_pseudo_english(monkeypatch, check_prices.SITE_CONFIG, built)
    monkeypatch.setattr(check_prices, "SITE", check_prices.SITE)
    monkeypatch.setattr(check_prices, "ROUTES", check_prices.ROUTES)
    monkeypatch.setattr(check_prices, "LOCALES", check_prices.LOCALES)
    return built


def point_at(directory):
    check_prices.use_site(directory, preview=True)


# ── Числа цены ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("russian, english", [
    (f"от 4{NBSP}000{NBSP}฿", "from 4,000 ฿"),
    (f"от 4{NARROW_NBSP}000{NBSP}฿", f"from{NBSP}4000{NBSP}฿"),
    ("35 ฿/минута", "35 ฿ per minute"),
    ("35 ฿/минута", "35 ฿/minute"),
    ("бесплатно", "free"),
    (f"300–35{NBSP}000{NBSP}฿", "300–35,000 ฿"),
    ("+500 ฿", "+500 ฿"),
])
def test_same_price_in_two_languages_has_the_same_numbers(russian, english):
    assert check_prices.integers(russian) == check_prices.integers(english)


def test_numbers_of_different_prices_differ():
    assert check_prices.integers("от 4 000 ฿") != check_prices.integers("from 400 ฿")


def test_range_keeps_both_bounds():
    assert check_prices.integers("600 -1200 ฿") == [600, 1200]


def test_prose_price_with_comma_groups_is_one_number():
    assert check_prices.price_numbers("from 4,000 ฿") == [4000]
    assert check_prices.price_numbers("300–35,000 ฿") == [300, 35000]


def test_decimal_comma_is_not_a_group():
    assert check_prices.price_numbers("в 2, 5000 ฿") == [5000]


# ── Позиционное равенство ─────────────────────────────────────────────────────

def test_clean_english_build_has_the_same_prices_row_by_row(english_site):
    point_at(english_site.out)
    compared = check_prices.check_language_prices()
    assert check_prices.problems == []
    assert compared > 190


def swap_first_two_rows(html):
    rows = re.findall(r'<tr class="pricelist__row.*?</tr>', html, re.S)
    return html.replace(rows[0], "\0").replace(rows[1], rows[0]).replace("\0", rows[1])


def test_swapped_rows_break_the_positional_parity(english_site, tmp_path):
    directory = copy_site(english_site, tmp_path)
    edit_file(english_page(directory, PAGE_WITH_WORD_PRICES, english_site), swap_first_two_rows)
    point_at(directory)
    check_prices.check_language_prices()
    assert any(PAGE_WITH_WORD_PRICES in problem and "[en]" in problem and "строка 1" in problem
               for problem in check_prices.problems), check_prices.problems


def replace_first_price_cell(text):
    """Правка: первая ячейка цены страницы получает другой текст."""
    return lambda html: re.sub(r'(<td class="pricelist__price">)[^<]*(</td>)',
                               rf"\g<1>{text}\g<2>", html, count=1)


def test_changed_price_in_an_english_row_is_reported(english_site, tmp_path):
    directory = copy_site(english_site, tmp_path)
    edit_file(english_page(directory, PAGE_WITH_OPEN_PRICES, english_site),
              replace_first_price_cell("from 3999 ฿"))
    point_at(directory)
    check_prices.check_language_prices()
    assert any(PAGE_WITH_OPEN_PRICES in problem and "3999" in problem
               for problem in check_prices.problems), check_prices.problems


def test_comma_grouping_of_the_same_price_passes(english_site, tmp_path):
    directory = copy_site(english_site, tmp_path)
    edit_file(english_page(directory, PAGE_WITH_OPEN_PRICES, english_site),
              replace_first_price_cell("from 4,000 ฿"))
    point_at(directory)
    check_prices.check_language_prices()
    assert check_prices.problems == []


def test_row_missing_on_the_english_page_is_reported(english_site, tmp_path):
    directory = copy_site(english_site, tmp_path)
    edit_file(english_page(directory, PAGE_WITH_WORD_PRICES, english_site),
              lambda html: re.sub(r'<tr class="pricelist__row.*?</tr>', "", html, count=1,
                                  flags=re.S))
    point_at(directory)
    check_prices.check_language_prices()
    assert any("строк" in problem and PAGE_WITH_WORD_PRICES in problem
               for problem in check_prices.problems)


def test_missing_english_page_is_a_problem_not_a_crash(english_site, tmp_path):
    directory = copy_site(english_site, tmp_path)
    english_page(directory, PAGE_WITH_WORD_PRICES, english_site).unlink()
    point_at(directory)
    check_prices.check_language_prices()
    assert any("нет страницы" in problem and PAGE_WITH_WORD_PRICES in problem
               for problem in check_prices.problems)


# ── Карточки по таблице маршрутов ─────────────────────────────────────────────

CARD_HTML = ('<a class="related-card" href="{href}">'
             '<span class="related-card__price">{shown}</span></a>')
CARD_PRICES = {PAGE_WITH_OPEN_PRICES: [{"section": "Цены", "items": [
    {"name": "Короткие волосы", "desc": "", "price": "от 3000 ฿"},
    {"name": "Длинные волосы", "desc": "", "price": "от 6000 ฿"},
]}]}


def english_locale():
    return parse_locale({"code": "en", "html_lang": "en", "og_locale": "en_GB",
                         "url_prefix": "/en", "months": ENGLISH_MONTHS,
                         "plural_rule": "english", "money": ENGLISH_MONEY,
                         "ui": {"price": {"from": "from {price}"}},
                         "slugs": {PAGE_WITH_OPEN_PRICES: "tokio-hair"}}, "en.yml")


@pytest.fixture
def routed_cards(monkeypatch):
    english = english_locale()
    routes = Routes([check_prices.LOCALE, english], [PAGE_WITH_OPEN_PRICES],
                    check_prices.SITE_CONFIG["base_url"], "ru")
    monkeypatch.setattr(check_prices, "ROUTES", routes)
    monkeypatch.setattr(check_prices, "PRICES", CARD_PRICES)
    return english


def card_problems(locale, href, shown):
    soup = BeautifulSoup(CARD_HTML.format(href=href, shown=shown), "html.parser")
    check_prices.check_cards("раздел", soup, locale)
    return check_prices.problems


def test_english_card_is_found_by_the_english_slug(routed_cards):
    assert card_problems(routed_cards, "/en/tokio-hair/", f"from 3,000{NBSP}฿") == []


def test_english_card_with_a_stale_price_is_reported(routed_cards):
    problems = card_problems(routed_cards, "/en/tokio-hair/", f"from 2500{NBSP}฿")
    assert len(problems) == 1 and PAGE_WITH_OPEN_PRICES in problems[0]


def test_card_to_an_unknown_address_is_reported(routed_cards):
    problems = card_problems(routed_cards, "/en/no-such-page/", f"from 3000{NBSP}฿")
    assert len(problems) == 1 and "/en/no-such-page/" in problems[0]


def test_russian_card_keeps_the_exact_text_comparison(routed_cards):
    assert card_problems(check_prices.LOCALE, f"/{PAGE_WITH_OPEN_PRICES}/",
                         f"от 3000{NBSP}฿") == []
    assert len(card_problems(check_prices.LOCALE, f"/{PAGE_WITH_OPEN_PRICES}/", "3000 ฿")) == 1


# ── Весь прогон ───────────────────────────────────────────────────────────────

def test_main_passes_on_the_english_build(english_site, capsys):
    assert check_prices.main(["--preview"]) == 0
    output = capsys.readouterr().out
    assert "языки: ru, en" in output and "PRICE PARITY OK" in output


def test_second_run_in_one_process_does_not_inherit_the_first_findings(english_site):
    assert check_prices.main(["--site", str(english_site.out)]) == 1
    assert check_prices.main(["--preview"]) == 0


def test_site_argument_expects_only_the_published_languages(english_site, capsys):
    assert check_prices.main(["--site", str(english_site.out)]) == 1
    output = capsys.readouterr().out
    assert "языки: ru" in output and "вне ожидаемых (ru)" in output


def test_expected_language_without_a_folder_is_reported(english_site, tmp_path, monkeypatch,
                                                       capsys):
    directory = copy_site(english_site, tmp_path)
    shutil.rmtree(directory / "en")
    monkeypatch.setattr(build, "PREVIEW_DIR", directory)
    assert check_prices.main(["--preview"]) == 1
    assert "язык en: ожидается по настройкам, но папки en/" in capsys.readouterr().out


def test_site_and_preview_arguments_exclude_each_other():
    with pytest.raises(SystemExit):
        check_prices.parse_args(["--site", "x", "--preview"])


def test_default_site_is_the_published_one():
    assert check_prices.parse_args([]).site == check_prices.DEFAULT_SITE
    assert check_prices.DEFAULT_SITE.name == "th.neva.beauty"
