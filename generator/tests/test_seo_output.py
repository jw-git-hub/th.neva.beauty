"""Метатеги и цены в тексте: то, что читают поиск и ИИ-ассистенты.

Проверяется слой, который не виден на странице и потому легко ломается молча:
цена в тексте против цены в таблице и заголовок карточки в мессенджере. Журнал дат —
в test_lastmod.py, выжимка llms.txt — в test_llms.py.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from locales import load_locale
from pages import og_title
from price_display import price_span
from price_tokens import price_index

NBSP = " "
LOCALE = load_locale("ru")

PRICES = {
    "massazh": [{"section": "Цены", "items": [
        {"name": "Массаж тела", "desc": "", "price": "20000 ฿"},
        {"name": "Массаж лица", "desc": "", "price": "1500 ฿"},
        {"name": "Одноразовая простыня", "desc": "", "price": "+100 ฿", "addon": True},
    ]}],
}

SITE = {"brand": "Neva Beauty"}


def test_price_in_text_matches_price_in_table():
    """Цена из {price:…} набрана так же, как в прайс-таблице."""
    index = price_index(PRICES, PRICES, LOCALE)
    assert index[("massazh", "Массаж тела")] == f"20{NBSP}000 ฿"


def test_price_span_skips_addons():
    assert price_span([PRICES["massazh"]], "฿", LOCALE) == f"1500–20{NBSP}000{NBSP}฿"


def test_price_span_is_none_without_prices():
    assert price_span([[]], "฿", LOCALE) is None


def test_og_title_comes_from_heading_not_from_seo_title():
    entry = {"h1": "Массаж на Самуи", "title": "Профессиональный массаж",
             "seo_title": "Массаж на Самуи — Neva Beauty"}
    assert og_title(entry, SITE, LOCALE) == "Массаж на Самуи — Neva Beauty"


def test_og_title_falls_back_to_title():
    assert og_title({"title": "Массаж"}, SITE, LOCALE) == "Массаж — Neva Beauty"
