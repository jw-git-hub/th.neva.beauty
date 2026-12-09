"""llms.txt — выжимка сайта для ИИ-ассистентов: факты, цены, вопросы и витрина.

Файл читают в отрыве от сайта, поэтому адреса в нём абсолютные, а то, чего на сайте
нет, названо прямо. Русский блок сверяется с опубликованным файлом до байта.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build
import taxonomy
from llms import build_llms, markdown_links, uncapitalize
from locales import load_locale
from price_tokens import price_index, render_page_prices
from routes import SHOP, Routes

BASE = "https://th.neva.beauty"
NBSP = " "
LOCALE = load_locale("ru")
PUBLISHED_LLMS = Path(__file__).resolve().parents[2] / "th.neva.beauty" / "llms.txt"

PRICES = {
    "massazh": [{"section": "Цены", "items": [
        {"name": "Массаж тела", "desc": "", "price": "20000 ฿"},
        {"name": "Массаж лица", "desc": "", "price": "1500 ฿"},
        {"name": "Одноразовая простыня", "desc": "", "price": "+100 ฿", "addon": True},
    ]}],
}

SITE = {
    "brand": "Neva Beauty",
    "brand_full": "Neva Beauty — Koh Samui",
    "base_url": BASE,
    "location": "о. Самуи, Таиланд",
    "hours": "Приём по записи",
    "booking_rule": "Перенести или отменить запись можно не позднее чем за сутки.",
    "contacts": {"whatsapp_url": "https://wa.me/1", "telegram_url": "https://t.me/x",
                 "instagram_url": "https://instagram.com/x"},
    "business": {"currency_sign": "฿", "telephone": "+79990289115",
                 "address": {"locality": "Koh Samui", "region": "Surat Thani"}},
}

CONTENT = {
    "llms_description": "Салон красоты на Самуи.",
    "home": {
        "seo_title": "Салон красоты на Самуи — Neva Beauty",
        # FAQ главной уходит в llms.txt: ассистент, прочитавший только выжимку,
        # должен уметь ответить на те же вопросы, что и страница.
        "faq": [{"q": "Как записаться?",
                 "a": 'Напишите в <a href="https://wa.me/1">WhatsApp</a> '
                      'или откройте <a href="/figura/">коррекцию фигуры</a>.'}],
    },
    "categories": [
        {"slug": "figura", "page_id": "figura", "title": "Коррекция фигуры",
         "is_page": True, "services": ["massazh"]},
        # раздел из одной услуги: своей страницы нет, адрес совпадает с адресом услуги.
        {"slug": "odna-usluga", "page_id": "odna-usluga", "title": "Раздел из одной услуги",
         "is_page": False, "services": ["odna-usluga"]},
    ],
    "services": {"massazh": {"title": "Профессиональный массаж",
                             "duration": "Массаж тела — 120 минут"}},
}

PRODUCTS = {
    "page": {"h1": "Косметика для волос", "seo_title": "Косметика — Neva Beauty"},
    "brands": [
        {"name": "Davines", "slug": "davines", "products": [
            {"title": "OI Oil", "kind": "Масло", "volume": "50 ml", "price": "1200 ฿",
             "desc": "Масло для блеска.", "image": "davines-oi-oil-50"},
            {"title": "OI Oil", "kind": "Масло", "volume": "135 ml", "price": "1900 ฿",
             "desc": "Тот же флакон побольше.", "image": "davines-oi-oil-135"},
        ]},
    ],
}


def make_routes(content):
    page_ids = list(content["services"]) + [cat["page_id"] for cat in content["categories"]
                                            if cat["is_page"]]
    return Routes([LOCALE], page_ids, BASE, LOCALE.code)


def llms_of(content=CONTENT, products=None):
    return build_llms(SITE, content, PRICES, products, LOCALE, make_routes(content))


def prepared_published_data():
    """Данные сборки в том виде, в каком их видит build_llms при настоящей сборке."""
    site, content, prices, products = build.load()
    locale = load_locale(site["locales"][0])
    routes = Routes([locale], taxonomy.page_ids(content), site["base_url"],
                    site["x_default_locale"], site.get("base_path", ""))
    taxonomy.enrich_categories(content, routes, locale)
    index = price_index(prices)
    for entry in [*content["services"].values(), *content["categories"]]:
        render_page_prices(entry, index)
    content["home"]["faq"] = build.render_faq_contacts(
        content["home"]["faq"], site["contacts"], routes, locale, index)
    return site, content, prices, products, locale, routes


def test_russian_llms_block_unchanged():
    """Русский блок после выноса строк в язык — тот же файл, что уже опубликован."""
    site, content, prices, products, locale, routes = prepared_published_data()
    built = build_llms(site, content, prices, products, locale, routes)
    assert built == PUBLISHED_LLMS.read_text(encoding="utf-8")


def test_llms_lists_every_url_once():
    lines = llms_of().splitlines()
    urls = [line.split("](")[1].rstrip(")") for line in lines if line.startswith("- [")]
    assert len(urls) == len(set(urls)), urls
    assert BASE + "/" in urls  # главная выведена ссылкой, а не только заголовком
    assert BASE + "/odna-usluga/" not in urls  # раздел без своей страницы


def test_llms_carries_facts_and_prices():
    text = llms_of()
    assert "о. Самуи, Таиланд" in text
    assert "приём по записи" in text
    assert f"20{NBSP}000" in text


def test_llms_names_what_the_site_does_not_publish():
    """Без явной строки про адрес ассистент дописывает адрес сам."""
    text = llms_of()
    assert "Точный адрес не публикуется" in text
    assert "Отзывов и рейтингов на сайте нет" in text


def test_llms_carries_duration_and_faq():
    text = llms_of()
    assert "длительность: массаж тела — 120 минут" in text
    assert "### Как записаться?" in text


def test_llms_page_addresses_come_from_routes():
    """Адрес страницы — из таблицы маршрутов, а не из поля раздела."""
    content = {**CONTENT, "categories": [{**CONTENT["categories"][0], "url": "/stale/"}]}
    text = llms_of(content)
    assert f"({BASE}/figura/)" in text
    assert "/stale/" not in text


def test_llms_lists_goods_with_prices():
    """Ассистента спрашивают «где купить Davines на Самуи» — ответ это список с ценами."""
    text = llms_of(products=PRODUCTS)
    assert Routes([LOCALE], [], BASE, LOCALE.code).url(LOCALE, SHOP) in text
    assert "OI Oil, 135 ml — 1900 ฿" in text
    assert "цены 1200–1900 ฿" in text
    assert "2 позиции" in text


def test_llms_stays_silent_without_goods():
    """Выжимка собирается и без витрины: раздел не должен появляться пустым."""
    assert "## Косметика на продажу" not in llms_of()


def test_markdown_links_absolutise_internal_hrefs():
    """Выжимку читают в отрыве от сайта: «/figura/» из неё никуда не ведёт."""
    html = 'См. <a href="/figura/">раздел</a> и <a href="https://wa.me/1">WhatsApp</a>.'
    assert markdown_links(html, BASE) == (
        "См. [раздел](https://th.neva.beauty/figura/) и [WhatsApp](https://wa.me/1).")


def test_uncapitalize_keeps_entity_spelling_inside_string():
    """Сплошной lower() испортил бы «Hydra Facial» — сущность пишется одинаково везде."""
    assert uncapitalize("Чистка и Hydra Facial") == "чистка и Hydra Facial"
