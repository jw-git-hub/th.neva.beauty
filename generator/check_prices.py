"""Парити-тест цен: сверяет data/prices.json (источник истины) с ценами
в собранном сайте. Падает (exit 1) при любом расхождении — защищает требование
100% точности цен.

Пять уровней сверки:
  1. таблица прайса — построчно против прайса своей страницы;
  2. суммы в прозе — каждое число со знаком бата (฿ или THB) вне таблицы обязано быть
     в прайсе хоть одной услуги (на витрине — ещё и в products.yml);
  3. карточки «от … ฿» — обязаны равняться минимуму той услуги, куда ведут;
  4. противоречия между страницами — услуга со своей страницей, попавшая
     строкой в чужой прайс, обязана стоить там столько же;
  5. витрина товара — карточка на /kosmetika/ против строки в products.yml.

Уровень 1 ловит ошибку показа, уровни 2–4 — ошибку содержания: выдуманную сумму
в тексте, устаревшую подпись на карточке и две разные цены одной услуги.
Уровень 5 держит товар под той же гарантией, что и услуги: цена на витрине
не может разойтись со своим источником.

Языки. Уровни 1, 4 и 5 сверяют русский текст с данными мастера. Страницы другого языка
сверяются с русскими позиционно (уровень 6): n-я строка прайса переводной страницы несёт
те же числа, что n-я русская, — слова вокруг цены переводчик меняет, цену не может.
Карточки и суммы в прозе (уровни 2 и 3) читаются на страницах всех языков; суммы прозы — по
записи суммы языка страницы (<html lang>): «20 000 ฿» у русской, «฿20,000» и «THB 400» у английской,
выжимка llms.txt — по блокам языков, каждый по записи суммы своего языка. Адреса страниц
берутся из таблицы маршрутов: у переводных страниц свои слаги.

Запуск: cd generator && ../.venv/bin/python check_prices.py [--site DIR | --preview]"""
import argparse
import re
import sys
from collections import Counter
from functools import lru_cache
from typing import NamedTuple
from pathlib import Path
from bs4 import BeautifulSoup

from build import load
from llms import language_blocks
from price_display import price_from
from price_markup import COMBO_ITEM, COMBO_VALUE, PRICE_CELL_SELECTOR, PRICE_ROW, PRICE_VALUE
from pricing import PROMO_PREFIX, format_price, price_name_parts
from routes import SHOP
from site_languages import (add_site_options, checked_directory, expected_locales,
                            foreign_language_error, make_routes, missing_language_errors)

ROOT = Path(__file__).resolve().parent
DEFAULT_SITE = ROOT.parent / "th.neva.beauty"
LLMS_TXT = "llms.txt"  # выжимка для ИИ: не HTML, но суммы в ней те же
CURRENCY_SIGN = "฿"

PRICE_NAME = ".pricelist__name"
PRICE_DESC = ".pricelist__desc"
PRICE_TABLE = ".pricelist"
# Сеты показываются карточками, а не строкой таблицы, но сверять их надо так же:
# для парити-теста это те же «название → цена».
COMBO_NAME = ".combo__name"
COMBO_DESC = ".combo__desc"
CARD = "a.related-card"
CARD_PRICE = ".related-card__price"
ROBOT_MARKUP = "script, style"
# Витрина товара: те же «название → цена», но карточками и из своего источника.
PRODUCT_CARD = ".product-card"
PRODUCT_NAME = ".product-card__body h3"
PRODUCT_VOLUME = ".product-card__vol"  # объём внутри заголовка: «OI Oil 50 ml»
PRODUCT_PRICE = ".product-card__price"

SITE_CONFIG, CONTENT, PRICES, PRODUCTS = load()

problems = []


def use_site(path, preview=False, locales_dir=None):
    """Каталог проверки и ожидаемые в нём языки (по настройкам: locales, в режиме черновика
    ещё preview_locales): LOCALE — основной, ROUTES — адреса страниц."""
    global SITE, LOCALES, LOCALE, ROUTES
    SITE = path
    LOCALES = expected_locales(SITE_CONFIG, preview, locales_dir)
    LOCALE = LOCALES[0]
    ROUTES = make_routes(SITE_CONFIG, CONTENT, LOCALES)


use_site(DEFAULT_SITE)


def clean(text):
    return re.sub(r"\s+", " ", text).strip()


def page_soup(path):
    return BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")


