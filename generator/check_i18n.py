"""Проверка языков сайта во всех ожидаемых страницах. Падает (exit 1) при нарушении.

Копия модуля vn.neva.beauty: правку переносить в оба сайта.
Отличия th: проверяемый каталог задаёт --site (по умолчанию опубликованный; ждём locales)
или --preview (черновик build.py --preview; ждём locales и preview_locales), а языки
берутся из настроек site.yml, а не из того, что нашлось в каталоге (site_languages.py):
ожидаемый язык без папки, страница на неожиданном языке (черновик в боевом каталоге),
<html lang> страницы не по языку её папки (русский в en/) и файл языка, не названный
в site.yml, — ошибки; закрытая страница сайта с одним языком держит прежние самоссылку
и x-default (опубликованный русский до запуска), у сайта с несколькими языками hreflang
у неё нет; кириллица ищется
и в JSON-LD, и в тексте ссылок на мессенджеры; лишней считается любая страница каталога,
которой нет в таблице маршрутов ожидаемых языков, а не только страница под префиксом
языка; урезана проверка base_path — её на сайте ещё нет; чужим для кириллицы считается
только другой язык сборки (lang переключателя), а не любой lang: пустой и мусорный не вырезаются;
переход на язык — только hreflang языка сборки (is_language_switch); в vn пока любой чужой, перенос —
строкой дорожной карты;
llms.txt разбирается на блоки языков (llms.language_blocks): блок неосновного языка обязан быть
и без кириллицы, как страница.

Английская версия ломается тихо: страница открывается и выглядит правильно, а поисковик
видит лишний hreflang, ссылка ведёт на несуществующий файл или в русский раздел, а в
разметку попала кириллица. Здесь это ловится по собранным файлам:
  - hreflang и canonical каждой страницы сверены с одной таблицей маршрутов, поэтому
    взаимность пар следует сама: обе страницы пары читают одни и те же адреса;
  - структура страницы (заголовки, вопросы FAQ, строки прайса, типы JSON-LD)
    одинакова на всех языках;
  - ссылки, картинки и манифест неосновных языков указывают на существующие файлы,
    а ссылки на страницы — внутрь своего языка;
  - в неосновных языках нет кириллицы вне элементов с чужим lang (переключатель):
    ни в тексте, ни в атрибутах, ни в скриптах, стилях и JSON-LD, ни в раскодированном ?text=
    ссылок WhatsApp, ни в служебных файлах под префиксом языка (манифест, json, txt, xml, js, css, svg);
  - llms.txt: блок каждого неосновного языка обязан быть и без кириллицы (llms_errors);
  - sitemap содержит canonical каждой собранной страницы без noindex, без повторов и
    без лишнего; ожидаемый список берётся из самих страниц, а не из функции сборки sitemap;
  - у каждой страницы языка есть собранный файл, а в каталоге нет страниц,
    которых таблица маршрутов не знает (остались от прежнего адреса или чужого языка).
Запуск: python generator/check_i18n.py [--site DIR | --preview]"""
import argparse
import copy
import json
import re
import sys
import urllib.parse
from collections import Counter, namedtuple

from bs4 import BeautifulSoup

import language_switch
import taxonomy
from build import OUT, load
from llms import language_blocks
from price_markup import PRICE_ROW_SELECTOR
from routes import FIXED_PAGES, INDEX_FILE
from site_languages import (add_site_options, checked_directory, expected_locales,
                            foreign_language_error, make_routes, missing_language_errors,
                            unlisted_language_errors)

DEFAULT_SITE = OUT
SITEMAP_FILE = "sitemap.xml"
LLMS_FILE = "llms.txt"
X_DEFAULT = "x-default"
NOINDEX_TOKEN = "noindex"
HTML_EXTENSION = ".html"
# Служебные текстовые файлы под префиксом языка: в них тоже не должно быть кириллицы.
LANGUAGE_TEXT_SUFFIXES = (".webmanifest", ".json", ".txt", ".xml", ".js", ".css", ".svg")
JSON_LD_TYPE = "application/ld+json"
JSON_LD_SELECTOR = f'script[type="{JSON_LD_TYPE}"]'
# Всё, что тянется с адреса: ссылки, подключения, картинки, карточка превью.
ADDRESSED_SELECTOR = "a[href], link[href], img[src], meta[property='og:image'][content]"
ADDRESS_ATTRIBUTES = ("href", "src", "content")
# Сообщение, с которого начнётся разговор: wa.me/номер?text=…
MESSAGE_PARAMETER = "text"
# Кириллица буквой или записью \\uXXXX (так |tojson пишет её в скриптах): весь блок
# U+0400–U+04FF, включая расширенную кириллицу U+0460–U+04FF (ѣ, ҙ, ӏ и подобные).
CYRILLIC_PATTERN = r"(?:[\u0400-\u04FF]|\\u04[0-9a-fA-F]{2})"
# Фрагмент вокруг кириллицы: 20 знаков до буквы, сама буква и 39 после — всего до 60.
FRAGMENT_RE = re.compile(r"[^\n]{0,20}" + CYRILLIC_PATTERN + r"[^\n]{0,39}")
FRAGMENT_LIMIT = 3
FRAGMENT_SEPARATOR = " | "
HTML_LANG_RE = re.compile(r"<html\b[^>]*\blang=[\"']([^\"']*)[\"']", re.IGNORECASE)
HTML_HEAD_SIZE = 2000  # <html lang> стоит в самом начале страницы
SITEMAP_LOC_RE = re.compile(r"<loc>([^<]+)</loc>")

