"""Карточка превью ссылки на втором языке: разметка из данных языка, режим --card,
адрес файла в данных английского и размер готовой карточки.

Сама отрисовка (qlmanage, macOS) в тестах не запускается: проверяется всё, что ей
предшествует, и готовый файл в опубликованном th.neva.beauty/."""
import sys
from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build
import make_brand_assets
import schema
import translation
from locales import load_locale, localized_site

ENGLISH = "en"
MAIN = "ru"
ENGLISH_CARD = "/assets/img/og-cover-en.jpg"
RUSSIAN_CARD = "/assets/img/og-cover.jpg"
BASE_URL = "https://th.neva.beauty"
PUBLISHED = Path(__file__).resolve().parents[2] / "th.neva.beauty"
SERVICES_SEPARATOR = " · "


@pytest.fixture(scope="module")
def english_data():
    data = build.load()
    return translation.prepare(load_locale(ENGLISH), load_locale(MAIN), data)


@pytest.fixture(scope="module")
def russian_data():
    data = build.load()
    return translation.prepare(load_locale(MAIN), load_locale(MAIN), data)


def test_card_of_english_is_an_english_page_with_the_english_directions(english_data):
    html = make_brand_assets.card_html(english_data.site, english_data.content["categories"],
                                       html_lang="en")
    soup = BeautifulSoup(html, "html.parser")
    titles = [category["title"] for category in english_data.content["categories"]]
    assert soup.html["lang"] == "en"
    assert titles and titles[0] == "Hair"
    assert soup.select_one(".card__services").get_text() == SERVICES_SEPARATOR.join(titles)


def test_card_of_english_keeps_each_direction_in_its_own_unbreakable_span(english_data):
    html = make_brand_assets.card_html(english_data.site, english_data.content["categories"],
                                       html_lang="en")
    soup = BeautifulSoup(html, "html.parser")
    titles = [category["title"] for category in english_data.content["categories"]]
    services = [span.get_text() for span in soup.select(".card__services > .card__service")]
    assert services == titles


def test_card_of_the_main_language_stays_russian_by_default(russian_data):
    html = make_brand_assets.card_html(russian_data.site, russian_data.content["categories"])
    assert BeautifulSoup(html, "html.parser").html["lang"] == "ru"


def test_card_of_the_main_language_keeps_each_direction_unbreakable_too(russian_data):
    html = make_brand_assets.card_html(russian_data.site, russian_data.content["categories"])
    soup = BeautifulSoup(html, "html.parser")
    titles = [category["title"] for category in russian_data.content["categories"]]
    services = [span.get_text() for span in soup.select(".card__services > .card__service")]
    style = soup.style.get_text()
    assert services == titles
    assert ".card__service{white-space:nowrap}" in style
    assert ":lang(" not in style


def test_card_of_the_main_language_is_refused_before_any_rendering(monkeypatch):
    rendered = []
    monkeypatch.setattr(make_brand_assets, "render_page", lambda *args: rendered.append(args))
    with pytest.raises(SystemExit, match="запуск без --card"):
        make_brand_assets.build_card_of_language(MAIN)
    assert rendered == []


def test_card_flag_is_read_from_arguments():
    assert make_brand_assets.parse_args([]).card is None
    assert make_brand_assets.parse_args(["--card", ENGLISH]).card == ENGLISH


def test_english_site_names_its_own_card(english_data):
    site = localized_site(build.load().site, load_locale(ENGLISH))
    assert site["og_image"]["default"] == ENGLISH_CARD
    assert english_data.site["og_image"]["default"] == ENGLISH_CARD


def test_english_card_is_published_in_the_preview_size():
    with Image.open(PUBLISHED / ENGLISH_CARD.lstrip("/")) as card:
        assert card.size == (make_brand_assets.OG_WIDTH, make_brand_assets.OG_HEIGHT)


def business_image(site):
    graph = schema.business_nodes(site, ["ru", "en"])
    return next(node for node in graph if node["@type"] == "BeautySalon")["image"]


def test_business_image_of_english_pages_is_the_english_card(english_data):
    assert business_image(english_data.site) == BASE_URL + ENGLISH_CARD


def test_business_image_of_russian_pages_is_unchanged(russian_data):
    assert business_image(russian_data.site) == BASE_URL + RUSSIAN_CARD
