"""Сборка страниц по типам: каждая функция возвращает готовый HTML одной страницы.

Образец — pages vn.neva.beauty (BuildContext, build_<тип>, build_all).
Отличия th: вместо страницы записи — витрина косметики; страницы несут разметку
Product и список разделов на главной; цены в текстах — плейсхолдеры {price:...}, их раскрывает
rich_text.prepare_texts до сборки страниц, поэтому здесь данные уже готовы; HTML проходит
типограф языка (typograph_html), а страница отдаётся с признаком indexable: служебные
(политика, 404) закрыты от индексации и в журнал дат и sitemap не попадают.
"""
from dataclasses import dataclass
from pathlib import Path

import images
import schema
import taxonomy
from lastmod import LASTMOD_PLACEHOLDER
from price_display import price_view
from pricing import price_aggregate, service_offer_catalog
from routes import HOME, NOT_FOUND, PRIVACY, SHOP
from shop import product_items
from typography import typograph_html

HOME_IMAGE = "/assets/img/hero.webp"
HOME_IMAGE_STEM = "hero"
HOME_IMAGE_SLOT = "home_hero"
SERVICE_IMAGE_SLOT = "service_hero"


@dataclass(frozen=True)
class BuiltPage:
    """Готовая страница: идентификатор, HTML и признак «индексируется».
    Индексируемая страница получает дату изменения и попадает в sitemap."""
    page_id: str
    html: str
    indexable: bool


@dataclass
class BuildContext:
    """Всё, что нужно для сборки страниц одного языка. Данные — копия языка:
    сборка раскрывает в них тексты на месте (build.prepare_locale_data)."""
    site: dict
    content: dict
    prices: dict
    products: dict
    locale: object
    routes: object
    env: object
    languages: list  # html_lang всех языков сборки в порядке таблицы маршрутов
    out_dir: Path

    def t(self, key, **params):
        return self.locale.t(key, **params)

    def path(self, page_id):
        return self.routes.path(self.locale, page_id)

    def url(self, page_id):
        return self.routes.url(self.locale, page_id)

    def schema(self, nodes=None):
        """JSON-LD страницы: общий граф бизнеса плюс узлы самой страницы."""
        return schema.render(self.site, self.languages, nodes)

    def render(self, template_name, **context):
        """Страница из шаблона, прошедшая типограф по правилам языка. Неразрывные
        пробелы встают в готовую разметку до того, как с неё снимут отпечаток для
        даты изменения."""
        template = self.env.get_template(template_name)
        return typograph_html(template.render(**context), self.locale.html_lang)

    def provider_ref(self):
        """Ссылка на узел бизнеса: продавец и исполнитель в разметке страниц."""
        return {"@id": self.site["base_url"] + "/" + schema.BUSINESS_ID}


def og_image_path(ctx, slug):
    """Превью страницы для мессенджеров: `og-<slug>.jpg`, иначе общая обложка.

    Ссылку на услугу чаще всего пересылают в WhatsApp, и карточка должна
    показывать именно эту процедуру, а не общий кадр салона."""
    path = f"/assets/img/og-{slug}.jpg"
    return path if (ctx.out_dir / path.lstrip("/")).exists() else None


def og_title(entry, site, locale):
    """Заголовок карточки ссылки в мессенджере — из h1, а не из title.

    Это разные задачи: title пишется под выдачу и несёт поисковый запрос,
    а карточку в WhatsApp читает человек, которому ссылку прислали. Заголовок
    страницы для него понятнее строки с перечислением ключей."""
    heading = entry.get("h1") or entry["title"]
    return locale.t("og.title", heading=heading, brand=site["brand"])


def _webpage_node(ctx, page_id, entry, image, main_entity_suffix, breadcrumb=True):
    return schema.webpage_node(
        ctx.url(page_id), ctx.site["base_url"], entry["seo_title"], entry["seo_desc"],
        ctx.locale.html_lang, breadcrumb=breadcrumb, image=image,
        main_entity_id=ctx.url(page_id) + main_entity_suffix,
        date_modified=LASTMOD_PLACEHOLDER)


def _home_sections_node(ctx):
    """Список направлений: главная показывает пять разделов карточками, а в графе
    этого не было — из разметки не следовало, что у салона вообще есть разделы."""
    return schema.item_list_node(
        ctx.t("schema.sections_name", brand=ctx.site["brand_full"]),
        [{"name": cat["title"], "url": ctx.url(cat["page_id"])}
         for cat in ctx.content["categories"]],
        ctx.url(HOME))


