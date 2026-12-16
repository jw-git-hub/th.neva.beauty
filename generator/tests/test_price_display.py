"""Подача прайса: типографика цены и разбор названия позиции.

Цены и названия в prices.json лежат ровно как на старом сайте — это источник
истины. Здесь проверяется только слой показа: он не должен менять ни одной
цифры, иначе парити-тест с прайсом потеряет смысл.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from locales import MoneyFormat, load_locale, parse_locale
from price_display import item_price_label, price_from, price_span, price_view, shown_price
from price_tokens import price_index
from pricing import format_price, price_name_parts
from tests.pseudo_translation import ENGLISH_MONEY, ENGLISH_MONTHS

NBSP = " "
LOCALE = load_locale("ru")
RUSSIAN = LOCALE.money


def test_simple_price_unchanged():
    assert format_price("2500 ฿", RUSSIAN) == "2500 ฿"


def test_five_digit_price_gets_thousands_separator():
    assert format_price("20000 ฿", RUSSIAN) == f"20{NBSP}000 ฿"


def test_four_digit_price_stays_solid():
    assert format_price("9000 ฿", RUSSIAN) == "9000 ฿"


def test_range_with_space_before_hyphen_normalised():
    assert format_price("600 -1200 ฿", RUSSIAN) == "600–1200 ฿"


def test_range_without_spaces_normalised():
    assert format_price("500-1000 ฿", RUSSIAN) == "500–1000 ฿"


def test_range_with_en_dash_left_as_is():
    assert format_price("300–500 ฿", RUSSIAN) == "300–500 ฿"


def test_from_price_keeps_prefix():
    assert format_price("от 3000 ฿", RUSSIAN) == "от 3000 ฿"


def test_per_minute_rate_keeps_shape():
    assert format_price("35 ฿/минута", RUSSIAN) == "35 ฿/минута"


ENGLISH_MONEY_FORMAT = MoneyFormat(**ENGLISH_MONEY)


@pytest.mark.parametrize("price, expected", [
    ("20000 ฿", "฿20,000"), ("2500 ฿", "฿2,500"), ("400 ฿", "฿400"),
    ("600 -1200 ฿", "฿600–฿1,200"), ("500-1000 ฿", "฿500–฿1,000"), ("300–500 ฿", "฿300–฿500"),
    ("+2000 ฿", "+฿2,000"), ("20 000 ฿", "฿20,000"), (f"20{NBSP}000{NBSP}฿", "฿20,000"),
    ("฿35 per minute", "฿35 per minute"), ("free", "free"), ("35 ฿/minute", "35 ฿/minute")])
def test_english_amount_has_the_sign_first_and_commas(price, expected):
    assert format_price(price, ENGLISH_MONEY_FORMAT) == expected


@pytest.mark.parametrize("price, expected", [
    ("20000 ฿", f"20{NBSP}000 ฿"), ("2500 ฿", "2500 ฿"), ("600 -1200 ฿", "600–1200 ฿"),
    ("+2000 ฿", "+2000 ฿"), ("35 ฿/минута", "35 ฿/минута")])
def test_russian_amount_is_written_as_before(price, expected):
    assert format_price(price, RUSSIAN) == expected


def test_shown_price_of_an_open_ended_price_has_the_sign_first_in_english():
    assert shown_price({"price": "от 2500 ฿"}, ENGLISH) == "from ฿2,500"
    assert shown_price({"price": "от 2500 ฿"}, LOCALE) == f"от{NBSP}2500 ฿"


TWO_PRICES = [{"section": "Цены", "items": [
    {"name": "Малая", "desc": "", "price": "300 ฿"},
    {"name": "Большая", "desc": "", "price": "35000 ฿"}]}]


def test_price_from_and_span_write_the_language_amount():
    assert price_from(TWO_PRICES, "฿", ENGLISH) == "from ฿300"
    assert price_span([TWO_PRICES], "฿", ENGLISH) == "฿300–฿35,000"
    assert price_from(TWO_PRICES, "฿", LOCALE) == f"от{NBSP}300{NBSP}฿"
    assert price_span([TWO_PRICES], "฿", LOCALE) == f"300–35{NBSP}000{NBSP}฿"


def test_span_of_one_price_and_open_ended_span_in_english():
    one = [{"section": "Цены", "items": [{"name": "A", "desc": "", "price": "2500 ฿"}]}]
    assert price_span([one], "฿", ENGLISH) == "฿2,500"
    assert price_span([OPEN_ENDED], "฿", ENGLISH) == "from ฿2,000"
    open_top = [{"section": "Цены", "items": [{"name": "A", "desc": "", "price": "от 6000 ฿"}]}]
    assert price_span([open_top], "฿", ENGLISH) == "from ฿6,000"


def test_plain_name_has_no_qualifier():
    assert price_name_parts("Верхняя губа") == {
        "name": "Верхняя губа", "note": "", "promo": False}


def test_tilda_suffix_becomes_qualifier():
    assert price_name_parts("Женская - Длинные / густые волосы") == {
        "name": "Женская", "note": "Длинные / густые волосы", "promo": False}


def test_promo_prefix_becomes_badge():
    assert price_name_parts("Акция - Фулфейс + зона шеи + декольте") == {
        "name": "Фулфейс + зона шеи + декольте", "note": "", "promo": True}


def test_hyphen_without_spaces_is_part_of_the_name():
    assert price_name_parts("РФ-лифтинг")["name"] == "РФ-лифтинг"


SECTIONS = [
    {"section": "Цены", "items": [
        {"name": "Тату - 3x5 см", "desc": "", "price": "2500 ฿"},
        {"name": "Курс", "desc": "10 процедур", "price": "15000 ฿"},
        {"name": "Одноразовая игла", "desc": "", "price": "+500 ฿", "addon": True},
    ]},
]


def test_view_splits_name_and_formats_price():
    view = price_view(SECTIONS, LOCALE)
    assert view[0]["items"][0] == {
        "name": "Тату", "note": "3x5 см", "promo": False, "desc": "", "price": "2500 ฿"}
    assert view[0]["items"][1]["price"] == f"15{NBSP}000 ฿"


def test_view_keeps_source_untouched():
    price_view(SECTIONS, LOCALE)
    assert SECTIONS[0]["items"][0]["name"] == "Тату - 3x5 см"


def test_price_from_takes_the_lowest_standalone_price():
    assert price_from(SECTIONS, "฿", LOCALE) == f"от{NBSP}2500{NBSP}฿"


def test_price_from_is_none_without_standalone_prices():
    only_addons = [{"section": "Цены", "items": [
        {"name": "Доплата", "desc": "", "price": "+500 ฿"}]}]
    assert price_from(only_addons, "฿", LOCALE) is None


def test_from_wording_comes_from_locale():
    english = parse_locale({
        "code": "en", "html_lang": "en", "og_locale": "en_US", "url_prefix": "/en/",
        "months": ENGLISH_MONTHS, "plural_rule": "english", "money": ENGLISH_MONEY,
        "ui": {"price": {"from": "from {price}"}}}, "test")
    from_price = [{"section": "Цены", "items": [
        {"name": "Окрашивание", "desc": "", "price": "от 4000 ฿"}]}]
    assert price_from(from_price, "฿", english) == "from ฿4,000"


ENGLISH = parse_locale({
    "code": "en", "html_lang": "en", "og_locale": "en_US", "url_prefix": "/en/",
    "months": ENGLISH_MONTHS, "plural_rule": "english", "money": ENGLISH_MONEY,
    "ui": {"price": {"from": "from {price}", "promo": "Promo"}}}, "test")
OPEN_ENDED = [{"section": "Цены", "items": [
    {"name": "Акция - Окрашивание", "desc": "", "price": "от 4000 ฿"},
    {"name": "Стрижка", "desc": "", "price": "2000 ฿"}]}]


def test_shown_price_of_an_open_ended_master_price_uses_the_locale_phrase():
    assert shown_price({"price": "от 4000 ฿"}, ENGLISH) == "from ฿4,000"
    assert shown_price({"price": "от 4000 ฿"}, LOCALE) == f"от{NBSP}4000 ฿"


def test_shown_price_writes_an_amount_the_way_the_language_does():
    assert shown_price({"price": "20000 ฿"}, ENGLISH) == "฿20,000"
    assert shown_price({"price": "20000 ฿"}, LOCALE) == f"20{NBSP}000 ฿"


def test_shown_price_reads_the_translated_text_only_for_display():
    item = {"price": "35 ฿/минута", "price_text": "35 ฿ per minute"}
    assert shown_price(item, ENGLISH) == "35 ฿ per minute"
    assert shown_price({"price": "35 ฿/минута", "price_text": "฿35 per minute"}, ENGLISH) == "฿35 per minute"
    assert shown_price({"price": "35 ฿/минута"}, LOCALE) == "35 ฿/минута"


def test_view_cell_of_an_open_ended_price_has_no_russian_word():
    cell = price_view(OPEN_ENDED, ENGLISH)[0]["items"][0]["price"]
    assert cell == "from ฿4,000" and "от" not in cell


def test_view_takes_the_promo_flag_from_the_translated_name_parts():
    """Перевод несёт признак акции от мастера: слово в переведённом названии его не задаёт."""
    translated = [{"section": "Prices", "items": [
        {"name": "Promo - Colouring", "desc": "", "price": "3000 ฿",
         "name_parts": {"name": "Colouring", "note": "", "promo": True}},
        {"name": "Promo - Cut", "desc": "", "price": "3000 ฿",
         "name_parts": {"name": "Promo - Cut", "note": "", "promo": False}}]}]
    first, second = price_view(translated, ENGLISH)[0]["items"]
    assert (first["promo"], first["name"]) == (True, "Colouring")
    assert (second["promo"], second["name"]) == (False, "Promo - Cut")
    assert price_view(OPEN_ENDED, LOCALE)[0]["items"][0]["promo"] is True


def test_shown_price_of_a_word_starting_with_ot_is_left_as_is():
    """Цена-слово «отдельно» не открытая цена: «от дельно» на странице быть не должно."""
    assert shown_price({"price": "отдельно"}, ENGLISH) == "отдельно"


# Прайс мастера и прайс языка идут в одном порядке: перевод слова-цены лежит только
# в прайсе языка, а ключи, «от» и дорогой вариант читаются из мастера.
SERVICE = "consultations"
MASTER_PRICES = {SERVICE: [{"section": "Цены", "items": [
    {"name": "Консультация", "desc": "", "price": "бесплатно"},
    {"name": "Стрижка", "desc": "", "price": "2000 ฿"},
    {"name": "Стрижка - Длинные волосы", "desc": "", "price": "2500 ฿"},
]}]}
ENGLISH_PRICES = {SERVICE: [{"section": "Prices", "items": [
    {"name": "Consultation", "desc": "", "price": "бесплатно", "price_text": "free"},
    {"name": "Haircut", "desc": "", "price": "2000 ฿"},
    {"name": "Haircut - Long hair", "desc": "", "price": "2500 ฿"},
]}]}


def test_price_in_text_of_a_translated_price_word_reads_the_language_price_list():
    index = price_index(MASTER_PRICES, ENGLISH_PRICES, ENGLISH)
    assert index[(SERVICE, "Консультация")] == "free"
    assert index[(SERVICE, "Консультация", "Цены")] == "free"


def test_price_in_text_keeps_the_russian_keys_and_the_russian_price_word():
    index = price_index(MASTER_PRICES, MASTER_PRICES, LOCALE)
    assert index[(SERVICE, "Консультация")] == "бесплатно"


def test_item_label_of_a_translated_price_word_reads_the_language_price_list():
    label = item_price_label(MASTER_PRICES, ENGLISH_PRICES, SERVICE, "Консультация", ENGLISH)
    assert label == "free"


def test_item_label_takes_the_pricier_variant_from_the_master_in_another_language():
    label = item_price_label(MASTER_PRICES, ENGLISH_PRICES, SERVICE, "Стрижка", ENGLISH)
    assert label == f"from{NBSP}฿2,000"


def test_item_label_of_an_unknown_position_names_it():
    with pytest.raises(KeyError, match="Укладка"):
        item_price_label(MASTER_PRICES, ENGLISH_PRICES, SERVICE, "Укладка", ENGLISH)
