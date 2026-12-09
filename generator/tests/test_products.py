"""Витрина товара: данные, разметка и место страницы в сайте.

Товар — второй источник истины рядом с прайсом услуг, и ломается он тише:
цена шампуня не участвует в AggregateOffer услуги, поэтому расхождение
не всплывёт нигде, кроме самой карточки. Здесь проверяется то, что связывает
products.yml со страницей: плоский список, разброс цен, узлы Product
и пункт меню, который сдвигает нумерацию всей навигации.
"""
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import schema
from build import (PRODUCTS_URL, build_llms, build_nav, position_count,
                   product_items, product_span)
from locales import load_locale

BASE = "https://th.neva.beauty"
LOCALE = load_locale("ru")
SHELF = yaml.safe_load(
    (Path(__file__).resolve().parent.parent / "data/products.yml").read_text(encoding="utf-8"))

PRODUCTS = {
    "page": {"h1": "Косметика для волос", "seo_title": "Косметика — Neva Beauty"},
    "brands": [
        {"name": "Davines", "slug": "davines", "heading": "Davines", "lead": "Из Пармы.",
         "products": [
             {"title": "OI Oil", "kind": "Масло", "volume": "50 ml",
              "price": "1200 ฿", "desc": "Масло для блеска.",
              "image": "davines-oi-oil-50", "image_alt": "Флакон"},
             {"title": "OI Oil", "kind": "Масло", "volume": "135 ml",
              "price": "1900 ฿", "desc": "Тот же флакон побольше.",
              "image": "davines-oi-oil-135", "image_alt": "Флакон"},
         ]},
        {"name": "LEBEL", "slug": "lebel", "heading": "LEBEL", "lead": "Из Японии.",
         "products": [
             {"title": "viege Shampoo", "kind": "Шампунь",
              "volume": "240 ml", "price": "1200 ฿", "desc": "Шампунь на травах.",
              "image": "lebel-viege-shampoo", "image_alt": "Флакон"},
         ]},
    ],
}


def test_flat_list_carries_brand_price_and_image():
    """Плоскому списку хватает данных на разметку: бренд, цена числом, адрес кадра."""
    items = product_items(PRODUCTS, BASE)
    assert [item["brand"] for item in items] == ["Davines", "Davines", "LEBEL"]
    assert [item["price_value"] for item in items] == [1200, 1900, 1200]
    assert items[0]["image_url"] == BASE + "/assets/img/davines-oi-oil-50.webp"


def test_span_covers_cheapest_and_dearest():
    assert product_span(product_items(PRODUCTS, BASE), "฿") == "1200–1900 ฿"


def test_span_collapses_when_everything_costs_the_same():
    """Одна цена на всю витрину — это цена, а не диапазон «от и до себя же»."""
    single = {"brands": [{"name": "Davines", "slug": "davines", "products": [
        {"title": "OI Oil", "kind": "Масло", "volume": "50 ml", "price": "1200 ฿",
         "desc": "", "image": "x"}]}]}
    assert product_span(product_items(single, BASE), "฿") == "1200 ฿"


def test_product_name_carries_volume():
    """«OI Oil» продаётся в двух флаконах: без объёма это один товар с двумя ценами."""
    items = product_items(PRODUCTS, BASE)
    names = [schema.product_node(item, "THB", {"@id": "#business"}, BASE)["name"]
             for item in items]
    assert names[:2] == ["Davines OI Oil, 50 ml", "Davines OI Oil, 135 ml"]
    assert len(set(names)) == len(names)


def test_offer_is_available_and_priced():
    item = product_items(PRODUCTS, BASE)[0]
    offer = schema.product_node(item, "THB", {"@id": "#business"}, BASE)["offers"]
    assert offer["availability"] == schema.IN_STOCK
    assert offer["price"] == 1200
    assert offer["priceCurrency"] == "THB"


def test_offer_is_limited_to_the_delivery_country():
    """Товар отдают в салоне или отправляют по Таиланду: за границей страны
    предложение не действует, и разметка не должна обещать обратного."""
    item = product_items(PRODUCTS, BASE)[0]
    without = schema.product_node(item, "THB", {"@id": "#business"}, BASE)["offers"]
    within = schema.product_node(item, "THB", {"@id": "#business"}, BASE, "TH")["offers"]
    assert "eligibleRegion" not in without
    assert within["eligibleRegion"] == {"@type": "Country", "name": "TH"}


def test_offer_states_that_cosmetics_are_not_returnable():
    """Косметика возврату не подлежит. Google требует applicableCountry, поэтому
    без страны политику не ставим."""
    item = product_items(PRODUCTS, BASE)[0]
    without = schema.product_node(item, "THB", {"@id": "#business"}, BASE)["offers"]
    within = schema.product_node(item, "THB", {"@id": "#business"}, BASE, "TH")["offers"]
    assert "hasMerchantReturnPolicy" not in without
    assert within["hasMerchantReturnPolicy"] == {
        "@type": "MerchantReturnPolicy",
        "applicableCountry": "TH",
        "returnPolicyCategory": "https://schema.org/MerchantReturnNotPermitted",
    }