def build_home(ctx):
    home = ctx.content["home"]
    base_url = ctx.site["base_url"]
    nodes = [_webpage_node(ctx, HOME, home, base_url + HOME_IMAGE, schema.ITEMLIST_ID,
                           breadcrumb=False),
             _home_sections_node(ctx)]
    if home.get("faq"):
        nodes.append(schema.faq_node(home["faq"], ctx.url(HOME)))
    page = {"id": HOME, "url": ctx.path(HOME), "seo_title": home["seo_title"],
            "seo_desc": home["seo_desc"], "og_title": home.get("og_title"),
            "schema_json": ctx.schema(nodes),
            "hero_image": HOME_IMAGE,  # LCP-элемент → preload в base.html.j2
            "hero_stem": HOME_IMAGE_STEM, "hero_slot": HOME_IMAGE_SLOT,
            "og_image_alt": ctx.site["og_image"]["default_alt"],
            # Подтверждение прав в панелях вебмастеров ставит только главная основного языка.
            "verification": ctx.locale.code == ctx.routes.locales[0].code}
    return ctx.render("home.html.j2", site=ctx.site, page=page, home=home,
                      categories=ctx.content["categories"], prices=ctx.prices)


def _booking_channel(ctx):
    """Канал записи один на все услуги: записываются в мессенджер, номер тот же."""
    business = ctx.site["business"]
    return schema.booking_channel_node(ctx.site["contacts"], business["telephone"],
                                       business["language"], ctx.t("schema.booking_channel"))


def _service_crumbs(ctx, slug, svc, cat):
    crumbs = [{"name": ctx.t("nav.home"), "url": ctx.url(HOME)}]
    if cat["is_page"]:
        crumbs.append({"name": cat["title"], "url": ctx.url(cat["page_id"])})
    crumbs.append({"name": svc["title"], "url": ctx.url(slug)})
    return crumbs


def _service_nodes(ctx, slug, svc, cat, sections):
    business = ctx.site["business"]
    currency = business.get("currency")
    url = ctx.url(slug)
    hero = ctx.site["base_url"] + f"/assets/img/{svc['hero_image']}.webp"
    catalog = service_offer_catalog(ctx.t("service.catalog_name", title=svc["title"]),
                                    sections, currency, url)
    nodes = [_webpage_node(ctx, slug, svc, hero, schema.SERVICE_ID),
             schema.breadcrumb_node(_service_crumbs(ctx, slug, svc, cat), url),
             schema.service_node(svc["title"], svc["intro"], ctx.provider_ref(),
                                 business["address"]["locality"],
                                 price_aggregate(sections, currency), catalog,
                                 page_url=url, image=hero, channel=_booking_channel(ctx),
                                 category=cat["title"])]
    if svc.get("faq"):
        nodes.append(schema.faq_node(svc["faq"], url))
    return nodes


def _service_page(ctx, slug, svc, nodes):
    return {"id": slug, "url": ctx.path(slug), "seo_title": svc["seo_title"],
            "seo_desc": svc["seo_desc"],
            "og_title": svc.get("og_title") or og_title(svc, ctx.site, ctx.locale),
            "schema_json": ctx.schema(nodes),
            "hero_image": f"/assets/img/{svc['hero_image']}.webp",  # LCP → preload
            "hero_stem": svc["hero_image"], "hero_slot": SERVICE_IMAGE_SLOT,
            "og_image": og_image_path(ctx, slug),
            "og_image_alt": svc.get("image_alt") or ctx.t(
                "og.image_alt", title=svc["title"], brand=ctx.site["brand_full"])}


def build_service(ctx, slug):
    svc = ctx.content["services"][slug]
    cat = taxonomy.category_of(ctx.content, slug)
    sections = ctx.prices.get(slug, [])
    page = _service_page(ctx, slug, svc, _service_nodes(ctx, slug, svc, cat, sections))
    return ctx.render("service.html.j2", site=ctx.site, page=page, svc=svc, slug=slug,
                      category=cat, sections=price_view(sections, ctx.locale),
                      services=ctx.content["services"])


def _first_card_image(ctx, cat):
    """Адрес картинки первой карточки услуги раздела — самого крупного её варианта,
    того же файла, что стоит в `src` карточки. Обложки раздела на его странице нет:
    разметка называет картинкой страницы то, что на ней видно. None — у карточки
    картинки нет."""
    services = ctx.content["services"]
    first = next((services[slug] for slug in cat["services"] if slug in services), None)
    if not first or not first.get("hero_image"):
        return None
    return ctx.site["base_url"] + f"/assets/img/{images.related_stem(first['hero_image'])}.webp"


