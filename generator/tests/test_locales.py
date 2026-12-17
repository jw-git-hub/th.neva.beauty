"""Язык сайта как сменная деталь: загрузка файла языка и строки интерфейса."""
import copy
import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build
import locales
from locales import (SITE_LANGUAGE_LINKS, Locale, MoneyFormat, _merge_dicts, load_locale, localized_site,
                     merge_overrides, parse_locale, site_problems, site_strings, ui_problems)
from tests.pseudo_translation import ENGLISH_MONEY, ENGLISH_MONTHS, pseudo_locale_file

NBSP = "\xa0"  # неразрывный пробел, как в typography.py
UNSAFE_CHARS = "&<>\"'"
MINIMAL_LOCALE_YAML = (
    "code: {code}\nhtml_lang: ru\nog_locale: ru_RU\nurl_prefix: \"\"\n"
    "months: [a, b, c, d, e, f, g, h, i, j, k, l]\nplural_rule: east_slavic\n"
    "money: {{sign_first: false, group_separator: \" \", group_from_digits: 5}}\nui: {{}}\n")


RAW = {"code": "en", "html_lang": "en", "og_locale": "en_GB", "url_prefix": "/en",
       "months": ENGLISH_MONTHS, "plural_rule": "english", "money": ENGLISH_MONEY, "ui": {}}


def make_locale(ui):
    return Locale(code="xx", html_lang="xx", og_locale="xx_XX", url_prefix="", ui=ui,
                  money=MoneyFormat(False, NBSP, 5))


def test_t_unknown_key_raises():
    with pytest.raises(KeyError, match="nav.nope"):
        load_locale("ru").t("nav.nope")


def test_t_missing_param_names_the_file_and_the_key():
    with pytest.raises(KeyError, match=r"locales/xx\.yml ui price\.from.*price"):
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


def parse_with(**changes):
    return parse_locale({**RAW, **changes}, "en.yml")


@pytest.mark.parametrize("content", [None, ["code: en"], "code: en"])
def test_parse_locale_content_must_be_a_mapping(content):
    with pytest.raises(ValueError, match="^en.yml: содержимое файла должно быть словарём"):
        parse_locale(content, "en.yml")


def test_load_locale_empty_file_names_the_file(tmp_path):
    (tmp_path / "en.yml").write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="^en.yml: содержимое файла должно быть словарём"):
        load_locale("en", tmp_path)


@pytest.mark.parametrize("ui", [None, [], "Home", ["nav"]])
def test_parse_locale_ui_must_be_a_mapping(ui):
    with pytest.raises(ValueError, match="^en.yml: ui должен быть словарём"):
        parse_with(ui=ui)


@pytest.mark.parametrize("name", ["site", "slugs"])
@pytest.mark.parametrize("value", [["tagline"], "Salon", 5])
def test_parse_locale_site_and_slugs_must_be_mapping_or_empty(name, value):
    with pytest.raises(ValueError, match=f"^en.yml: {name} должен быть словарём"):
        parse_with(**{name: value})


@pytest.mark.parametrize("name", ["site", "slugs"])
@pytest.mark.parametrize("value", [None, [], ""])
def test_parse_locale_site_and_slugs_may_be_empty(name, value):
    assert getattr(parse_with(**{name: value}), name) == {}


@pytest.mark.parametrize("slugs", [{"massazh": 5}, {"massazh": None}, {5: "massage"}])
def test_parse_locale_slugs_are_strings_to_strings(slugs):
    with pytest.raises(ValueError, match="^en.yml: slugs.*строка"):
        parse_with(slugs=slugs)


@pytest.mark.parametrize("months", [
    ", ".join(ENGLISH_MONTHS), [], ENGLISH_MONTHS[:11], ENGLISH_MONTHS + ["Extra"],
    [*ENGLISH_MONTHS[:11], ""], [*ENGLISH_MONTHS[:11], "  "], [*ENGLISH_MONTHS[:11], 12]])
def test_parse_locale_months_are_twelve_non_empty_strings(months):
    with pytest.raises(ValueError, match="^en.yml: months должен быть списком из 12"):
        parse_with(months=months)


def test_parse_locale_unknown_plural_rule_names_the_file():
    with pytest.raises(ValueError, match="^en.yml: plural_rule 'klingon'.*english"):
        parse_with(plural_rule="klingon")


