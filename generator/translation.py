"""Данные одного языка: тексты, витрина, прайс, строки site.yml, интерфейс, политика.

Копия модуля vn.neva.beauty: правку переносить в оба сайта.
Отличия th: принимает и возвращает SiteData сборки (site, content, prices, products);
накладка есть и у витрины (locales/<код>/products.yml); прайс переводится целиком, а не
при показе; автотест пар строк (translation_pairs) проверяет и накладку витрины, а
каталог языков (directory) передаётся и ему — глоссарий и исключения пар берутся оттуда;
prepare начинает ошибку с translation_lock.lock_help, если у языка есть замок (в vn этой
инструкции нет); имена файлов накладок (CONTENT_FILE, PRODUCTS_FILE) живут в locales.py —
их знает и translation_lock, а импорт translation в нём дал бы круг; _translated_prices
передаёт в PriceTranslation запись суммы языка (locale.money): английские разряды и знак
валюты; модуль не знает build.

Основной язык (первый в site.yml, живёт в корне) — мастер: его данные берутся как
есть. Любой другой язык собирается из data/locales/<код>/: накладок content.yml и
products.yml, словаря prices.yml и privacy.html.j2. Все проблемы перевода собираются
в один список: сборка падает сразу со всем списком, и этот же список печатает
translation_status.py. Загруженные данные не меняются: язык получает собственные копии.
"""
import copy

import yaml

import overlay
import pair_exceptions
import pair_terms
import price_translation
import translation_lock
import translation_pairs
import translation_problem
from locales import (CONTENT_FILE, LOCALES_DIR, PRIVACY_FILE, PRODUCTS_FILE, localized_site,
                     site_problems, ui_problems)
from translation_problem import tag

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
        price_translation.sanitized(raw_catalog), promo_word, locale.money)
    return translator.translate_prices(data.prices)


def _privacy_problems(locale, directory):
    if privacy_exists(locale.code, directory):
        return []
    return tag(translation_problem.PRIVACY, [
        f"privacy: нет перевода политики ({locale.code}/{PRIVACY_FILE})"])


def _untranslated(page_problems, group):
    """Пути, по которым накладка не дала перевода: до первого «:» сообщения."""
    return [problem.partition(":")[0] for problem in page_problems if problem.group == group]


def _privacy_texts(locale, main_locale, directory):
    """(русский шаблон, перевод шаблона) политики или None, если перевода нет."""
    if not privacy_exists(locale.code, directory):
        return None
    return tuple(translation_lock.load_privacy_source(code, directory)
                 for code in (main_locale.code, locale.code))


def _pairs(data, content, products, page_problems, locale, catalog, main_locale, directory):
    """Пары «русская — английская строка» всех текстов языка."""
    return (translation_pairs.content_pairs(
                data.content, content, _untranslated(page_problems, translation_problem.CONTENT))
            + translation_pairs.product_pairs(
                data.products, products, _untranslated(page_problems, translation_problem.PRODUCTS))
            + translation_pairs.site_pairs(data.site, locale.site)
            + translation_pairs.price_pairs(data.prices, catalog)
            + translation_pairs.privacy_pairs(_privacy_texts(locale, main_locale, directory)))


def _pair_problems(data, content, products, page_problems, locale, raw_catalog, main_locale,
                   directory):
    """Автотест пар: числа, подстановки, ссылки, теги и обязательные термины глоссария."""
    pairs = _pairs(data, content, products, page_problems, locale,
                   price_translation.sanitized(raw_catalog), main_locale, directory)
    return translation_pairs.pair_problems(
        pairs, pair_terms.load_terms(locale.code, directory),
        pair_exceptions.load_exceptions(locale.code, directory))


def _lock_problems(locale, main_locale, data, directory):
    """Замок ставится после одобрения перевода. Нет замка — нечего сверять."""
    locked = translation_lock.load_lock(locale.code, directory)
    if locked is None:
        return []
    current = translation_lock.source_fingerprints(
        data, main_locale, translation_lock.load_privacy_source(main_locale.code, directory))
    return tag(translation_problem.LOCK, translation_lock.lock_problems(locked, current, locale.code))


def translation_problems(locale, main_locale, data, directory=LOCALES_DIR, check_lock=True):
    """(данные языка, все проблемы перевода). Основной язык проблем не имеет.
    check_lock=False — для lock_translation: он решает, ставить ли замок, и сам замка не ждёт."""
    if locale.code == main_locale.code:
        return _copy_of(data), []
    content, products, problems = _page_problems(data, locale, directory)
    page_problems = list(problems)
    raw_catalog = load_price_catalog(locale.code, directory)
    price_problems = tag(translation_problem.PRICES, price_translation.catalog_problems(
        data.prices, raw_catalog, data.site["business"]))
    site, site_texts = _localized_site(data.site, locale)
    problems += (price_problems + tag(translation_problem.UI, ui_problems(main_locale, locale))
                 + site_texts + _privacy_problems(locale, directory))
    problems += _pair_problems(data, content, products, page_problems, locale, raw_catalog,
                               main_locale, directory)
    if check_lock:
        problems += _lock_problems(locale, main_locale, data, directory)
    prices = _translated_prices(data, locale, raw_catalog, price_problems)
    return data._replace(site=site, content=content, prices=prices, products=products), problems


def _lock_header(code, directory):
    """Инструкция замка — первой строкой ошибки, если у языка есть замок: перевод уже
    принят, и любая ошибка почти всегда значит, что он отстал от русской правки (в замок
    не входят цены — их правка падает в группе prices); причина названа в списке ниже."""
    has_lock = translation_lock.load_lock(code, directory) is not None
    return translation_lock.lock_help(code) if has_lock else ""


def prepare(locale, main_locale, data, directory=LOCALES_DIR):
    """Данные языка для сборки: копии, а для неосновного языка — с переводом. Перевод
    с проблемами — ошибка со всем списком."""
    language, problems = translation_problems(locale, main_locale, data, directory)
    if problems:
        raise ValueError(_lock_header(locale.code, directory)
                         + f"Перевод {locale.code} не готов, проблем: {len(problems)}. "
                         f"Список — python generator/translation_status.py {locale.code}\n"
                         + "\n".join(problems))
    return language
