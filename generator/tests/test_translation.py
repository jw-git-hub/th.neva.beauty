"""Данные языка из мастера и накладки: копии, проблемы по группам, один список ошибок.

Псевдоанглийский пишется во временный каталог языков: настоящих файлов английского
в generator/data/locales/ нет.
"""
import copy
import sys
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build
import translation
import translation_status
from locales import PRIVACY_FILE, load_locale
from tests.pseudo_translation import PREFIX, copy_locales, write_pseudo_locale
from translation_problem import Problem

ALL_GROUPS = {"ui", "content", "products", "prices", "site", "privacy"}


@pytest.fixture(scope="module")
def data():
    return build.load()


@pytest.fixture(scope="module")
def main():
    return load_locale("ru")


@pytest.fixture
def directory(tmp_path, data):
    return write_pseudo_locale(copy_locales(tmp_path), data)


@pytest.fixture
def english(directory):
    return load_locale("en", directory)


def problems_of(english, main, data, directory):
    return translation.translation_problems(english, main, data, directory)[1]


def container_ids(node):
    """Адреса в памяти всех словарей и списков дерева, включая вложенные."""
    if isinstance(node, dict):
        children = list(node.values())
    elif isinstance(node, list):
        children = node
    else:
        return set()
    return {id(node)}.union(*map(container_ids, children))


def test_main_language_is_a_deep_copy_of_the_master(data, main):
    language = translation.prepare(main, main, data)
    assert tuple(language) == tuple(data)
    assert type(language) is type(data)
    shared = set().union(*map(container_ids, language)) & set().union(*map(container_ids, data))
    assert shared == set()


def test_main_language_has_no_problems(data, main):
    assert translation.translation_problems(main, main, data)[1] == []


def test_full_pseudo_translation_has_no_problems(english, main, data, directory):
    assert problems_of(english, main, data, directory) == []


def test_prepare_returns_the_translated_data(english, main, data, directory):
    site, content, prices, products = translation.prepare(english, main, data, directory)
    assert content["home"]["seo_title"].startswith(PREFIX)
    assert products["page"]["h1"].startswith(PREFIX)
    assert products["brands"][0]["products"][0]["kind"].startswith(PREFIX)
    assert site["tagline"].startswith(PREFIX)
    assert prices["massazh"][0]["section"].startswith(PREFIX)


def test_prepare_keeps_what_the_master_decides(english, main, data, directory):
    """Идентификаторы, цены и код категории Google остаются мастеровыми."""
    _, content, prices, products = translation.prepare(english, main, data, directory)
    assert list(content["services"]) == list(data.content["services"])
    assert content["home"]["popular"][0]["name"] == data.content["home"]["popular"][0]["name"]
    assert products["brands"][0]["products"][0]["google_category"] == (
        data.products["brands"][0]["products"][0]["google_category"])
    assert [item["price"] for item in prices["massazh"][0]["items"]] == [
        item["price"] for item in data.prices["massazh"][0]["items"]]


def test_prepare_never_mutates_the_loaded_data(english, main, data, directory):
    before = copy.deepcopy(tuple(data))
    translation.prepare(english, main, data, directory)
    assert tuple(data) == before


def test_translation_with_problems_never_mutates_the_loaded_data(data, main, tmp_path):
    english = replace(main, code="en", html_lang="en", url_prefix="/en", ui={}, site={})
    empty = copy_locales(tmp_path)
    before = copy.deepcopy(tuple(data))
    assert problems_of(english, main, data, empty)
    with pytest.raises(ValueError):
        translation.prepare(english, main, data, empty)
    assert tuple(data) == before


def test_prepare_twice_gives_equal_results(english, main, data, directory):
    first = translation.prepare(english, main, data, directory)
    assert translation.prepare(english, main, data, directory) == first


def test_empty_translation_lists_every_gap_by_group(data, main, tmp_path):
    empty = copy_locales(tmp_path)
    english = replace(main, code="en", html_lang="en", url_prefix="/en", ui={}, site={})
    problems = problems_of(english, main, data, empty)
    assert ALL_GROUPS <= {problem.group for problem in problems}
    assert "privacy: нет перевода политики (en/privacy.html.j2)" in problems
    assert "site tagline: нет перевода" in problems
    assert not any("«от" in problem for problem in problems)  # цены с «от» не переводятся


def test_missing_site_strings_are_named(english, main, data, directory):
    english = replace(english, site={})
    problems = problems_of(english, main, data, directory)
    for path in ("tagline", "location", "hours", "booking_rule", "locations[0].city",
                 "locations[1].country", "og_image.default_alt"):
        assert f"site {path}: нет перевода" in problems


def test_site_override_with_a_typo_is_a_line_not_a_traceback(english, main, data, directory):
    english = replace(english, site={**english.site, "taglin": "Typo"})
    problems = problems_of(english, main, data, directory)
    assert any(problem.group == "site" and "taglin" in problem for problem in problems)


def test_missing_ui_key_is_named(english, main, data, directory):
    ui = {key: text for key, text in english.ui.items() if key != "nav.home"}
    assert "ui nav.home: нет перевода" in problems_of(replace(english, ui=ui), main, data, directory)