@pytest.mark.parametrize("prefix", ["en", "/En", "/en/us", "/1en", "/-en", "/en_us", "/en us", 5])
def test_parse_locale_url_prefix_must_be_empty_or_slash_and_lowercase_word(prefix):
    with pytest.raises(ValueError, match="^en.yml: url_prefix"):
        parse_with(url_prefix=prefix)


@pytest.mark.parametrize("prefix, expected", [
    ("", ""), ("/", ""), ("/en", "/en"), ("/en/", "/en"), ("/en-gb", "/en-gb"), ("/e2", "/e2")])
def test_parse_locale_url_prefix_is_normalised(prefix, expected):
    assert parse_with(url_prefix=prefix).url_prefix == expected


def test_parse_locale_without_money_names_the_file_and_the_field():
    raw = {key: value for key, value in RAW.items() if key != "money"}
    with pytest.raises(ValueError, match=r"^en\.yml: нет обязательных ключей \['money'\]"):
        parse_locale(raw, "en.yml")


@pytest.mark.parametrize("money, field", [
    ({"sign_first": "yes", "group_separator": ",", "group_from_digits": 4}, "money.sign_first"),
    ({"sign_first": True, "group_separator": "", "group_from_digits": 4}, "money.group_separator"),
    ({"sign_first": True, "group_separator": "1", "group_from_digits": 4}, "money.group_separator"),
    ({"sign_first": True, "group_separator": 5, "group_from_digits": 4}, "money.group_separator"),
    ({"sign_first": True, "group_separator": ",", "group_from_digits": 1}, "money.group_from_digits"),
    ({"sign_first": True, "group_separator": ",", "group_from_digits": True}, "money.group_from_digits"),
    ({"sign_first": True, "group_separator": ",", "group_from_digits": "4"}, "money.group_from_digits"),
])
def test_parse_locale_money_with_a_crooked_field_names_the_file_and_the_field(money, field):
    with pytest.raises(ValueError, match=rf"^en\.yml: {field}"):
        parse_with(money=money)


@pytest.mark.parametrize("money", [
    None, [], {"sign_first": True, "group_separator": ","},
    {"sign_first": True, "group_separator": ",", "group_from_digits": 4, "extra": 1}])
def test_parse_locale_money_must_be_exactly_the_three_fields(money):
    with pytest.raises(ValueError, match=r"^en\.yml: money"):
        parse_with(money=money)


def test_ru_locale_money_is_the_russian_record_of_an_amount():
    assert load_locale("ru").money == MoneyFormat(False, NBSP, 5)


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


def test_merge_dicts_result_shares_no_nested_data_with_the_base():
    """Правка результата (накладка, шаблон) не должна менять site.yml, общий для языков."""
    base = {"business": {"hours": ["пн", "вт"]}, "tagline": "Слоган"}
    merged = _merge_dicts(base, {"tagline": "Tagline"}, "")
    merged["business"]["hours"].append("ср")
    merged["business"]["city"] = "Samui"
    assert base == {"business": {"hours": ["пн", "вт"]}, "tagline": "Слоган"}


def test_localized_site_errors_name_the_locale_file():
    locale = parse_locale({**RAW, "site": {"og_image": None}}, "en.yml")
    with pytest.raises(ValueError, match=r"locales/en\.yml site\.og_image"):
        localized_site({"og_image": {"default_alt": "Альт"}}, locale)


def test_site_strings_are_the_six_groups_of_the_real_site():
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


def untranslatable(site):
    """Проблемы блока site файла языка, кроме отсутствующих переводов."""
    problems = site_problems(build.load().site, parse_with(site=site))
    return [problem for problem in problems if "нет перевода" not in problem]


def test_site_problems_empty_site_root_is_not_a_problem():
    assert untranslatable({}) == []


@pytest.mark.parametrize("path, site", [
    ("business.currency", {"business": {"currency": "USD"}}),
    ("contacts.whatsapp_url", {"contacts": {"whatsapp_url": "https://wa.me/1"}}),
    ("business.telephone", {"business": {"telephone": "+1 555"}}),
    ("locations[0].current", {"locations": [{"current": False}, {"city": "Da Nang"}]}),
    ("business.same_as", {"business": {"same_as": []}}),
    ("contacts", {"contacts": {}}),
])
def test_site_problems_untranslatable_field_is_one_problem(path, site):
    assert untranslatable(site) == [
        f"site {path}: поле не переводится — значение берётся из site.yml"]


