import hashlib, json, re, urllib.parse, yaml, rcssmin
from datetime import date
from pathlib import Path
from markupsafe import Markup
from jinja2 import Environment, FileSystemLoader, select_autoescape
import images, schema, taxonomy
from contacts import contact_link, fill_contact_links, tracking_attrs
from locales import LOCALES_DIR, load_locale
from price_display import item_price_label, price_from, price_span, price_view, price_with_note
from price_tokens import price_index, render_page_prices, render_prices
from pricing import format_price, price_aggregate, price_values, service_offer_catalog
from routes import HOME, NOT_FOUND, PRIVACY, SHOP, Routes
from typography import NBSP, typograph_html

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent / "th.neva.beauty"
SOURCES = ROOT / "sources"
ICONS = SOURCES / "icons"

# Витрина товара. Адрес считает таблица маршрутов (routes.SHOP), подписи — файл языка:
# страница одна, и её место в меню это решение о структуре сайта, а не данные о товаре.
PRODUCTS_URL = f"/{SHOP}/"
# Места ссылок связи в тексте из yml (см. contacts.PLACES).
FAQ_PLACE = "faq"
TILE_PLACE = "text"
# Подписи витрины (nav.shop_label, nav.shop_title) — в файле языка, место в меню — в taxonomy.
# В подвале у витрины свой блок с заголовком, а не строка в списке «Услуги»
# (задача 133): косметика — не услуга.

# Цвет фона бренда (токен --bg). Один и тот же для meta theme-color и для манифеста:
# браузер красит им адресную строку и заставку, и оба должны совпадать с реальным
# фоном страницы, иначе при запуске видна цветная вспышка.
THEME_COLOR = "#FBF4F0"

# Порядок каскада для единого bundle.min.css. Все CSS сайта склеиваются в один
# минифицированный файл → один render-blocking запрос вместо шести, общий кэш на
# весь сайт. fonts первым (@font-face), затем токены/база, затем постраничные слои.
CSS_BUNDLE_ORDER = ["fonts", "tokens", "base", "components",
                    "aurora", "reveal", "home", "service", "products", "legal",
                    "narrow"]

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
    return site, content, prices, products

def env():
    # Второй каталог — тексты языка (locales/<код>/privacy.html.j2), которые подключает шаблон.
    e = Environment(loader=FileSystemLoader([ROOT/"templates", LOCALES_DIR]),
                    autoescape=select_autoescape(["html","j2"]))
    e.filters["handle"] = social_handle
    e.filters["price"] = format_price
    e.tests["match"] = lambda s, pat: re.match(pat, s) is not None
    e.globals["icon"] = icon
    e.globals["contact_marks"] = tracking_attrs
    e.globals["theme_color"] = THEME_COLOR
    # Заглушки даты изменения: настоящую дату подставляет write_page уже в готовый
    # HTML — иначе подстановка даты сама делала бы страницу изменённой (см. ниже).
    e.globals["lastmod_placeholder"] = LASTMOD_PLACEHOLDER
    e.globals["lastmod_human_placeholder"] = LASTMOD_HUMAN_PLACEHOLDER
    return e

def render_html(template, lang, **context):
    """Страница из шаблона, прошедшая типограф по правилам языка lang. Неразрывные
    пробелы встают в готовую разметку до того, как с неё снимут отпечаток для
    даты изменения."""
    return typograph_html(template.render(**context), lang)


