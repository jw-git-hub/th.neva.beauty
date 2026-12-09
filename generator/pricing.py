"""Разбор строки прайса: типографика цены, предложения для разметки, границы и диапазон.

Модуль знает формат prices.json — «от 2500 ฿», «+500 ฿», «35 ฿/минута», «600 -1200 ฿» —
и ничего не знает о языке сайта: слова вокруг цены подставляет price_display.py.
Метки формата вынесены в константы: это данные мастера, а не строки интерфейса.
Товар витрины (product_items, product_span) читается тем же разбором цены.
"""
import re

import schema

# Формат prices.json: «от» — нижняя граница, «+» — доплата к другой процедуре,
# «/» — тариф за единицу времени. Это язык данных заказчика, он не меняется
# вместе с языком сайта.
FROM_MARK = "от"
ADDON_MARK = "+"
PER_UNIT_MARK = "/"

# Число цены: первая цифра и дальше цифры с разделителями разрядов (обычный
# и неразрывный пробел). «1 600 000» — одно число, «600 -1200» — два.
_PRICE_NUMBER_RE = re.compile(r"\d[\d\s ]*")


# --- подача прайса ---------------------------------------------------------
# Цены и названия хранятся в prices.json ровно как на старом сайте — это
# источник истины и предмет парити-теста. Всё ниже меняет только подачу
# на странице: типографику и разбор названия. Значения не трогаются.

# Диапазон в выгрузке записан тремя способами: «600 -1200», «500-1000»,
# «300–500». Для клиента это одна форма, и выглядеть она должна одинаково.
_PRICE_RANGE_RE = re.compile(r"(\d)\s*[-–—]\s*(\d)")
_DIGIT_GROUP_RE = re.compile(r"\d+")
# С какой разрядности сумма получает разделитель: четырёхзначные в русской
# типографике пишут слитно, у пятизначных без пробела теряется порядок.
GROUPED_FROM_DIGITS = 5
NBSP = " "


def _group_digits(match):
    digits = match.group(0)
    if len(digits) < GROUPED_FROM_DIGITS:
        return digits
    return f"{int(digits):,}".replace(",", NBSP)


def format_price(price):
    """Цена в единой типографике: одно тире в диапазоне, разряды у крупных сумм.

    «600 -1200 ฿» и «500-1000 ฿» приходят к «600–1200 ฿», «20000 ฿» —
    к «20 000 ฿». Числа не меняются, парити-тест сверяет с этим же видом."""
    return _DIGIT_GROUP_RE.sub(_group_digits, _PRICE_RANGE_RE.sub(r"\1–\2", price.strip()))


NAME_QUALIFIER_SEP = " - "
PROMO_PREFIX = "Акция"


def price_name_parts(name):
    """Название позиции как «услуга + уточнение цены».

    В выгрузке Tilda модификатор приклеен к названию дефисом: «Женская -
    Длинные / густые волосы», «Тату - 3x5 см». Это не разные услуги, а варианты
    одной, и читаться они должны строкой меню, а не строкой базы. Отдельный
    случай — префикс «Акция»: там уточнением идёт сама услуга, а слово
    «Акция» работает меткой."""
    head, sep, tail = name.partition(NAME_QUALIFIER_SEP)
    if not sep:
        return {"name": name, "note": "", "promo": False}
    if head == PROMO_PREFIX:
        return {"name": tail, "note": "", "promo": True}
    return {"name": head, "note": tail, "promo": False}


def price_values(price):
    """Самостоятельные цены из строки прайса, числами.

    Цена выводится на странице дословно, поэтому в прайсе встречаются формы
    «600 -1200 ฿», «от 2500 ฿», «+500 ฿», «35 ฿/минута». В диапазон для
    AggregateOffer идут только самостоятельные цены: доплата к другой процедуре
    и тариф за единицу времени ценой услуги не являются."""
    text = price.strip()
    if not text or text.startswith(ADDON_MARK) or PER_UNIT_MARK in text:
        return []
    return [int(re.sub(r"\D", "", m)) for m in _PRICE_NUMBER_RE.findall(text)]