@pytest.mark.parametrize("site", [
    {"locations": [{"city": "Koh Samui"}, {"url": "https://vn.neva.beauty/en/"}]},
    {"og_image": {"default": "/assets/img/og-cover-en.jpg"}},
    {"business": {"image": "/assets/img/og-cover-en.jpg"}},
    {"tagline": "Salon", "locations": [{"city": "Samui"}, {"country": "Vietnam"}],
     "og_image": {"default_alt": "Alt"}},
])
def test_site_problems_language_links_and_translatable_strings_are_allowed(site):
    assert untranslatable(site) == []


def test_site_language_links_are_the_salon_site_the_preview_card_and_the_business_image():
    assert SITE_LANGUAGE_LINKS == ("locations[].url", "og_image.default", "business.image")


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


def ui_problems_of(main, **changes):
    return ui_problems(main, replace(main, code="en", ui={**main.ui, **changes}))


POSITION_FORMS = ("count.position.one", "count.position.few", "count.position.many")


def english_of(main, drop=(), **changes):
    """Перевод по правилу english: русские строки без форм из drop, с заменами changes."""
    ui = {key: text for key, text in {**main.ui, **changes}.items() if key not in drop}
    return replace(main, code="en", plural_rule="english", ui=ui)


def test_ui_problems_english_gives_one_and_many_without_few():
    main = load_locale("ru")
    assert ui_problems(main, english_of(main, drop=["count.position.few"])) == []


def test_ui_problems_english_with_few_is_an_extra_key_of_the_rule():
    main = load_locale("ru")
    assert ui_problems(main, english_of(main)) == [
        "ui count.position.few: лишний ключ — у правила english формы few нет"]


def test_ui_problems_english_without_many_is_a_missing_translation():
    main = load_locale("ru")
    other = english_of(main, drop=["count.position.few", "count.position.many"])
    assert ui_problems(main, other) == ["ui count.position.many: нет перевода"]


def test_ui_problems_english_many_without_count_loses_the_param():
    main = load_locale("ru")
    other = english_of(main, drop=["count.position.few"], **{"count.position.many": "items"})
    assert ui_problems(main, other) == ["ui count.position.many: потерян параметр {count}"]


def test_ui_problems_russian_without_few_is_a_missing_translation():
    main = load_locale("ru")
    other = replace(main, code="en", ui={k: v for k, v in main.ui.items()
                                         if k != "count.position.few"})
    assert ui_problems(main, other) == ["ui count.position.few: нет перевода"]


def test_ui_problems_unknown_form_of_a_plural_stem_is_not_in_the_main_language():
    main = load_locale("ru")
    other = english_of(main, drop=["count.position.few"], **{"count.position.zero": "none"})
    assert ui_problems(main, other) == ["ui count.position.zero: лишний ключ — в основном языке его нет"]


@pytest.mark.parametrize("lone_form", ["one", "many"])
def test_ui_problems_lone_form_key_is_an_ordinary_key_not_a_plural_stem(lone_form):
    main = load_locale("ru")
    key = f"booking.{lone_form}"
    main = replace(main, ui={**main.ui, key: "Booking"})
    other = english_of(main, drop=["count.position.few"])
    assert ui_problems(main, other) == []
    assert ui_problems(main, replace(other, ui={k: v for k, v in other.ui.items() if k != key})) == [
        f"ui {key}: нет перевода"]


def test_ui_problems_form_missing_in_main_is_compared_with_the_many_form():
    main = replace(load_locale("ru"), plural_rule="english", ui={
        "count.position.one": "{count} item", "count.position.many": "{count} items"})
    other = replace(main, code="ru", plural_rule="east_slavic", ui={
        "count.position.one": "{count} позиция", "count.position.few": "позиции",
        "count.position.many": "{count} позиций"})
    assert ui_problems(main, other) == ["ui count.position.few: потерян параметр {count}"]


def test_ui_problems_form_name_outside_a_plural_stem_is_an_ordinary_key():
    main = load_locale("ru")
    other = english_of(main, drop=["count.position.few"], **{"nav.few": "few"})
    assert ui_problems(main, other) == ["ui nav.few: лишний ключ — в основном языке его нет"]


@pytest.mark.parametrize("empty", ["", "   ", NBSP])
def test_ui_problems_empty_translation_of_non_empty_string(empty):
    assert ui_problems_of(load_locale("ru"), **{"nav.home": empty}) == [
        "ui nav.home: пустой перевод"]


def test_ui_problems_empty_date_placeholder_is_a_problem():
    assert ui_problems_of(load_locale("ru"), **{"date.placeholder": ""}) == [
        "ui date.placeholder: пустой перевод"]


