"""Сборка сайта: данные → страницы каждого языка → файлы уровня сайта.

Образец — build vn.neva.beauty (цикл по языкам, окружение Jinja на язык).
Отличия th: каталог сборки задаёт BuildConfig, а не глобальная папка сайта, поэтому
сборка идёт и в боевую папку, и в черновик `.preview/` (--preview, туда же попадают
языки из preview_locales), и в каталог теста; журнал дат читается из одного файла,
а пишется в другой, и черновик не трогает боевой журнал.

Сборка меняет данные на месте (адреса разделов, раскрытые цены и FAQ), поэтому каждый
язык получает собственную копию загруженных данных: язык не видит текстов, которые
раскрыл предыдущий.
"""
import argparse, json, re, shlex, shutil, urllib.parse, yaml
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import NamedTuple

from markupsafe import Markup
from jinja2 import Environment, FileSystemLoader, select_autoescape
import images, language_switch, pages, taxonomy, translation
from contacts import contact_link, tracking_attrs
from lastmod import (LASTMOD_PATH, LASTMOD_PLACEHOLDER, build_sitemap, lastmod_history,
                     save_lastmod, write_page)
from llms import build_llms
from locales import LOCALES_DIR, load_locale, localized_site
from price_display import item_display_name, item_price_label, price_from, shown_price
from price_tokens import price_index
from rich_text import prepare_texts
from routes import NOT_FOUND, Routes
from shop import attach_google_categories, product_name
from sitewide import (THEME_COLOR, asset_url, build_css_bundle, build_manifest,
                      copy_multilingual_fonts, copy_static, css_layers, indexnow_key_file, write)

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent / "th.neva.beauty"
TEMPLATES_DIR = ROOT / "templates"
SOURCES = ROOT / "sources"
ICONS = SOURCES / "icons"
# Черновик: языки из preview_locales собираются сюда, рядом с боевой папкой, но вне неё
# и вне git. Просмотр: python -m http.server -d .preview/th.neva.beauty
PREVIEW_ROOT = ROOT.parent / ".preview"
PREVIEW_DIR = PREVIEW_ROOT / "th.neva.beauty"
PREVIEW_JOURNAL = PREVIEW_ROOT / "lastmod.json"


class SiteData(NamedTuple):
    """Данные сайта: site.yml, content.yml, prices.json, products.yml. Распаковывается
    как четвёрка (site, content, prices, products)."""
    site: dict
    content: dict
    prices: dict
    products: dict


@dataclass(frozen=True)
class BuildConfig:
    """Куда и что собирать. Остальное — значения по умолчанию боевой сборки."""
    out_dir: Path          # каталог собранного сайта
    history_path: Path     # журнал дат, из которого читается прошлая сборка
    journal_path: Path     # журнал дат, в который пишется эта сборка
    locale_codes: tuple    # языки сборки в порядке site.yml; первый — основной
    base_path: str = ""    # префикс ссылок на ассеты и страницы (превью по подпути)
    static_dir: Path = OUT  # откуда берётся статика; совпадает с out_dir — не копируется
    locales_dir: Path = LOCALES_DIR  # файлы языков и тексты политики


@dataclass(frozen=True)
class LocaleBuild:
    """Результат сборки одного языка: страницы и блок llms.txt."""
    pages: list
    llms: str


@dataclass
class Journal:
    """Журнал дат изменения: history — прошлая сборка, entries — текущая."""
    history: dict
    entries: dict
    today: str


def icon(name, cls="icon"):
    svg = (ICONS / f"{name}.svg").read_text(encoding="utf-8")
    # Strip license comment, collapse multiline <svg ...> tag, replace class attribute
    svg = re.sub(r'<!--.*?-->\s*', '', svg, flags=re.DOTALL)
    svg = re.sub(r'<svg\s+', '<svg ', svg, count=1)
    svg = re.sub(r'<svg ([^>]*?)class="[^"]*"', f'<svg class="{cls}"', svg, count=1)
    return Markup(svg)

def social_handle(profile_url):
    """@имя из ссылки на профиль: подпись всегда совпадает с самой ссылкой."""
    return "@" + profile_url.rstrip("/").rsplit("/", 1)[-1]