def displayed_name(name):
    """Название позиции так, как его читает клиент в таблице.

    Строка прайса и строка на странице отличаются подачей: суффикс из выгрузки
    Tilda уходит в подпись, префикс «Акция» — в метку. Сверять надо именно вид
    на странице, иначе парити-тест ловил бы собственное оформление, а не
    расхождение с прайсом."""
    parts = price_name_parts(name)
    prefix = f"{PROMO_PREFIX} " if parts["promo"] else ""
    return clean(f"{prefix}{parts['name']} {parts['note']}")


def price_items():
    """Плоский список позиций всех прайсов: (слаг услуги, раздел, позиция)."""
    return [(slug, section["section"], item)
            for slug, sections in PRICES.items()
            for section in sections
            for item in section["items"]]


# Сумма — число со знаком валюты после («2500 ฿») или перед («฿2,500», «THB 400»);
# диапазон — «ЧИСЛО–ЧИСЛО» со знаком при одном или обоих концах. Диапазон пишется без
# пробелов вокруг тире («600–1200 ฿»), поэтому «Morpheus 8 — 15 000 ฿» читается как одно
# число, а не как два: тире с пробелами разделяет, тире без пробелов связывает.
# Разделитель разрядов — из записи суммы языка страницы: пробел-подобный (пробел,
# неразрывный, узкий неразрывный) ставит разряды по правилам своего языка, запятая
# отделяет ровно три цифры. У русской страницы запятая не разделитель: «4,000 ฿» там не 4000.
CURRENCY_CODE = SITE_CONFIG["business"]["currency"]
CURRENCY_SIGN_PATTERN = rf"(?:{re.escape(CURRENCY_SIGN)}|(?<![A-Za-z]){CURRENCY_CODE}(?![A-Za-z]))"
SPACE_SEPARATORS = " \u00a0\u202f"
RANGE_DASH = "[–-]"
# Разделители разрядов, которые знают языки сайта: по ним ищутся все суммы страницы, а
# записанные не по записи её языка («9,500 ฿» у русской, «9 500 ฿» у английской) — находка.
KNOWN_SEPARATORS = (" ", ",")
# Число со знаком после не начинается внутри слова: у «Morpheus8 ฿15,000» и «M22 ฿7,000»
# цифра названия не берёт знак у суммы, который стоит перед ней.
WORD_START = r"(?<!\w)"
# Между знаком валюты и числом — только пробелы той же строки: перенос строки не склеивает
# «Цены в ฿» с числом «3 процедуры» на следующей.
SAME_LINE_SPACES = rf"[{SPACE_SEPARATORS}]*"


def group_pattern(separator):
    """Один разряд после разделителя: у пробела — любая группа цифр, у остальных — три."""
    if separator.isspace():
        return rf"[{SPACE_SEPARATORS}]\d+"
    return rf"{re.escape(separator)}\d{{3}}"


@lru_cache(maxsize=None)
def amount_regexes(separators):
    """Число с разрядами и сумма целиком для набора разделителей: (число, сумма)."""
    kinds = "|".join(f"(?:{group})+" for group in dict.fromkeys(group_pattern(s) for s in separators))
    number = rf"\d+(?:{kinds})?"  # разряды одного вида: «2,500 3» — число и ещё число, а не одно
    before = rf"{CURRENCY_SIGN_PATTERN}{SAME_LINE_SPACES}"
    tail = rf"(?:{RANGE_DASH}(?:{before})?{number})?"
    sign_first = rf"{before}{number}{tail}"
    sign_last = rf"{WORD_START}{number}{tail}[{SPACE_SEPARATORS}]?{CURRENCY_SIGN_PATTERN}"
    # «до1500 ฿»: число, приклеенное к слову слева, — сумма, если знак за ним не начинает
    # следующую («Morpheus8 ฿15,000»: цифра названия, сумма — 15000)
    glued = (rf"(?<=[^\W\d_])\d+[{SPACE_SEPARATORS}]?{CURRENCY_SIGN_PATTERN}"
             rf"(?!{SAME_LINE_SPACES}\d)")
    return re.compile(number), re.compile(f"{sign_first}|{sign_last}|{glued}")


class AmountReading(NamedTuple):
    """Суммы текста: numbers — записанные по записи языка, misgrouped — с чужими разрядами."""
    numbers: list
    misgrouped: list


def grouped_numbers(span, separators):
    """Числа суммы span при разрядах, допустимых separators."""
    number_re, amount_re = amount_regexes(separators)
    return [int(re.sub(r"\D", "", number))
            for match in amount_re.finditer(span)
            for number in number_re.findall(match.group(0))]


