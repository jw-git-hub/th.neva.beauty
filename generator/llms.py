"""llms.txt — выжимка сайта для ИИ-ассистентов (llmstxt.org): блок одного языка.
Файл сайта — блоки языков подряд, каждый начинается со строки-заголовка (heading);
language_blocks разбирает файл обратно на блоки, чтобы проверки читали каждый язык
по его правилам.

Образец — сборка llms.txt в vn.neva.beauty (там она живёт в sitewide.py).
Отличия th: модуль строит блок одного языка, блоки склеивает build.write_sitewide (у vn —
sitewide.build_llms_file); обратный разбор на блоки (language_blocks) — только у th; в блоке
есть витрина с позициями и ценами, цены разделов и услуг из прайса, длительность процедур и факты о салоне
(что на сайте есть и чего нет); строка политики конфиденциальности есть только у
неосновного языка и определяется по url_prefix (у vn правило другое — разделу нужна
ui.llms.pages_title). Слова файла — строки ui.llms.*, подпись политики — ui.footer.privacy,
адреса страниц — таблица маршрутов, склонение «позиций» — Locale.count.

Кроме карты ссылок файл несёт факты, цены, длительность процедур и вопросы
с ответами: ассистент, прочитавший только его, должен уметь ответить, где
салон, на каком языке говорят, сколько стоит и сколько длится процедура.
Отдельно перечислено то, чего на сайте нет: без явной строки «адрес
не публикуется» ассистент дописывает адрес сам. Разделы без своей страницы
(одна услуга) в карту не выводятся — их адрес это адрес самой услуги,
и второй раз тот же URL под другой подписью только путает.
"""
import re

from price_display import price_span, price_with_note, shown_price
from routes import HOME, PRIVACY, SHOP
from shop import product_items, product_span

# Ссылка в HTML-ответе FAQ → markdown-ссылка для llms.txt. Относительный адрес
# разворачивается в абсолютный: файл читают в отрыве от сайта, и «/volosy/»
# из него никуда не ведёт.
_LINK_RE = re.compile(r'<a [^>]*href="([^"]+)"[^>]*>(.*?)</a>', re.S)
_TAG_RE = re.compile(r"<[^>]+>")
FACT_SEPARATOR = ", "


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


def _facts_lines(site, locale):
    t, business = locale.t, site["business"]
    return [t("llms.facts_title"),
            t("llms.location", location=site["location"], region=business["address"]["region"]),
            t("llms.hours", hours=uncapitalize(site["hours"])),
            t("llms.languages"),
            t("llms.currency", sign=business["currency_sign"]),
            t("llms.phone", phone=business["telephone"]),
            t("llms.reschedule", rule=uncapitalize(site["booking_rule"]))]


def _absent_lines(site, locale):
    t = locale.t
    return [t("llms.absent_title"), t("llms.absent_address"), t("llms.absent_hours"),
            t("llms.absent_reviews"), t("llms.absent_clinic", brand=site["brand_full"])]


def _category_line(cat, prices, site, locale, routes):
    sign = site["business"]["currency_sign"]
    span = price_span([prices.get(slug, []) for slug in cat["services"]], sign, locale)
    note = (locale.t("llms.section_with_prices", count=len(cat["services"]), span=span)
            if span else locale.t("llms.section"))
    return f"- [{cat['title']}]({routes.url(locale, cat['page_id'])}){note}"


def _privacy_lines(locale, routes):
    """Политика конфиденциальности — только в блоках неосновных языков (у основного
    url_prefix пуст, routes это гарантирует): русский блок остаётся прежним байт в байт,
    результат как у vn, правило другое. Подпись — строка футера."""
    if not locale.url_prefix:
        return []
    return [f"- [{locale.t('footer.privacy')}]({routes.url(locale, PRIVACY)})"]


def _pages_lines(site, content, prices, locale, routes):
    """Главная, разделы со своей страницей и политика конфиденциальности."""
    lines = [locale.t("llms.pages_title"),
             f"- [{content['home']['seo_title']}]({routes.url(locale, HOME)})"]
    lines += [_category_line(cat, prices, site, locale, routes)
              for cat in content["categories"] if cat["is_page"]]
    return lines + _privacy_lines(locale, routes)


