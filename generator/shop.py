"""Товар витрины: плоский список позиций и разброс цен.

Модуль только у th: в vn.neva.beauty витрины нет, и образца нет.
Позиции читаются тем же разбором цены, что и услуги (pricing.py), поэтому цена на
витрине, в разметке и в llms.txt берётся из одного источника. Название позиции
(product_name) собирается одной функцией для шаблона и для разметки.
"""
from pricing import format_price, price_values


def attach_google_categories(products):
    """Пишет в каждую позицию код Google Product Taxonomy (google_category) по её виду.

    Ключ таблицы — вид по-русски, как в products.yml, поэтому вызывать надо, пока данные
    ещё русские: накладка перевода меняет kind, и поиск по нему молча вернул бы None.
    Позиция без кода в таблице получает None — категории в разметке у неё не будет."""
    codes = products.get("google_categories", {})
    for brand in products["brands"]:
        for item in brand["products"]:
            item["google_category"] = codes.get(item["kind"])


def product_name(brand_name, item):
    """Название позиции: бренд, название и объём — «Davines OI Oil, 50 ml».

    «OI Oil» есть в двух флаконах, и без объёма это для робота один товар с двумя
    ценами. Одна функция на шаблон (подпись ссылки «Спросить») и на разметку Product."""
    return f"{brand_name} {item['title']}, {item['volume']}"


def product_items(products, base_url):
    """Плоский список товара: бренд рядом с позицией, цена числом, кадр адресом.

    Витрина сгруппирована по брендам, а разметке, выжимке для ИИ и парити-тесту
    цен нужен ровно плоский список — иначе вложенность разбирал бы каждый сам.
    Код категории позиция уже несёт (attach_google_categories)."""
    items = []
    for brand in products["brands"]:
        for item in brand["products"]:
            values = price_values(item["price"])
            items.append({**item,
                          "brand": brand["name"],
                          "brand_slug": brand["slug"],
                          "name": product_name(brand["name"], item),
                          "price_value": values[0] if values else None,
                          "image_url": f"{base_url}/assets/img/{item['image']}.webp"})
    return items


def product_span(items, currency_sign, money):
    """«1100–2100 ฿» (en: «฿1,100–฿2,100») — разброс цен витрины одной строкой."""
    values = sorted(item["price_value"] for item in items if item["price_value"])
    if not values:
        return ""
    if values[0] == values[-1]:
        return format_price(f"{values[0]} {currency_sign}", money)
    return format_price(f"{values[0]}–{values[-1]} {currency_sign}", money)
