"""Накладка перевода на мастер: проблемы с путями и сверка списков полей с настоящими файлами.

Список переводимых полей — решение о том, что видит посетитель на языке. Поле мастера,
которое видно на странице, но не попало ни в список переводимых, ни в список «из мастера
без перевода», роняет тест: такая находка не должна пройти молча.
"""
import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build
import overlay
from overlay import CONTENT_FIELDS, PRODUCT_FIELDS, merge_translation
from tests.pseudo_translation import pseudo_overlay

MASTER = {
    "home": {"seo_title": "Главная", "hero_title_lines": ["Красота", "на Самуи"],
             "faq": [{"q": "Вопрос?", "a": "Ответ."}],
             "popular": [{"slug": "massazh", "label": "Массаж", "name": "Массаж тела"}]},
    "services": {"massazh": {"title": "Массаж", "hero_image": "massazh", "related": ["smas"]}},
}
FULL = {
    "home": {"seo_title": "Home", "hero_title_lines": ["Beauty on Samui"],
             "faq": [{"q": "Question?", "a": "Answer."}], "popular": [{"label": "Massage"}]},
    "services": {"massazh": {"title": "Massage"}},
}

# Поля мастера, которые не переводятся, и причина. Строковые ключи файлов, которых нет ни
# здесь, ни в списках переводимых полей, — находка (test_every_string_key_is_decided).
CONTENT_MASTER_ONLY = {
    "slug": "идентификатор страницы и часть адреса",
    "icon": "имя файла иконки",
    "image": "имя файла картинки",
    "hero_image": "имя файла картинки",
    "related": "список идентификаторов услуг",
    "services": "список идентификаторов услуг",
    "name": "popular[].name — ключ позиции прайса: цена ищется по нему, а на карточке стоит "
            "название позиции из прайса языка (build.bind_prices, item_name)",
    "category": "taxonomy.enrich_categories перезаписывает его переведённым названием раздела",
}
PRODUCT_MASTER_ONLY = {
    "slug": "идентификатор бренда, якорь на странице",
    "icon": "имя файла иконки",
    "image": "имя файла картинки",
    "services": "список идентификаторов услуг",
    "name": "название бренда — торговая марка",
    "volume": "объём в ml и g, латиница",
    "price": "цена в батах: число и знак валюты",
    "source": "адрес фото у производителя",
}


def problems_of(overlay_data, fields=CONTENT_FIELDS, master=MASTER):
    return merge_translation(master, overlay_data, fields)[1]


def test_full_translation_merges():
    merged, problems = merge_translation(MASTER, FULL, CONTENT_FIELDS)
    assert problems == []
    assert merged["home"]["faq"][0]["q"] == "Question?"
    assert merged["home"]["popular"][0]["name"] == "Массаж тела"
    assert merged["services"]["massazh"]["related"] == ["smas"]


def test_hero_lines_may_split_differently():
    merged, _ = merge_translation(MASTER, FULL, CONTENT_FIELDS)
    assert merged["home"]["hero_title_lines"] == ["Beauty on Samui"]


def test_master_is_not_mutated():
    snapshot = copy.deepcopy(MASTER)
    merge_translation(MASTER, FULL, CONTENT_FIELDS)
    assert MASTER == snapshot


def test_missing_field_is_named_with_its_path():
    partial = copy.deepcopy(FULL)
    del partial["home"]["faq"][0]["a"]
    assert problems_of(partial) == ["home.faq[0].a: нет перевода"]


def test_missing_subtree_names_every_field():
    partial = copy.deepcopy(FULL)
    del partial["services"]
    assert problems_of(partial) == ["services.massazh.title: нет перевода"]


def test_extra_key_is_error():
    extra = copy.deepcopy(FULL)
    extra["home"]["subtitle"] = "Extra"
    assert "home.subtitle: лишний ключ — в мастере его нет" in problems_of(extra)


