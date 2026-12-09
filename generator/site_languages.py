"""Языки собранного сайта для проверок: какие лежат в каталоге и их таблица маршрутов.

Общее для check_content, check_prices и check_i18n. Боевой каталог несёт языки из
site.yml (locales); черновой — ещё и языки preview_locales, чья папка в нём есть:
от каталога зависит и список страниц, и sitemap, и заглушки дат.
"""
import taxonomy
from locales import LOCALES_DIR, load_locale
from routes import Routes


def built_locales(site_dir, site, locales_dir=None):
    """Языки, собранные в site_dir: все из locales, затем черновые, чья папка на месте.
    Основной язык первый. Файл языка читается из locales_dir (по умолчанию LOCALES_DIR)."""
    directory = locales_dir or LOCALES_DIR
    published = [load_locale(code, directory) for code in site["locales"]]
    drafts = [load_locale(code, directory) for code in site.get("preview_locales") or []]
    return published + [locale for locale in drafts
                        if (site_dir / locale.url_prefix.lstrip("/")).is_dir()]


def make_routes(site, content, locales):
    """Таблица маршрутов сайта по его настройкам и составу страниц."""
    return Routes(locales, taxonomy.page_ids(content), site["base_url"],
                  site["x_default_locale"], site.get("base_path", "").rstrip("/"))