def test_ui_problems_empty_translation_of_empty_string_is_fine():
    main = load_locale("ru")
    main = replace(main, ui={**main.ui, "nav.home": ""})
    assert ui_problems(main, replace(main, code="en")) == []


@pytest.mark.parametrize("text", ["from {price", "from price}", "from {price} {", "{{ {price"])
def test_ui_problems_unbalanced_brace_is_a_problem_not_an_exception(text):
    problems = ui_problems_of(load_locale("ru"), **{"price.from": text})
    assert problems == ["ui price.from: непарная фигурная скобка — "
                        "буквальные { и } пишутся удвоенными"]


def test_ui_problems_extra_param_is_a_problem():
    problems = ui_problems_of(load_locale("ru"), **{"nav.home": "Home {brand}"})
    assert problems == ["ui nav.home: лишний параметр {brand} — в русской строке его нет; "
                        "намеренный — в UI_EXTRA_PARAMS"]


def test_ui_problems_extra_param_listed_for_the_key_is_allowed(monkeypatch):
    monkeypatch.setattr(locales, "UI_EXTRA_PARAMS", {"nav.home": ("brand",)})
    assert ui_problems_of(load_locale("ru"), **{"nav.home": "Home {brand}"}) == []


@pytest.mark.parametrize("allowed", [{"nav.home": ("brand",)}, {"nav.open_menu": ("brand",)}])
def test_ui_problems_other_extra_param_is_a_problem(monkeypatch, allowed):
    """Разрешён только записанный параметр и только для своего ключа."""
    monkeypatch.setattr(locales, "UI_EXTRA_PARAMS", allowed)
    text = "Home {city}" if "nav.home" in allowed else "Home {brand}"
    problems = ui_problems_of(load_locale("ru"), **{"nav.home": text})
    assert len(problems) == 1
    assert problems[0].startswith("ui nav.home: лишний параметр {")


def test_ui_extra_params_keys_exist_in_main_language():
    assert set(locales.UI_EXTRA_PARAMS) <= set(load_locale("ru").ui)


def test_ui_extra_params_are_not_in_the_main_string():
    """Параметр, уже стоящий в русской строке, в списке лишний."""
    main = load_locale("ru")
    redundant = {key: names for key, names in locales.UI_EXTRA_PARAMS.items()
                 if set(names) & locales._params(main.ui[key])}
    assert redundant == {}


@pytest.mark.parametrize("field", ["", "0", "0.title", "[0]"])
def test_ui_problems_positional_field_is_one_problem(field):
    problems = ui_problems_of(load_locale("ru"), **{"nav.home": f"Home {{{field}}}"})
    assert problems == [f"ui nav.home: позиционная подстановка {{{field}}} — "
                        f"допустимы только именованные, как в русской строке"]


@pytest.mark.parametrize("text", ["Home {}", "Home {0}"])
def test_t_positional_field_names_the_file_and_the_key(text):
    with pytest.raises(IndexError, match=r"locales/xx\.yml ui nav\.home: позиционная"):
        make_locale({"nav.home": text}).t("nav.home")


def test_ui_problems_doubled_braces_are_not_params():
    assert ui_problems_of(load_locale("ru"), **{"nav.home": "Home {{brand}}"}) == []


@pytest.mark.parametrize("field", ["price!r", "price:d", "price!s:>10", "price:{width}"])
def test_ui_problems_conversion_or_format_spec_is_one_problem(field):
    problems = ui_problems_of(load_locale("ru"), **{"price.from": f"from {{{field}}}"})
    assert problems == [f"ui price.from: подстановка {{{field}}} с преобразованием или "
                        f"форматом — допустимы только простые именованные, как в русской строке"]


@pytest.mark.parametrize("text", ["от {price:d}", "от {price!x}", "от {price"])
def test_t_malformed_field_names_the_file_and_the_key(text):
    with pytest.raises(ValueError, match=r"locales/xx\.yml ui price\.from: строка не подставляется"):
        make_locale({"price.from": text}).t("price.from", price="฿400")


def test_pseudo_english_has_one_and_many_and_passes_ui_problems():
    main = load_locale("ru")
    raw = pseudo_locale_file("en", "en", "en_GB", build.load().site)
    english = parse_locale(raw, "en.yml")
    forms_given = sorted(key for key in english.ui if key.startswith("count.position."))
    assert forms_given == ["count.position.many", "count.position.one"]
    assert ui_problems(main, english) == []
