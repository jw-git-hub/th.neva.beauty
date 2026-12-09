"""Данные одного языка: тексты, витрина, прайс, строки site.yml, интерфейс, политика.

Копия модуля vn.neva.beauty: правку переносить в оба сайта.
Отличия th: принимает и возвращает SiteData сборки (site, content, prices, products);
накладка есть и у витрины (locales/<код>/products.yml); прайс переводится целиком, а не
при показе; замка перевода и автотеста пар нет (этап 5); модуль не знает build; корень накладки,
не ставший словарём, в сообщении называет файл языка (<код>/content.yml).

Основной язык (первый в site.yml, живёт в корне) — мастер: его данные берутся как
есть. Любой другой язык собирается из data/locales/<код>/: накладок content.yml и
products.yml, словаря prices.yml и privacy.html.j2. Все проблемы перевода собираются
в один список: сборка падает сразу со всем списком, и этот же список печатает
translation_status.py. Загруженные данные не меняются: язык получает собственные копии.
"""
import copy

import yaml

import overlay
import price_translation
import translation_problem
from locales import LOCALES_DIR, PRIVACY_FILE, localized_site, site_problems, ui_problems
from translation_problem import tag

CONTENT_FILE = "content.yml"
PRODUCTS_FILE = "products.yml"
PRICES_FILE = "prices.yml"
PROMO_KEY = "price.promo"


def _load_yaml(code, name, directory):
    path = directory / code / name
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def load_overlay(code, directory=LOCALES_DIR):
    return _load_yaml(code, CONTENT_FILE, directory)


def load_products_overlay(code, directory=LOCALES_DIR):
    return _load_yaml(code, PRODUCTS_FILE, directory)


def load_price_catalog(code, directory=LOCALES_DIR):
    return _load_yaml(code, PRICES_FILE, directory)


def privacy_exists(code, directory=LOCALES_DIR):
    return (directory / code / PRIVACY_FILE).exists()


def _copy_of(data):
    return data._replace(**copy.deepcopy(data._asdict()))


def _localized_site(site, locale):
    """(site языка, проблемы строк site). Опечатка в ключе файла языка — строка в списке:
    без неё translation_status упал бы трейсбеком."""
    problems = site_problems(site, locale)
    try:
        return localized_site(site, locale), tag(translation_problem.SITE, problems)
    except ValueError as error:
        return copy.deepcopy(site), tag(translation_problem.SITE, [*problems, f"site: {error}"])


def _page_problems(data, locale, directory):
    """(тексты, витрина, проблемы): накладки content.yml и products.yml на мастер."""
    content, content_texts = overlay.merge_translation(
        data.content, load_overlay(locale.code, directory), overlay.CONTENT_FIELDS,
        f"{locale.code}/{CONTENT_FILE}")
    products, product_texts = overlay.merge_translation(
        data.products, load_products_overlay(locale.code, directory), overlay.PRODUCT_FIELDS,
        f"{locale.code}/{PRODUCTS_FILE}")
    problems = (tag(translation_problem.CONTENT, content_texts)
                + tag(translation_problem.PRODUCTS, product_texts))
    return content, products, problems


def _translated_prices(data, locale, raw_catalog, price_problems):
    """Прайс языка. Со словарём в проблемах переводить нечем: копия мастера, её отбросит
    prepare вместе со всем результатом."""
    promo_word = locale.ui.get(PROMO_KEY)
    if price_problems or not isinstance(promo_word, str):
        return copy.deepcopy(data.prices)
    translator = price_translation.PriceTranslation(
        price_translation.sanitized(raw_catalog), promo_word)
    return translator.translate_prices(data.prices)


def _privacy_problems(locale, directory):
    if privacy_exists(locale.code, directory):
        return []
    return tag(translation_problem.PRIVACY, [
        f"privacy: нет перевода политики ({locale.code}/{PRIVACY_FILE})"])


def translation_problems(locale, main_locale, data, directory=LOCALES_DIR):
    """(данные языка, все проблемы перевода). Основной язык проблем не имеет."""
    if locale.code == main_locale.code:
        return _copy_of(data), []
    content, products, problems = _page_problems(data, locale, directory)
    raw_catalog = load_price_catalog(locale.code, directory)
    price_problems = tag(translation_problem.PRICES, price_translation.catalog_problems(
        data.prices, raw_catalog, data.site["business"]))
    site, site_texts = _localized_site(data.site, locale)
    problems += (price_problems + tag(translation_problem.UI, ui_problems(main_locale, locale))
                 + site_texts + _privacy_problems(locale, directory))
    prices = _translated_prices(data, locale, raw_catalog, price_problems)
    return data._replace(site=site, content=content, prices=prices, products=products), problems


def prepare(locale, main_locale, data, directory=LOCALES_DIR):
    """Данные языка для сборки: копии, а для неосновного языка — с переводом. Перевод
    с проблемами — ошибка со всем списком."""
    language, problems = translation_problems(locale, main_locale, data, directory)
    if problems:
        raise ValueError(f"Перевод {locale.code} не готов, проблем: {len(problems)}. "
                         f"Список — python generator/translation_status.py {locale.code}\n"
                         + "\n".join(problems))
    return language
