"""Переключатель языка: ссылки на пару страницы собираются из таблицы маршрутов."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build
import taxonomy
from language_switch import is_multilingual, language_links
from locales import load_locale
from routes import HOME, NOT_FOUND, PRIVACY, SHOP, Routes

BASE_URL = "https://th.neva.beauty"
RU, EN = load_locale("ru"), load_locale("en")


def routes_of(*locales, base_path=""):
    return Routes(list(locales), taxonomy.page_ids(build.load().content),
                  BASE_URL, "ru", base_path)


def test_service_page_links_in_site_order():
    russian, english = language_links(routes_of(RU, EN), RU, "massazh")
    assert (russian.code, russian.href, russian.is_current) == ("ru", "/massazh/", True)
    assert (english.code, english.html_lang, english.href,
            english.is_current) == ("en", "en", "/en/massage/", False)


def test_labels_come_from_the_target_language():
    russian, english = language_links(routes_of(RU, EN), RU, HOME)
    assert (english.short, english.name, english.label) == (
        "EN", "English", "EN — English version")
    assert english.href == "/en/"
    assert (russian.short, russian.name, russian.label) == (
        "RU", "Русский", "RU — русская версия")


@pytest.mark.parametrize("page_id, russian_href, english_href", [
    (HOME, "/", "/en/"),
    (SHOP, "/kosmetika/", "/en/shop/"),
    (PRIVACY, "/privacy/", "/en/privacy/"),
    (NOT_FOUND, "/404.html", "/en/404.html"),
    ("korrekciya-figury", "/korrekciya-figury/", "/en/body-contouring/"),
])
def test_every_kind_of_page_links_its_pair(page_id, russian_href, english_href):
    links = language_links(routes_of(RU, EN), EN, page_id)
    assert [link.href for link in links] == [russian_href, english_href]


def test_base_path_is_prefixed():
    links = language_links(routes_of(RU, EN, base_path="/th.neva.beauty"), RU, HOME)
    assert [link.href for link in links] == ["/th.neva.beauty/", "/th.neva.beauty/en/"]


def test_one_language_site_has_no_switch():
    assert language_links(routes_of(RU), RU, "massazh") == []


@pytest.mark.parametrize("language_count, expected", [(1, False), (2, True), (3, True)])
def test_site_is_multilingual_from_two_languages(language_count, expected):
    assert is_multilingual(language_count) is expected


def test_templates_get_the_links_of_their_own_language():
    env = build.make_env(EN, routes_of(RU, EN), build.published_config(build.load().site))
    hrefs = env.from_string(
        "{{ language_links({'id': 'massazh'}) | map(attribute='href') | join(' ') }}")
    current = env.from_string(
        "{{ language_links({'id': 'massazh'}) | selectattr('is_current')"
        " | map(attribute='code') | join }}")
    assert hrefs.render() == "/massazh/ /en/massage/"
    assert current.render() == "en"
