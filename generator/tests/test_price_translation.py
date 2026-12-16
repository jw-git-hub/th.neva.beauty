"""Словарь перевода прайса: ключи, маски чисел, цены-слова и валюта.

Цен в словаре нет по построению: число подставляет сборка из русской строки. Цены с
«от» в словарь не попадают совсем — слово «от» берётся из ui.price.from.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import price_translation as pt
from locales import MoneyFormat
from pricing import price_catalog
from tests.pseudo_translation import ENGLISH_MONEY

ENGLISH = MoneyFormat(**ENGLISH_MONEY)
BUSINESS = {"currency_sign": "฿", "currency": "THB"}
PRICES = {"elektroepilyaciya": [{"section": "Цены", "items": [
    {"name": "Лицо", "desc": "5 сеансов — курс 2800 ฿", "price": "3500 ฿"},
    {"name": "Женская - Длинные / густые волосы", "desc": "", "price": "от 2300 ฿"},
    {"name": "Акция - Фулфейс", "desc": "", "price": "3000 ฿"},
    {"name": "Остальное тело", "desc": "", "price": "35 ฿/минута"},
    {"name": "Обработка: гель", "desc": "", "price": "бесплатно"}]}]}
CATALOG = {
    "sections": {"Цены": "Prices"},
    "names": {"Лицо": "Face", "Женская": "Women's", "Длинные / густые волосы": "Long / thick hair",
              "Фулфейс": "Full face", "Остальное тело": "Rest of the body",
              "Обработка: гель": "Aftercare: gel"},
    "descs": {"{0} сеансов — курс {1} ฿": "{0} sessions — course {1} ฿"},
    "prices": {"{0} ฿/минута": "{0} ฿/minute", "бесплатно": "free"}}
DIGITS_BEFORE_CURRENCY = ("prices names «Лицо»: в переводе цифры перед валютой (฿, THB) — "
                          "цены в переводе нет")


def problems(**changes):
    return pt.catalog_problems(PRICES, {**CATALOG, **changes}, BUSINESS)


def test_mask_numbers_numbers_with_thousand_spaces():
    assert pt.mask_numbers("5 сеансов — курс 1 000 000 ฿") == (
        "{0} сеансов — курс {1} ฿", ["5", "1 000 000"])


def test_required_keys_split_name_and_qualifier_and_skip_promo_word():
    keys = {(kind, key) for _, kind, key in pt.required_keys(PRICES)}
    assert ("names", "Женская") in keys and ("names", "Длинные / густые волосы") in keys
    assert ("names", "Фулфейс") in keys
    assert ("names", "Акция") not in keys
    assert ("names", "Женская - Длинные / густые волосы") not in keys


def test_required_keys_take_only_word_prices_without_the_from_mark():
    prices = {key for _, kind, key in pt.required_keys(PRICES) if kind == "prices"}
    assert prices == {"{0} ฿/минута", "бесплатно"}


def test_full_catalog_passes():
    assert problems() == []


def test_missing_name_is_named():
    names = {key: value for key, value in CATALOG["names"].items() if key != "Лицо"}
    assert problems(names=names) == ["prices names «Лицо»: нет перевода (elektroepilyaciya)"]


def test_missing_word_price_is_named():
    assert problems(prices={"бесплатно": "free"}) == [
        "prices prices «{0} ฿/минута»: нет перевода (elektroepilyaciya)"]


def test_from_price_in_the_dictionary_is_an_extra_key():
    """«от 2300 ฿» словарь не знает: слово берётся из ui.price.from."""
    assert "prices prices «от {0} ฿»: лишний ключ — в прайсе такой строки нет" in problems(
        prices={**CATALOG["prices"], "от {0} ฿": "from {0} ฿"})


def test_unused_key_is_error():
    assert "prices names «Лоб»: лишний ключ — в прайсе такой строки нет" in problems(
        names={**CATALOG["names"], "Лоб": "Forehead"})


@pytest.mark.parametrize("name", ["Face 2 500 ฿", "Face 500฿", "Face 500 THB", "Face 5 thb"])
def test_digits_before_baht_or_thb_are_error(name):
    assert DIGITS_BEFORE_CURRENCY in problems(names={**CATALOG["names"], "Лицо": name})


@pytest.mark.parametrize("name", ["Face 30 min", "Face THB", "Face 3 thbs", "Face ฿"])
def test_numbers_beside_other_words_are_fine(name):
    assert problems(names={**CATALOG["names"], "Лицо": name}) == []


def test_digits_in_desc_translation_are_error():
    assert ("prices descs «{0} сеансов — курс {1} ฿»: в переводе цифры — "
            "числа подставляются масками {0}, {1}…") in problems(
        descs={"{0} сеансов — курс {1} ฿": "5 sessions — course {1} ฿"})


def test_digits_in_word_price_translation_are_error():
    assert ("prices prices «{0} ฿/минута»: в переводе цифры — "
            "числа подставляются масками {0}, {1}…") in problems(
        prices={**CATALOG["prices"], "{0} ฿/минута": "35 per minute"})


def test_lost_mask_is_error():
    assert ("prices descs «{0} сеансов — курс {1} ฿»: маски перевода [0] "
            "не совпадают с масками ключа [0, 1]") in problems(
        descs={"{0} сеансов — курс {1} ฿": "{0} sessions"})


@pytest.mark.parametrize("translation", [
    "{0} sessions — course {1} ฿ {name}",
    "{0} sessions — course {1} ฿ {",
    "{0} sessions — course {1} ฿ }",
    "{0} sessions — course {1} ฿ {}",
    "{0} sessions — course {1!r} ฿",
    "{0} sessions — course {1:>5} ฿",
], ids=["named-field", "lone-open-brace", "lone-close-brace", "empty-field",
        "conversion", "format-spec"])
def test_mask_with_anything_but_a_number_is_error_not_a_crash(translation):
    """Перевод разбирается как строка формата: именованное поле, пустое поле, одиночная
    скобка, преобразование и формат дали бы KeyError, IndexError или ValueError при сборке."""
    assert problems(descs={"{0} сеансов — курс {1} ฿": translation}) == [
        "prices descs «{0} сеансов — курс {1} ฿»: допустимы только маски {0}, {1}…"]


def test_word_price_with_a_named_field_is_error_not_a_crash():
    assert problems(prices={"{0} ฿/минута": "{price} ฿/minute", "бесплатно": "free"}) == [
        "prices prices «{0} ฿/минута»: допустимы только маски {0}, {1}…"]


def test_qualifier_separator_inside_a_translated_name_is_error():
    """Название и уточнение склеиваются « - »: лишний разделитель развалил бы их при разборе."""
    assert ("prices names «Женская»: в переводе « - » — так название разделится "
            "на название и уточнение") in problems(
        names={**CATALOG["names"], "Женская": "Women's - hair"})


def test_override_for_unknown_service_is_error():
    assert "prices overrides «massazh»: такой услуги в прайсе нет" in problems(
        overrides={"massazh": {"names": {"Лицо": "Face"}}})


def test_unknown_top_key_is_error():
    assert "prices «extra»: неизвестный раздел словаря" in problems(extra={})


def test_catalog_that_is_not_a_dictionary_gives_a_line_not_a_traceback():
    assert problems_of_raw(["a"])[0].startswith("prices: файл должен быть словарём")


def problems_of_raw(raw):
    return pt.catalog_problems(PRICES, raw, BUSINESS)


@pytest.mark.parametrize("key, crooked", [("names", []), ("descs", ["a"]), ("sections", "x"),
                                          ("overrides", ["a"])])
def test_crooked_part_of_the_catalog_is_a_line(key, crooked):
    assert any("должен быть словарём" in problem for problem in problems(**{key: crooked}))


def translated(**changes):
    return pt.PriceTranslation({**CATALOG, **changes}, "Promo", ENGLISH).translate_prices(PRICES)


def items_of(prices):
    return prices["elektroepilyaciya"][0]["items"]


def test_translate_prices_rewrites_words_and_keeps_numbers():
    items = items_of(translated())
    assert items[0]["desc"] == "5 sessions — course 2,800 ฿"
    assert items[0]["price"] == "3500 ฿" and "price_text" not in items[0]
    assert items[3]["price_text"] == "35 ฿/minute"
    assert items[4]["price_text"] == "free"


def test_masked_numbers_get_the_digit_groups_of_the_language():
    prices = {"elektroepilyaciya": [{"section": "Цены", "items": [
        {"name": "Лицо", "desc": "Первое посещение. Далее — 5000 ฿", "price": "3500 ฿"}]}]}
    catalog = {**CATALOG, "descs": {"Первое посещение. Далее — {0} ฿": "First visit, then ฿{0}"}}
    result = pt.PriceTranslation(catalog, "Promo", ENGLISH).translate_prices(prices)
    assert items_of(result)[0]["desc"] == "First visit, then ฿5,000"


def test_masked_numbers_keep_the_russian_groups_for_the_russian_format():
    russian = MoneyFormat(sign_first=False, group_separator="\xa0", group_from_digits=5)
    prices = {"elektroepilyaciya": [{"section": "Цены", "items": [
        {"name": "Лицо", "desc": "Далее — 2800 ฿, курс 20000 ฿", "price": "3500 ฿"}]}]}
    catalog = {**CATALOG, "descs": {"Далее — {0} ฿, курс {1} ฿": "Then {0} ฿, course {1} ฿"}}
    result = pt.PriceTranslation(catalog, "Promo", russian).translate_prices(prices)
    assert items_of(result)[0]["desc"] == "Then 2800 ฿, course 20\xa0000 ฿"


def test_translate_prices_keeps_the_master_price_of_every_item():
    """Предложения, диапазоны и «от» считаются по price: перевод цены-слова его не трогает."""
    master = [item["price"] for item in PRICES["elektroepilyaciya"][0]["items"]]
    assert [item["price"] for item in items_of(translated())] == master


def test_natural_translation_without_the_slash_does_not_change_the_offers():
    """«35 ฿ per minute» без «/» не должно сделать тариф за минуту самостоятельной ценой."""
    result = translated(prices={**CATALOG["prices"], "{0} ฿/минута": "{0} ฿ per minute"})
    assert items_of(result)[3]["price_text"] == "35 ฿ per minute"
    offers = [[item["offer"] for item in section["items"]]
              for section in price_catalog(result["elektroepilyaciya"])]
    assert offers == [[item["offer"] for item in section["items"]]
                      for section in price_catalog(PRICES["elektroepilyaciya"])]


def test_translate_prices_rebuilds_the_raw_name_from_translated_parts():
    names = [item["name"] for item in items_of(translated())]
    assert names == ["Face", "Women's - Long / thick hair", "Promo - Full face",
                     "Rest of the body", "Aftercare: gel"]


def test_name_parts_carry_the_promo_flag_of_the_master_name():
    promo, women = items_of(translated())[2], items_of(translated())[1]
    assert promo["name_parts"] == {"name": "Full face", "note": "", "promo": True}
    assert women["name_parts"] == {"name": "Women's", "note": "Long / thick hair", "promo": False}
    assert items_of(translated())[0]["name_parts"] == {"name": "Face", "note": "", "promo": False}


def test_translated_name_equal_to_the_promo_word_is_not_a_promo():
    """«Женская» переведена словом акции: собранное «Promo - Long / thick hair» по слову
    читалось бы акцией, а признак идёт из мастера."""
    result = translated(names={**CATALOG["names"], "Женская": "Promo"})
    item = items_of(result)[1]
    assert item["name"] == "Promo - Long / thick hair"
    assert item["name_parts"] == {"name": "Promo", "note": "Long / thick hair", "promo": False}


def test_translate_prices_leaves_the_from_price_as_it_is():
    """Слово «от» в данных остаётся русским маркером: язык подставляет своё при показе."""
    assert items_of(translated())[1]["price"] == "от 2300 ฿"


def test_translate_prices_translates_the_section_and_keeps_flags():
    prices = {"elektroepilyaciya": [{**PRICES["elektroepilyaciya"][0], "combo": True}]}
    result = pt.PriceTranslation(CATALOG, "Promo", ENGLISH).translate_prices(prices)
    assert result["elektroepilyaciya"][0]["section"] == "Prices"
    assert result["elektroepilyaciya"][0]["combo"] is True


def test_translate_prices_does_not_touch_the_source():
    snapshot = repr(PRICES)
    translated()
    assert repr(PRICES) == snapshot


def test_override_of_a_service_wins():
    result = translated(overrides={"elektroepilyaciya": {"names": {"Лицо": "Face (electro)"}}})
    assert items_of(result)[0]["name"] == "Face (electro)"
