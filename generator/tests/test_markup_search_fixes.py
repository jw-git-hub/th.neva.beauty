"""Разметка для поисковиков и видимая крошка витрины (задача 152).

Четыре правила, которые легко потерять правкой шаблона:
- верхняя цена «от» не называется верхней ценой услуги;
- картинка раздела в разметке — та, что видна на странице;
- у записи салона есть логотип и описание на языке страницы;
- последняя видимая крошка витрины называется так же, как в BreadcrumbList.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build
import pricing
import schema
import taxonomy
from routes import HOME, SHOP
from test_english_build import BASE_URL, SERVICE_WITH_OPEN_PRICES, graph_of, node_of, soup_of

CLOSED_TOP_SERVICE = "massazh"
NBSP = "\xa0"


def locale_texts(built, locale):
    return build.prepare_locale_data(built.data, locale, built.routes, built.cfg.locales_dir)


def service_offers(built, locale, page_id):
    return node_of(graph_of(built, locale, page_id), "Service").get("offers", {})


def test_aggregate_names_no_top_price_when_the_top_is_a_from_price():
    sections = [{"section": "A", "items": [{"name": "Короткие", "price": "от 4000 ฿", "desc": ""},
                                           {"name": "Длинные", "price": "от 7000 ฿", "desc": ""}]}]
    aggregate = pricing.price_aggregate(sections, "THB")
    assert aggregate["low"] == 4000 and aggregate["high"] is None


def test_service_node_without_top_price_has_no_high_price():
    node = schema.service_node("Услуга", "Описание", {"@id": "#b"}, "Koh Samui",
                               {"low": 4000, "high": None, "count": 3, "currency": "THB"})
    assert node["offers"]["lowPrice"] == 4000
    assert "highPrice" not in node["offers"]


def test_tokio_inkarami_has_no_high_price_in_both_languages(built):
    for locale in built.locales:
        offers = service_offers(built, locale, SERVICE_WITH_OPEN_PRICES)
        assert offers["lowPrice"] == 4000, locale.code
        assert "highPrice" not in offers, locale.code


def test_closed_top_service_keeps_its_high_price(built):
    for locale in built.locales:
        assert "highPrice" in service_offers(built, locale, CLOSED_TOP_SERVICE), locale.code


def category_pages(built, locale):
    content = locale_texts(built, locale).content
    return [cat["page_id"] for cat in content["categories"] if cat["is_page"]]


def test_category_image_in_markup_is_an_image_on_the_page(built):
    for locale in built.locales:
        for page_id in category_pages(built, locale):
            soup = soup_of(built, locale, page_id)
            shown = {BASE_URL + img["src"] for img in soup.find_all("img")
                     if img["src"].startswith("/assets/")}
            image = node_of(graph_of(built, locale, page_id), "WebPage").get("primaryImageOfPage")
            assert image in shown, f"{locale.code} {page_id}: {image} нет среди картинок страницы"


def test_category_image_is_the_first_service_card(built):
    for locale in built.locales:
        for page_id in category_pages(built, locale):
            card = soup_of(built, locale, page_id).select_one(".related-card img")
            image = node_of(graph_of(built, locale, page_id), "WebPage")["primaryImageOfPage"]
            assert image == BASE_URL + card["src"], f"{locale.code} {page_id}"


def test_category_og_image_stays_the_category_cover(built):
    for locale in built.locales:
        for page_id in category_pages(built, locale):
            og = soup_of(built, locale, page_id).find("meta", property="og:image")["content"]
            assert "/og-" in og, f"{locale.code} {page_id}: превью для мессенджеров изменилось"


def test_salon_node_has_logo_and_description_in_page_language(built):
    for locale in built.locales:
        description = locale_texts(built, locale).content["llms_description"]
        for page_id in (HOME, SHOP, *category_pages(built, locale)):
            graph = graph_of(built, locale, page_id)
            salon = node_of(graph, "BeautySalon")
            assert salon["logo"] == node_of(graph, "Organization")["logo"], page_id
            assert salon["description"] == description, f"{locale.code} {page_id}"
    russian, english = (locale_texts(built, locale).content["llms_description"]
                        for locale in built.locales)
    assert russian != english


def test_shop_last_breadcrumb_is_the_name_in_markup(built):
    for locale in built.locales:
        crumbs = soup_of(built, locale, SHOP).select_one("nav.breadcrumbs")
        # Типограф связывает слова неразрывным пробелом: для глаза это та же строка.
        last = crumbs.select_one("[aria-current=page]").get_text(strip=True).replace(NBSP, " ")
        items = node_of(graph_of(built, locale, SHOP), "BreadcrumbList")["itemListElement"]
        assert last == items[-1]["name"], locale.code
        assert last == locale.t("nav.shop_title"), locale.code
