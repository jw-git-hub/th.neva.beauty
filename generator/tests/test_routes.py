"""Таблица маршрутов: адрес страницы считается из языка и идентификатора, а не склеивается."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from locales import load_locale, parse_locale
from routes import HOME, NOT_FOUND, PRIVACY, SHOP, Routes
from tests.pseudo_translation import ENGLISH_MONTHS

BASE_URL = "https://th.neva.beauty"
SERVICE = "lazernaya-epilyaciya"
PAGE_IDS = [SERVICE, "volosy"]
RU = load_locale("ru")


def make_locale(code, prefix, slugs=None):
    return parse_locale({"code": code, "html_lang": code, "og_locale": code,
                         "url_prefix": prefix, "months": ENGLISH_MONTHS,
                         "plural_rule": "english",
                         "ui": {}, "slugs": slugs or {}}, f"{code}.yml")


def make_routes(locales=(RU,), base_path=""):
    return Routes(list(locales), PAGE_IDS, BASE_URL, "ru", base_path)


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
