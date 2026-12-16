"""Витрина товара: данные, разметка и место страницы в сайте.

Товар — второй источник истины рядом с прайсом услуг, и ломается он тише:
цена шампуня не участвует в AggregateOffer услуги, поэтому расхождение
не всплывёт нигде, кроме самой карточки. Здесь проверяется то, что связывает
products.yml со страницей: плоский список, разброс цен, узлы Product
и адрес страницы. Выжимка llms.txt — в test_llms.py.
"""
import copy
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import schema
from build import load
from locales import MoneyFormat, load_locale
from routes import SHOP
from shop import attach_google_categories, product_items, product_name, product_span
from tests.pseudo_translation import ENGLISH_MONEY

BASE = "https://th.neva.beauty"
RUSSIAN = load_locale("ru").money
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
    assert product_span(product_items(PRODUCTS, BASE), "฿", RUSSIAN) == "1200–1900 ฿"


def test_span_has_the_sign_first_in_english():
    items = product_items(PRODUCTS, BASE)
    assert product_span(items, "฿", MoneyFormat(**ENGLISH_MONEY)) == "฿1,200–฿1,900"


def test_span_collapses_when_everything_costs_the_same():
    """Одна цена на всю витрину — это цена, а не диапазон «от и до себя же»."""
    single = {"brands": [{"name": "Davines", "slug": "davines", "products": [
        {"title": "OI Oil", "kind": "Масло", "volume": "50 ml", "price": "1200 ฿",
         "desc": "", "image": "x"}]}]}
    assert product_span(product_items(single, BASE), "฿", RUSSIAN) == "1200 ฿"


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
    shelf = {**copy.deepcopy(PRODUCTS), "google_categories": {"Масло": 486}}
    attach_google_categories(shelf)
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
    shelf = copy.deepcopy(SHELF)
    attach_google_categories(shelf)
    uncategorized = [item["title"] for item in product_items(shelf, BASE)
                     if item["google_category"] is None]
    assert uncategorized == []


def test_google_category_survives_translated_kind():
    """Накладка перевода меняет kind, а код категории уже записан в позицию:
    поиск по переведённому виду вернул бы None, и разметка потеряла бы категорию."""
    shelf = {**copy.deepcopy(PRODUCTS), "google_categories": {"Масло": 486}}
    attach_google_categories(shelf)
    translated = copy.deepcopy(shelf)
    for brand in translated["brands"]:
        for item in brand["products"]:
            item["kind"] = "Oil"
    item = product_items(translated, BASE)[0]
    category = schema.product_node(item, "THB", {"@id": "#business"}, BASE)["category"]
    assert category["codeValue"] == "486"
    assert category["name"] == "Oil"


def test_product_name_is_brand_title_and_volume():
    """Название с опубликованной страницы витрины: бренд, название, объём."""
    real = copy.deepcopy(SHELF)["brands"][0]
    assert product_name(real["name"], real["products"][0]) == "Davines LOVE CURL Shampoo, 250 ml"


def test_schema_and_template_name_come_from_the_same_function():
    item = product_items(PRODUCTS, BASE)[1]
    assert item["name"] == product_name(item["brand"], item) == "Davines OI Oil, 135 ml"
    assert schema.product_node(item, "THB", {"@id": "#business"}, BASE)["name"] == item["name"]


def test_product_list_holds_every_position_in_order():
    url = f"{BASE}/{SHOP}/"
    node = schema.product_list_node("Витрина", product_items(PRODUCTS, BASE),
                                    "THB", {"@id": "#business"}, url)
    assert node["@id"] == url + schema.PRODUCTS_ID
    assert node["numberOfItems"] == 3
    assert [entry["position"] for entry in node["itemListElement"]] == [1, 2, 3]
    # Своих адресов у товара нет: предложение ведёт на якорь бренда той же страницы.
    assert node["itemListElement"][2]["item"]["offers"]["url"] == url + "#lebel"


def test_loaded_data_already_carries_google_categories():
    """Коды пишет загрузка, пока данные русские: накладка перевода идёт после неё."""
    positions = [item for brand in load().products["brands"] for item in brand["products"]]
    assert all(item["google_category"] for item in positions)
