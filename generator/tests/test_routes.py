"""Таблица маршрутов: адрес страницы считается из языка и идентификатора, а не склеивается."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from locales import load_locale, parse_locale
from routes import HOME, NOT_FOUND, PRIVACY, SHOP, Routes
from tests.pseudo_translation import ENGLISH_MONEY, ENGLISH_MONTHS

BASE_URL = "https://th.neva.beauty"
SERVICE = "lazernaya-epilyaciya"
PAGE_IDS = [SERVICE, "volosy"]
RU = load_locale("ru")


def make_locale(code, prefix, slugs=None, html_lang=None):
    return parse_locale({"code": code, "html_lang": html_lang or code, "og_locale": code,
                         "url_prefix": prefix, "months": ENGLISH_MONTHS,
                         "plural_rule": "english", "money": ENGLISH_MONEY,
                         "ui": {}, "slugs": slugs or {}}, f"{code}.yml")


def make_routes(locales=(RU,), base_path="", x_default_locale="ru"):
    return Routes(list(locales), PAGE_IDS, BASE_URL, x_default_locale, base_path)


def test_paths():
    routes = make_routes()
    assert routes.path(RU, HOME) == "/"
    assert routes.path(RU, SERVICE) == "/lazernaya-epilyaciya/"
    assert routes.path(RU, SHOP) == "/kosmetika/"
    assert routes.path(RU, PRIVACY) == "/privacy/"
    assert routes.path(RU, NOT_FOUND) == "/404.html"


def test_out_file():
    routes = make_routes()
    assert routes.out_file(RU, HOME) == "index.html"
    assert routes.out_file(RU, SERVICE) == "lazernaya-epilyaciya/index.html"
    assert routes.out_file(RU, NOT_FOUND) == "404.html"


def test_href_has_base_path():
    routes = make_routes(base_path="/th.neva.beauty")
    assert routes.href(RU, SHOP) == "/th.neva.beauty/kosmetika/"
    assert routes.url(RU, SHOP) == "https://th.neva.beauty/kosmetika/"


def test_unknown_page_raises():
    with pytest.raises(ValueError, match="net-takoy"):
        make_routes().path(RU, "net-takoy")


def test_localize_links():
    english = make_locale("en", "/en", {SERVICE: "laser-hair-removal"})
    routes = make_routes([RU, english])
    html = 'см. <a href="/lazernaya-epilyaciya/#ceny">цены</a>'
    assert routes.localize_links(english, html) == \
        'см. <a href="/en/laser-hair-removal/#ceny">цены</a>'
    assert routes.localize_links(RU, html) == html


def test_localize_links_adds_base_path():
    routes = make_routes(base_path="/th.neva.beauty")
    assert routes.localize_links(RU, '<a href="/volosy/">Волосы</a>') == \
        '<a href="/th.neva.beauty/volosy/">Волосы</a>'


def test_localize_links_keeps_external_and_protocol_relative_links():
    html = '<a href="https://wa.me/1">a</a> <a href="//cdn.example/x">b</a>'
    assert make_routes().localize_links(RU, html) == html


def test_localize_links_rejects_single_quotes():
    with pytest.raises(ValueError, match="одинарных кавычках"):
        make_routes().localize_links(RU, "<a href='/volosy/'>Волосы</a>")


def test_localize_links_rejects_home_by_path():
    with pytest.raises(ValueError, match="home"):
        make_routes().localize_links(RU, '<a href="/home/">Главная</a>')


def test_localize_links_rejects_unknown_id():
    with pytest.raises(ValueError, match="net-takoy"):
        make_routes().localize_links(RU, '<a href="/net-takoy/">?</a>')


def test_alternates_single_locale():
    routes = make_routes()
    assert routes.alternates(SERVICE) == {"ru": "https://th.neva.beauty/lazernaya-epilyaciya/"}
    assert routes.x_default(SERVICE) == routes.alternates(SERVICE)["ru"]


def test_first_locale_must_live_in_root():
    with pytest.raises(ValueError, match="корне"):
        make_routes([make_locale("ru", "/ru")])


def test_unknown_x_default_locale_raises():
    with pytest.raises(ValueError, match="x_default_locale"):
        Routes([RU], PAGE_IDS, BASE_URL, "de")


def test_alternates_are_keyed_by_html_lang_not_by_code():
    en_us = make_locale("en", "/en", {SERVICE: "laser-hair-removal"}, html_lang="en-US")
    assert make_routes([RU, en_us]).alternates(SERVICE) == {
        "ru": "https://th.neva.beauty/lazernaya-epilyaciya/",
        "en-US": "https://th.neva.beauty/en/laser-hair-removal/"}


def test_x_default_points_to_the_configured_language_not_the_first():
    english = make_locale("en", "/en", {SERVICE: "laser-hair-removal"})
    routes = make_routes([RU, english], x_default_locale="en")
    assert routes.x_default(SERVICE) == "https://th.neva.beauty/en/laser-hair-removal/"
    assert make_routes([RU, english]).x_default(SERVICE) == \
        "https://th.neva.beauty/lazernaya-epilyaciya/"


def test_empty_locale_list_is_error():
    with pytest.raises(ValueError, match="языков"):
        make_routes([])


def test_url_prefixes_must_be_unique():
    with pytest.raises(ValueError, match="de.*префикс.*en"):
        make_routes([RU, make_locale("en", "/en"), make_locale("de", "/en")])


def test_slug_of_unknown_page_is_error():
    typo = make_locale("en", "/en", {"lazernaya-epilyacia": "laser"})
    with pytest.raises(ValueError, match="en.*lazernaya-epilyacia"):
        make_routes([RU, typo])


@pytest.mark.parametrize("page_id", [HOME, NOT_FOUND])
def test_slug_of_page_without_own_path_is_error(page_id):
    ignored = make_locale("en", "/en", {page_id: "start"})
    with pytest.raises(ValueError, match=f"en.*{page_id}.*собственного"):
        make_routes([RU, ignored])


@pytest.mark.parametrize("bad", [
    "", "Body", "body shaping", "a/b", "-body", "body-", "body--shaping", "тело"])
def test_slug_must_be_lowercase_latin_digits_and_hyphens(bad):
    malformed = make_locale("en", "/en", {SERVICE: bad})
    with pytest.raises(ValueError, match=f"en.*слаг.*{SERVICE}"):
        make_routes([RU, malformed])


def test_well_formed_slug_passes():
    fine = make_locale("en", "/en", {SERVICE: "laser-2-removal"})
    assert make_routes([RU, fine]).path(fine, SERVICE) == "/en/laser-2-removal/"


def test_slugs_must_be_unique_within_language():
    clash = make_locale("en", "/en", {SERVICE: "hair", "volosy": "hair"})
    with pytest.raises(ValueError, match="en.*hair"):
        make_routes([RU, clash])


def test_slug_equal_to_id_of_another_page_is_error():
    clash = make_locale("en", "/en", {SERVICE: "volosy"})
    with pytest.raises(ValueError, match="en.*volosy"):
        make_routes([RU, clash])


def test_html_lang_must_be_unique():
    with pytest.raises(ValueError, match="html_lang"):
        make_routes([RU, make_locale("en", "/en", html_lang="ru")])


def test_base_path_loses_trailing_slash():
    assert make_routes(base_path="/th.neva.beauty/").href(RU, HOME) == "/th.neva.beauty/"


def test_localize_links_home_link():
    english = make_locale("en", "/en")
    assert make_routes([RU, english]).localize_links(english, '<a href="/">home</a>') == \
        '<a href="/en/">home</a>'


@pytest.mark.parametrize("tail", ["#ceny", "?utm=1", "?utm=1#ceny"])
def test_localize_links_keeps_anchor_and_query(tail):
    english = make_locale("en", "/en", {SERVICE: "laser-hair-removal"})
    html = f'<a href="/lazernaya-epilyaciya/{tail}">x</a>'
    assert make_routes([RU, english]).localize_links(english, html) == \
        f'<a href="/en/laser-hair-removal/{tail}">x</a>'


def test_not_found_redirects_of_main_locale_list_other_locales():
    english = make_locale("en", "/en")
    assert make_routes([RU, english]).not_found_redirects(RU) == \
        [{"prefix": "/en/", "page": "/en/404.html"}]


def test_not_found_redirects_of_other_locale_are_empty():
    english = make_locale("en", "/en")
    assert make_routes([RU, english]).not_found_redirects(english) == []


def test_not_found_redirects_of_single_locale_are_empty():
    assert make_routes().not_found_redirects(RU) == []


def test_not_found_redirects_carry_base_path():
    english = make_locale("en", "/en")
    routes = make_routes([RU, english], base_path="/th.neva.beauty")
    assert routes.not_found_redirects(RU) == \
        [{"prefix": "/th.neva.beauty/en/", "page": "/th.neva.beauty/en/404.html"}]
