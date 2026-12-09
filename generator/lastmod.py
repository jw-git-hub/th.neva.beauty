"""Журнал дат изменения страниц: отпечаток, дата для sitemap и для читателя.

Модуль только у th: в vn.neva.beauty даты берутся из прежнего sitemap, а не из журнала.
Здесь дата хранится вместе с отпечатком страницы (data/lastmod.json) и обновляется
только вместе с ней. Язык задаёт вид даты в тексте (ui.date.human, месяцы файла языка)
и заглушку этой даты (ui.date.placeholder).
"""
import hashlib
import json
import re
from pathlib import Path

from sitewide import write

# Дата последнего изменения страницы для sitemap. Проставлять во все записи дату
# сборки — значит объявлять весь сайт изменённым при каждой пересборке; поисковик
# после двух-трёх таких обходов перестаёт доверять полю целиком. Поэтому дата
# хранится вместе с отпечатком страницы и обновляется только вместе с ней.
LASTMOD_PATH = Path(__file__).resolve().parent / "data" / "lastmod.json"
# Отпечатки ассетов (?v=1a2b3c4d) из отпечатка страницы вырезаем: правка CSS
# меняет ссылку на бандл на всех страницах, но текст страницы не трогает.
_ASSET_VERSION_RE = re.compile(r"\?v=[0-9a-f]+")
# Дата изменения стоит в самой странице (dateModified в JSON-LD), и это замкнутый
# круг: подставить дату — значит изменить страницу, а значит и её дату. Разрываем
# так же, как с отпечатками ассетов: страница рендерится с постоянной заглушкой,
# отпечаток считается по ней, и только потом на её место встаёт настоящая дата.
LASTMOD_PLACEHOLDER = "0000-00-00"
SITEMAP_NAMESPACE = "http://www.sitemaps.org/schemas/sitemap/0.9"


def format_date(iso_date, locale):
    """«2026-08-31» → «31 августа 2026 года» (вид даты задан языком).

    Неразрывные пробелы стоят в строке языка, а не ставятся типографом: дата
    подставляется на место заглушки уже после него."""
    year, month, day = (int(part) for part in iso_date.split("-"))
    return locale.t("date.human", day=day, month=locale.months[month - 1], year=year)


def page_digest(html):
    return hashlib.sha1(_ASSET_VERSION_RE.sub("", html).encode("utf-8")).hexdigest()


def lastmod_history(path):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def page_date(url, digest, history, today):
    """Дата изменения страницы: прежняя, если отпечаток совпал, иначе сегодняшняя."""
    known = history.get(url)
    return known["date"] if known and known["hash"] == digest else today


def save_lastmod(journal, path):
    path.write_text(
        json.dumps(journal, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")


def write_page(path: Path, url: str, html: str, journal: dict, history: dict, today: str, locale):
    """Записывает индексируемую страницу и проставляет ей дату изменения.

    Отпечаток снимается с разметки, где на месте даты стоит заглушка, поэтому
    подстановка даты сама по себе страницу «изменённой» не делает."""
    digest = page_digest(html)
    date_str = page_date(url, digest, history, today)
    journal[url] = {"hash": digest, "date": date_str}
    write(path, html.replace(locale.t("date.placeholder"), format_date(date_str, locale))
                    .replace(LASTMOD_PLACEHOLDER, date_str))


def build_sitemap(urls, base_url, journal):
    """sitemap.xml по журналу, заполненному при записи страниц."""
    rows = "\n".join(
        f'  <url><loc>{base_url}{url}</loc>'
        f'<lastmod>{journal[url]["date"]}</lastmod></url>' for url in urls)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<urlset xmlns="{SITEMAP_NAMESPACE}">\n'
            + rows + '\n</urlset>\n')