def read_amounts(text, separators):
    """Суммы текста: ищутся по всем известным разделителям, а числа берутся только из тех,
    что записаны по separators. Сумма с чужими разрядами не читается последней группой:
    «9,500 ฿» на русской странице — не 500, а находка."""
    separators = tuple(dict.fromkeys(separators))
    reading = AmountReading([], [])
    for match in amount_regexes(KNOWN_SEPARATORS)[1].finditer(text):
        span = match.group(0)
        known = grouped_numbers(span, KNOWN_SEPARATORS)
        if grouped_numbers(span, separators) == known:
            reading.numbers.extend(known)
        else:
            reading.misgrouped.append(clean(span))
    return reading


def page_amounts(text, money):
    """Суммы текста страницы языка money."""
    return read_amounts(text, (money.group_separator,))


def price_numbers(text, money):
    """Все суммы текста страницы языка money числами: «10 000 ฿» → 10000, «300–5000 ฿» →
    300 и 5000; на английской странице ещё «฿2,500», «THB 400», «฿600–฿1,200»."""
    return page_amounts(text, money).numbers


def catalogue_numbers():
    """Все суммы прайсов — единственные числа, которые сайту можно называть ценой."""
    return {number for _, _, item in price_items()
            for number in price_numbers(format_price(item["price"], LOCALE.money), LOCALE.money)}


def product_prices():
    """Плоский список витрины: (название, объём, цена) из products.yml."""
    return [(item["title"], item["volume"], item["price"])
            for brand in PRODUCTS["brands"] for item in brand["products"]]


def product_numbers():
    """Суммы витрины. Отдельно от прайса услуг: цену товара можно называть
    только на витрине, иначе опечатка в прайсе процедуры пройдёт молча,
    случайно совпав с ценой шампуня."""
    return {number for _, _, price in product_prices()
            for number in price_numbers(format_price(price, LOCALE.money), LOCALE.money)}


# ── Уровень 1: таблица прайса против prices.json ──────────────────────────────

def expected_rows():
    """Эталон — строки прайса из data/prices.json (источник истины)."""
    rows = Counter()
    for slug, _, item in price_items():
        if clean(item["price"]):
            rows[(slug, displayed_name(item["name"]),
                  clean(format_price(item["price"], LOCALE.money)))] += 1
    return rows


def rendered_entry(node, name_sel, desc_sel, value_sel):
    """Пара «название → цена» так, как её видит клиент.

    Пояснение к позиции в сверку не идёт: это подпись оформления, а не часть
    названия из прайса."""
    name = node.select_one(name_sel)
    desc = name.select_one(desc_sel)
    if desc:
        desc.extract()
    return clean(name.get_text()), clean(node.select_one(value_sel).get_text())


def rendered_rows():
    """Факт — позиции прайса из собранных страниц услуг: строки и карточки сетов."""
    rows = Counter()
    for slug in PRICES:
        soup = page_soup(SITE / ROUTES.out_file(LOCALE, slug))
        for row in soup.select(PRICE_ROW):
            rows[(slug, *rendered_entry(row, PRICE_NAME, PRICE_DESC, PRICE_VALUE))] += 1
        for card in soup.select(COMBO_ITEM):
            rows[(slug, *rendered_entry(card, COMBO_NAME, COMBO_DESC, COMBO_VALUE))] += 1
    return rows


def check_table_rows():
    """Уровень 1. Возвращает пару «позиций в прайсах, позиций на страницах»."""
    expected, rendered = expected_rows(), rendered_rows()
    for label, missing in (("нет на странице", expected - rendered),
                           ("нет в прайсе", rendered - expected)):
        for (slug, name, price), count in sorted(missing.items()):
            problems.append(f"таблица {slug}: {label} — «{name}» {price} ×{count}")
    return sum(expected.values()), sum(rendered.values())


# ── Уровни 2 и 3: один проход по собранным страницам ──────────────────────────

def card_page_id(href, locale):
    """Страница с прайсом, на которую ведёт карточка: адрес читается через таблицу маршрутов
    языка карточки, а не отрезается от строки — у переводных страниц свои слаги."""
    return next((page_id for page_id in PRICES if ROUTES.href(locale, page_id) == href), None)


def card_price_matches(shown, expected, locale):
    """Русская карточка сверяется текстом слово в слово; переводная — числами: слова
    вокруг цены («from», «от») и запись разрядов у языка свои."""
    if locale.code == LOCALE.code:
        return clean(shown) == clean(expected)
    return integers(shown) == integers(expected)