# Всё, что проверкам страницы нужно знать о сайте: каталог и страницы, которые в нём ждут.
Setup = namedtuple("Setup", "routes base_url base_path site_dir page_ids site")
Signature = namedtuple("Signature", "headings faq_questions price_rows json_ld_types")
# Итог обхода страниц: ошибки, отпечатки {страница: {язык: Signature}}, число прочитанных
# страниц и адреса, которые обязаны быть в sitemap.
PageReport = namedtuple("PageReport", "errors signatures checked indexable_urls")
SiteReport = namedtuple("SiteReport", "errors checked")
SIGNATURE_LABELS = {"headings": "уровни заголовков", "faq_questions": "вопросов FAQ",
                    "price_rows": "строк прайса", "json_ld_types": "типы JSON-LD"}


def is_noindex(soup):
    """Страница закрыта от индексации своим meta robots, а не списком в проверке."""
    robots = soup.find("meta", attrs={"name": "robots"})
    return bool(robots) and NOINDEX_TOKEN in robots.get("content", "").lower()


def alternate_pairs(soup):
    """Все (hreflang, href) страницы; повтор остаётся повтором."""
    return [(link["hreflang"], link.get("href", ""))
            for link in soup.select("link[rel~=alternate][hreflang]")]


def expected_alternates(page_id, routes):
    pairs = [(locale.html_lang, routes.url(locale, page_id)) for locale in routes.locales]
    return pairs + [(X_DEFAULT, routes.x_default(page_id))]


def hreflang_errors(soup, page_id, locale, routes, noindex):
    """Индексируемая страница и любая страница сайта с одним языком — свой canonical и полный
    набор hreflang со всеми языками и x-default; закрытая страница сайта с несколькими
    языками — ни одного hreflang."""
    if noindex and language_switch.is_multilingual(len(routes.locales)):
        return noindex_hreflang_errors(soup, page_id, locale)
    return canonical_errors(soup, page_id, locale, routes) \
        + alternate_errors(alternate_pairs(soup), page_id, locale, routes)


def noindex_hreflang_errors(soup, page_id, locale):
    found = alternate_pairs(soup)
    if not found:
        return []
    return [f"{page_id} [{locale.code}]: hreflang на странице noindex: {sorted(found)}"]


def canonical_errors(soup, page_id, locale, routes):
    canonical = soup.find("link", rel="canonical")
    actual = canonical.get("href") if canonical else None
    expected = routes.url(locale, page_id)
    if actual == expected:
        return []
    return [f"{page_id} [{locale.code}]: canonical {actual!r}, ожидался {expected!r}"]


def alternate_errors(found, page_id, locale, routes):
    expected = sorted(expected_alternates(page_id, routes))
    if sorted(found) == expected:
        return []
    return [f"{page_id} [{locale.code}]: hreflang {sorted(found)}, ожидались {expected}"]


def json_ld_nodes(soup):
    """Узлы JSON-LD страницы: из @graph, из списка или сам объект."""
    nodes = []
    for script in soup.select(JSON_LD_SELECTOR):
        data = json.loads(script.string or "null")
        nodes += data.get("@graph", [data]) if isinstance(data, dict) else list(data or [])
    return nodes


def count_type(data, type_name):
    """Сколько узлов указанного @type во вложенной структуре."""
    if isinstance(data, dict):
        own = 1 if data.get("@type") == type_name else 0
        return own + sum(count_type(value, type_name) for value in data.values())
    if isinstance(data, list):
        return sum(count_type(item, type_name) for item in data)
    return 0


def node_type_name(node):
    node_type = node.get("@type", "")
    return "+".join(sorted(node_type)) if isinstance(node_type, list) else str(node_type)