def load():
    site = yaml.safe_load((ROOT/"data/site.yml").read_text(encoding="utf-8"))
    content = yaml.safe_load((ROOT/"data/content.yml").read_text(encoding="utf-8"))
    prices = json.loads((ROOT/"data/prices.json").read_text(encoding="utf-8"))
    products = yaml.safe_load((ROOT/"data/products.yml").read_text(encoding="utf-8"))
    attach_google_categories(products)  # по русскому виду товара: до накладки перевода
    return SiteData(site, content, prices, products)


def published_config(site):
    """Боевая сборка: языки из locales, журнал читается и пишется в одно место."""
    return BuildConfig(OUT, LASTMOD_PATH, LASTMOD_PATH, tuple(site["locales"]),
                       site.get("base_path", "").rstrip("/"))


def preview_config(site):
    """Черновик: языки из locales и preview_locales (ключа может не быть — после запуска
    английского его убирают), журнал читается боевой, а пишется рядом с черновиком —
    боевой журнал остаётся как был."""
    codes = tuple(site["locales"]) + tuple(site.get("preview_locales") or [])
    return BuildConfig(PREVIEW_DIR, LASTMOD_PATH, PREVIEW_JOURNAL, codes,
                       site.get("base_path", "").rstrip("/"))


def bind_routes(environment, routes, locale):
    """Адреса страниц в шаблонах: ссылка и canonical берутся из таблицы маршрутов,
    а не склеиваются из слагов. От языка окружения зависят href, url и alternate_og_locales —
    og_locale остальных языков сборки в порядке таблицы маршрутов (у одноязычной сборки
    пусто); alternates и x_default одинаковы во всех окружениях. multilingual — в сборке
    больше одного языка; всё, что второй язык меняет в русском выводе, включается им,
    а не настройками site.yml: черновик и сборка запуска одинаковы. not_found_redirects(page) —
    куда корневая 404 отправляет чужие языки (для остальных страниц пусто)."""
    environment.globals["href"] = lambda page_id: routes.href(locale, page_id)
    environment.globals["url"] = lambda page_id: routes.url(locale, page_id)
    environment.globals["alternates"] = routes.alternates
    environment.globals["x_default"] = routes.x_default
    environment.globals["multilingual"] = language_switch.is_multilingual(len(routes.locales))
    environment.globals["alternate_og_locales"] = [
        other.og_locale for other in routes.locales if other.code != locale.code]
    environment.globals["not_found_redirects"] = lambda page: (
        routes.not_found_redirects(locale) if page["id"] == NOT_FOUND else [])


def bind_language_switch(environment, routes, locale):
    """Переключатель языка в шаблонах: language_links(page) даёт ссылки на пару страницы
    на каждом языке сборки; текущим считается язык окружения. Языков меньше двух — пусто."""
    environment.globals["language_links"] = lambda page: language_switch.language_links(
        routes, locale, page["id"])


def bind_locale(environment, locale):
    """Язык в шаблонах: t(ключ, **параметры) берёт строку интерфейса из файла языка,
    locale даёт коды языка для разметки (html_lang, og_locale) и выбор текста политики,
    заглушка видимой даты изменения — вид даты в тексте задан языком."""
    environment.globals["t"] = locale.t
    environment.globals["locale"] = locale
    environment.globals["lastmod_human_placeholder"] = locale.t("date.placeholder")


def bind_contacts(environment, contacts):
    """Ссылки связи в шаблонах: contact(канал, место, текст) собирает атрибуты ссылки
    по адресам из site.yml."""
    environment.globals["contact"] = lambda channel, place, message=None: contact_link(
        contacts, channel, place, message)


def bind_prices(environment, site, master_prices, prices, locale):
    """Цены «от N ฿» в шаблонах: на карточках услуг (считаем один раз на все страницы —
    карточка одной услуги встречается и в разделе, и в «Смотрите также») и на карточках
    «Частое» главной, где цена конкретной позиции показана той же формой, что в текстах.
    Позицию карточки ищут по её русскому названию (popular[].name), поэтому цену берут
    из прайса мастера, а название для показа — из прайса языка (prices)."""
    currency_sign = site["business"]["currency_sign"]
    price_from_by_slug = {slug: price_from(sections, currency_sign, locale)
                          for slug, sections in master_prices.items()}
    environment.globals["price_from"] = price_from_by_slug.get
    environment.globals["item_price"] = lambda slug, name: item_price_label(
        master_prices, prices, slug, name, locale)
    environment.globals["item_name"] = lambda slug, name: item_display_name(
        master_prices, prices, slug, name)


