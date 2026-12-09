"""Подача цены на странице: «от 2500 ฿», «300–35 000 ฿», подписи карточек.

Какие позиции прайса открыты сверху, решает pricing.py по сырой строке мастера;
слова вокруг цены берутся из языка (Locale.format_from), поэтому модуль не знает,
как «от» звучит на конкретном языке.
"""
from pricing import (FROM_MARK, NBSP, PRICE_TEXT_KEY, format_price, is_from_price, item_offer, offer_bounds,
                     open_ended, price_catalog, price_name_parts, price_offer)


def shown_price(item, locale):
    """Цена позиции строкой для страницы: «2500 ฿», «300–35 000 ฿», «от 4000 ฿».

    Единственное место, где читается price_text — перевод цены-слова («35 ฿/минута»);
    все вычисления (предложения, диапазоны, «от») идут по русской строке item["price"],
    которую перевод не трогает. «от» читается только в ней: слово для открытой цены
    берёт Locale.format_from — то же, что у price_from и price_span, поэтому на языке
    без «от» его в странице нет."""
    if PRICE_TEXT_KEY in item:
        return format_price(item[PRICE_TEXT_KEY])
    formatted = format_price(item["price"])
    if not is_from_price(formatted):
        return formatted
    return locale.format_from(formatted[len(FROM_MARK):].strip())


def price_view(sections, locale):
    """Разделы прайса в виде для показа — исходные данные не меняются.

    Флаг combo несут разделы из сетов — «Подмышки + глубокое бикини». Строкой
    прайса такой набор не читается: клиенту важно, что это отдельное
    предложение, а не ещё одна зона. Шаблон показывает их карточками, как на
    vn.neva.beauty."""
    return [{
        "section": sec["section"],
        "combo": bool(sec.get("combo")),
        "items": [dict(price_name_parts(item["name"], locale.t("price.promo")),
                       desc=item["desc"], price=shown_price(item, locale))
                  for item in sec["items"]],
    } for sec in sections]


def price_from(sections, currency_sign, locale):
    """Нижняя цена услуги строкой «от 2500 ฿» — подпись для карточки услуги.

    Карточки на странице раздела и в «Смотрите также» показывают только фото
    и название: выбирая между тремя видами эпиляции, клиент вынужден открыть
    каждую страницу, чтобы увидеть цену. Берём ту же нижнюю границу, что уходит
    в AggregateOffer, — расхождение с прайсом невозможно."""
    bounds = [offer_bounds(item["offer"])
              for section in price_catalog(sections) for item in section["items"]]
    if not bounds:
        return None
    lowest = format_price(str(min(low for low, _ in bounds)))
    return locale.format_from(f"{lowest}{NBSP}{currency_sign}")


def price_span(sections_list, currency_sign, locale):
    """Диапазон цен по нескольким прайсам строкой «300–35 000 ฿», или None.

    Границы берутся из того же каталога, что уходит в AggregateOffer, поэтому
    выжимка для ИИ не может назвать цену, которой нет в прайсе.

    Если самая дорогая позиция сама задана как «от … ฿» — верхней границы у прайса
    нет, и закрытый диапазон её выдумает. Такой прайс сворачивается в «от … ฿»:
    у Tokio Inkarami все три длины стоят «от», и «3000–6000 ฿» обещало потолок,
    которого салон не называл."""
    offers = [item["offer"]
              for sections in sections_list
              for section in price_catalog(sections) for item in section["items"]]
    if not offers:
        return None
    bounds = [offer_bounds(offer) for offer in offers]
    top = max(high for _, high in bounds)
    low = format_price(str(min(low for low, _ in bounds)))
    high = format_price(str(top))
    if any(open_ended(offer) for offer, (_, hi) in zip(offers, bounds) if hi == top):
        return locale.format_from(f"{low}{NBSP}{currency_sign}")
    span = low if low == high else f"{low}–{high}"
    return f"{span}{NBSP}{currency_sign}"


def pricier_variant(sections, name):
    """Есть ли в прайсе строка «то же название - уточнение» дороже, чем name.

    Прайс волос устроен парами: «Женская — 2000 ฿» и «Женская - Длинные / густые
    волосы — 2300 ฿». Назвать первую сумму точной значит соврать половине клиентов:
    для них цена начинается от неё. Правило механическое, чтобы новая пара в прайсе
    не потребовала помнить про него."""
    base = None
    for section in sections:
        for item in section["items"]:
            if item["name"] == name:
                base = price_offer(item["price"])
                break
    if not base:
        return False
    ceiling = offer_bounds(base)[1]
    prefix = name + " - "
    return any(offer_bounds(offer)[0] > ceiling
               for section in sections for item in section["items"]
               if item["name"].startswith(prefix) and (offer := item_offer(item)))


def paired_items(master_prices, prices, slug):
    """Позиции услуги парами «секция мастера, позиция мастера, позиция языка».

    Прайсы мастера и языка идут в одном порядке разделов и позиций: накладка перевода
    сохраняет структуру мастера. Ключи, «от» и дорогой вариант читаются из позиции
    мастера, а показ — из позиции языка: слово-цена переведена только в ней."""
    for master_section, section in zip(master_prices.get(slug, []), prices.get(slug, [])):
        for master_item, item in zip(master_section["items"], section["items"]):
            yield master_section, master_item, item


def item_price_label(master_prices, prices, slug, name, currency_sign, locale):
    """Подпись цены позиции для карточки: «7000 ฿» или «от 7000 ฿».

    Позицию ищут по русскому названию мастера (popular[].name)."""
    for _, master_item, item in paired_items(master_prices, prices, slug):
        if master_item["name"] != name:
            continue
        price = shown_price(item, locale)
        if not is_from_price(master_item["price"]) and pricier_variant(master_prices[slug], name):
            price = locale.format_from(price)
        return price.replace(" ", NBSP)
    raise KeyError(f"нет позиции прайса {name!r} у услуги {slug!r}")


def item_display_name(master_prices, prices, slug, name):
    """Название позиции прайса на языке страницы.

    Карточка «Частое» названа русским названием позиции мастера (popular[].name: по нему
    ищется цена), а показывает название из прайса языка."""
    for _, master_item, item in paired_items(master_prices, prices, slug):
        if master_item["name"] == name:
            return item["name"]
    raise KeyError(f"нет позиции прайса {name!r} у услуги {slug!r}")


def price_with_note(svc, span):
    """Диапазон услуги с оговоркой price_note, если он охватывает не весь прайс.

    Диапазон складывается из позиций с самостоятельной ценой, а тариф за минуту
    в него не входит: электроэпиляция выглядела как «300–700 ฿», хотя тело
    считают поминутно и сеанс стоит кратно больше. Оговорка пишется в content.yml
    руками — вывести её из прайса нельзя, длительность сеанса там не задана."""
    note = svc.get("price_note")
    if not span or not note:
        return span
    return f"{span}, {note}"
