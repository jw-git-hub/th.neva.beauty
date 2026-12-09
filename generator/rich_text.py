"""Тексты страниц из yml, готовые к выводу: ссылки связи, цены, внутренние ссылки.

Образец — подстановки в текстах vn.neva.beauty (там они живут в pages.py).
Отличия th: цены берутся из прайса плейсхолдером {price:слаг:позиция} (price_tokens.py),
мессенджеры пишутся только как href="{whatsapp}", а плитки с иконкой тоже могут нести
ссылку; подготовка текстов всех страниц языка собрана здесь одним шагом (prepare_texts).

Порядок подстановок в одном тексте: метки ссылок связи, затем цены, затем перевод
внутренних ссылок в адреса языка. Плейсхолдер, который никто не раскрыл, — ошибка
сборки: иначе фигурная скобка уезжает в текст страницы, и её видит посетитель.
Что считается нераскрытым — unresolved_tokens.py, то же определение у check_content.
"""
from markupsafe import Markup

from contacts import fill_contact_links
from price_tokens import render_page_prices, render_prices
from unresolved_tokens import UNRESOLVED_RE

# Места ссылок связи в тексте из yml (см. contacts.PLACES).
FAQ_PLACE = "faq"
TILE_PLACE = "text"
TILE_FIELDS = ("overview", "benefits")


def render_rich_text(text, contacts, place, locale, routes, prices_index=None):
    """Финализирует HTML-текст страницы: ссылки на мессенджеры href="{whatsapp}"
    получают адрес из site.yml и метки для Метрики (place — где в странице стоит текст,
    см. contacts.PLACES), {price:...} заменяются ценами из прайса, а внутренние ссылки
    href="/<id>/" переводятся в адреса языка страницы с base_path — чтобы они работали
    и на превью по подпути."""
    text = fill_contact_links(text, contacts, place)
    if prices_index:
        text = render_prices(text, prices_index)
    unresolved = UNRESOLVED_RE.search(text)
    if unresolved:
        raise ValueError(f"Нераскрытый плейсхолдер {unresolved.group(0)} в тексте: {text[:80]!r}")
    return routes.localize_links(locale, text)


def render_faq_contacts(faq, contacts, locale, routes, prices_index=None):
    """Ответы FAQ, готовые к выводу: те же подстановки, что и в остальном тексте."""
    return [{"q": item["q"],
             "a": render_rich_text(item["a"], contacts, FAQ_PLACE, locale, routes, prices_index)}
            for item in faq]


def render_tiles(tiles, contacts, locale, routes):
    """Плитки с иконкой, готовые к выводу: в тексте плитки может стоять ссылка
    на соседнюю страницу, и она переводится в адрес языка так же, как в FAQ."""
    return [{**tile, "text": Markup(render_rich_text(tile["text"], contacts, TILE_PLACE,
                                                     locale, routes))}
            for tile in tiles]


def _prepare_service(svc, contacts, locale, routes, prices_index):
    render_page_prices(svc, prices_index)
    for field in TILE_FIELDS:
        if svc.get(field):
            svc[field] = render_tiles(svc[field], contacts, locale, routes)
    if svc.get("faq"):
        svc["faq"] = render_faq_contacts(svc["faq"], contacts, locale, routes, prices_index)


def _prepare_category(cat, contacts, locale, routes, prices_index):
    render_page_prices(cat, prices_index)
    if cat.get("faq"):
        cat["faq"] = render_faq_contacts(cat["faq"], contacts, locale, routes, prices_index)


def prepare_texts(site, content, products, locale, routes, prices_index):
    """Раскрывает тексты всех страниц языка на месте: цены в лидах и описаниях,
    плитки, ответы FAQ главной, услуг, разделов и витрины. Данные должны быть копией
    языка (build.prepare_locale_data): второй проход по раскрытому тексту дал бы
    другой результат, а общий исходник языки сломали бы друг другу."""
    contacts = site["contacts"]
    home = content["home"]
    if home.get("faq"):
        home["faq"] = render_faq_contacts(home["faq"], contacts, locale, routes, prices_index)
    for svc in content["services"].values():
        _prepare_service(svc, contacts, locale, routes, prices_index)
    for cat in content["categories"]:
        if cat["is_page"]:
            _prepare_category(cat, contacts, locale, routes, prices_index)
    shop = products["page"]
    shop["faq"] = render_faq_contacts(shop["faq"], contacts, locale, routes, prices_index)