def test_category_is_a_google_taxonomy_code_not_russian_text():
    """Вид кириллицей Google в category отмечает как недопустимое значение:
    в разметку идёт код таксономии, русское название — подписью к нему."""
    shelf = {**PRODUCTS, "google_categories": {"Масло": 486}}
    item = product_items(shelf, BASE)[0]
    category = schema.product_node(item, "THB", {"@id": "#business"}, BASE)["category"]
    assert category == {"@type": "CategoryCode",
                        "inCodeSet": schema.GOOGLE_TAXONOMY_URL,
                        "codeValue": "486",
                        "name": "Масло"}


def test_product_without_a_code_carries_no_category():
    item = product_items(PRODUCTS, BASE)[0]
    assert "category" not in schema.product_node(item, "THB", {"@id": "#business"}, BASE)


def test_every_kind_on_the_shelf_has_a_google_category():
    """Новый вид товара без кода молча остался бы в разметке без категории."""
    kinds = {item["kind"] for item in product_items(SHELF, BASE)}
    assert kinds - set(SHELF["google_categories"]) == set()


def test_product_list_holds_every_position_in_order():
    url = BASE + PRODUCTS_URL
    node = schema.product_list_node("Витрина", product_items(PRODUCTS, BASE),
                                    "THB", {"@id": "#business"}, url)
    assert node["@id"] == url + schema.PRODUCTS_ID
    assert node["numberOfItems"] == 3
    assert [entry["position"] for entry in node["itemListElement"]] == [1, 2, 3]
    # Своих адресов у товара нет: предложение ведёт на якорь бренда той же страницы.
    assert node["itemListElement"][2]["item"]["offers"]["url"] == url + "#lebel"


NAV_CATEGORIES = [
    {"slug": "volosy", "title": "Волосы", "url": "/volosy/", "is_page": True,
     "services": ["uhod-za-volosami"]},
    {"slug": "kosmetologiya", "title": "Косметология", "url": "/kosmetologiya/",
     "is_page": True, "services": ["uhod-za-volosami"]},
]
NAV_SERVICES = {"uhod-za-volosami": {"title": "Уход за волосами"}}


def test_shop_stands_right_after_home_not_next_to_cosmetology():
    """В меню витрина идёт сразу за «Главной». «Косметика» и «Косметология» рядом
    различаются одной буквой, поэтому соседями они стоять не должны."""
    labels = [item["label"] for item in build_nav(NAV_CATEGORIES, NAV_SERVICES, LOCALE)]
    assert labels == ["Главная", "Косметика", "Волосы", "Косметология"]


def test_llms_lists_goods_with_prices():
    """Ассистента спрашивают «где купить Davines на Самуи» — ответ это список с ценами."""
    site = {
        "brand_full": "Neva Beauty — Koh Samui", "base_url": BASE,
        "location": "о. Самуи, Таиланд", "hours": "Приём по записи",
        "booking_rule": "Отменить можно за сутки.",
        "contacts": {"whatsapp_url": "https://wa.me/1", "telegram_url": "https://t.me/x",
                     "instagram_url": "https://instagram.com/x"},
        "business": {"currency_sign": "฿", "telephone": "+79990289115",
                     "address": {"locality": "Koh Samui", "region": "Surat Thani"}},
    }
    content = {"llms_description": "Салон.", "home": {"seo_title": "Салон", "faq": []},
               "categories": [], "services": {}}
    text = build_llms(site, content, {}, LOCALE, PRODUCTS)
    assert BASE + PRODUCTS_URL in text
    assert "OI Oil, 135 ml — 1900 ฿" in text
    assert "цены 1200–1900 ฿" in text


def test_position_count_agrees_with_number():
    """«24 позиций» — ошибка согласования, которую видно в первой же строке раздела."""
    assert [position_count(n) for n in (1, 2, 5, 11, 12, 18, 21, 24, 25, 111, 112)] == [
        "1 позиция", "2 позиции", "5 позиций", "11 позиций", "12 позиций", "18 позиций",
        "21 позиция", "24 позиции", "25 позиций", "111 позиций", "112 позиций"]


def test_llms_stays_silent_without_goods():
    """Выжимка собирается и без витрины: раздел не должен появляться пустым."""
    content = {"llms_description": "Салон.", "home": {"seo_title": "Салон", "faq": []},
               "categories": [], "services": {}}
    site = {
        "brand_full": "Neva Beauty — Koh Samui", "base_url": BASE,
        "location": "о. Самуи, Таиланд", "hours": "Приём по записи",
        "booking_rule": "Отменить можно за сутки.",
        "contacts": {"whatsapp_url": "https://wa.me/1", "telegram_url": "https://t.me/x",
                     "instagram_url": "https://instagram.com/x"},
        "business": {"currency_sign": "฿", "telephone": "+79990289115",
                     "address": {"locality": "Koh Samui", "region": "Surat Thani"}},
    }
    assert "## Косметика на продажу" not in build_llms(site, content, {}, LOCALE)