def check_cards(page_name, soup, locale):
    """Уровень 3: «от … ฿» на карточке равно минимуму прайса своей услуги."""
    for card in soup.select(CARD):
        shown = card.select_one(CARD_PRICE)
        if not shown:
            continue
        page_id = card_page_id(card["href"], locale)
        if page_id is None:
            problems.append(f"карточка {page_name} → {card['href']}: нет такой страницы с прайсом")
            continue
        expected = clean(price_from(PRICES.get(page_id, []), CURRENCY_SIGN, LOCALE) or "")
        if not card_price_matches(shown.get_text(), expected, locale):
            problems.append(f"карточка {page_name} → /{page_id}/: показано "
                            f"«{clean(shown.get_text())}», в прайсе «{expected}»")


def prose_text(soup):
    """Текст страницы без таблиц прайса и без разметки для роботов.

    Таблицу сверяет уровень 1, JSON-LD собирается из того же каталога цен —
    здесь остаётся то, что писал человек: описания, преимущества, ответы FAQ."""
    for element in soup.select(f"{ROBOT_MARKUP}, {PRICE_TABLE}"):
        element.decompose()
    return soup.get_text(" ")


def check_prose(page_name, reading, allowed, language):
    """Уровень 2: сумма, названная прозой, обязана быть в прайсе и записана по записи языка."""
    for span in reading.misgrouped:
        problems.append(f"проза {page_name}: сумма «{span}» записана не по записи языка {language}")
    for number in reading.numbers:
        if number not in allowed:
            problems.append(f"проза {page_name}: суммы {number} {CURRENCY_SIGN} "
                            f"нет ни в одном прайсе")


def check_llms(text, allowed):
    """Уровень 2 для выжимки для ИИ: суммы каждого блока языка читаются по записи его языка;
    у ожидаемого языка нет блока — находка."""
    blocks = language_blocks(text, SITE_CONFIG, LOCALES)
    for locale in LOCALES:
        if locale.code not in blocks:
            problems.append(f"{LLMS_TXT}: нет блока языка {locale.code}")
            continue
        check_prose(f"{LLMS_TXT} [{locale.code}]", page_amounts(blocks[locale.code], locale.money),
                    allowed, locale.code)


def check_pages():
    """Уровни 2 и 3 по всем собранным страницам плюс выжимка для ИИ.

    Карточки читаются до прозы: prose_text() выбрасывает узлы из дерева."""
    allowed = catalogue_numbers()
    # Витрина и выжимка для ИИ называют ещё и цены товара — им список шире.
    with_products = allowed | product_numbers()
    shop_pages = {Path(ROUTES.out_file(locale, SHOP)) for locale in LOCALES}
    locale_by_lang = {locale.html_lang: locale for locale in LOCALES}
    for path in sorted(SITE.rglob("*.html")):
        page_name = path.relative_to(SITE)
        soup = page_soup(path)
        locale = locale_by_lang.get(soup.html.get("lang", "") if soup.html else "")
        if locale is None:
            problems.append(foreign_language_error(page_name, soup.html.get("lang", "")
                                                   if soup.html else "", LOCALES))
            continue
        check_cards(page_name, soup, locale)
        check_prose(page_name, page_amounts(prose_text(soup), locale.money),
                    with_products if page_name in shop_pages else allowed, locale.code)
    check_llms((SITE / LLMS_TXT).read_text(encoding="utf-8"), with_products)


# ── Уровень 5: витрина товара против products.yml ─────────────────────────────

def expected_products():
    """Эталон — позиции витрины из data/products.yml (источник истины)."""
    return Counter((title, volume, clean(format_price(price, LOCALE.money)))
                   for title, volume, price in product_prices())


def rendered_products():
    """Факт — карточки с собранной страницы витрины."""
    path = SITE / ROUTES.out_file(LOCALE, SHOP)
    rows = Counter()
    if not path.exists():
        return rows
    for card in page_soup(path).select(PRODUCT_CARD):
        # Объём — вложенный span заголовка, поэтому вынимается из дерева,
        # а не отрезается от строки: у названий бывают свои цифры.
        heading = card.select_one(PRODUCT_NAME)
        volume = heading.select_one(PRODUCT_VOLUME).extract()
        rows[(clean(heading.get_text()),
              clean(volume.get_text()),
              clean(card.select_one(PRODUCT_PRICE).get_text()))] += 1
    return rows


def check_products():
    """Уровень 5. Возвращает пару «позиций в products.yml, позиций на витрине»."""
    expected, rendered = expected_products(), rendered_products()
    for label, missing in (("нет на витрине", expected - rendered),
                           ("нет в products.yml", rendered - expected)):
        for (title, volume, price), count in sorted(missing.items()):
            problems.append(f"витрина: {label} — «{title}, {volume}» {price} ×{count}")
    return sum(expected.values()), sum(rendered.values())


# ── Уровень 4: противоречия между страницами ──────────────────────────────────