def make_env(locale, routes, cfg):
    """Окружение Jinja одного языка: строки интерфейса и адреса берутся из языка."""
    # Второй каталог — тексты языка (<код>/privacy.html.j2), которые подключает шаблон.
    environment = Environment(loader=FileSystemLoader([TEMPLATES_DIR, cfg.locales_dir]),
                              autoescape=select_autoescape(["html", "j2"]))
    environment.filters["handle"] = social_handle
    environment.filters["price"] = lambda item: shown_price(item, locale)
    environment.globals.update(
        icon=icon, contact_marks=tracking_attrs, theme_color=THEME_COLOR,
        base_path=cfg.base_path,
        # Заглушка даты изменения: настоящую дату подставляет write_page уже в готовый
        # HTML — иначе подстановка даты сама делала бы страницу изменённой (см. lastmod.py).
        lastmod_placeholder=LASTMOD_PLACEHOLDER,
        asset=lambda path: asset_url(cfg.base_path, path, cfg.out_dir),
        # адаптивные картинки: ширины и sizes из images.py, один набор на разметку и preload
        srcset=lambda stem, slot: images.srcset(stem, slot, cfg.base_path),
        img_sizes=images.sizes, img_width=images.width, img_height=images.height,
        card_image=images.related_stem, product_name=product_name)
    bind_routes(environment, routes, locale)
    bind_language_switch(environment, routes, locale)
    bind_locale(environment, locale)
    return environment


def prepare_locale_data(data, locale, routes, locales_dir=LOCALES_DIR):
    """Данные одного языка: собственная копия загруженных (для неосновного языка — с
    накладкой перевода), дополненная адресами разделов, связанными услугами, меню
    и раскрытыми текстами. Загруженные данные остаются нетронутыми для следующего языка.
    Цены в текстах ({price:слаг:позиция}) ищутся по русским названиям мастера: переводчик
    сохраняет плейсхолдеры как есть."""
    site, content, prices, products = translation.prepare(
        locale, routes.locales[0], data, locales_dir)
    taxonomy.enrich_categories(content, routes, locale)
    taxonomy.fill_related(content)
    site["nav"] = taxonomy.build_nav(content, routes, locale)
    site["shop"] = taxonomy.shop_nav_item(routes, locale)
    # Темы, в которых компетентен салон, — ровно названия его услуг: список
    # уходит в Organization.knowsAbout и собирается здесь, чтобы не разойтись
    # с составом сайта после добавления или снятия услуги.
    site["business"]["knows_about"] = [svc["title"] for svc in content["services"].values()]
    prepare_texts(site, content, products, locale, routes, price_index(data.prices, prices, locale))
    # Описание салона в разметке — тот же текст, что в первой строке справки для ИИ
    # (llms.txt): одно описание на языке страницы, без отдельной строки в переводе.
    site["business"]["description"] = content["llms_description"]
    return SiteData(site, content, prices, products)


def x_default_code(site, codes):
    """Язык hreflang="x-default" сборки с языками codes: site.yml x_default_locale, если он
    в сборке, иначе основной язык — на страницу, которой в сборке нет, ссылаться нельзя.
    Язык, не названный ни в locales, ни в preview_locales, — ошибка настроек."""
    wanted = site["x_default_locale"]
    known = list(site["locales"]) + list(site.get("preview_locales") or [])
    if wanted not in known:
        raise ValueError(f"x_default_locale = {wanted!r}: такого языка нет среди {known}")
    return wanted if wanted in codes else codes[0]


def make_routes(cfg, data, locales):
    codes = [locale.code for locale in locales]
    return Routes(locales, taxonomy.page_ids(data.content), data.site["base_url"],
                  x_default_code(data.site, codes), cfg.base_path)


def build_locale(cfg, locale, data, routes):
    """Страницы и блок llms.txt одного языка. Ничего не записывает: запись и журнал дат
    — дело build_site."""
    language = prepare_locale_data(data, locale, routes, cfg.locales_dir)
    environment = make_env(locale, routes, cfg)
    bind_contacts(environment, language.site["contacts"])
    bind_prices(environment, language.site, data.prices, language.prices, locale)
    context = pages.BuildContext(
        language.site, language.content, language.prices, language.products, locale, routes,
        environment, [item.html_lang for item in routes.locales], cfg.out_dir)
    return LocaleBuild(pages.build_all(context),
                       build_llms(language.site, language.content, language.prices,
                                  language.products, locale, routes))


