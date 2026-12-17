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
import llms
from checked_site import copy_site, edit_file, english_page, use_pseudo_english
from locales import MoneyFormat, load_locale, parse_locale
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


def parse_money(settings):
    return MoneyFormat(**settings)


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


RUSSIAN = check_prices.LOCALE.money
ENGLISH = parse_money(ENGLISH_MONEY)


@pytest.mark.parametrize("text, expected", [
    ("Сеанс — 15 000 ฿", [15000]),
    (f"Сеанс — 15{NBSP}000{NBSP}฿", [15000]),
    (f"15{NARROW_NBSP}000 ฿", [15000]),
    ("300–5000 ฿", [300, 5000]),
    ("Morpheus 8 — 15 000 ฿", [15000]),
    ("2500 ฿", [2500]),
    ("в 2, 5000 ฿", [5000]),
    ("курс 10 процедур, 2026 год", []),
])
def test_russian_page_reads_amounts_with_the_sign_after(text, expected):
    assert check_prices.price_numbers(text, RUSSIAN) == expected


def test_comma_is_not_a_group_separator_on_a_russian_page():
    assert 4000 not in check_prices.price_numbers("4,000 ฿", RUSSIAN)


@pytest.mark.parametrize("text, expected", [
    ("from ฿2,500", [2500]),
    ("฿600–฿1,200", [600, 1200]),
    ("THB 400", [400]),
    ("THB 1,500–2,000", [1500, 2000]),
    ("+฿2,000", [2000]),
    ("2,500 ฿", [2500]),
    ("฿20,000", [20000]),
    ("฿35 per minute", [35]),
    ("from 4,000 ฿", [4000]),
    ("300–35,000 ฿", [300, 35000]),
    ("Morpheus8, 3 sessions", []),
    ("THB 400, 3 sessions", [400]),
    ("Morpheus 8 — ฿15,000", [15000]),
    ("Morpheus8 ฿15,000", [15000]),
    ("M22 ฿7,000", [7000]),
    ("Morpheus8 from ฿15,000", [15000]),
])
def test_english_page_reads_amounts_with_the_sign_on_either_side(text, expected):
    assert check_prices.price_numbers(text, ENGLISH) == expected


def test_number_ending_a_word_does_not_take_the_sign_of_the_amount_after_it():
    assert check_prices.price_numbers("Morpheus8 ฿15,000 и M22 ฿7,000", ENGLISH) == [15000, 7000]
    assert check_prices.price_numbers("Morpheus 8 — 15 000 ฿", RUSSIAN) == [15000]


def test_catalogue_reads_the_raw_range_with_a_space_before_the_dash(monkeypatch):
    """«600 -1200 ฿» — документированная сырая запись диапазона: обе границы суммы."""
    monkeypatch.setattr(check_prices, "price_items", lambda: [("slug", "Раздел", {"price": "600 -1200 ฿"})])
    monkeypatch.setattr(check_prices, "product_prices", lambda: [("Шампунь", "250 мл", "600 -1200 ฿")])
    assert check_prices.catalogue_numbers() == {600, 1200}
    assert check_prices.product_numbers() == {600, 1200}


# ── Чтение сумм: границы строки, смена разрядов, слово перед суммой ──────────

@pytest.mark.parametrize("money, text, numbers, misgrouped", [
    (ENGLISH, "฿2,500 3 times", [2500], []),
    (RUSSIAN, "Цены в ฿\n3 процедуры", [], []),
    (ENGLISH, "THB\n400", [], []),
    (RUSSIAN, "до1500 ฿", [1500], []),
    (ENGLISH, "฿ 2,500", [2500], []),
    (RUSSIAN, "до 1500 ฿", [1500], []),
    (ENGLISH, "Morpheus8 ฿15,000", [15000], []),
    (ENGLISH, "M22 ฿7,000", [7000], []),
    (RUSSIAN, "M22 7000 ฿", [7000], []),
    (RUSSIAN, "9,500 ฿", [], ["9,500 ฿"]),
    (ENGLISH, "฿9 500", [], ["฿9 500"]),
    (ENGLISH, "from ฿600–฿1,200", [600, 1200], []),
])
def test_amounts_are_read_within_a_line_and_with_one_kind_of_digit_groups(
        money, text, numbers, misgrouped):
    reading = check_prices.page_amounts(text, money)
    assert reading.numbers == numbers and reading.misgrouped == misgrouped


# ── Разряды не по записи языка страницы ───────────────────────────────────────

CATALOGUE_AMOUNT = 500


@pytest.mark.parametrize("money, text, span", [
    (RUSSIAN, "Курс — 9,500 ฿", "9,500 ฿"),
    (RUSSIAN, "Курс — 12,300 ฿", "12,300 ฿"),
    (ENGLISH, "Course 9 500 ฿", "9 500 ฿"),
    (ENGLISH, "Course ฿100 500", "฿100 500"),
    (ENGLISH, "THB 10 000", "THB 10 000"),
])
def test_amount_grouped_not_by_the_page_language_is_no_number_but_a_finding(money, text, span):
    reading = check_prices.read_amounts(text, (money.group_separator,))
    assert reading.numbers == [] and reading.misgrouped == [span]
    assert check_prices.price_numbers(text, money) == []


