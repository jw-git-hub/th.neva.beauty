"""Разбор строки прайса: типографика цены, предложения для разметки, границы и диапазон.

Модуль знает формат prices.json — «от 2500 ฿», «+500 ฿», «35 ฿/минута», «600 -1200 ฿» —
и ничего не знает о языке сайта: слова вокруг цены подставляет price_display.py.
Метки формата вынесены в константы: это данные мастера, а не строки интерфейса.
Товар витрины читает тем же разбором цены shop.py.
"""
import re

import schema

# Формат prices.json: «от» — нижняя граница, «+» — доплата к другой процедуре,
# «/» — тариф за единицу времени. Это язык данных заказчика, он не меняется
# вместе с языком сайта.
FROM_MARK = "от"
ADDON_MARK = "+"
PER_UNIT_MARK = "/"
# Ключ позиции с переводом цены-слова: только для показа (price_display.shown_price),
# вычисления читают price — строку мастера.
PRICE_TEXT_KEY = "price_text"
# Ключ позиции с частями переведённого названия {name, note, promo}: только для показа
# (price_display.price_view); признак акции переводу даёт русское название мастера.
NAME_PARTS_KEY = "name_parts"
# Название позиции: «Услуга - уточнение» (модификатор приклеен дефисом), а метка
# «Акция» в начале названия делает уточнением саму услугу.
NAME_QUALIFIER_SEP = " - "
PROMO_PREFIX = "Акция"

# Число цены: первая цифра и дальше цифры с разделителями разрядов (обычный
# и неразрывный — оба входят в \s). «1 600 000» — одно число, «600 -1200» — два.
_PRICE_NUMBER_RE = re.compile(r"\d[\d\s]*")
# Открытая цена: метка «от», пробелы, цифра.
_FROM_PRICE_RE = re.compile(rf"{FROM_MARK}\s*\d", re.IGNORECASE)


# --- подача прайса: типографика цены и разбор названия -----------------------
# Цены и названия хранятся в prices.json ровно как на старом сайте — это
# источник истины и предмет парити-теста. Всё до price_name_parts включительно
# меняет только подачу на странице: типографику и разбор названия. Значения
# не трогаются.

# Диапазон в выгрузке записан тремя способами: «600 -1200», «500-1000»,
# «300–500». Для клиента это одна форма, и выглядеть она должна одинаково.
_PRICE_RANGE_RE = re.compile(r"(\d)\s*[-–—]\s*(\d)")
_DIGIT_GROUP_RE = re.compile(r"\d+")
_WHITESPACE_RE = re.compile(r"\s")
# Сумма целиком в записи мастера: [+]число[–число] знак. Знак — последний символ, не буква,
# не цифра и не пробел; число может уже содержать пробелы между разрядами. Строка другой
# формы («35 ฿/минута», «free») под образец не попадает.
_AMOUNT_RE = re.compile(r"(\+?)(\d[\d\s]*?)(?:–(\d[\d\s]*?))?\s*([^\w\s])")


def group_digits(digits, money):
    """Число цифрами с разрядами языка: «20000» → «20 000» (ru) или «20,000» (en).
    Короче порога языка — без изменений."""
    digits = _WHITESPACE_RE.sub("", digits)
    if len(digits) < money.group_from_digits:
        return digits
    return f"{int(digits):,}".replace(",", money.group_separator)


def _move_sign_first(text):
    """«600–1200 ฿» → «฿600–฿1200», «+2000 ฿» → «+฿2000». Пробелы между разрядами исходной
    строки склеиваются: разряды расставит group_digits. Строка другой формы — как есть."""
    match = _AMOUNT_RE.fullmatch(text)
    if not match:
        return text
    plus, low, high, sign = match.groups()
    numbers = [_WHITESPACE_RE.sub("", number) for number in (low, high) if number]
    return plus + "–".join(f"{sign}{number}" for number in numbers)


def format_price(price, money):
    """Цена в единой типографике языка: одно тире в диапазоне, разряды у крупных сумм,
    знак валюты там, где его ставит язык (money).

    По-русски «600 -1200 ฿» и «500-1000 ฿» приходят к «600–1200 ฿», «20000 ฿» — к
    «20 000 ฿»; по-английски «20000 ฿» — к «฿20,000», «600 -1200 ฿» — к «฿600–฿1,200».
    Числа не меняются, парити-тест сверяет с этим же видом."""
    text = _PRICE_RANGE_RE.sub(r"\1–\2", price.strip())
    if money.sign_first:
        text = _move_sign_first(text)
    return _DIGIT_GROUP_RE.sub(lambda match: group_digits(match.group(0), money), text)


def price_name_parts(name):
    """Название позиции как «услуга + уточнение цены».

    В выгрузке Tilda модификатор приклеен к названию дефисом: «Женская -
    Длинные / густые волосы», «Тату - 3x5 см». Это не разные услуги, а варианты
    одной, и читаться они должны строкой меню, а не строкой базы. Отдельный
    случай — префикс «Акция»: там уточнением идёт сама услуга, а слово
    «Акция» работает меткой. Разбирается только русское название мастера: у перевода
    части и признак акции лежат в NAME_PARTS_KEY."""
    head, sep, tail = name.partition(NAME_QUALIFIER_SEP)
    if not sep:
        return {"name": name, "note": "", "promo": False}
    if head == PROMO_PREFIX:
        return {"name": tail, "note": "", "promo": True}
    return {"name": head, "note": tail, "promo": False}


# --- разбор цены: самостоятельные цены, предложения, границы ----------------
# Вычисления идут по строке мастера, на показ они не влияют.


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


def is_from_price(price):
    """Цена вида «от 2500 ฿». Метка «от» — слово данных мастера (FROM_MARK): ищется
    только в русской строке прайса, переведённые строки её не несут. Метка стоит
    отдельным словом перед числом: цена-слово «отдельно» открытой ценой не является."""
    return bool(_FROM_PRICE_RE.match(price.strip()))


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
    if is_from_price(price):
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


def catalog_offers(sections):
    """Предложения всех позиций каталога прайса — те же, что уходят в OfferCatalog."""
    return [item["offer"] for section in price_catalog(sections) for item in section["items"]]


def catalog_bounds(sections):
    """Нижняя и верхняя границы цены каждой позиции каталога: [(низ, верх), …]."""
    return [offer_bounds(offer) for offer in catalog_offers(sections)]


def price_aggregate(sections, currency):
    """Диапазон цен услуги (min/max/кол-во позиций) для AggregateOffer.

    Считается из того же каталога, что и попозиционная разметка, поэтому
    диапазон не может разойтись с ценами конкретных услуг. Возвращает None,
    если самостоятельных цен нет (числа не выдумываем, берём ровно из прайса).

    Если самая высокая позиция задана как «от … ฿», верхней цены у услуги нет:
    high равен None, и разметка называет только нижнюю."""
    offers = catalog_offers(sections)
    if not offers:
        return None
    values = [value for offer in offers for value in offer_bounds(offer)]
    return {"low": min(values), "high": None if top_is_open(offers) else max(values),
            "count": len(offers), "currency": currency}


def open_ended(offer):
    """Цена вида «от 6000 ฿»: нижняя граница есть, верхней нет."""
    return "price" not in offer and "max" not in offer


def top_is_open(offers):
    """Самая высокая цена среди предложений — цена «от»: потолка у прайса нет."""
    bounds = [offer_bounds(offer) for offer in offers]
    top = max(high for _, high in bounds)
    return any(open_ended(offer) for offer, (_, high) in zip(offers, bounds) if high == top)