def test_untranslatable_field_is_error():
    wrong = copy.deepcopy(FULL)
    wrong["home"]["popular"][0]["name"] = "Body massage"
    assert ("home.popular[0].name: поле не переводится, в переводе его быть не должно"
            in problems_of(wrong))


def test_list_of_other_length_gives_one_problem_with_path():
    short = copy.deepcopy(FULL)
    short["home"]["faq"] = []
    assert problems_of(short) == ["home.faq: в мастере 1 элементов, в переводе 0"]


def test_empty_translation_of_a_text_is_error():
    empty = copy.deepcopy(FULL)
    empty["home"]["seo_title"] = ""
    assert problems_of(empty) == ["home.seo_title: перевод должен быть непустой строкой"]


def test_empty_master_string_allows_empty_translation():
    """booking_rule витрины пуст в мастере: пустой перевод — не проблема."""
    master = {"page": {"booking_rule": "", "h1": "Косметика"}}
    assert problems_of({"page": {"booking_rule": "", "h1": "Cosmetics"}}, PRODUCT_FIELDS, master) == []


def test_empty_master_string_does_not_need_the_key():
    """Правило записи витрины снято намеренно: ключа в переводе может не быть."""
    master = {"page": {"booking_rule": "", "h1": "Косметика"}}
    merged, problems = merge_translation(master, {"page": {"h1": "Cosmetics"}}, PRODUCT_FIELDS)
    assert problems == []
    assert merged["page"]["booking_rule"] == ""


def test_text_in_place_of_an_empty_master_string_is_error():
    master = {"page": {"booking_rule": "", "h1": "Косметика"}}
    wrong = {"page": {"booking_rule": "Cancel a day ahead", "h1": "Cosmetics"}}
    assert problems_of(wrong, PRODUCT_FIELDS, master) == [
        "page.booking_rule: в мастере пусто — перевод тоже пустой"]


def test_empty_master_list_does_not_need_the_key_and_takes_no_text():
    master = {"page": {"hero_title_lines": [], "h1": "Косметика"}}
    assert problems_of({"page": {"h1": "Cosmetics"}}, CONTENT_FIELDS, master) == []
    wrong = {"page": {"hero_title_lines": ["Beauty"], "h1": "Cosmetics"}}
    assert problems_of(wrong, CONTENT_FIELDS, master) == [
        "page.hero_title_lines: в мастере пусто — перевод тоже пустой"]


@pytest.mark.parametrize("field, empty, fields", [
    ("booking_rule", "", PRODUCT_FIELDS), ("hero_title_lines", [], CONTENT_FIELDS)])
def test_null_in_place_of_an_empty_master_leaf_is_fine(field, empty, fields):
    """Ключ без значения в YAML (`booking_rule:`) — тоже пустой лист, не текст."""
    master = {"page": {field: empty, "h1": "Косметика"}}
    merged, problems = merge_translation(master, {"page": {field: None, "h1": "Cosmetics"}}, fields)
    assert problems == []
    assert merged["page"][field] == empty


PRODUCT_MASTER = {"brands": [{"name": "Davines", "heading": "Марка", "products": [
    {"title": "LOVE CURL Shampoo", "kind": "Шампунь"}]}],
    "page": {"steps": [{"title": "Напишите"}]}}


def product_overlay(title=None, step_title="Write"):
    product = {"kind": "Shampoo"} | ({"title": title} if title else {})
    step = {"title": step_title} if step_title else {}
    return {"brands": [{"heading": "Brand", "products": [product]}], "page": {"steps": [step]}}


def test_official_product_title_is_kept_from_the_master():
    merged, problems = merge_translation(PRODUCT_MASTER, product_overlay(), PRODUCT_FIELDS)
    assert problems == []
    assert merged["brands"][0]["products"][0]["title"] == "LOVE CURL Shampoo"


def test_changed_product_title_is_error_with_its_path():
    assert problems_of(product_overlay("LOVE CURL Shampoo EN"), PRODUCT_FIELDS,
                       PRODUCT_MASTER) == [
        "brands[0].products[0].title: поле не переводится, в переводе его быть не должно"]