def test_ui_value_that_is_not_a_string_gives_a_line(english, main, data, directory):
    for value in (5, None):
        problems = problems_of(replace(english, ui={**english.ui, "price.from": value}),
                               main, data, directory)
        assert f"ui price.from: перевод должен быть строкой, а не {type(value).__name__}" in problems


def test_gap_in_content_overlay_is_named_with_its_path(english, main, data, directory):
    path = directory / "en" / "content.yml"
    path.write_text(path.read_text(encoding="utf-8").replace("seo_title:", "seo_titel:", 1),
                    encoding="utf-8")
    problems = problems_of(english, main, data, directory)
    assert "home.seo_title: нет перевода" in problems
    assert "home.seo_titel: лишний ключ — в мастере его нет" in problems


def test_gap_in_products_overlay_is_a_products_problem(english, main, data, directory):
    (directory / "en" / "products.yml").write_text("{}", encoding="utf-8")
    problems = [problem for problem in problems_of(english, main, data, directory)
                if problem.group == "products"]
    assert "page.h1: нет перевода" in problems


def test_overlay_that_is_not_a_dictionary_names_its_file(english, main, data, directory):
    for name, group in (("content.yml", "content"), ("products.yml", "products")):
        (directory / "en" / name).write_text("- just\n- a list\n", encoding="utf-8")
        problems = [problem for problem in problems_of(english, main, data, directory)
                    if problem.group == group]
        assert f"en/{name}: в переводе должен быть словарь" in problems


def test_word_price_without_translation_is_a_prices_problem(english, main, data, directory):
    path = directory / "en" / "prices.yml"
    path.write_text(path.read_text(encoding="utf-8").replace("бесплатно", "кое-что", 1),
                    encoding="utf-8")
    problems = problems_of(english, main, data, directory)
    assert any(problem.group == "prices" and "бесплатно" in problem for problem in problems)


def test_broken_price_mask_is_a_prices_problem_not_a_crash(english, main, data, directory):
    path = directory / "en" / "prices.yml"
    catalog = yaml.safe_load(path.read_text(encoding="utf-8"))
    catalog["prices"]["{0} ฿/минута"] = "{price} ฿/minute"
    path.write_text(yaml.safe_dump(catalog, allow_unicode=True), encoding="utf-8")
    problems = problems_of(english, main, data, directory)
    assert [problem for problem in problems if "допустимы только маски" in problem] == [
        "prices prices «{0} ฿/минута»: допустимы только маски {0}, {1}…"]
    assert all(problem.group == "prices" for problem in problems if "маски" in problem)


def test_prepare_raises_with_the_whole_list(data, main, tmp_path):
    english = replace(main, code="en", html_lang="en", url_prefix="/en", ui={}, site={})
    with pytest.raises(ValueError) as error:
        translation.prepare(english, main, data, copy_locales(tmp_path))
    message = str(error.value)
    assert "home.seo_title: нет перевода" in message
    assert "page.h1: нет перевода" in message
    assert "ui nav.home: нет перевода" in message


def test_group_comes_from_the_problem_not_from_its_text():
    problems = [Problem("ui nav.home: нет перевода", "content"),
                Problem("home.seo_title: нет перевода", "ui")]
    groups = translation_status.grouped(problems)
    assert {group: list(items) for group, items in groups.items()} == {
        "content": [problems[0]], "ui": [problems[1]]}


def test_status_prints_every_group_and_exits_one_for_a_gap(main, tmp_path, capsys):
    empty = copy_locales(tmp_path)
    (empty / "en.yml").write_text(
        (empty / "ru.yml").read_text(encoding="utf-8").replace("code: ru", "code: en")
        .replace("html_lang: ru", "html_lang: en").replace('url_prefix: ""', 'url_prefix: "/en"'),
        encoding="utf-8")
    with pytest.raises(SystemExit) as stop:
        translation_status.main("en", empty)
    assert stop.value.code == 1
    printed = capsys.readouterr().out
    for group in ("content", "products", "prices", "site", "privacy"):
        assert f"## {group}:" in printed


def test_status_is_green_for_a_full_translation(directory, capsys):
    with pytest.raises(SystemExit) as stop:
        translation_status.main("en", directory)
    assert stop.value.code == 0
    assert "Проблем перевода en: 0" in capsys.readouterr().out


def test_privacy_file_name_is_the_one_the_template_includes():
    template = (Path(build.TEMPLATES_DIR) / "privacy.html.j2").read_text(encoding="utf-8")
    assert f"~ '/{PRIVACY_FILE}'" in template


def test_translated_word_prices_keep_the_master_price_and_carry_a_display_text(
        english, main, data, directory):
    _, _, prices, _ = translation.prepare(english, main, data, directory)
    for service_id, sections in data.prices.items():
        for section, translated in zip(sections, prices[service_id]):
            assert [item["price"] for item in translated["items"]] == [
                item["price"] for item in section["items"]]
    words = [item for item in prices["elektroepilyaciya"][0]["items"] if "price_text" in item]
    assert len(words) == 2 and all(item["price_text"].startswith(PREFIX) for item in words)