def price_offer(price):
    """Цена одной позиции прайса как предложение, или None, если она им не является.

    {"price": n} — фиксированная цена, {"min": a, "max": b} — диапазон,
    {"min": a} — форма «от 2500 ฿». Отсев тот же, что у price_values():
    доплату и тариф за минуту отдельно купить нельзя, предложением они не будут."""
    values = price_values(price)
    if not values:
        return None
    if len(values) > 1:
        return {"min": values[0], "max": values[-1]}
    if price.strip().lower().startswith(FROM_MARK):
        return {"min": values[0]}
    return {"price": values[0]}


def item_offer(item):
    """Позиция прайса как предложение, или None, если купить её отдельно нельзя.

    Часть надбавок видна по строке цены («+500 ฿», «35 ฿/минута»), часть — нет:
    «Одноразовая игла — 100 ฿» или «Доплата за густоту — 500-1000 ฿» выглядят
    обычной ценой. Такие позиции помечены в прайсе флагом addon вручную."""
    if item.get("addon"):
        return None
    return price_offer(item["price"])


def price_catalog(sections):
    """Разделы прайса с разобранными ценами — сырьё для OfferCatalog.
    Позиции без самостоятельной цены и опустевшие разделы отбрасываются."""
    catalog = []
    for sec in sections:
        items = [
            {"name": item["name"], "desc": item["desc"], "offer": offer}
            for item in sec["items"]
            if (offer := item_offer(item))
        ]
        if items:
            catalog.append({"section": sec["section"], "items": items})
    return catalog


def service_offer_catalog(catalog_name, sections, currency, url):
    """OfferCatalog страницы услуги, или None, если предлагать нечего.
    catalog_name — готовое название каталога на языке страницы."""
    catalog = price_catalog(sections)
    if not catalog:
        return None
    return schema.offer_catalog_node(catalog_name, catalog, currency, url)


def offer_bounds(offer):
    """Нижняя и верхняя границы цены предложения."""
    if "price" in offer:
        return offer["price"], offer["price"]
    return offer["min"], offer.get("max", offer["min"])


def price_aggregate(sections, currency):
    """Диапазон цен услуги (min/max/кол-во позиций) для AggregateOffer.

    Считается из того же каталога, что и попозиционная разметка, поэтому
    диапазон не может разойтись с ценами конкретных услуг. Возвращает None,
    если самостоятельных цен нет (числа не выдумываем, берём ровно из прайса)."""
    bounds = [offer_bounds(item["offer"])
              for section in price_catalog(sections) for item in section["items"]]
    if not bounds:
        return None
    values = [value for pair in bounds for value in pair]
    offers = len(bounds)
    return {"low": min(values), "high": max(values),
            "count": offers, "currency": currency}


def open_ended(offer):
    """Цена вида «от 6000 ฿»: нижняя граница есть, верхней нет."""
    return "price" not in offer and "max" not in offer


def product_items(products, base_url):
    """Плоский список товара: бренд рядом с позицией, цена числом, кадр адресом.

    Витрина сгруппирована по брендам, а разметке, выжимке для ИИ и парити-тесту
    цен нужен ровно плоский список — иначе вложенность разбирал бы каждый сам."""
    items = []
    google_categories = products.get("google_categories", {})
    for brand in products["brands"]:
        for item in brand["products"]:
            values = price_values(item["price"])
            items.append({**item,
                          "brand": brand["name"],
                          "brand_slug": brand["slug"],
                          "google_category": google_categories.get(item["kind"]),
                          "price_value": values[0] if values else None,
                          "image_url": f"{base_url}/assets/img/{item['image']}.webp"})
    return items


def product_span(items, currency_sign):
    """«1100–2100 ฿» — разброс цен витрины одной строкой."""
    values = sorted(item["price_value"] for item in items if item["price_value"])
    if not values:
        return ""
    if values[0] == values[-1]:
        return format_price(f"{values[0]} {currency_sign}")
    return format_price(f"{values[0]}–{values[-1]} {currency_sign}")