def write_pages(cfg, locale, routes, built_pages, journal):
    """Индексируемые страницы получают дату из журнала, служебные пишутся как есть."""
    for page in built_pages:
        path = cfg.out_dir / routes.out_file(locale, page.page_id)
        if page.indexable:
            write_page(path, routes.path(locale, page.page_id), page.html,
                       journal.entries, journal.history, journal.today, locale)
        else:
            write(path, page.html)


def write_sitewide(cfg, site, urls, llms_blocks, journal):
    """Файлы уровня сайта: sitemap (после страниц: дата берётся из отпечатка готового
    HTML), llms.txt, ключ IndexNow, CNAME."""
    save_lastmod(journal.entries, cfg.journal_path)
    write(cfg.out_dir/"sitemap.xml", build_sitemap(urls, site["base_url"], journal.entries))
    write(cfg.out_dir/"llms.txt", "\n".join(llms_blocks))
    # ключ IndexNow — файл в корне, без перевода строки: содержимое сверяется с ключом как есть
    write(cfg.out_dir/indexnow_key_file(site["indexnow_key"]), site["indexnow_key"])
    # CNAME — боевой домен для GitHub Pages. Кладём в артефакт, иначе workflow-деплой
    # каждый раз сбрасывает кастомный домен в настройках Pages. Хост берём из base_url.
    write(cfg.out_dir/"CNAME", urllib.parse.urlsplit(site["base_url"]).netloc + "\n")


def write_manifest(cfg, site, locale):
    """Манифест языка — имя и иконка при добавлении на главный экран; лежит в префиксе языка.
    site — site.yml языка (localized_site): слоган в имени манифеста на языке страниц."""
    path = cfg.out_dir / locale.url_prefix.lstrip("/") / "site.webmanifest"
    write(path, build_manifest(site, cfg.base_path, locale.url_prefix))


def prepare_assets(cfg, multilingual):
    """Статика, шрифты и CSS-бандл — до страниц: asset_url хеширует файлы каталога.
    Шрифты со знаком «·» ставятся поверх опубликованных только на двух языках и больше."""
    copy_static(cfg.static_dir, cfg.out_dir)
    if multilingual:
        copy_multilingual_fonts(cfg.out_dir)
    build_css_bundle(cfg.out_dir, css_layers(multilingual))


def build_site(cfg):
    """Собирает сайт в cfg.out_dir: ассеты кладутся до страниц, затем страницы каждого
    языка, затем файлы уровня сайта."""
    data = load()
    locales = [load_locale(code, cfg.locales_dir) for code in cfg.locale_codes]
    routes = make_routes(cfg, data, locales)
    prepare_assets(cfg, language_switch.is_multilingual(len(cfg.locale_codes)))
    cfg.journal_path.parent.mkdir(parents=True, exist_ok=True)
    journal = Journal(lastmod_history(cfg.history_path), {}, date.today().isoformat())
    urls, llms_blocks = [], []
    for locale in locales:
        built = build_locale(cfg, locale, data, routes)
        write_pages(cfg, locale, routes, built.pages, journal)
        write_manifest(cfg, localized_site(data.site, locale), locale)
        urls += [routes.path(locale, page.page_id) for page in built.pages if page.indexable]
        llms_blocks.append(built.llms)
    write_sitewide(cfg, data.site, urls, llms_blocks, journal)


def parse_args(argv):
    parser = argparse.ArgumentParser(description="Сборка сайта th.neva.beauty")
    parser.add_argument("--preview", action="store_true",
                        help="собрать черновик (locales + preview_locales) в .preview/, "
                             "боевую папку и журнал дат не трогать")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    site = load().site
    if not args.preview:
        build_site(published_config(site))
        return
    cfg = preview_config(site)
    if cfg.out_dir.exists():
        shutil.rmtree(cfg.out_dir)
    build_site(cfg)
    print(f"Черновик собран. Просмотр: python -m http.server -d {shlex.quote(str(cfg.out_dir))}")

if __name__ == "__main__":
    main()