def write(path: Path, html: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
    print("→", path.relative_to(OUT.parent))

def build_css_bundle():
    """Склеивает CSS-слои в порядке каскада и минифицирует в единый bundle.min.css.
    Один render-blocking запрос вместо шести; относительные url() внутри (../fonts,
    ../img) работают и на превью по подпути, и на боевом домене.

    Слои-исходники лежат в `sources/css/` и в публикуемую папку не копируются:
    страницы ссылаются только на бандл, отдельные файлы никто не запрашивает."""
    parts = [f.read_text(encoding="utf-8")
             for name in CSS_BUNDLE_ORDER
             if (f := SOURCES / "css" / f"{name}.css").exists()]
    bundle = rcssmin.cssmin("\n".join(parts))
    out = OUT / "assets" / "css" / "bundle.min.css"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(bundle, encoding="utf-8")
    print("→", out.relative_to(OUT.parent), f"({len(bundle) // 1024} KB minified)")

def asset_url(base_path, path):
    """Ссылка на ассет с отпечатком содержимого: `?v=1a2b3c4d`.

    Имена файлов постоянные, поэтому без отпечатка вернувшийся посетитель после
    деплоя получает из кэша старый CSS или JS. Отпечаток меняется вместе с файлом
    и заставляет браузер скачать новую версию."""
    digest = hashlib.sha1((OUT / path.lstrip("/")).read_bytes()).hexdigest()[:8]
    return f"{base_path}{path}?v={digest}"


def og_image_path(slug):
    """Превью страницы для мессенджеров: `og-<slug>.jpg`, иначе общая обложка.

    Ссылку на услугу чаще всего пересылают в WhatsApp, и карточка должна
    показывать именно эту процедуру, а не общий кадр салона."""
    path = f"/assets/img/og-{slug}.jpg"
    return path if (OUT / path.lstrip("/")).exists() else None


def og_title(entry, site, locale):
    """Заголовок карточки ссылки в мессенджере — из h1, а не из title.

    Это разные задачи: title пишется под выдачу и несёт поисковый запрос,
    а карточку в WhatsApp читает человек, которому ссылку прислали. Заголовок
    страницы для него понятнее строки с перечислением ключей."""
    heading = entry.get("h1") or entry["title"]
    return locale.t("og.title", heading=heading, brand=site["brand"])


def render_rich_text(text, contacts, place, routes, locale, prices_index=None):
    """Финализирует HTML-текст страницы: подставляет URL мессенджеров вместо
    плейсхолдеров {whatsapp}/{telegram}/{instagram} (единый источник — site.yml),
    цены из прайса вместо {price:...} и переводит внутренние ссылки href="/<id>/"
    в адреса языка страницы с base_path — чтобы они работали и на превью по подпути.
    Ссылки связи в href получают метки для Метрики; place — где в странице стоит
    текст (contacts.PLACES)."""
    text = fill_contact_links(text, contacts, place)
    tokens = {
        "{whatsapp}": contacts["whatsapp_url"],
        "{telegram}": contacts["telegram_url"],
        "{instagram}": contacts["instagram_url"],
    }
    for token, url in tokens.items():
        text = text.replace(token, url)
    if prices_index:
        text = render_prices(text, prices_index)
    return routes.localize_links(locale, text)


def render_faq_contacts(faq, contacts, routes, locale, prices_index=None):
    """Ответы FAQ, готовые к выводу: те же подстановки, что и в остальном тексте."""
    return [{"q": item["q"],
             "a": render_rich_text(item["a"], contacts, FAQ_PLACE, routes, locale, prices_index)}
            for item in faq]


def render_tiles(tiles, contacts, routes, locale):
    """Плитки с иконкой, готовые к выводу: в тексте плитки может стоять ссылка
    на соседнюю страницу, и она переводится в адрес языка так же, как в FAQ."""
    return [{**tile, "text": Markup(render_rich_text(tile["text"], contacts, TILE_PLACE,
                                                     routes, locale))}
            for tile in tiles]


# Ссылка в HTML-ответе FAQ → markdown-ссылка для llms.txt. Относительный адрес
# разворачивается в абсолютный: файл читают в отрыве от сайта, и «/volosy/»
# из него никуда не ведёт.
_LINK_RE = re.compile(r'<a [^>]*href="([^"]+)"[^>]*>(.*?)</a>', re.S)
_TAG_RE = re.compile(r"<[^>]+>")


def uncapitalize(text):
    """Строчная только первая буква: строка встраивается в перечисление после
    двоеточия. Сплошной lower() испортил бы написание сущностей внутри строки —
    «Hydra Facial» и «Tokio Inkarami» обязаны выглядеть одинаково везде."""
    return text[:1].lower() + text[1:]


def markdown_links(html, base_url):
    """HTML-ответ FAQ как markdown: ссылки сохраняются, остальные теги убираются."""
    def link(match):
        href, text = match.group(1), match.group(2)
        return f"[{text}]({base_url + href if href.startswith('/') else href})"
    return _TAG_RE.sub("", _LINK_RE.sub(link, html)).strip()


def product_items(products, base_url):
    """Плоский список товара: бренд рядом с позицией, цена числом, кадр адресом.

    Витрина сгруппирована по брендам, а разметке, выжимке для ИИ и парити-тесту
    цен нужен ровно плоский список — иначе вложенность разбирал бы каждый сам."""
    items = []
    google_categories = products.get("google_categories", {})
    for brand in products["brands"]:
        for item in brand["products"]:
            values = price_values(item["price"])
            items.append({**item,
                          "brand": brand["name"],
                          "brand_slug": brand["slug"],
                          "google_category": google_categories.get(item["kind"]),
                          "price_value": values[0] if values else None,
                          "image_url": f"{base_url}/assets/img/{item['image']}.webp"})
    return items


def product_span(items, currency_sign):
    """«1100–2100 ฿» — разброс цен витрины одной строкой."""
    values = sorted(item["price_value"] for item in items if item["price_value"])
    if not values:
        return ""
    if values[0] == values[-1]:
        return format_price(f"{values[0]} {currency_sign}")
    return format_price(f"{values[0]}–{values[-1]} {currency_sign}")


def position_count(count):
    """«1 позиция», «24 позиции», «18 позиций» — число с согласованным словом."""
    tail, teen = count % 10, count % 100
    if tail == 1 and teen != 11:
        word = "позиция"
    elif 2 <= tail <= 4 and not 12 <= teen <= 14:
        word = "позиции"
    else:
        word = "позиций"
    return f"{count} {word}"


def build_llms(site, content, prices, locale, products=None):
    """llms.txt — выжимка сайта для ИИ-ассистентов (llmstxt.org).

    Кроме карты ссылок файл несёт факты, цены, длительность процедур и вопросы
    с ответами: ассистент, прочитавший только его, должен уметь ответить, где
    салон, на каком языке говорят, сколько стоит и сколько длится процедура.
    Отдельно перечислено то, чего на сайте нет: без явной строки «адрес
    не публикуется» ассистент дописывает адрес сам. Разделы без своей страницы
    (одна услуга) в карту не выводятся — их адрес это адрес самой услуги,
    и второй раз тот же URL под другой подписью только путает."""
    base = site["base_url"]
    b = site["business"]
    c = site["contacts"]
    sign = b["currency_sign"]
    lines = [
        f"# {site['brand_full']}",
        "",
        f"> {content['llms_description']}",
        "",
        "## Коротко",
        f"- Локация: {site['location']}, провинция {b['address']['region']}",
        f"- Как попасть: {uncapitalize(site['hours'])}",
        "- Языки обслуживания: русский, английский",
        f"- Валюта прайса: тайский бат ({sign})",
        f"- Телефон и WhatsApp: {b['telephone']}",
        f"- Правило переноса: {uncapitalize(site['booking_rule'])}",
        "",
        "## Чего на сайте нет",
        "- Точный адрес не публикуется: его сообщают при записи в мессенджере.",
        "- Часы работы не заявлены: салон принимает по предварительной записи.",
        "- Отзывов и рейтингов на сайте нет, и салон их не собирает.",
        "- Neva Beauty — Koh Samui это салон красоты, а не медицинская клиника.",
        "",
        "## Страницы",
        f"- [{content['home']['seo_title']}]({base}/)",
    ]
    for cat in content["categories"]:
        if not cat["is_page"]:
            continue
        span = price_span([prices.get(slug, []) for slug in cat["services"]], sign, locale)
        note = f" — раздел из {len(cat['services'])} услуг, цены {span}" if span else " — раздел"
        lines.append(f"- [{cat['title']}]({base}{cat['url']}){note}")
    lines += ["", "## Услуги"]
    for slug, svc in content["services"].items():
        span = price_with_note(svc, price_span([prices.get(slug, [])], sign, locale))
        facts = [f"цены {span}" if span else None,
                 f"длительность: {uncapitalize(svc['duration'])}" if svc.get("duration") else None]
        note = " — " + ", ".join(fact for fact in facts if fact) if any(facts) else ""
        lines.append(f"- [{svc['title']}]({base}/{slug}/){note}")
    if products:
        # Витрина отдельным разделом: ассистента спрашивают «где на Самуи купить
        # Davines», и ответ на это — список позиций с ценами, а не ссылка на страницу.
        items = product_items(products, base)
        page = products["page"]
        lines += ["", "## Косметика на продажу",
                  f"- [{page['h1']}]({base}{PRODUCTS_URL}) — {position_count(len(items))}, "
                  f"цены {product_span(items, sign)}",
                  "- Корзины на сайте нет: заказ оформляют в мессенджере, товар "
                  "отдают в салоне или отправляют доставкой по Таиланду."]
        for brand in products["brands"]:
            lines += ["", f"### {brand['name']}"]
            for item in brand["products"]:
                lines.append(f"- {item['title']}, {item['volume']} — "
                             f"{format_price(item['price'])} — {item['kind']}. {item['desc']}")
    lines += ["", "## Частые вопросы"]
    for item in content["home"]["faq"]:
        lines += [f"### {item['q']}", markdown_links(item["a"], base), ""]
    lines += [
        "## Контакты",
        f"- WhatsApp: {c['whatsapp_url']}",
        f"- Telegram: {c['telegram_url']}",
        f"- Instagram: {c['instagram_url']}",
        "",
    ]
    return "\n".join(lines)


# Дата последнего изменения страницы для sitemap. Проставлять во все записи дату
# сборки — значит объявлять весь сайт изменённым при каждой пересборке; поисковик
# после двух-трёх таких обходов перестаёт доверять полю целиком. Поэтому дата
# хранится вместе с отпечатком страницы и обновляется только вместе с ней.
LASTMOD_PATH = ROOT / "data" / "lastmod.json"
# Отпечатки ассетов (?v=1a2b3c4d) из отпечатка страницы вырезаем: правка CSS
# меняет ссылку на бандл на всех 23 страницах, но текст страницы не трогает.
_ASSET_VERSION_RE = re.compile(r"\?v=[0-9a-f]+")
# Дата изменения стоит в самой странице (dateModified в JSON-LD), и это замкнутый
# круг: подставить дату — значит изменить страницу, а значит и её дату. Разрываем
# так же, как с отпечатками ассетов: страница рендерится с постоянной заглушкой,
# отпечаток считается по ней, и только потом на её место встаёт настоящая дата.
LASTMOD_PLACEHOLDER = "0000-00-00"
# Ту же дату страница показывает человеку: dateModified в разметке отвечает поиску,
# но ИИ цитирует то, что читает в тексте, а YMYL-страница без видимой даты выглядит
# недатированной. Заглушка отдельная — вид у даты в тексте русский, не ISO.
LASTMOD_HUMAN_PLACEHOLDER = "00 месяца 0000 года"
MONTHS_RU = ("января", "февраля", "марта", "апреля", "мая", "июня",
             "июля", "августа", "сентября", "октября", "ноября", "декабря")


def format_date_ru(iso_date):
    """«2026-08-31» → «31 августа 2026 года», число не отрывается от слова.

    Неразрывные пробелы ставятся здесь, а не типографом: дата подставляется
    на место заглушки уже после него."""
    year, month, day = (int(part) for part in iso_date.split("-"))
    return f"{day}{NBSP}{MONTHS_RU[month - 1]} {year}{NBSP}года"


def page_digest(html):
    return hashlib.sha1(_ASSET_VERSION_RE.sub("", html).encode("utf-8")).hexdigest()


def lastmod_history():
    if LASTMOD_PATH.exists():
        return json.loads(LASTMOD_PATH.read_text(encoding="utf-8"))
    return {}


def page_date(url, digest, history, today):
    """Дата изменения страницы: прежняя, если отпечаток совпал, иначе сегодняшняя."""
    known = history.get(url)
    return known["date"] if known and known["hash"] == digest else today


def save_lastmod(journal):
    LASTMOD_PATH.write_text(
        json.dumps(journal, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")


def write_page(path: Path, url: str, html: str, journal: dict, history: dict, today: str):
    """Записывает индексируемую страницу и проставляет ей дату изменения.

    Отпечаток снимается с разметки, где на месте даты стоит заглушка, поэтому
    подстановка даты сама по себе страницу «изменённой» не делает."""
    digest = page_digest(html)
    date_str = page_date(url, digest, history, today)
    journal[url] = {"hash": digest, "date": date_str}
    write(path, html.replace(LASTMOD_HUMAN_PLACEHOLDER, format_date_ru(date_str))
                    .replace(LASTMOD_PLACEHOLDER, date_str))


def build_manifest(site, base_path):
    """site.webmanifest — имя и иконка для «добавить на главный экран» на Android.
    Собирается, а не лежит статикой: пути внутри должны учитывать base_path, иначе
    на превью по подпути GitHub Pages манифест уводит на несуществующие иконки.
    purpose «any maskable» — одна иконка и как есть, и под маску адаптивных иконок:
    цветок занимает ~58 % кадра и не обрезается ни одной формой маски."""
    icons = [{"src": f"{base_path}/icon-{size}.png", "sizes": f"{size}x{size}",
              "type": "image/png", "purpose": "any maskable"} for size in (192, 512)]
    manifest = {
        "name": f"{site['brand']} — {site['tagline']}",
        "short_name": site["brand"],
        "start_url": f"{base_path}/",
        "display": "standalone",
        "background_color": THEME_COLOR,
        "theme_color": THEME_COLOR,
        "icons": icons,
    }
    return json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"


def indexnow_key_file(key):
    """Имя файла с ключом IndexNow в корне сайта — по нему поисковик проверяет ключ."""
    return f"{key}.txt"


def build_sitemap(urls, base_url, journal):
    """sitemap.xml по журналу, заполненному при записи страниц."""
    rows = "\n".join(
        f'  <url><loc>{base_url}{url}</loc>'
        f'<lastmod>{journal[url]["date"]}</lastmod></url>' for url in urls)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + rows + '\n</urlset>\n')


def bind_routes(environment, routes, locale):
    """Адреса страниц в шаблонах: ссылка и canonical берутся из таблицы маршрутов,
    а не склеиваются из слагов. Все четыре привязаны к языку окружения."""
    environment.globals["href"] = lambda page_id: routes.href(locale, page_id)
    environment.globals["url"] = lambda page_id: routes.url(locale, page_id)
    environment.globals["alternates"] = routes.alternates
    environment.globals["x_default"] = routes.x_default


def bind_locale(environment, locale):
    """Язык в шаблонах: t(ключ, **параметры) берёт строку интерфейса из файла языка,
    locale даёт коды языка для разметки (html_lang, og_locale) и выбор текста политики."""
    environment.globals["t"] = locale.t
    environment.globals["locale"] = locale


def bind_contacts(environment, contacts):
    """Ссылки связи в шаблонах: contact(канал, место, текст) собирает атрибуты ссылки
    по адресам из site.yml."""
    environment.globals["contact"] = lambda channel, place, message=None: contact_link(
        contacts, channel, place, message)


def main():
    site, content, prices, products = load()
    locale = load_locale(site["locales"][0])
    e = env()
    # Префикс пути для ссылок на ассеты/страницы: пусто на боевом домене (сайт в корне),
    # "/th.neva.beauty" для превью на GitHub Pages по подпути проекта. SEO-URL (base_url) не трогает.
    base_path = site.get("base_path", "").rstrip("/")
    e.globals["base_path"] = base_path
    prices_index = price_index(prices)  # цены для плейсхолдеров {price:...} в текстах
    build_css_bundle()  # единый минифицированный bundle.min.css
    e.globals["asset"] = lambda path: asset_url(base_path, path)  # после сборки bundle
    # адаптивные картинки: ширины и sizes из images.py, один набор на разметку и preload
    e.globals["srcset"] = lambda stem, slot: images.srcset(stem, slot, base_path)
    e.globals["img_sizes"] = images.sizes
    e.globals["img_width"] = images.width
    e.globals["img_height"] = images.height
    e.globals["card_image"] = images.related_stem
    routes = Routes([locale], taxonomy.page_ids(content), site["base_url"],
                    site["x_default_locale"], base_path)
    bind_routes(e, routes, locale)
    bind_locale(e, locale)
    bind_contacts(e, site["contacts"])
    taxonomy.enrich_categories(content, routes, locale)
    taxonomy.fill_related(content)
    site["nav"] = taxonomy.build_nav(content, routes, locale)
    site["shop"] = taxonomy.shop_nav_item(routes, locale)
    # Темы, в которых компетентен салон, — ровно названия его услуг: список
    # уходит в Organization.knowsAbout и собирается здесь, чтобы не разойтись
    # с составом сайта после добавления или снятия услуги.
    site["business"]["knows_about"] = [svc["title"] for svc in content["services"].values()]
    base_schema = schema.render(site)  # общий граф бизнеса — на всех страницах
    # Журнал дат изменения: history — прошлая сборка, journal — текущая.
    today = date.today().isoformat()
    history, journal = lastmod_history(), {}
    # «от N ฿» на карточках услуг — считаем один раз на все страницы,
    # карточка одной услуги встречается и в разделе, и в «Смотрите также».
    currency_sign = site["business"]["currency_sign"]
    price_from_by_slug = {slug: price_from(sections, currency_sign, locale)
                          for slug, sections in prices.items()}
    e.globals["price_from"] = price_from_by_slug.get
    # Цена конкретной позиции для карточек «Частое» на главной — той же формой,
    # что и в текстах: «от N ฿», если у позиции есть строка дороже.
    e.globals["item_price"] = lambda slug, name: item_price_label(
        prices, slug, name, currency_sign, locale)
    # главная
    base_url = site["base_url"]
    home = content["home"]
    home_url = routes.url(locale, HOME)
    # Список направлений: главная показывает пять разделов карточками, а в графе
    # этого не было — из разметки не следовало, что у салона вообще есть разделы.
    home_sections = schema.item_list_node(
        locale.t("schema.sections_name", brand=site["brand_full"]),
        [{"name": cat["title"], "url": routes.url(locale, cat["page_id"])}
         for cat in content["categories"]],
        home_url)
    home_nodes = [schema.webpage_node(home_url, base_url, home["seo_title"],
                                      home["seo_desc"],
                                      image=base_url + "/assets/img/hero.webp",
                                      main_entity_id=home_url + schema.ITEMLIST_ID,
                                      date_modified=LASTMOD_PLACEHOLDER),
                  home_sections]
    home_faq = home.get("faq", [])
    if home_faq:
        home["faq"] = render_faq_contacts(home_faq, site["contacts"], routes, locale, prices_index)
        home_nodes.append(schema.faq_node(home["faq"], home_url))
    page = {"id": HOME, "url": routes.path(locale, HOME), "seo_title": home["seo_title"],
            "seo_desc": home["seo_desc"], "og_title": home.get("og_title"),
            "schema_json": schema.render(site, home_nodes),
            "hero_image": "/assets/img/hero.webp",  # LCP-элемент → preload в base.html.j2
            "hero_stem": "hero", "hero_slot": "home_hero",
            "og_image_alt": site["og_image"]["default_alt"],
            "verification": locale.code == site["locales"][0]}
    write_page(OUT/routes.out_file(locale, HOME), routes.path(locale, HOME),
               render_html(e.get_template("home.html.j2"), locale.html_lang,
        site=site, page=page, home=content["home"], categories=content["categories"],
        prices=prices),
        journal, history, today)
    # услуги
    tpl = e.get_template("service.html.j2")
    provider_ref = {"@id": base_url + "/" + schema.BUSINESS_ID}
    area_name = site["business"]["address"]["locality"]
    currency = site["business"].get("currency")
    # Канал записи один на все услуги: записываются в мессенджер, номер тот же.
    booking_channel = schema.booking_channel_node(
        site["contacts"], site["business"]["telephone"], site["business"]["language"])
    category_by_slug = {slug: cat for cat in content["categories"] for slug in cat["services"]}
    for slug, svc in content["services"].items():
        sections = prices.get(slug, [])
        cat = category_by_slug[slug]
        render_page_prices(svc, prices_index)
        url = routes.url(locale, slug)
        hero = base_url + f"/assets/img/{svc['hero_image']}.webp"
        crumbs = [{"name": locale.t("nav.home"), "url": home_url}]
        if cat["is_page"]:
            crumbs.append({"name": cat["title"], "url": routes.url(locale, cat["page_id"])})
        crumbs.append({"name": svc["title"], "url": url})
        nodes = [
            schema.webpage_node(url, base_url, svc["seo_title"], svc["seo_desc"],
                                breadcrumb=True, image=hero,
                                main_entity_id=url + schema.SERVICE_ID,
                                date_modified=LASTMOD_PLACEHOLDER),
            schema.breadcrumb_node(crumbs, url),
            schema.service_node(
                svc["title"], svc["intro"], provider_ref, area_name,
                price_aggregate(sections, currency),
                service_offer_catalog(svc["title"], sections, currency, url),
                page_url=url, image=hero, channel=booking_channel,
                category=cat["title"]),
        ]
        for tiles_field in ("overview", "benefits"):
            if svc.get(tiles_field):
                svc[tiles_field] = render_tiles(svc[tiles_field], site["contacts"], routes, locale)
        if svc.get("faq"):
            svc["faq"] = render_faq_contacts(svc["faq"], site["contacts"], routes, locale,
                                             prices_index)
            nodes.append(schema.faq_node(svc["faq"], url))
        page = {"id": slug, "url": routes.path(locale, slug), "seo_title": svc["seo_title"], "seo_desc": svc["seo_desc"],
                "og_title": svc.get("og_title") or og_title(svc, site, locale),
                "schema_json": schema.render(site, nodes),
                "hero_image": f"/assets/img/{svc['hero_image']}.webp",  # LCP → preload
                "hero_stem": svc["hero_image"], "hero_slot": "service_hero",
                "og_image": og_image_path(slug),
                "og_image_alt": svc.get("image_alt") or locale.t(
                    "og.image_alt", title=svc["title"], brand=site["brand_full"])}
        write_page(OUT/routes.out_file(locale, slug), routes.path(locale, slug), render_html(tpl, locale.html_lang,
            site=site, page=page, svc=svc, slug=slug, category=cat,
            sections=price_view(sections), services=content["services"]),
            journal, history, today)
    # категории (только группы с несколькими услугами)
    cat_tpl = e.get_template("category.html.j2")
    for cat in content["categories"]:
        if not cat["is_page"]:
            continue
        render_page_prices(cat, prices_index)
        url = routes.url(locale, cat["page_id"])
        nodes = [
            schema.webpage_node(url, base_url, cat["seo_title"], cat["seo_desc"],
                                breadcrumb=True,
                                image=base_url + f"/assets/img/{cat['image']}.webp",
                                main_entity_id=url + schema.ITEMLIST_ID,
                                date_modified=LASTMOD_PLACEHOLDER),
            schema.breadcrumb_node([
                {"name": locale.t("nav.home"), "url": home_url},
                {"name": cat["title"], "url": url},
            ], url),
            schema.item_list_node(cat["title"], [
                {"name": content["services"][slug]["title"],
                 "url": routes.url(locale, slug), "service": True}
                for slug in cat["services"]
            ], url),
        ]
        if cat.get("faq"):
            cat["faq"] = render_faq_contacts(cat["faq"], site["contacts"], routes, locale,
                                             prices_index)
            nodes.append(schema.faq_node(cat["faq"], url))
        page = {"id": cat["page_id"], "url": cat["url"], "seo_title": cat["seo_title"], "seo_desc": cat["seo_desc"],
                "og_title": cat.get("og_title") or og_title(cat, site, locale),
                "schema_json": schema.render(site, nodes),
                "og_image": og_image_path(cat["slug"]),
                "og_image_alt": cat.get("image_alt") or locale.t(
                    "og.image_alt", title=cat["title"], brand=site["brand_full"])}
        write_page(OUT/routes.out_file(locale, cat["page_id"]), cat["url"], render_html(cat_tpl, locale.html_lang,
            site=site, page=page, cat=cat, services=content["services"],
            categories=content["categories"]),
            journal, history, today)
    # витрина товара — единственная страница сайта, где предлагают не услугу, а вещь
    shop = products["page"]
    url = routes.url(locale, SHOP)
    items = product_items(products, base_url)
    shop["faq"] = render_faq_contacts(shop["faq"], site["contacts"], routes, locale, prices_index)
    nodes = [
        schema.webpage_node(url, base_url, shop["seo_title"], shop["seo_desc"],
                            breadcrumb=True, image=items[0]["image_url"],
                            main_entity_id=url + schema.PRODUCTS_ID,
                            date_modified=LASTMOD_PLACEHOLDER),
        schema.breadcrumb_node([
            {"name": locale.t("nav.home"), "url": home_url},
            {"name": locale.t("nav.shop_title"), "url": url},
        ], url),
        schema.product_list_node(shop["h1"], items, currency, provider_ref, url,
                                 region=site["business"]["address"]["country"]),
        schema.faq_node(shop["faq"], url),
    ]
    shop_og = og_image_path(SHOP)
    page = {"id": SHOP, "url": routes.path(locale, SHOP), "seo_title": shop["seo_title"], "seo_desc": shop["seo_desc"],
            "og_title": og_title(shop, site, locale),
            "schema_json": schema.render(site, nodes),
            "og_image": shop_og,
            # Подпись только к своей карточке: без неё в разметку уходит общая
            # обложка, и описывать её должен её собственный alt из site.yml.
            "og_image_alt": locale.t("og.image_alt", title=shop["h1"], brand=site["brand_full"])
            if shop_og else None}
    write_page(OUT/routes.out_file(locale, SHOP), routes.path(locale, SHOP),
               render_html(e.get_template("products.html.j2"), locale.html_lang,
                   site=site, page=page, page_data=shop, brands=products["brands"],
                   services=[{"slug": slug, "title": content["services"][slug]["title"]}
                             for slug in shop["services"]]),
               journal, history, today)
    # privacy (служебная — не индексируем; seo_desc нужен для превью ссылки в мессенджере)
    page = {"id": PRIVACY, "url": routes.path(locale, PRIVACY), "seo_title": locale.t("privacy.seo_title", brand=site["brand"]),
            "seo_desc": locale.t("privacy.seo_desc", brand=site["brand_full"]),
            "schema_json": base_schema, "noindex": True}
    write(OUT/routes.out_file(locale, PRIVACY), render_html(e.get_template("privacy.html.j2"), locale.html_lang, site=site, page=page))
    # 404 (служебная — не индексируем)
    page = {"id": NOT_FOUND, "url": routes.path(locale, NOT_FOUND), "seo_title": locale.t("not_found.seo_title", brand=site["brand"]),
            "seo_desc": locale.t("not_found.seo_desc", brand=site["brand_full"]),
            "schema_json": base_schema, "noindex": True}
    write(OUT/routes.out_file(locale, NOT_FOUND), render_html(e.get_template("404.html.j2"), locale.html_lang, site=site, page=page))
    # sitemap (собирается после страниц: дата берётся из отпечатка готового HTML)
    category_ids = [cat["page_id"] for cat in content["categories"] if cat["is_page"]]
    # /privacy/ и /404.html — noindex, в sitemap не включаем
    page_ids = [HOME] + list(content["services"]) + category_ids + [SHOP]
    urls = [routes.path(locale, page_id) for page_id in page_ids]
    save_lastmod(journal)
    write(OUT/"sitemap.xml", build_sitemap(urls, base_url, journal))
    # site.webmanifest — имя и иконка при добавлении на главный экран
    write(OUT/"site.webmanifest", build_manifest(site, base_path))
    # llms.txt — выжимка сайта для ИИ-ассистентов
    write(OUT/"llms.txt", build_llms(site, content, prices, locale, products))
    # ключ IndexNow — файл в корне, без перевода строки: содержимое сверяется с ключом как есть
    write(OUT/indexnow_key_file(site["indexnow_key"]), site["indexnow_key"])
    # CNAME — боевой домен для GitHub Pages. Кладём в артефакт, иначе workflow-деплой
    # каждый раз сбрасывает кастомный домен в настройках Pages. Хост берём из base_url.
    write(OUT/"CNAME", urllib.parse.urlsplit(base_url).netloc + "\n")

if __name__ == "__main__":
    main()