def signature(soup):
    """Отпечаток структуры страницы: он обязан совпасть на всех языках."""
    nodes = json_ld_nodes(soup)
    headings = tuple(int(tag.name[1]) for tag in soup.find_all(re.compile(r"^h[1-6]$")))
    return Signature(headings=headings,
                     faq_questions=count_type(nodes, "Question"),
                     price_rows=len(soup.select(PRICE_ROW_SELECTOR)),
                     json_ld_types=tuple(sorted(node_type_name(node) for node in nodes)))


def signature_errors(page_id, signatures, main_code):
    """Отпечаток страницы каждого языка против основного. signatures: {код языка: Signature}."""
    if main_code not in signatures:
        return []
    main = signatures[main_code]
    errors = []
    for code, current in signatures.items():
        for field in Signature._fields:
            if getattr(current, field) != getattr(main, field):
                errors.append(f"{page_id} [{code}]: {SIGNATURE_LABELS[field]} "
                              f"{getattr(current, field)}, у {main_code}: {getattr(main, field)}")
    return errors


def site_path(address, base_url, base_path):
    """Путь внутри сайта (без base_path, запроса и якоря) или None для чужих адресов."""
    address = address.strip()
    if address.startswith(base_url):
        address = address[len(base_url):] or "/"
    if not address.startswith("/") or address.startswith("//"):
        return None
    path = urllib.parse.unquote(urllib.parse.urlsplit(address).path)
    if base_path and (path == base_path or path.startswith(base_path + "/")):
        path = path[len(base_path):] or "/"
    return path


def is_page_path(path):
    """Каталог или .html — страница; файл с другим расширением (css, jpg, xml) — нет."""
    last = path.rstrip("/").rsplit("/", 1)[-1]
    return path.endswith("/") or path.endswith(HTML_EXTENSION) or "." not in last


def file_exists(site_dir, path):
    target = site_dir / path.lstrip("/")
    return (target / INDEX_FILE).is_file() if target.is_dir() else target.is_file()


def is_language_switch(tag, locale, routes):
    """Ссылка с hreflang другого языка сборки (переключатель, оговорка политики) уходит
    из языка намеренно; пустой, чужой для сборки и свой hreflang — не переход."""
    return tag.name == "a" \
        and primary_language(tag.get("hreflang")) in foreign_languages(locale, routes.locales)


def link_problem(tag, path, locale, setup):
    if not file_exists(setup.site_dir, path):
        return f"нет файла {path}"
    prefix = locale.url_prefix + "/"
    if tag.name == "a" and is_page_path(path) and not is_language_switch(tag, locale, setup.routes) \
            and not (path + "/").startswith(prefix):
        return f"ссылка {path} ведёт за пределы {prefix}"
    return None


def link_errors(soup, page_name, locale, setup):
    """Ссылки, подключения и картинки страницы неосновного языка: файл существует,
    страница лежит под префиксом языка."""
    errors = []
    for tag in soup.select(ADDRESSED_SELECTOR):
        address = next(tag[name] for name in ADDRESS_ATTRIBUTES if tag.has_attr(name))
        path = site_path(address, setup.base_url, setup.base_path)
        problem = link_problem(tag, path, locale, setup) if path is not None else None
        if problem:
            errors.append(f"{page_name}: <{tag.name}> {address!r}: {problem}")
    return errors


def fragment_errors(text, name):
    """Одна строка о кириллице в тексте: число мест и до трёх коротких фрагментов."""
    fragments = [match.group().strip() for match in FRAGMENT_RE.finditer(text)]
    if not fragments:
        return []
    shown = FRAGMENT_SEPARATOR.join(fragments[:FRAGMENT_LIMIT])
    return [f"{name}: кириллица ({len(fragments)} мест): {shown}"]


def message_texts(soup):
    """Раскодированный ?text= ссылок: сообщение, с которого начнётся разговор в мессенджере.
    В адресе оно записано процентами, поэтому кириллицы в разметке не видно."""
    texts = []
    for link in soup.select("a[href]"):
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(link["href"]).query)
        texts += query.get(MESSAGE_PARAMETER, [])
    return texts


def primary_language(lang):
    """Основной подтег языка: «en-GB» и «EN» дают «en»."""
    return (lang or "").split("-")[0].lower()


def foreign_languages(locale, locales):
    """Основные подтеги других языков сборки: чужой язык для страницы языка locale.
    Пустой, мусорный или неизвестный lang в их число не входит."""
    own = primary_language(locale.html_lang)
    return {primary_language(other.html_lang) for other in locales} - {own}


