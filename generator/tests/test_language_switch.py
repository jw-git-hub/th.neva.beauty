"""Переключатель языка: ссылки на пару страницы собираются из таблицы маршрутов."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build
import taxonomy
from bs4 import BeautifulSoup

from language_switch import is_multilingual, language_links
from locales import load_locale
from routes import HOME, NOT_FOUND, PRIVACY, SHOP, Routes
from test_build import make_config

BASE_URL = "https://th.neva.beauty"
RU, EN = load_locale("ru"), load_locale("en")
PAGE_IDS = taxonomy.page_ids(build.load().content)
PAGE = "massazh"
PAIR_LINKS = ".lang-pill, .lang-line a"


def routes_of(*locales, base_path=""):
    return Routes(list(locales), PAGE_IDS, BASE_URL, "ru", base_path)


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


def page_soup(built, locale, page_id=PAGE):
    path = built.out / built.routes.out_file(locale, page_id)
    return BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")


@pytest.mark.parametrize("page_index, target_index", [(0, 1), (1, 0)])
def test_page_has_the_pill_of_the_other_language_in_header_and_drawer(
        built, page_index, target_index):
    target = built.locales[target_index]
    soup = page_soup(built, built.locales[page_index])
    assert len(soup.select(".lang-pill")) == 2
    pills = soup.select(".site-header .lang-pill") + soup.select(".drawer__home-row .lang-pill")
    assert len(pills) == 2
    for pill in pills:
        assert pill.attrs == {
            "class": ["lang-pill"], "href": built.routes.href(target, PAGE),
            "hreflang": target.html_lang, "lang": target.html_lang,
            "aria-label": target.t("language.switch_label")}
        assert pill.get_text() == target.t("language.short")


def test_home_row_leads_the_drawer_menu(built):
    russian = built.locales[0]
    row = page_soup(built, russian).select_one(".drawer__nav").find(recursive=False)
    assert (row.name, row["class"], row["style"]) == ("div", ["drawer__home-row"], "--i:1")
    link, pill = row.find_all("a", recursive=False)
    assert link["class"] == ["drawer__link"]
    assert link["href"] == built.routes.href(russian, HOME)
    assert pill["class"] == ["lang-pill"]


def test_footer_line_marks_the_current_language_without_a_link(built):
    russian, english = built.locales
    soup = page_soup(built, russian)
    lines = soup.select(".site-footer__bottom p.lang-line.site-footer__langs")
    assert len(lines) == 1
    current = lines[0].select_one(".lang-line__current")
    assert (current["lang"], current["aria-current"], current.get_text()) == (
        "ru", "true", russian.t("language.name"))
    (link,) = lines[0].find_all("a")
    assert (link["hreflang"], link["lang"], link["href"], link.get_text()) == (
        "en", "en", built.routes.href(english, PAGE), english.t("language.name"))
    assert lines[0].select_one('[aria-hidden="true"]').get_text().strip() == "·"


@pytest.mark.parametrize("page_id", [HOME, SHOP, PRIVACY, NOT_FOUND, *PAGE_IDS])
def test_switch_links_lead_to_built_pages(built, page_id):
    for index, locale in enumerate(built.locales):
        other = built.locales[1 - index]
        links = page_soup(built, locale, page_id).select(PAIR_LINKS)
        assert links
        assert {link["href"] for link in links} == {built.routes.href(other, page_id)}
        assert (built.out / built.routes.out_file(other, page_id)).exists()


def test_switch_has_no_language_memory(built):
    for locale in built.locales:
        assert not page_soup(built, locale, HOME).select("[data-lang]")


def test_one_language_build_has_no_switch(tmp_path):
    cfg = make_config(tmp_path, locale_codes=("ru",))
    build.build_site(cfg)
    markers = ("lang-pill", "lang-line", "drawer__home-row")
    for page in cfg.out_dir.rglob("*.html"):
        html = page.read_text(encoding="utf-8")
        assert not [marker for marker in markers if marker in html], page