def _service_note(svc, span, locale):
    facts = [locale.t("llms.price", span=span) if span else None,
             locale.t("llms.duration", duration=uncapitalize(svc["duration"]))
             if svc.get("duration") else None]
    facts = [fact for fact in facts if fact]
    return " — " + FACT_SEPARATOR.join(facts) if facts else ""


def _services_lines(site, content, prices, locale, routes):
    sign = site["business"]["currency_sign"]
    lines = [locale.t("llms.services_title")]
    for slug, svc in content["services"].items():
        span = price_with_note(svc, price_span([prices.get(slug, [])], sign, locale))
        lines.append(f"- [{svc['title']}]({routes.url(locale, slug)}){_service_note(svc, span, locale)}")
    return lines


def _shop_lines(products, site, locale, routes):
    """Витрина отдельным разделом: ассистента спрашивают «где на Самуи купить
    Davines», и ответ на это — список позиций с ценами, а не ссылка на страницу."""
    t = locale.t
    items = product_items(products, site["base_url"])
    summary = t("llms.shop_summary", positions=locale.count("count.position", len(items)),
                span=product_span(items, site["business"]["currency_sign"], locale.money))
    lines = [t("llms.shop_title"),
             f"- [{products['page']['h1']}]({routes.url(locale, SHOP)}){summary}",
             t("llms.shop_note")]
    for brand in products["brands"]:
        lines += ["", t("llms.shop_brand", brand=brand["name"])]
        lines += [t("llms.product", title=item["title"], volume=item["volume"],
                    price=shown_price(item, locale), kind=item["kind"],
                    desc=item["desc"])
                  for item in brand["products"]]
    return lines


def _faq_lines(site, content, locale):
    lines = [locale.t("llms.faq_title")]
    for item in content["home"]["faq"]:
        lines += [locale.t("llms.faq_question", question=item["q"]),
                  markdown_links(item["a"], site["base_url"]), ""]
    return lines


def _contact_lines(site, locale):
    contacts = site["contacts"]
    return [locale.t("llms.contacts_title"),
            f"- WhatsApp: {contacts['whatsapp_url']}",
            f"- Telegram: {contacts['telegram_url']}",
            f"- Instagram: {contacts['instagram_url']}",
            ""]


def heading(site, locale):
    """Строка-заголовок блока языка: по ней блок находят в файле. brand_full язык не переводит
    (его нет в SITE_TEXT_FIELDS), поэтому заголовок по site.yml верен и для сборки, и для проверок."""
    return locale.t("llms.heading", brand=site["brand_full"])


def language_blocks(text, site, locales):
    """Блоки языков файла: {код языка: текст блока}. Блок идёт от строки-заголовка своего
    языка (строка равна заголовку целиком: русский — начало английского) до следующего
    найденного заголовка или конца файла; язык без заголовка в словарь не попадает."""
    headings = {heading(site, locale): locale.code for locale in locales}
    starts, offset = [], 0
    for line in text.splitlines(keepends=True):
        if line.rstrip("\r\n") in headings:
            starts.append((offset, headings[line.rstrip("\r\n")]))
        offset += len(line)
    ends = [start for start, _ in starts[1:]] + [len(text)]
    return {code: text[start:end] for (start, code), end in zip(starts, ends)}


def build_llms(site, content, prices, products, locale, routes):
    """Блок llms.txt одного языка. products — None, если витрины нет."""
    t = locale.t
    lines = [heading(site, locale), "",
             t("llms.summary", description=content["llms_description"]), ""]
    lines += _facts_lines(site, locale) + [""]
    lines += _absent_lines(site, locale) + [""]
    lines += _pages_lines(site, content, prices, locale, routes) + [""]
    lines += _services_lines(site, content, prices, locale, routes)
    if products:
        lines += [""] + _shop_lines(products, site, locale, routes)
    lines += [""] + _faq_lines(site, content, locale)
    lines += _contact_lines(site, locale)
    return "\n".join(lines)