def without_foreign_language(soup, foreign):
    """Копия страницы без элементов, чей lang — другой язык сборки (переключатель языка);
    en-GB и EN на английской странице остаются — сравнивается только основной подтег.
    Исходный soup не меняется."""
    copied = copy.copy(soup)
    for element in copied.find_all(lang=True):
        if not element.decomposed and primary_language(element.get("lang")) in foreign:
            element.decompose()
    return copied


def cyrillic_errors(soup, page_name, foreign):
    """Кириллица неосновного языка: вся разметка — текст, атрибуты, скрипты, стили, JSON-LD —
    и сообщения ссылок. Элементы с lang другого языка сборки (foreign) не читаются."""
    page_text = str(without_foreign_language(soup, foreign))
    return fragment_errors(page_text, page_name) \
        + fragment_errors("\n".join(message_texts(soup)), f"{page_name} ?text=")


def language_file_errors(site_dir, locales):
    """Кириллица в служебных текстовых файлах под префиксом неосновного языка
    (манифест языка и подобные): не HTML, поэтому страничная проверка их не видит."""
    errors = []
    for locale in locales[1:]:
        root = site_dir / locale.url_prefix.lstrip("/")
        for found in sorted(root.rglob("*")):
            if found.is_file() and found.suffix in LANGUAGE_TEXT_SUFFIXES:
                shown = str(found.relative_to(site_dir))
                errors += fragment_errors(found.read_text(encoding="utf-8"), shown)
    return errors


def sitemap_errors(sitemap_text, expected_urls):
    """<loc> sitemap равны ожидаемым адресам без повторов."""
    found = Counter(SITEMAP_LOC_RE.findall(sitemap_text))
    errors = [f"sitemap: нет адреса {url}" for url in expected_urls if url not in found]
    errors += [f"sitemap: лишний адрес {url}" for url in found if url not in expected_urls]
    errors += [f"sitemap: адрес {url} повторён {count} раз"
               for url, count in found.items() if count > 1]
    return errors


def indexable_urls_of(soup):
    """canonical страницы, если она открыта для индексации; иначе пусто. Список — чтобы
    складывать результаты страниц."""
    canonical = soup.find("link", rel="canonical")
    if is_noindex(soup) or not canonical or not canonical.get("href"):
        return []
    return [canonical["href"]]


def page_errors(soup, name, page_id, locale, setup):
    """Проверки одной страницы (soup — её разбор), не требующие сравнения с другими языками."""
    errors = hreflang_errors(soup, page_id, locale, setup.routes, is_noindex(soup))
    if locale.code != setup.routes.locales[0].code:
        errors += link_errors(soup, name, locale, setup)
        errors += cyrillic_errors(soup, name, foreign_languages(locale, setup.routes.locales))
    return errors


def stale_page_errors(site_dir, expected_files):
    """Страницы каталога, которых нет среди ожидаемых файлов: после смены адреса старый
    файл остался бы в сборке, а черновой язык мог бы уехать в публикацию."""
    return [f"лишняя страница: {found.relative_to(site_dir)}"
            for found in sorted(site_dir.rglob("*" + HTML_EXTENSION))
            if found not in expected_files]


def page_language_of(path):
    """Значение <html lang> по началу файла страницы; пустая строка — не указано."""
    with path.open(encoding="utf-8") as page:
        found = HTML_LANG_RE.search(page.read(HTML_HEAD_SIZE))
    return found.group(1) if found else ""


def folder_locale(relative_path, locales):
    """Язык папки страницы: тот, чей префикс — первая папка пути; иначе основной (корень)."""
    first = "/" + relative_path.parts[0]
    prefixed = {locale.url_prefix: locale for locale in locales}
    return prefixed.get(first, prefixed[""])


def folder_language_error(page_name, lang, locale):
    """<html lang> страницы не тот, что у языка её папки (русский в en/ или наоборот)."""
    if lang == locale.html_lang:
        return None
    return (f"{page_name}: язык страницы {lang!r} не совпадает с языком папки — "
            f"для {locale.code} ожидается {locale.html_lang!r}")


def page_language_error(site_dir, path, locales):
    """Язык страницы вне ожидаемых или не по её папке; ошибки языка вне ожидаемых — первые,
    чтобы одна страница не давала двух замечаний о том же."""
    page_name, lang = str(path.relative_to(site_dir)), page_language_of(path)
    return (foreign_language_error(page_name, lang, locales)
            or folder_language_error(page_name, lang,
                                     folder_locale(path.relative_to(site_dir), locales)))


