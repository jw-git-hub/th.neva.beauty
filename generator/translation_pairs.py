"""Автотест пар «русская — английская строка»: числа, плейсхолдеры, ссылки, теги, термины.

Переводчик может потерять «6 сеансов», сломать ссылку, пропустить абзац или заменить
«LPG-массаж» общим словом — глазом это в тысяче строк не найти. Каждая пара проверяется
механически, а находки входят в общий список проблем перевода (translation.py): сборка
падает, translation_status.py их показывает. Проблемы с адресом строки — как у замка
и накладки, сообщения по-русски. Отступления — pair_exceptions.yml (pair_exceptions.py).
Плейсхолдеры строк интерфейса проверяет locales.ui_problems, цифры перед валютой — прайс (price_translation).

Копия модуля vn.neva.beauty: правку переносить в оба сайта.
Отличия th:
- пары витрины: products.yml по PRODUCT_FIELDS (product_pairs), путь как у проблем накладки
  («brands[0].products[3].desc»), группа products; SEO-поля без терминов — seo_title,
  seo_desc, og_title;
- подстановки {…} вырезаются из текста до поиска чисел и терминов (pair_terms.plain_text):
  {price:слаг:Название|Уточнение} несёт кириллицу, пробелы и цифры («Лицо|Morpheus 8»,
  «Тату - 3x5 см»); сама подстановка сверяется как есть (проверка placeholders);
- числа разбираются по языку стороны пары: русская — разряды пробелом (обычным,
  неразрывным, узким, тонким), дробь запятой или точкой; английская — разряды запятой, дробь точкой;
- политика — Jinja-шаблон privacy.html.j2 обоих языков; оговорка вырезается, как у vn
  (элемент со ссылкой hreflang="ru");
- слово required глоссария ищется по правилам pair_terms th (дефис = пробел, окончания
  у каждого слова фразы).
"""
import re
from collections import Counter
from dataclasses import dataclass

from bs4 import BeautifulSoup

import overlay
import pair_exceptions
import pair_terms
import price_translation
import translation_problem
from locales import site_strings
from pair_exceptions import Finding
from pair_terms import PLACEHOLDER_RE

CHECK_NUMBERS, CHECK_PLACEHOLDERS, CHECK_LINKS = "numbers", "placeholders", "links"
CHECK_TAGS, CHECK_TERMS = "tags", pair_exceptions.TERMS_CHECK
CHECKS = (CHECK_NUMBERS, CHECK_PLACEHOLDERS, CHECK_LINKS, CHECK_TAGS, CHECK_TERMS)

CHECKS_OF_PAGE = CHECKS
CHECKS_OF_SITE = (CHECK_NUMBERS, CHECK_PLACEHOLDERS)
CHECKS_OF_PRICE = (CHECK_NUMBERS,)
CHECKS_OF_PRIVACY = (CHECK_LINKS, CHECK_TAGS)
SEO_FIELDS = ("seo_title", "seo_desc", "og_title")  # обещания там намеренно опущены: терминов нет
PRICE_KINDS = ("sections", "names")  # описания прайса уже под масками
PRIVACY_PATH = "privacy"

NUMBER_SEPARATORS = " \u00a0\u202f\u2009"  # пробел, неразрывный, узкий неразрывный, тонкий
RUSSIAN_NUMBER_RE = re.compile(rf"\d+(?:[{NUMBER_SEPARATORS}]\d{{3}}(?!\d))*(?:[.,]\d+)?")
ENGLISH_NUMBER_RE = re.compile(r"\d{1,3}(?:,\d{3})+(?!\d)(?:\.\d+)?|\d+(?:\.\d+)?")
DISCLAIMER_LANGUAGE = "ru"  # абзац-оговорка английской политики ссылается на русскую
BLOCK_TAGS = ("p", "li", "td", "th", "dd", "blockquote")  # оговорка — этот элемент целиком


@dataclass(frozen=True)
class Pair:
    path: str
    ru: str
    en: str  # None — перевода нет, это уже названо другой проверкой
    checks: tuple
    is_document: bool = False  # политика: теги сравниваются по порядку во всём документе
    group: str = translation_problem.CONTENT  # группа проблем строки в translation_status.py


def _page_checks(path):
    return CHECKS_OF_PAGE if path.rpartition(".")[2] not in SEO_FIELDS \
        else tuple(check for check in CHECKS_OF_PAGE if check != CHECK_TERMS)


