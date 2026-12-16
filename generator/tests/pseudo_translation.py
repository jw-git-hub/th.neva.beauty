"""Псевдоперевод для тестов: «EN » и латиница вместо каждой русской строки.

Образец — pseudo_translation vn.neva.beauty.
Отличия th: русские буквы заменяются латинскими (транслитерация), поэтому любая
кириллица, оставшаяся на странице языка, — непереведённая строка, а не результат
псевдоперевода; накладка пишется и для витрины (products.yml), прайс получает словарь
цен-слов, строки интерфейса переводятся целиком. Подстановки {…} и теги внутри строк
не трогаются: по ним сборка находит цены и ссылки. Числа пишутся по-английски — разряды
запятой, дробь точкой: автотест пар разбирает английскую сторону именно так.

Псевдоязык живёт только во временном каталоге теста: тесты берут свои копии, а настоящий
перевод из generator/data/locales/ проверяет test_real_translations.py.
"""
import re
import shutil

import yaml

import overlay
import price_translation as pt
from locales import LOCALES_DIR, SITE_LOCATION_FIELDS, SITE_OG_FIELDS, SITE_TEXT_FIELDS
from plural import FORMS, forms
from pricing import NAME_QUALIFIER_SEP

PREFIX = "EN "
# Английский title заканчивается « | Neva Beauty», русский — « — Neva Beauty»: псевдоперевод
# меняет связку, чтобы собранные им страницы проходили проверку суффикса title.
RUSSIAN_BRAND_SUFFIX = " — Neva Beauty"
ENGLISH_BRAND_SUFFIX = " | Neva Beauty"
# Аппарат по-русски «Morpheus 8», по-английски «Morpheus8»: псевдоперевод пишет по-английски.
RUSSIAN_MORPHEUS, ENGLISH_MORPHEUS = "Morpheus 8", "Morpheus8"
FROM_PHRASE = "from {price}"
RUSSIAN_PLURAL_RULE, ENGLISH_PLURAL_RULE = "east_slavic", "english"
# Запись суммы английского: «฿20,000», разряды с четырёх цифр («฿2,500»).
ENGLISH_MONEY = {"sign_first": True, "group_separator": ",", "group_from_digits": 4}
ENGLISH_MONTHS = ["January", "February", "March", "April", "May", "June", "July",
                  "August", "September", "October", "November", "December"]
# Страницы трёх видов — раздел, услуга, витрина — получают слаг «<код>-<идентификатор>»,
# остальные остаются с слагом = идентификатор: сквозные тесты идут и по пути «слаг ≠ id»,
# и по пути «слаг = id».
SLUGGED_PAGES = ("volosy", "massazh", "kosmetika")
CONTENT_FILE, PRODUCTS_FILE, PRICES_FILE = "content.yml", "products.yml", "prices.yml"
PRIVACY_FILE = "privacy.html.j2"
SITE_FILE = "site.yml"

# Одна русская буква — не больше одной латинской: перевод не длиннее оригинала, и заголовок
# или описание в границах длины остаются в них (проверки check_content их читают).
_LETTERS = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "z",
    "з": "z", "и": "i", "й": "j", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "h", "ц": "c",
    "ч": "c", "ш": "s", "щ": "s", "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "u",
    "я": "a"}
_TRANSLITERATION = str.maketrans(
    {**_LETTERS, **{letter.upper(): latin.capitalize() for letter, latin in _LETTERS.items()}})
# Теги и подстановки ({price:…}, {whatsapp}, {title}) остаются как есть.
_KEEP_RE = re.compile(r"(<[^>]*>|\{[^}]*\})")
# Предлог «с» рядом с латинской «S» («Scarlet S с кожей») дал бы «S s» — повтор слова,
# которого в настоящем переводе нет: проверка двойных слов приняла бы его за находку.
_PREPOSITION_RE = re.compile(r"(?<!\w)с(?!\w)")
# Русская запись числа: дробь запятой («1,5»), разряды пробелом (обычным, неразрывным,
# узким, тонким — «10 000»). По-английски — «1.5» и «10,000».
_DECIMAL_COMMA_RE = re.compile(r"(?<=\d),(?=\d)")
_GROUPED_NUMBER_RE = re.compile(r"(?<!\d)\d{1,3}(?:[ \u00a0\u202f\u2009]\d{3})+(?!\d)")
_GROUP_SEPARATOR_RE = re.compile(r"[ \u00a0\u202f\u2009]")
# Подпись ячейки таблицы политики — атрибут, который тоже читает человек.
_LABEL_RE = re.compile(r'(data-label=")([^"]*)(")')


def _english_numbers(chunk):
    dotted = _DECIMAL_COMMA_RE.sub(".", chunk)
    return _GROUPED_NUMBER_RE.sub(lambda number: _GROUP_SEPARATOR_RE.sub(",", number[0]), dotted)


def _transliterate(chunk):
    english = _PREPOSITION_RE.sub("so", chunk).translate(_TRANSLITERATION)
    return _english_numbers(english.replace(RUSSIAN_MORPHEUS, ENGLISH_MORPHEUS))


def pseudo_text(text):
    """«EN » + текст латиницей; пустая строка остаётся пустой."""
    if not text:
        return text
    chunks = _KEEP_RE.split(text)
    translated = PREFIX + "".join(chunk if index % 2 else _transliterate(chunk)
                                  for index, chunk in enumerate(chunks))
    return _english_brand_suffix(translated)


