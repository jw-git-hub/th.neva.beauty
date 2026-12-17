"""Языки проверяемого сайта: какие ждём (из настроек) и их таблица маршрутов.

Общее для check_content, check_prices и check_i18n. Какие языки должны быть в каталоге,
говорит site.yml, а не папки каталога: боевой каталог ждёт locales, черновой (--preview,
как у build.py) — locales и preview_locales. Папка, которой не хватает, и страница
языка вне ожидаемых — ошибки, а не повод молча проверить меньше.
"""
from pathlib import Path

import build
import taxonomy
from locales import LOCALES_DIR, load_locale
from routes import Routes

LOCALE_FILE_SUFFIX = ".yml"


def add_site_options(parser, published_dir):
    """--site КАТАЛОГ (для разовых прогонов и тестов: ждём только locales) или --preview
    (каталог черновика сборки: ждём locales и preview_locales); вместе — нельзя."""
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--site", type=Path, default=published_dir,
                       help="каталог собранного сайта (по умолчанию опубликованный)")
    group.add_argument("--preview", action="store_true",
                       help="проверить черновик build.py --preview: каталог .preview/th.neva.beauty, "
                            "языки locales и preview_locales")


def checked_directory(args):
    """Каталог проверки по аргументам командной строки."""
    return build.PREVIEW_DIR if args.preview else args.site


def expected_locales(site, preview, locales_dir=None):
    """Языки, которые обязаны лежать в каталоге, основной первым: locales и, в режиме
    черновика, preview_locales. Файл языка читается из locales_dir (по умолчанию LOCALES_DIR)."""
    codes = list(site["locales"])
    if preview:
        codes += site.get("preview_locales") or []
    return [load_locale(code, locales_dir or LOCALES_DIR) for code in codes]


def missing_language_errors(site_dir, locales):
    """Ожидаемый неосновной язык без своей папки: проверка прошла бы, не увидев ни одной
    его страницы."""
    return [f"язык {locale.code}: ожидается по настройкам, но папки "
            f"{locale.url_prefix.lstrip('/')}/ в {site_dir} нет"
            for locale in locales[1:] if not (site_dir / locale.url_prefix.lstrip("/")).is_dir()]


def unlisted_language_errors(site, locales_dir=None):
    """Файл языка есть, а в site.yml он не назван ни в locales, ни в preview_locales:
    настройки сборки и шаг CI (он включается по файлу языка) расходятся."""
    named = set(site["locales"]) | set(site.get("preview_locales") or [])
    return [f"язык {path.stem}: есть файл {path.name}, но в site.yml язык не назван "
            f"ни в locales, ни в preview_locales"
            for path in sorted((locales_dir or LOCALES_DIR).glob("*" + LOCALE_FILE_SUFFIX))
            if path.stem not in named]


def foreign_language_error(page_name, lang, locales):
    """Страница на языке вне ожидаемых (например, черновик, попавший в публикацию)."""
    expected = [locale.html_lang for locale in locales]
    if lang in expected:
        return None
    return (f"{page_name}: язык страницы {lang!r} вне ожидаемых "
            f"({', '.join(expected)}) — черновик в боевом каталоге или лишний язык")


def make_routes(site, content, locales):
    """Таблица маршрутов сайта по его настройкам и составу страниц."""
    codes = [locale.code for locale in locales]
    return Routes(locales, taxonomy.page_ids(content), site["base_url"],
                  build.x_default_code(site, codes), site.get("base_path", "").rstrip("/"))