def language_errors(site_dir, locales):
    """Языки страниц каталога: черновой язык не должен попасть в публикацию, а язык страницы
    должен совпадать с языком её папки."""
    errors = (page_language_error(site_dir, path, locales)
              for path in sorted(site_dir.rglob("*" + HTML_EXTENSION)))
    return [error for error in errors if error]


def expected_pages(setup):
    """(язык, идентификатор страницы, файл) всех страниц всех ожидаемых языков."""
    return [(locale, page_id, setup.site_dir / setup.routes.out_file(locale, page_id))
            for locale in setup.routes.locales for page_id in setup.page_ids]


def check_pages(setup):
    """Обход всех ожидаемых страниц: PageReport. Нет файла пары — ошибка, а не сбой."""
    errors, signatures, urls, expected_files, checked = [], {}, [], set(), 0
    for locale, page_id, path in expected_pages(setup):
        expected_files.add(path)
        shown = str(path.relative_to(setup.site_dir))
        if not path.is_file():
            errors.append(f"нет пары: {shown}")
            continue
        html = path.read_text(encoding="utf-8")
        soup = BeautifulSoup(html, "html.parser")
        errors += page_errors(soup, shown, page_id, locale, setup)
        signatures.setdefault(page_id, {})[locale.code] = signature(soup)
        urls += indexable_urls_of(soup)
        checked += 1
    errors += stale_page_errors(setup.site_dir, expected_files)
    errors += language_file_errors(setup.site_dir, setup.routes.locales)
    errors += language_errors(setup.site_dir, setup.routes.locales)
    return PageReport(errors, signatures, checked, urls)


def llms_errors(site_dir, site, locales):
    """llms.txt: блок каждого неосновного языка есть и без кириллицы. Файл не страница,
    а блоки его языков — свои тексты, поэтому читается блок, а не весь файл."""
    if not language_switch.is_multilingual(len(locales)):
        return []
    path = site_dir / LLMS_FILE
    if not path.is_file():
        return [f"нет файла {LLMS_FILE}"]
    blocks = language_blocks(path.read_text(encoding="utf-8"), site, locales)
    errors = []
    for locale in locales[1:]:
        name = f"{LLMS_FILE} [{locale.code}]"
        if locale.code in blocks:
            errors += fragment_errors(blocks[locale.code], name)
        else:
            errors.append(f"{LLMS_FILE}: нет блока языка {locale.code}")
    return errors


def sitemap_report(setup, indexable_urls):
    path = setup.site_dir / SITEMAP_FILE
    if not path.is_file():
        return [f"нет файла {SITEMAP_FILE}"]
    return sitemap_errors(path.read_text(encoding="utf-8"), indexable_urls)


def check_site(setup):
    """Все проверки каталога: SiteReport (ошибки и число прочитанных страниц)."""
    report = check_pages(setup)
    errors = list(report.errors)
    main_code = setup.routes.locales[0].code
    for page_id, by_locale in report.signatures.items():
        errors += signature_errors(page_id, by_locale, main_code)
    errors += llms_errors(setup.site_dir, setup.site, setup.routes.locales)
    errors += sitemap_report(setup, report.indexable_urls)
    return SiteReport(errors, report.checked)


def make_setup(site, content, locales, site_dir):
    return Setup(make_routes(site, content, locales), site["base_url"],
                 site.get("base_path", "").rstrip("/"), site_dir,
                 (*FIXED_PAGES, *taxonomy.page_ids(content)), site)


def check_directory(site_dir, site, content, preview, locales_dir=None):
    """Проверка каталога по настройкам site.yml: (ожидаемые языки, SiteReport). Ошибки
    состава языков идут первыми — без них остальные проверки смотрели бы меньше, чем ждут."""
    locales = expected_locales(site, preview, locales_dir)
    report = check_site(make_setup(site, content, locales, site_dir))
    errors = (unlisted_language_errors(site, locales_dir)
              + missing_language_errors(site_dir, locales) + report.errors)
    return locales, SiteReport(errors, report.checked)


def parse_args(argv):
    parser = argparse.ArgumentParser(description="Проверка языков сайта по собранным страницам")
    add_site_options(parser, DEFAULT_SITE)
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    site, content, _, _ = load()
    locales, report = check_directory(checked_directory(args), site, content, args.preview)
    print(f"языки: {', '.join(locale.code for locale in locales)}; "
          f"страниц проверено: {report.checked}")
    if report.errors:
        print("\n".join(report.errors))
        return 1
    print("I18N OK — пары языков, hreflang, ссылки и алфавит в порядке")
    return 0


if __name__ == "__main__":
    sys.exit(main())