def _text_or_none(value):
    return value if isinstance(value, str) and value.strip() else None


def _is_under(path, roots):
    """Путь строки равен одному из корней или лежит внутри него (словарь «a.b», список «a[0]»)."""
    return any(path == root or path.startswith((f"{root}.", f"{root}[")) for root in roots)


def _master_pairs(master, merged, untranslated_paths, fields, group):
    russian, english = overlay.source_strings(master, fields), overlay.source_strings(merged, fields)
    return [Pair(path, text, None if _is_under(path, untranslated_paths) else english.get(path),
                 _page_checks(path), group=group) for path, text in russian.items()]


def content_pairs(content, merged, untranslated_paths):
    """Тексты страниц: путь как у overlay.source_strings. Непереведённое — без пары;
    путь из untranslated_paths закрывает и всё, что лежит под ним (список другой длины)."""
    return _master_pairs(content, merged, untranslated_paths, overlay.CONTENT_FIELDS,
                         translation_problem.CONTENT)


def product_pairs(products, merged, untranslated_paths):
    """Тексты витрины (products.yml): путь как у проблем накладки, группа products."""
    return _master_pairs(products, merged, untranslated_paths, overlay.PRODUCT_FIELDS,
                         translation_problem.PRODUCTS)


def site_pairs(site, locale_site):
    english = site_strings(locale_site)
    return [Pair(f"site {path}", text, _text_or_none(english.get(path)), CHECKS_OF_SITE,
                 group=translation_problem.SITE)
            for path, text in site_strings(site).items()]


def _price_label(kind, key, owner=None):
    return f"prices {kind} «{key}»" + (f" ({owner})" if owner else "")


def _price_dictionaries(catalog):
    """[(услуга или None, вид, словарь)] — общие словари и переопределения услуг."""
    found = [(None, kind, catalog.get(kind) or {}) for kind in PRICE_KINDS]
    for service_id, kinds in (catalog.get(price_translation.OVERRIDES) or {}).items():
        found += [(service_id, kind, (kinds or {}).get(kind) or {}) for kind in PRICE_KINDS]
    return found


def _translated_price_pairs(catalog):
    return {_price_label(kind, key, owner): Pair(_price_label(kind, key, owner), key,
                                                 _text_or_none(value), CHECKS_OF_PRICE,
                                                 group=translation_problem.PRICES)
            for owner, kind, dictionary in _price_dictionaries(catalog)
            for key, value in dictionary.items()}


def price_pairs(prices, catalog):
    """Разделы и названия прайса: ключ словаря — русская строка, значение — перевод.
    Строки прайса без перевода тоже становятся парами — без английской стороны."""
    pairs = _translated_price_pairs(catalog)
    for _, kind, key in price_translation.required_keys(prices):
        label = _price_label(kind, key)
        if kind in PRICE_KINDS:
            pairs.setdefault(label, Pair(label, key, None, CHECKS_OF_PRICE,
                                         group=translation_problem.PRICES))
    return list(pairs.values())


def privacy_pairs(privacy):
    """Политика целиком: (русский html, английский html) или None, если перевода нет."""
    if privacy is None:
        return []
    return [Pair(PRIVACY_PATH, privacy[0], privacy[1], CHECKS_OF_PRIVACY, is_document=True,
                 group=translation_problem.PRIVACY)]


def _russian_numbers(text):
    return [re.sub(f"[{NUMBER_SEPARATORS}]", "", raw).replace(",", ".")
            for raw in RUSSIAN_NUMBER_RE.findall(pair_terms.plain_text(text))]


def _english_numbers(text):
    return [raw.replace(",", "") for raw in ENGLISH_NUMBER_RE.findall(pair_terms.plain_text(text))]


def _show(items):
    return "[" + ", ".join(items) + "]"


def _by_value(numbers):
    return sorted(numbers, key=float)


def _numbers(pair, terms):
    russian, english = _russian_numbers(pair.ru), _english_numbers(pair.en)
    if Counter(russian) == Counter(english):
        return []
    message = (f"числа: в русском {_show(_by_value(russian))}, "
               f"в переводе {_show(_by_value(english))}")
    return [Finding(pair.path, CHECK_NUMBERS, message)]