def cross_page_conflicts(slug, title, items):
    """Строки чужих прайсов, где услуга `slug` стоит не столько же.

    Услуга со своей страницей встречается и в прайсе раздела — там она названа
    полным именем («Davines Naturaltech Tailoring», «Tokio Inkarami - Короткие
    волосы»). Цена такой строки обязана совпадать с одной из цен своей страницы,
    иначе клиент видит два разных числа за одну процедуру, а робот — противоречие
    в разметке."""
    own = {clean(item["price"]) for owner, _, item in items if owner == slug}
    return [(owner, section, item) for owner, section, item in items
            if owner != slug and title.lower() in item["name"].lower()
            and clean(item["price"]) not in own]


def check_cross_page():
    """Уровень 4 по всем услугам, у которых есть своя страница."""
    items = price_items()
    for slug, service in CONTENT["services"].items():
        own = ", ".join(sorted({clean(item["price"])
                                for owner, _, item in items if owner == slug}))
        for owner, section, item in cross_page_conflicts(slug, service["title"], items):
            problems.append(f"противоречие /{slug}/: «{item['name']}» в прайсе "
                            f"{owner} ({section}) стоит {clean(item['price'])}, "
                            f"на своей странице — {own}")


# ── Уровень 6: переводные страницы против русских ────────────────────────────

GROUP_SEPARATOR_RE = re.compile(r"(?<=\d)[ \u00a0\u202f,](?=\d)")
INTEGER_RE = re.compile(r"\d+")


def integers(text):
    """Все целые числа текста; разряды склеены: «от 4 000 ฿» и «from 4,000 ฿» дают [4000],
    «35 ฿/минута» и «35 ฿ per minute» — [35], «бесплатно» и «free» — []."""
    return [int(number) for number in INTEGER_RE.findall(GROUP_SEPARATOR_RE.sub("", text))]


def price_cells(soup):
    """Тексты цен страницы услуги в порядке строк: цена строки таблицы или карточки сета."""
    return [clean(cell.get_text()) for cell in soup.select(PRICE_CELL_SELECTOR)]


def check_page_prices(page_id, locale):
    """Цены страницы услуги на языке locale против русской страницы, строка за строкой.
    Возвращает число сверенных строк."""
    path = SITE / ROUTES.out_file(locale, page_id)
    if not path.is_file():
        problems.append(f"прайс {page_id} [{locale.code}]: нет страницы {path.relative_to(SITE)}")
        return 0
    main_cells = price_cells(page_soup(SITE / ROUTES.out_file(LOCALE, page_id)))
    cells = price_cells(page_soup(path))
    if len(cells) != len(main_cells):
        problems.append(f"прайс {page_id} [{locale.code}]: строк {len(cells)}, "
                        f"у {LOCALE.code}: {len(main_cells)}")
        return 0
    for number, (main_cell, cell) in enumerate(zip(main_cells, cells), start=1):
        if integers(cell) != integers(main_cell):
            problems.append(f"прайс {page_id} [{locale.code}], строка {number}: «{cell}» "
                            f"≠ «{main_cell}» у {LOCALE.code}")
    return len(cells)


def check_language_prices():
    """Уровень 6. Возвращает число строк, сверенных с русскими, по всем неосновным языкам."""
    return sum(check_page_prices(page_id, locale)
               for locale in LOCALES[1:] for page_id in PRICES)


def parse_args(argv):
    parser = argparse.ArgumentParser(description="Парити-тест цен собранного сайта")
    add_site_options(parser, DEFAULT_SITE)
    return parser.parse_args(argv)


def main(argv=None):
    problems.clear()  # находки прошлого запуска в этом же процессе — не наши
    args = parse_args(argv)
    use_site(checked_directory(args), args.preview)
    problems.extend(missing_language_errors(SITE, LOCALES))
    expected_total, rendered_total = check_table_rows()
    check_pages()
    check_cross_page()
    products_expected, products_rendered = check_products()
    compared = check_language_prices()
    for problem in problems:
        print("  ", problem)
    print(f"языки: {', '.join(locale.code for locale in LOCALES)}")
    print(f"позиций в прайсах: {expected_total}, на страницах: {rendered_total}")
    print(f"позиций на витрине: {products_expected}, в products.yml: {products_rendered}")
    if len(LOCALES) > 1:
        print(f"строк прайса сверено с {LOCALE.code} по языкам "
              f"{', '.join(locale.code for locale in LOCALES[1:])}: {compared}")
    print("PRICE PARITY OK" if not problems
          else f"PRICE PARITY FAILED: расхождений {len(problems)}")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