def _english_brand_suffix(text):
    if text.endswith(RUSSIAN_BRAND_SUFFIX):
        return text[:-len(RUSSIAN_BRAND_SUFFIX)] + ENGLISH_BRAND_SUFFIX
    return text


def _pseudo_leaf(value):
    return [pseudo_text(line) for line in value] if isinstance(value, list) else pseudo_text(value)


def _child_path(path, key):
    return f"{path}.{key}" if path else str(key)


def pseudo_overlay(node, fields, path=""):
    """Накладка той же формы, что мастер: только переводимые поля. Поля, которые решает
    мастер (официальные названия товаров), в накладку не попадают."""
    if isinstance(node, list):
        return [pseudo_overlay(item, fields, f"{path}[]") for item in node]
    result = {}
    for key, value in node.items():
        child = _child_path(path, key)
        if overlay.is_master_only(child):
            continue
        if key in fields:
            result[key] = _pseudo_leaf(value)
        elif overlay.is_container(value):
            result[key] = pseudo_overlay(value, fields, child)
    return result


def pseudo_prices(prices):
    """Словарь прайса: каждая строка, которой нужен перевод, получает псевдоперевод."""
    catalog = {kind: {} for kind in pt.KINDS}
    for _, kind, key in pt.required_keys(prices):
        catalog[kind][key] = pseudo_text(key).replace(NAME_QUALIFIER_SEP, " — ")
    return catalog


def pseudo_site(site):
    """Переопределения site.yml для языка: «EN » перед каждой строкой, которую язык переводит."""
    result = {field: pseudo_text(site[field]) for field in SITE_TEXT_FIELDS}
    result["locations"] = [{field: pseudo_text(place[field]) for field in SITE_LOCATION_FIELDS}
                           for place in site["locations"]]
    result["og_image"] = {field: pseudo_text(site["og_image"][field]) for field in SITE_OG_FIELDS}
    return result


def pseudo_ui(tree):
    """Строки интерфейса: каждая строка псевдопереведена, вложенность та же."""
    return {key: pseudo_ui(value) if isinstance(value, dict) else pseudo_text(value)
            for key, value in tree.items()}


def english_plural_forms(tree):
    """Строки склонения — только формы правила english: русские one/few/many теряют few."""
    if set(tree) == set(FORMS[RUSSIAN_PLURAL_RULE]):
        return {form: tree[form] for form in forms(ENGLISH_PLURAL_RULE)}
    return {key: english_plural_forms(value) if isinstance(value, dict) else value
            for key, value in tree.items()}


def pseudo_locale_file(code, html_lang, og_locale, site):
    """Файл языка data/locales/<код>.yml: русский файл с чужими кодами, строками, слоганом
    и слагами трёх страниц."""
    russian = yaml.safe_load((LOCALES_DIR / "ru.yml").read_text(encoding="utf-8"))
    ui = english_plural_forms(pseudo_ui(russian["ui"]))
    ui["price"]["from"] = FROM_PHRASE
    return {"code": code, "html_lang": html_lang, "og_locale": og_locale,
            "url_prefix": f"/{code}", "months": ENGLISH_MONTHS, "plural_rule": ENGLISH_PLURAL_RULE,
            "money": ENGLISH_MONEY,
            "slugs": {page_id: f"{code}-{page_id}" for page_id in SLUGGED_PAGES},
            "ui": ui, "site": pseudo_site(site)}


def pseudo_privacy():
    """Политика на псевдоязыке: те же блоки в том же порядке, что у русской, —
    проверки сверяют структуру страницы пары."""
    source = (LOCALES_DIR / "ru" / PRIVACY_FILE).read_text(encoding="utf-8")
    return pseudo_text(_LABEL_RE.sub(
        lambda match: match[1] + _transliterate(match[2]) + match[3], source))


def _dump(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")


def write_pseudo_locale(directory, data, code="en", html_lang="en", og_locale="en_GB"):
    """Кладёт в каталог языков полный псевдоперевод: файл языка, накладки текстов и витрины,
    словарь прайса и политику. Возвращает каталог для BuildConfig.locales_dir."""
    _dump(directory / f"{code}.yml", pseudo_locale_file(code, html_lang, og_locale, data.site))
    _dump(directory / code / CONTENT_FILE, pseudo_overlay(data.content, overlay.CONTENT_FIELDS))
    _dump(directory / code / PRODUCTS_FILE, pseudo_overlay(data.products, overlay.PRODUCT_FIELDS))
    _dump(directory / code / PRICES_FILE, pseudo_prices(data.prices))
    (directory / code / PRIVACY_FILE).write_text(pseudo_privacy(), encoding="utf-8")
    return directory


def main_language_code(source=LOCALES_DIR):
    """Код основного языка: первый в locales из site.yml (лежит рядом с каталогом языков)."""
    site = yaml.safe_load((source.parent / SITE_FILE).read_text(encoding="utf-8"))
    return site["locales"][0]


def copy_locales(tmp_path, source=LOCALES_DIR):
    """Копия каталога языков в tmp_path: только основной язык (файл и каталог), к нему
    дописываются псевдоязыки. Другие языки источника — настоящий перевод, когда он
    установлен, — в копию не попадают: тесты, которым нужен «пустой» перевод, не должны
    видеть его глоссарий, исключения и замок."""
    directory = tmp_path / "locales"
    directory.mkdir(parents=True)
    main_code = main_language_code(source)
    shutil.copy2(source / f"{main_code}.yml", directory / f"{main_code}.yml")
    shutil.copytree(source / main_code, directory / main_code)
    return directory