def _placeholders(pair, terms):
    """По находке на каждый расходящийся плейсхолдер: исключение снимает один из них,
    а потеря любого другого в той же строке по-прежнему видна."""
    russian, english = PLACEHOLDER_RE.findall(pair.ru), PLACEHOLDER_RE.findall(pair.en)
    differing = sorted(set(Counter(russian) - Counter(english)) | set(Counter(english) - Counter(russian)))
    message = (f"плейсхолдеры: в русском {_show(sorted(russian))}, "
               f"в переводе {_show(sorted(english))}")
    return [Finding(pair.path, CHECK_PLACEHOLDERS,
                    message + (f" — {name}" if len(differing) > 1 else ""), name)
            for name in differing]


def _document(html_text):
    """Разбор html без абзаца-оговорки: элемента, в котором ссылка hreflang="ru"."""
    soup = BeautifulSoup(html_text, "html.parser")
    while (link := soup.find("a", hreflang=DISCLAIMER_LANGUAGE)) is not None:
        (link.find_parent(BLOCK_TAGS) or link).decompose()
    return soup


def _difference(russian, english):
    lost, extra = Counter(russian) - Counter(english), Counter(english) - Counter(russian)
    parts = [f"нет в переводе {_show(sorted(lost.elements()))}"] if lost else []
    return parts + ([f"лишнее в переводе {_show(sorted(extra.elements()))}"] if extra else [])


def _links(pair, terms):
    hrefs = [[link["href"] for link in _document(text).find_all("a", href=True)]
             for text in (pair.ru, pair.en)]
    parts = _difference(*hrefs)
    return [Finding(pair.path, CHECK_LINKS, "ссылки: " + "; ".join(parts))] if parts else []


def _tag_names(text):
    return [tag.name for tag in _document(text).find_all(True)]


def _tag_at(names, index):
    return f"<{names[index]}>" if index < len(names) else "конец документа"


def _sequence_message(russian, english):
    index = next((i for i, (a, b) in enumerate(zip(russian, english)) if a != b),
                 min(len(russian), len(english)))
    return (f"теги: порядок расходится на позиции {index + 1} (в русском {_tag_at(russian, index)}, "
            f"в переводе {_tag_at(english, index)}); всего тегов в русском {len(russian)}, "
            f"в переводе {len(english)}")


def _tags(pair, terms):
    russian, english = _tag_names(pair.ru), _tag_names(pair.en)
    if pair.is_document:
        message = _sequence_message(russian, english) if russian != english else None
    else:
        parts = _difference(russian, english)
        message = "теги: " + "; ".join(parts) if parts else None
    return [Finding(pair.path, CHECK_TAGS, message)] if message else []


def _terms_message(missing):
    found = ", ".join(f"«{fragment}» (термин «{term.ru}»)" for term, fragment in missing.found)
    if not missing.present:
        return f"термины: в русском {found}, в переводе нет «{missing.required}»"
    return (f"термины: в русском {found}, в переводе «{missing.required}» только "
            f"{missing.present} из {len(missing.found)} — по одному на термин")


def _terms(pair, terms):
    """По находке на каждое слово required, которого в переводе меньше, чем терминов."""
    return [Finding(pair.path, CHECK_TERMS, _terms_message(missing), missing.required)
            for missing in pair_terms.missing_words(pair.ru, pair.en, terms)]


CHECKERS = {CHECK_NUMBERS: _numbers, CHECK_PLACEHOLDERS: _placeholders, CHECK_LINKS: _links,
            CHECK_TAGS: _tags, CHECK_TERMS: _terms}


def pair_findings(pair, terms):
    found = []
    for check in pair.checks:
        found += CHECKERS[check](pair, terms)
    return found


def pair_problems(pairs, terms, exceptions):
    """Проблемы всех пар: «<путь>: <что не так>» плюс проблемы самих исключений."""
    findings = [finding for pair in pairs if pair.en is not None
                for finding in pair_findings(pair, terms)]
    kept, problems = pair_exceptions.apply_exceptions(
        findings, exceptions, CHECKS, {pair.path for pair in pairs},
        {pair.path for pair in pairs if pair.en is not None})
    group_of_path = {pair.path: pair.group for pair in pairs}
    return ([translation_problem.Problem(f"{finding.path}: {finding.message}",
                                         group_of_path[finding.path]) for finding in kept]
            + translation_problem.tag(translation_problem.PAIR_EXCEPTIONS, problems))