@pytest.mark.parametrize("money, text", [
    (RUSSIAN, f"Курс — 9{NBSP}500{NBSP}฿ и 2500 ฿"),
    (ENGLISH, "Course ฿9,500 and THB 400, from 2,500 ฿"),
    (ENGLISH, "from ฿2,500 per 3 sessions"),
])
def test_amount_grouped_by_the_page_language_has_no_finding(money, text):
    reading = check_prices.read_amounts(text, (money.group_separator,))
    assert reading.misgrouped == [] and reading.numbers


@pytest.mark.parametrize("money, text, span", [
    (RUSSIAN, "Курс — 9,500 ฿", "9,500 ฿"),
    (ENGLISH, "Course 9 500 ฿", "9 500 ฿"),
])
def test_misgrouped_amount_is_reported_even_if_its_last_group_is_in_the_catalogue(
        money, text, span):
    reading = check_prices.read_amounts(text, (money.group_separator,))
    check_prices.check_prose("страница", reading, {CATALOGUE_AMOUNT}, "ru")
    assert len(check_prices.problems) == 1
    assert f"«{span}» записана не по записи языка ru" in check_prices.problems[0]


def llms_with_blocks(russian_body, english_body=None):
    """Файл llms.txt из блоков языков: у каждого свой заголовок, как его пишет сборка."""
    site = check_prices.SITE_CONFIG
    blocks = [f"{llms.heading(site, check_prices.LOCALE)}\n{russian_body}\n"]
    if english_body is not None:
        blocks.append(f"{llms.heading(site, load_locale('en'))}\n{english_body}\n")
    return "\n".join(blocks)


@pytest.fixture
def two_languages(monkeypatch):
    monkeypatch.setattr(check_prices, "LOCALES", [check_prices.LOCALE, load_locale("en")])


@pytest.fixture
def one_language(monkeypatch):
    monkeypatch.setattr(check_prices, "LOCALES", [check_prices.LOCALE])


LLMS_ALLOWED = {700, 20000, 2500, 400}


def llms_problems(text):
    check_prices.check_llms(text, LLMS_ALLOWED)
    return check_prices.problems


def test_comma_grouped_amount_in_the_russian_llms_block_is_reported(two_languages):
    problems = llms_problems(llms_with_blocks("цена 9,500 ฿", "price ฿2,500"))
    assert len(problems) == 1
    assert "llms.txt [ru]" in problems[0]
    assert "«9,500 ฿» записана не по записи языка ru" in problems[0]


def test_space_grouped_amount_in_the_english_llms_block_is_reported(two_languages):
    problems = llms_problems(llms_with_blocks("цена 700 ฿", "price ฿9 500"))
    assert len(problems) == 1
    assert "llms.txt [en]" in problems[0]
    assert "«฿9 500» записана не по записи языка en" in problems[0]


def test_amounts_of_each_llms_block_are_read_by_its_own_language(two_languages):
    text = llms_with_blocks(f"цены 700–20{NBSP}000{NBSP}฿", "prices from ฿2,500, THB 400")
    assert llms_problems(text) == []


def test_bilingual_llms_without_the_english_block_is_reported(two_languages):
    problems = llms_problems(llms_with_blocks("цена 700 ฿"))
    assert problems == ["llms.txt: нет блока языка en"]


def test_llms_of_one_language_needs_only_its_block(one_language):
    assert llms_problems(llms_with_blocks("цена 700 ฿")) == []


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


# ── Проза английской страницы ─────────────────────────────────────────────────

INVENTED_PROSE = "<p>Treatment from ฿99,999 today.</p>"
CATALOGUE_PROSE = "<p>Treatment from ฿4,000 today.</p>"
INVENTED_PROSE_PROBLEM = "суммы 99999 ฿ нет ни в одном прайсе"


def add_prose(paragraph):
    return lambda html: html.replace("</main>", f"{paragraph}</main>", 1)


def test_invented_english_amount_in_prose_is_reported(english_site, tmp_path):
    directory = copy_site(english_site, tmp_path)
    page = english_page(directory, PAGE_WITH_OPEN_PRICES, english_site)
    edit_file(page, add_prose(INVENTED_PROSE))
    point_at(directory)
    check_prices.check_pages()
    assert any(page.name in problem and INVENTED_PROSE_PROBLEM in problem
               for problem in check_prices.problems), check_prices.problems


def test_catalogue_english_amount_in_prose_passes(english_site, tmp_path):
    directory = copy_site(english_site, tmp_path)
    edit_file(english_page(directory, PAGE_WITH_OPEN_PRICES, english_site),
              add_prose(CATALOGUE_PROSE))
    point_at(directory)
    check_prices.check_pages()
    assert check_prices.problems == []


def test_misgrouped_english_amount_in_prose_is_reported(english_site, tmp_path):
    directory = copy_site(english_site, tmp_path)
    page = english_page(directory, PAGE_WITH_OPEN_PRICES, english_site)
    edit_file(page, add_prose("<p>Treatment from 4 000 ฿ today.</p>"))
    point_at(directory)
    check_prices.check_pages()
    assert any(page.name in problem and "«4 000 ฿» записана не по записи языка en" in problem
               for problem in check_prices.problems), check_prices.problems


def test_invented_english_amount_in_llms_is_reported(english_site, tmp_path):
    directory = copy_site(english_site, tmp_path)
    edit_file(directory / check_prices.LLMS_TXT, lambda text: f"{text}\nfrom ฿99,999\n")
    point_at(directory)
    check_prices.check_pages()
    assert any(check_prices.LLMS_TXT in problem and INVENTED_PROSE_PROBLEM in problem
               for problem in check_prices.problems), check_prices.problems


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