def test_title_of_another_place_is_still_translated():
    assert problems_of(product_overlay(step_title=None), PRODUCT_FIELDS, PRODUCT_MASTER) == [
        "page.steps[0].title: нет перевода"]


def test_master_only_path_ignores_list_numbers():
    assert overlay.is_master_only("brands[3].products[11].title")
    assert not overlay.is_master_only("page.steps[0].title")


def test_root_of_the_overlay_that_is_not_a_dictionary_names_the_file():
    problems = merge_translation(MASTER, ["not", "a", "dictionary"], CONTENT_FIELDS,
                                 source="en/content.yml")[1]
    assert problems[0] == "en/content.yml: в переводе должен быть словарь"
    assert not any(problem.startswith(":") for problem in problems)


def test_fields_decide_what_is_translated():
    """Одно и то же поле в одном файле переводится, в другом — нет."""
    master = {"page": {"kind": "Шампунь"}}
    assert problems_of({"page": {"kind": "Shampoo"}}, PRODUCT_FIELDS, master) == []
    assert problems_of({"page": {"kind": "Shampoo"}}, CONTENT_FIELDS, master) == [
        "page.kind: поле не переводится, в переводе его быть не должно"]


def is_text_value(value):
    return isinstance(value, str) or (
        isinstance(value, list) and bool(value) and all(isinstance(item, str) for item in value))


def string_keys(node):
    """Ключи мастера, под которыми лежит строка или список строк (числа — не тексты)."""
    found = set()
    for key, value in (node.items() if isinstance(node, dict) else enumerate(node)):
        if is_text_value(value):
            found.add(key)
        elif isinstance(value, (dict, list)):
            found |= string_keys(value)
    return found


@pytest.mark.parametrize("name, master_index, fields, master_only", [
    ("content.yml", 1, CONTENT_FIELDS, CONTENT_MASTER_ONLY),
    ("products.yml", 3, PRODUCT_FIELDS, PRODUCT_MASTER_ONLY)])
def test_every_string_key_is_decided(name, master_index, fields, master_only):
    undecided = string_keys(build.load()[master_index]) - set(fields) - set(master_only)
    assert undecided == set(), f"{name}: поле нужно отнести к переводимым или к «из мастера»"


@pytest.mark.parametrize("master_index, fields, master_only", [
    (1, CONTENT_FIELDS, CONTENT_MASTER_ONLY), (3, PRODUCT_FIELDS, PRODUCT_MASTER_ONLY)])
def test_master_only_fields_exist_and_do_not_overlap_translatable(master_index, fields,
                                                                  master_only):
    assert set(master_only) <= string_keys(build.load()[master_index])
    assert not set(master_only) & set(fields)


@pytest.mark.parametrize("master_index, fields", [(1, CONTENT_FIELDS), (3, PRODUCT_FIELDS)])
def test_every_translatable_field_exists_in_the_master(master_index, fields):
    """Поле в списке, которого нет в мастере, — мёртвая запись."""
    assert set(fields) <= string_keys(build.load()[master_index])


def test_real_masters_merge_with_pseudo_overlay():
    data = build.load()
    for master, fields in ((data.content, CONTENT_FIELDS), (data.products, PRODUCT_FIELDS)):
        merged, problems = merge_translation(master, pseudo_overlay(master, fields), fields)
        assert problems == []
        assert merged != master


def test_real_product_titles_and_empty_booking_rule_need_no_translation():
    products = build.load().products
    problems = merge_translation(products, pseudo_overlay(products, PRODUCT_FIELDS),
                                 PRODUCT_FIELDS)[1]
    titles = [product["title"] for brand in products["brands"] for product in brand["products"]]
    assert problems == [] and len(titles) == 24
    gaps = merge_translation(products, {}, PRODUCT_FIELDS)[1]
    assert not [gap for gap in gaps if ".title:" in gap and "products[" in gap]
    assert "page.booking_rule: нет перевода" not in gaps


