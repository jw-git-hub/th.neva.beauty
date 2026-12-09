"""Язык сайта как сменная деталь: загрузка файла языка и строки интерфейса."""
import copy
import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build
from locales import (Locale, load_locale, localized_site, merge_overrides, parse_locale,
                     site_problems, site_strings, ui_problems)

NBSP = "\xa0"  # неразрывный пробел, как в build.py
UNSAFE_CHARS = "&<>\"'"
MINIMAL_LOCALE_YAML = (
    "code: {code}\nhtml_lang: ru\nog_locale: ru_RU\nurl_prefix: \"\"\n"
    "months: [a, b, c, d, e, f, g, h, i, j, k, l]\nplural_rule: east_slavic\nui: {{}}\n")


def make_locale(ui):
    return Locale(code="xx", html_lang="xx", og_locale="xx_XX", url_prefix="", ui=ui)


def test_t_unknown_key_raises():
    with pytest.raises(KeyError, match="nav.nope"):
        load_locale("ru").t("nav.nope")


def test_t_missing_param_raises():
    with pytest.raises(KeyError):
        make_locale({"price.from": "от {price}"}).t("price.from")


def test_load_locale_code_mismatch_raises(tmp_path):
    (tmp_path / "xx.yml").write_text(
        MINIMAL_LOCALE_YAML.format(code="ru"), encoding="utf-8")
    with pytest.raises(ValueError, match="ожидался 'xx'"):
        load_locale("xx", tmp_path)


def test_load_locale_without_months_raises(tmp_path):
    (tmp_path / "xx.yml").write_text(
        "code: xx\nhtml_lang: xx\nog_locale: xx_XX\nurl_prefix: \"\"\nui: {}\n",
        encoding="utf-8")
    with pytest.raises(ValueError, match="months"):
        load_locale("xx", tmp_path)


def test_ru_locale_carries_months_and_plural_rule():
    locale = load_locale("ru")
    assert len(locale.months) == 12
    assert locale.months[7] == "августа"
    assert locale.plural_rule == "east_slavic"


def test_format_from_uses_locale_string():
    locale = make_locale({"price.from": "from {price}"})
    assert locale.format_from("4 000 ฿") == "from 4 000 ฿"


def test_ru_ui_has_no_escaped_chars():
    """Автоэкранирование Jinja превратило бы такой символ в &#34; и сдвинуло байты страниц."""
    # llms.txt — простой текст, шаблон его не экранирует: markdown-цитата «> » там законна.
    bad = {key: text for key, text in load_locale("ru").ui.items()
           if not key.startswith("llms.") and any(char in text for char in UNSAFE_CHARS)}
    assert bad == {}


def test_ru_price_from_keeps_non_breaking_space():
    assert load_locale("ru").format_from("2500") == f"от{NBSP}2500"


RAW = {"code": "en", "html_lang": "en", "og_locale": "en_GB", "url_prefix": "/en",
       "months": [], "plural_rule": "english", "ui": {}}


def test_merge_overrides_merges_dictionaries_by_key():
    base = {"business": {"currency": "THB", "city": "Самуи"}, "brand": "Neva"}
    assert merge_overrides(base, {"business": {"city": "Samui"}}) == {
        "business": {"currency": "THB", "city": "Samui"}, "brand": "Neva"}


def test_merge_overrides_merges_lists_of_dictionaries_item_by_item():
    base = {"locations": [{"city": "Самуи", "url": "/a"}, {"city": "Дананг", "url": "/b"}]}
    merged = merge_overrides(base, {"locations": [{"city": "Samui"}, {"city": "Da Nang"}]})
    assert merged["locations"] == [{"city": "Samui", "url": "/a"}, {"city": "Da Nang", "url": "/b"}]


def test_merge_overrides_list_of_other_length_is_error():
    with pytest.raises(ValueError, match="locations"):
        merge_overrides({"locations": [{"city": "a"}, {"city": "b"}]}, {"locations": [{"city": "x"}]})


def test_merge_overrides_unknown_key_is_error_with_path():
    with pytest.raises(ValueError, match=r"locations\[0\].sity"):
        merge_overrides({"locations": [{"city": "a"}]}, {"locations": [{"sity": "x"}]})


def test_merge_overrides_does_not_mutate_the_base():
    base = {"og_image": {"default_alt": "Альт"}}
    snapshot = copy.deepcopy(base)
    merge_overrides(base, {"og_image": {"default_alt": "Alt"}})
    assert base == snapshot


def test_localized_site_errors_name_the_locale_file():
    locale = parse_locale({**RAW, "site": {"og_image": None}}, "en.yml")
    with pytest.raises(ValueError, match=r"locales/en\.yml site\.og_image"):
        localized_site({"og_image": {"default_alt": "Альт"}}, locale)


def test_site_strings_are_the_five_groups_of_the_real_site():
    assert sorted(site_strings(build.load().site)) == [
        "booking_rule", "hours", "location", "locations[0].city", "locations[0].country",
        "locations[1].city", "locations[1].country", "og_image.default_alt", "tagline"]


def test_site_problems_name_every_missing_string():
    site = build.load().site
    problems = site_problems(site, parse_locale({**RAW, "site": {"tagline": "Salon"}}, "en.yml"))
    assert "site tagline: нет перевода" not in problems
    assert "site hours: нет перевода" in problems
    assert "site og_image.default_alt: нет перевода" in problems


def test_site_problems_accept_an_empty_string_for_an_empty_master_string():
    locale = parse_locale({**RAW, "site": {"hours": ""}}, "en.yml")
    assert "site hours: нет перевода" not in site_problems({"hours": ""}, locale)


def test_ui_problems_full_copy_has_none():
    main = load_locale("ru")
    assert ui_problems(main, replace(main, code="en", ui=dict(main.ui))) == []


def test_ui_problems_missing_extra_and_lost_param():
    main = load_locale("ru")
    ui = {key: text for key, text in main.ui.items() if key != "nav.home"}
    ui.update({"nav.extra": "Extra", "price.from": "from"})
    assert ui_problems(main, replace(main, code="en", ui=ui)) == [
        "ui nav.home: нет перевода", "ui price.from: потерян параметр {price}",
        "ui nav.extra: лишний ключ — в основном языке его нет"]


def test_ui_problems_extra_param_is_allowed():
    main = load_locale("ru")
    key = next(key for key, text in main.ui.items() if "{" not in text)
    assert ui_problems(main, replace(main, code="en", ui={**main.ui, key: "Text {title}"})) == []
