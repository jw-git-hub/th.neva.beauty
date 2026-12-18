"""llms.txt — выжимка сайта для ИИ-ассистентов: факты, цены, вопросы и витрина.

Файл читают в отрыве от сайта, поэтому адреса в нём абсолютные, а то, чего на сайте
нет, названо прямо. Русский блок сверяется с опубликованным файлом до байта.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build
from llms import build_llms, heading, language_blocks, markdown_links, uncapitalize
from locales import load_locale
from routes import PRIVACY, SHOP, Routes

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
    data = build.load()
    locale = load_locale(data.site["locales"][0])
    cfg = build.published_config(data.site)
    routes = build.make_routes(cfg, data, [locale])
    site, content, prices, products = build.prepare_locale_data(data, locale, routes)
    return site, content, prices, products, locale, routes


def test_russian_llms_block_unchanged():
    """Русский блок после выноса строк в язык — начало опубликованного файла: после
    выхода английского в llms.txt за ним идёт блок языка, и весь файл русскому не равен."""
    site, content, prices, products, locale, routes = prepared_published_data()
    built = build_llms(site, content, prices, products, locale, routes)
    published = PUBLISHED_LLMS.read_text(encoding="utf-8")
    assert published == built or published.startswith(built + "\n")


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


# ── Блоки языков в одном файле ────────────────────────────────────────────────

ENGLISH_LOCALE = load_locale("en")


def two_language_text():
    return "\n".join([build_llms(SITE, CONTENT, PRICES, None, LOCALE, make_routes(CONTENT)),
                      build_llms(SITE, CONTENT, PRICES, None, ENGLISH_LOCALE, make_routes(CONTENT))])


def test_heading_is_the_first_line_of_the_block():
    assert llms_of().splitlines()[0] == heading(SITE, LOCALE)


def test_language_blocks_split_two_languages():
    blocks = language_blocks(two_language_text(), SITE, [LOCALE, ENGLISH_LOCALE])
    assert list(blocks) == ["ru", "en"]
    assert blocks["ru"].startswith(heading(SITE, LOCALE) + "\n")
    assert blocks["en"].startswith(heading(SITE, ENGLISH_LOCALE) + "\n")


def test_russian_block_does_not_include_the_english_heading():
    blocks = language_blocks(two_language_text(), SITE, [LOCALE, ENGLISH_LOCALE])
    assert heading(SITE, ENGLISH_LOCALE) not in blocks["ru"].splitlines()
    assert heading(SITE, LOCALE) not in blocks["en"].splitlines()


def test_text_without_the_english_heading_has_only_the_russian_block():
    text = llms_of()
    assert language_blocks(text, SITE, [LOCALE, ENGLISH_LOCALE]) == {"ru": text}


def test_english_block_lists_privacy_policy_once():
    """Политика — страница сайта, ассистент должен знать её адрес. Подпись — строка
    «Privacy Policy» футера, адрес — из таблицы маршрутов."""
    routes = make_routes(CONTENT)
    block = build_llms(SITE, CONTENT, PRICES, None, ENGLISH_LOCALE, routes)
    privacy_url = routes.url(ENGLISH_LOCALE, PRIVACY)
    assert block.count(privacy_url) == 1
    assert f"- [{ENGLISH_LOCALE.t('footer.privacy')}]({privacy_url})" in block.splitlines()


def test_russian_block_has_no_privacy_policy():
    """В блоке основного языка строки политики нет: маршруты здесь на одном языке.
    Побайтное равенство опубликованному блоку держит test_russian_llms_block_unchanged."""
    routes = make_routes(CONTENT)
    block = build_llms(SITE, CONTENT, PRICES, None, LOCALE, routes)
    assert "/privacy" not in block