def _category_nodes(ctx, cat):
    url = ctx.url(cat["page_id"])
    services = ctx.content["services"]
    nodes = [
        _webpage_node(ctx, cat["page_id"], cat, _first_card_image(ctx, cat),
                      schema.ITEMLIST_ID),
        schema.breadcrumb_node([{"name": ctx.t("nav.home"), "url": ctx.url(HOME)},
                                {"name": cat["title"], "url": url}], url),
        schema.item_list_node(cat["title"], [
            {"name": services[slug]["title"], "url": ctx.url(slug), "service": True}
            for slug in cat["services"]], url)]
    if cat.get("faq"):
        nodes.append(schema.faq_node(cat["faq"], url))
    return nodes


def _category_page(ctx, cat):
    return {"id": cat["page_id"], "url": cat["url"], "seo_title": cat["seo_title"],
            "seo_desc": cat["seo_desc"],
            "og_title": cat.get("og_title") or og_title(cat, ctx.site, ctx.locale),
            "schema_json": ctx.schema(_category_nodes(ctx, cat)),
            "og_image": og_image_path(ctx, cat["slug"]),
            "og_image_alt": cat.get("image_alt") or ctx.t(
                "og.image_alt", title=cat["title"], brand=ctx.site["brand_full"])}


def build_category(ctx, cat):
    return ctx.render("category.html.j2", site=ctx.site, page=_category_page(ctx, cat),
                      cat=cat, services=ctx.content["services"],
                      categories=ctx.content["categories"])


def _shop_nodes(ctx, shop, items):
    """Витрина — единственная страница сайта, где предлагают не услугу, а вещь."""
    url = ctx.url(SHOP)
    business = ctx.site["business"]
    return [
        _webpage_node(ctx, SHOP, shop, items[0]["image_url"], schema.PRODUCTS_ID),
        schema.breadcrumb_node([{"name": ctx.t("nav.home"), "url": ctx.url(HOME)},
                                {"name": ctx.t("nav.shop_title"), "url": url}], url),
        schema.product_list_node(shop["h1"], items, business.get("currency"),
                                 ctx.provider_ref(), url, region=business["address"]["country"]),
        schema.faq_node(shop["faq"], url)]


def _shop_page(ctx, shop, items):
    shop_og = og_image_path(ctx, SHOP)
    return {"id": SHOP, "url": ctx.path(SHOP), "seo_title": shop["seo_title"],
            "seo_desc": shop["seo_desc"], "og_title": og_title(shop, ctx.site, ctx.locale),
            "schema_json": ctx.schema(_shop_nodes(ctx, shop, items)),
            "og_image": shop_og,
            # Подпись только к своей карточке: без неё в разметку уходит общая
            # обложка, и описывать её должен её собственный alt из site.yml.
            "og_image_alt": ctx.t("og.image_alt", title=shop["h1"],
                                  brand=ctx.site["brand_full"]) if shop_og else None}


def build_shop(ctx):
    shop = ctx.products["page"]
    items = product_items(ctx.products, ctx.site["base_url"])
    services = ctx.content["services"]
    return ctx.render("products.html.j2", site=ctx.site, page=_shop_page(ctx, shop, items),
                      page_data=shop, brands=ctx.products["brands"],
                      services=[{"slug": slug, "title": services[slug]["title"]}
                                for slug in shop["services"]])


def _noindex_page(ctx, page_id, key_prefix):
    """Служебная страница: закрыта от индексации, разметка — только общий граф бизнеса.
    seo_desc нужен для превью ссылки в мессенджере."""
    return {"id": page_id, "url": ctx.path(page_id),
            "seo_title": ctx.t(f"{key_prefix}.seo_title", brand=ctx.site["brand"]),
            "seo_desc": ctx.t(f"{key_prefix}.seo_desc", brand=ctx.site["brand_full"]),
            "schema_json": ctx.schema(), "noindex": True}


def build_privacy(ctx):
    page = _noindex_page(ctx, PRIVACY, "privacy")
    return ctx.render("privacy.html.j2", site=ctx.site, page=page)


def build_not_found(ctx):
    page = _noindex_page(ctx, NOT_FOUND, "not_found")
    return ctx.render("404.html.j2", site=ctx.site, page=page)


def build_all(ctx):
    """Все страницы языка в порядке сборки: главная, услуги, разделы со своей страницей,
    витрина — индексируемые; политика и 404 — служебные."""
    pages = [BuiltPage(HOME, build_home(ctx), True)]
    pages += [BuiltPage(slug, build_service(ctx, slug), True) for slug in ctx.content["services"]]
    pages += [BuiltPage(cat["page_id"], build_category(ctx, cat), True)
              for cat in ctx.content["categories"] if cat["is_page"]]
    pages.append(BuiltPage(SHOP, build_shop(ctx), True))
    pages.append(BuiltPage(PRIVACY, build_privacy(ctx), False))
    pages.append(BuiltPage(NOT_FOUND, build_not_found(ctx), False))
    return pages