def test_real_masters_list_every_gap_for_empty_overlay():
    data = build.load()
    problems = merge_translation(data.content, {}, CONTENT_FIELDS)[1]
    assert problems and all(problem.endswith("нет перевода") for problem in problems)


def test_container_is_a_dictionary_or_a_non_empty_list_of_dictionaries():
    assert overlay.is_container({"a": 1}) and overlay.is_container([{"a": 1}])
    assert not any(map(overlay.is_container, ([], ["a"], "a", 5, [{"a": 1}, "b"])))


TABLE_MASTER = {"compare": {"columns": ["Что делает", "Когда выбирают"],
                            "rows": [{"slug": "a", "cells": ["Раз", "Два"]}]}}


def table_overlay(columns, cells):
    return {"compare": {"columns": columns, "rows": [{"cells": cells}]}}


def test_table_cells_of_other_length_are_a_problem_with_the_path():
    for cells in (["One"], ["One", "Two", "Three"]):
        assert problems_of(table_overlay(["Does", "Chosen when"], cells), master=TABLE_MASTER) == [
            f"compare.rows[0].cells: в мастере 2 элементов, в переводе {len(cells)}"]


def test_table_columns_of_other_length_are_a_problem_with_the_path():
    assert problems_of(table_overlay(["Does"], ["One", "Two"]), master=TABLE_MASTER) == [
        "compare.columns: в мастере 2 элементов, в переводе 1"]


def test_table_of_the_same_length_passes():
    assert problems_of(table_overlay(["Does", "When"], ["One", "Two"]), master=TABLE_MASTER) == []


def test_only_hero_lines_may_change_length():
    assert overlay.FREE_LENGTH_FIELDS == ("hero_title_lines",)


def test_source_strings_gives_paths_like_the_overlay_problems():
    assert overlay.source_strings(MASTER, CONTENT_FIELDS) == {
        "home.seo_title": "Главная", "home.hero_title_lines": "Красота\nна Самуи",
        "home.faq[0].q": "Вопрос?", "home.faq[0].a": "Ответ.",
        "home.popular[0].label": "Массаж", "services.massazh.title": "Массаж"}


def test_source_strings_takes_the_fields_of_the_master():
    master = {"page": {"kind": "Шампунь", "h1": "Косметика"}}
    assert overlay.source_strings(master, ("h1",)) == {"page.h1": "Косметика"}
    assert overlay.source_strings(master, ("kind", "h1")) == {
        "page.kind": "Шампунь", "page.h1": "Косметика"}


def test_source_strings_leave_out_what_the_master_decides_and_empty_leaves():
    master = {"page": {"booking_rule": "", "h1": "Косметика"},
              "brands": [{"products": [{"title": "LOVE CURL Shampoo", "kind": "Шампунь"}]}],
              "steps": [{"title": "Напишите"}]}
    assert overlay.source_strings(master, PRODUCT_FIELDS) == {
        "page.h1": "Косметика", "brands[0].products[0].kind": "Шампунь",
        "steps[0].title": "Напишите"}


def test_source_strings_have_a_text_where_the_overlay_has_a_problem():
    """Путь строки из source_strings — тот же, каким называет проблему merge_translation."""
    paths = set(overlay.source_strings(MASTER, CONTENT_FIELDS))
    empty_problems = problems_of({})
    assert {problem.partition(":")[0] for problem in empty_problems} <= paths


@pytest.mark.parametrize("master_index, fields", [(1, CONTENT_FIELDS), (3, PRODUCT_FIELDS)])
def test_real_source_strings_are_exactly_the_gaps_of_an_empty_overlay(master_index, fields):
    master = build.load()[master_index]
    gaps = {problem.partition(":")[0] for problem in merge_translation(master, {}, fields)[1]}
    assert set(overlay.source_strings(master, fields)) == gaps
