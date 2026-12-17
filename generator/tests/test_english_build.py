"""Сборка двух языков — русского и псевдоанглийского — в tmp_path.

Псевдоанглийский (tests/pseudo_translation.py) даёт полную накладку той же формы, что
настоящий перевод, и проверяет каркас: страницы языка на месте, ссылки не уходят из
/en/, hreflang взаимен, манифест, llms.txt и разметка языка собраны из его данных.
Настоящего английского текста в репозитории нет.
"""
import copy
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build
import check_i18n
import taxonomy
from llms import build_llms, language_blocks
from locales import load_locale
from price_display import item_price_label
from routes import HOME, NOT_FOUND, PRIVACY, SHOP
from test_build import contents, make_config
from test_llms import prepared_published_data
from tests.pseudo_translation import PREFIX, SLUGGED_PAGES, copy_locales, write_pseudo_locale

ENGLISH = "en"
CYRILLIC_RE = re.compile("[А-Яа-яЁё]")
NBSP = "\xa0"
BASE_URL = "https://th.neva.beauty"
SERVICE_WITH_PROMO = "smas-lifting"
SERVICE_WITH_WORD_PRICES = "elektroepilyaciya"
SERVICE_WITH_OPEN_PRICES = "tokio-inkarami"
OPEN_ENDED_ITEM = "Короткие волосы"
LD_JSON = "application/ld+json"
SERVICE_ID = "#service"
PRODUCTS_ID = "#products"
SERVICE_PAGE = "massazh"  # услуга со своим слагом в английском: адрес собран из слага, а не из id
LOC_RE = re.compile(r"<loc>(.*?)</loc>")
PUBLISHED_SITEMAP = Path(__file__).resolve().parents[2] / "th.neva.beauty" / "sitemap.xml"


def build_both(tmp_path, name="site"):
    data = build.load()
    directory = write_pseudo_locale(copy_locales(tmp_path), data)
    cfg = make_config(tmp_path, name, locale_codes=("ru", ENGLISH), locales_dir=directory)
    build.build_site(cfg)
    locales = [load_locale(code, directory) for code in cfg.locale_codes]
    routes = build.make_routes(cfg, data, locales)
    return SimpleNamespace(cfg=cfg, data=data, locales=locales, routes=routes,
                           out=cfg.out_dir, english=locales[1])


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    return build_both(tmp_path_factory.mktemp("english"))


def page_ids(data):
    return [HOME, SHOP, PRIVACY, NOT_FOUND, *taxonomy.page_ids(data.content)]


def read_page(site, locale, page_id):
    return (site.out / site.routes.out_file(locale, page_id)).read_text(encoding="utf-8")


def soup_of(site, locale, page_id):
    return BeautifulSoup(read_page(site, locale, page_id), "html.parser")


def image_retry_script(html):
    start = html.index("var DELAYS")
    return html[start:html.index("</script>", start)]


def test_image_retry_script_has_no_line_comments_on_pages_of_both_languages(site):
    for locale in site.locales:
        for page_id in page_ids(site.data):
            assert "//" not in image_retry_script(read_page(site, locale, page_id)), (locale.code, page_id)


def test_pages_carry_the_language_codes(site):
    html = soup_of(site, site.english, HOME)
    assert html.html["lang"] == "en"
    assert html.find("meta", property="og:locale")["content"] == "en_GB"


def internal_links(soup):
    return [link["href"] for link in soup.find_all("a", href=True)
            if link["href"].startswith("/") and not link["href"].startswith("//")]


def test_russian_pages_link_into_en_only_through_the_language_switch(site):
    for page_id in page_ids(site.data):
        links = [link for link in soup_of(site, site.locales[0], page_id).find_all("a", href=True)
                 if link["href"].startswith(f"/{ENGLISH}/")]
        assert links, page_id
        assert all(link.get("hreflang") == ENGLISH for link in links), page_id


def test_manifest_of_en_starts_on_the_english_home_with_the_english_tagline(site):
    manifest = json.loads((site.out / ENGLISH / "site.webmanifest").read_text(encoding="utf-8"))
    assert manifest["start_url"] == f"/{ENGLISH}/"
    assert manifest["name"] == f"{site.data.site['brand']} — " + site.english.site["tagline"]
    assert manifest["name"].split(" — ", 1)[1].startswith(PREFIX)


def test_manifest_of_ru_keeps_the_russian_tagline(site):
    manifest = json.loads((site.out / "site.webmanifest").read_text(encoding="utf-8"))
    assert manifest["name"].endswith(site.data.site["tagline"])


def manifest_link(site, locale):
    return soup_of(site, locale, HOME).find("link", rel="manifest")["href"]


def test_each_language_links_its_own_manifest(site):
    """У английской главной свой манифест (/en/site.webmanifest), у русской — корневой."""
    assert manifest_link(site, site.english) == f"/{ENGLISH}/site.webmanifest"
    assert manifest_link(site, site.locales[0]) == "/site.webmanifest"


def english_llms_block(site):
    text = (site.out / "llms.txt").read_text(encoding="utf-8")
    return language_blocks(text, site.data.site, site.locales)[ENGLISH]


def test_llms_addresses_of_the_english_block_are_under_en(site):
    block = english_llms_block(site)
    addresses = re.findall(re.escape(BASE_URL) + r"[^)\s]*", block)
    assert addresses
    assert all(address.startswith(f"{BASE_URL}/{ENGLISH}/") for address in addresses), addresses
    for page_id in (HOME, SHOP, "massazh", "volosy"):
        assert site.routes.url(site.english, page_id) in addresses


def test_pseudo_english_walks_both_ways_through_the_slugs(site):
    """Раздел, услуга и витрина — со слагом «en-<id>», остальные — слаг = id."""
    for page_id in SLUGGED_PAGES:
        assert site.routes.path(site.english, page_id) == f"/{ENGLISH}/{ENGLISH}-{page_id}/"
        assert (site.out / site.routes.out_file(site.english, page_id)).exists()
    assert site.routes.path(site.english, SERVICE_WITH_PROMO) == f"/{ENGLISH}/{SERVICE_WITH_PROMO}/"


def test_llms_of_the_russian_block_has_no_english_addresses(site):
    text = (site.out / "llms.txt").read_text(encoding="utf-8")
    assert f"{BASE_URL}/{ENGLISH}/" not in text[:text.index(f"{PREFIX}# ")]


def graph_of(site, locale, page_id):
    html = read_page(site, locale, page_id)
    script = re.search(rf'<script type="{re.escape(LD_JSON)}">(.*?)</script>', html, re.S)
    return json.loads(script.group(1))["@graph"]


def product_nodes(graph):
    nodes = []
    for node in graph:
        nodes += [node] if node.get("@type") == "Product" else []
        for element in node.get("itemListElement", []):
            item = element.get("item")
            nodes += [item] if isinstance(item, dict) and item.get("@type") == "Product" else []
    return nodes


def test_google_category_of_a_product_equals_the_russian_one(site):
    russian = product_nodes(graph_of(site, site.locales[0], SHOP))
    english = product_nodes(graph_of(site, site.english, SHOP))
    assert russian and len(russian) == len(english)
    assert [node["category"]["codeValue"] for node in english] == [
        node["category"]["codeValue"] for node in russian]
    assert english[0]["category"]["name"].startswith(PREFIX)


def price_cells(site, page_id):
    soup = soup_of(site, site.english, page_id)
    return [cell.get_text().replace(NBSP, " ") for cell in soup.select(".pricelist__price")]


def test_open_ended_price_reads_from_in_the_cell_and_never_ot(site):
    cells = price_cells(site, SERVICE_WITH_OPEN_PRICES)
    assert cells[0] == "from ฿4,000"
    assert not any("от" in cell for cell in cells)


def test_open_ended_price_in_the_item_label_reads_from(site):
    prices = site.data.prices
    label = item_price_label(prices, prices, SERVICE_WITH_OPEN_PRICES, OPEN_ENDED_ITEM, site.english)
    assert label == f"from{NBSP}฿4,000"


def test_open_ended_price_in_json_ld_stays_a_minimum(site):
    graph = graph_of(site, site.english, SERVICE_WITH_OPEN_PRICES)
    specifications = [node["priceSpecification"] for node in find_offers(graph)]
    assert {"@type": "PriceSpecification", "priceCurrency": "THB", "minPrice": 4000} in specifications


def find_offers(node):
    if isinstance(node, dict):
        found = [node] if node.get("@type") == "Offer" else []
        return found + [offer for value in node.values() for offer in find_offers(value)]
    if isinstance(node, list):
        return [offer for value in node for offer in find_offers(value)]
    return []


def test_word_prices_come_from_the_dictionary(site):
    cells = price_cells(site, SERVICE_WITH_WORD_PRICES)
    assert f"{PREFIX}35 ฿/minuta" in cells
    assert f"{PREFIX}besplatno" in cells


def test_popular_cards_show_the_position_names_of_the_english_price_list(site):
    soup = soup_of(site, site.english, HOME)
    names = [name.get_text() for name in soup.select(".popular-card__name")]
    assert len(names) == len(site.data.content["home"]["popular"])
    assert all(name.startswith(PREFIX) and not CYRILLIC_RE.search(name) for name in names)


def test_popular_cards_of_the_russian_site_keep_the_russian_names(site):
    soup = soup_of(site, site.locales[0], HOME)
    assert [name.get_text() for name in soup.select(".popular-card__name")] == [
        item["name"] for item in site.data.content["home"]["popular"]]


def build_with_natural_word_prices(tmp_path):
    """Английский со словарём, где «35 ฿/минута» переведено без «/»: «35 ฿ per minute»."""
    data = build.load()
    directory = write_pseudo_locale(copy_locales(tmp_path), data)
    catalog_path = directory / ENGLISH / "prices.yml"
    catalog = yaml.safe_load(catalog_path.read_text(encoding="utf-8"))
    catalog["prices"] = {"{0} ฿/минута": "{0} ฿ per minute", "бесплатно": "free"}
    catalog_path.write_text(yaml.safe_dump(catalog, allow_unicode=True), encoding="utf-8")
    cfg = make_config(tmp_path, locale_codes=("ru", ENGLISH), locales_dir=directory)
    build.build_site(cfg)
    locales = [load_locale(code, directory) for code in cfg.locale_codes]
    return SimpleNamespace(cfg=cfg, data=data, locales=locales, out=cfg.out_dir,
                           routes=build.make_routes(cfg, data, locales), english=locales[1])


def aggregate_offer(graph):
    return next(node["offers"] for node in graph if "offers" in node
                and node["offers"].get("@type") == "AggregateOffer")


def service_llms_line(text, address):
    return next(line.split(" — ", 1)[1] for line in text.splitlines() if f"]({address})" in line)


@pytest.fixture(scope="module")
def natural(tmp_path_factory):
    return build_with_natural_word_prices(tmp_path_factory.mktemp("natural"))


def test_word_price_translation_without_slash_keeps_the_english_offers(natural):
    russian, english = natural.locales
    graph_ru = graph_of(natural, russian, SERVICE_WITH_WORD_PRICES)
    graph_en = graph_of(natural, english, SERVICE_WITH_WORD_PRICES)
    assert aggregate_offer(graph_en) == aggregate_offer(graph_ru)
    assert aggregate_offer(graph_en)["lowPrice"] == 300


SPAN_RE = re.compile(r"฿\d[\d,\xa0 –฿]*\d|\d[\d\xa0 –]*\xa0?฿")
MONEY_NOISE_RE = re.compile(r"[฿,\xa0 ]")


def span_numbers(line):
    """Числа первого диапазона цен строки llms.txt без знака валюты и разрядов: «300–700»
    и у «300–700 ฿», и у «฿300–฿700»."""
    return MONEY_NOISE_RE.sub("", SPAN_RE.search(line).group(0))


def test_word_price_translation_without_slash_keeps_the_english_llms_spans(natural):
    text = (natural.out / "llms.txt").read_text(encoding="utf-8")
    english_block = text[text.index(f"{PREFIX}# "):]
    for page_id in (SERVICE_WITH_WORD_PRICES, "massazh"):
        ru = service_llms_line(text, natural.routes.url(natural.locales[0], page_id))
        en = service_llms_line(english_block, natural.routes.url(natural.english, page_id))
        assert span_numbers(ru) == span_numbers(en)


def test_word_price_cell_shows_the_translated_text(natural):
    cells = price_cells(natural, SERVICE_WITH_WORD_PRICES)
    assert "35 ฿ per minute" in cells and "free" in cells


def test_promo_row_wears_the_english_badge(site):
    soup = soup_of(site, site.english, SERVICE_WITH_PROMO)
    badges = [badge.get_text() for badge in soup.select(".pricelist__badge")]
    assert badges and all(badge == site.english.t("price.promo") for badge in badges)


def test_english_build_passes_the_language_checks(site):
    """Пары страниц, hreflang, ссылки внутри /en/, кириллица, sitemap — проверки CI."""
    setup = check_i18n.make_setup(site.data.site, site.data.content, site.locales, site.out)
    assert check_i18n.check_site(setup).errors == []


def test_no_cyrillic_in_the_english_block_of_llms(site):
    """Английский блок llms.txt — не страница, но check_i18n читает и его (llms_errors)."""
    assert not CYRILLIC_RE.search(english_llms_block(site))


def test_two_builds_of_the_same_data_are_identical(site, tmp_path):
    again = build_both(tmp_path, "again")
    assert contents(again.out) == contents(site.out)


def test_build_keeps_loaded_data_with_the_english_locale(site):
    data = build.load()
    before = copy.deepcopy(tuple(data))
    for locale in site.locales:
        build.build_locale(site.cfg, locale, data, site.routes)
    assert tuple(data) == before


def node_of(graph, node_type):
    return next(node for node in graph if node.get("@type") == node_type)


def indexable_page_ids(site):
    return [page_id for page_id in page_ids(site.data) if page_id not in (PRIVACY, NOT_FOUND)]


def test_website_names_both_languages(site):
    """WebSite — на каждой странице обоих языков; WebPage — только на индексируемых
    (у политики и 404 его нет: pages._noindex_page)."""
    for locale in site.locales:
        for page_id in page_ids(site.data):
            graph = graph_of(site, locale, page_id)
            assert node_of(graph, "WebSite")["inLanguage"] == [loc.html_lang for loc in site.locales], page_id
        for page_id in indexable_page_ids(site):
            assert node_of(graph_of(site, locale, page_id), "WebPage")["inLanguage"] == locale.html_lang, page_id
    assert indexable_page_ids(site)


def shared_business_ids(site, locale):
    graph = graph_of(site, locale, HOME)
    return {node_type: node_of(graph, node_type)["@id"]
            for node_type in ("Organization", "BeautySalon", "WebSite")}


def service_titles(site, locale):
    prepared = build.prepare_locale_data(site.data, locale, site.routes, site.cfg.locales_dir)
    return {slug: service["title"] for slug, service in prepared.content["services"].items()}


def test_business_nodes_are_shared_and_page_nodes_are_own(site):
    russian, english = site.locales
    assert shared_business_ids(site, russian) == shared_business_ids(site, english)
    for locale in site.locales:
        service = node_of(graph_of(site, locale, SERVICE_PAGE), "Service")
        assert service["@id"] == site.routes.url(locale, SERVICE_PAGE) + SERVICE_ID
        assert service["name"] == service_titles(site, locale)[SERVICE_PAGE]
    assert service_titles(site, english)[SERVICE_PAGE] != service_titles(site, russian)[SERVICE_PAGE]
    assert site.routes.url(english, SERVICE_PAGE).startswith(f"{BASE_URL}/{ENGLISH}/")


def shop_products(site, locale):
    return product_nodes(graph_of(site, locale, SHOP))


def test_english_shop_markup_is_its_own(site):
    russian, english = site.locales
    shop_url = site.routes.url(english, SHOP)
    assert node_of(graph_of(site, english, SHOP), "ItemList")["@id"] == shop_url + PRODUCTS_ID
    products = shop_products(site, english)
    assert products and all(node["offers"]["url"].startswith(shop_url + "#") for node in products)
    assert [node["offers"]["price"] for node in products] == [
        node["offers"]["price"] for node in shop_products(site, russian)]
    assert all(en["description"] != ru["description"]
               for en, ru in zip(products, shop_products(site, russian)))
    for locale in site.locales:
        assert not any("@id" in node for node in shop_products(site, locale))


def sitemap_locations(path):
    return LOC_RE.findall(path.read_text(encoding="utf-8"))


def test_sitemap_lists_both_languages(site):
    """Сначала русские адреса в порядке опубликованного sitemap, затем английские
    индексируемые страницы. Английские адреса опубликованного файла не берутся: после
    запуска в нём слаги настоящего перевода, а не псевдоанглийского."""
    russian, english = site.locales
    published = [url for url in sitemap_locations(PUBLISHED_SITEMAP)
                 if not url.startswith(f"{BASE_URL}/{ENGLISH}/")]
    locations = sitemap_locations(site.out / "sitemap.xml")
    assert locations[:len(published)] == published
    assert sorted(locations[len(published):]) == sorted(
        site.routes.url(english, page_id) for page_id in indexable_page_ids(site))
    assert len(set(locations)) == len(locations) == 2 * len(indexable_page_ids(site))


def test_llms_of_two_languages_starts_with_the_russian_block(site):
    """Русский блок двуязычного llms.txt — тот же, что у одноязычной сборки на настоящих данных."""
    block = build_llms(*prepared_published_data())
    assert (site.out / "llms.txt").read_bytes().startswith((block + "\n").encode("utf-8"))


# ── hreflang и x-default двуязычной сборки ───────────────────────────────────

HREFLANG_SELECTOR = "link[rel=alternate][hreflang]"


def hreflang_addresses(soup):
    return {link["hreflang"]: link["href"] for link in soup.select(HREFLANG_SELECTOR)}


def test_x_default_of_every_indexable_page_is_the_english_address(site):
    russian, english = site.locales
    for page_id in indexable_page_ids(site):
        for locale in site.locales:
            assert hreflang_addresses(soup_of(site, locale, page_id)) == {
                "ru": site.routes.url(russian, page_id),
                "en": site.routes.url(english, page_id),
                "x-default": site.routes.url(english, page_id)}, (locale.code, page_id)


def test_closed_pages_of_both_languages_have_no_hreflang(site):
    for page_id in (PRIVACY, NOT_FOUND):
        for locale in site.locales:
            assert not soup_of(site, locale, page_id).select(HREFLANG_SELECTOR), (locale.code, page_id)


def alternate_og_locales(soup):
    return [meta["content"] for meta in soup.find_all("meta", property="og:locale:alternate")]


def test_every_page_names_the_other_language_as_og_locale_alternate(site):
    """Ровно один og:locale:alternate — og_locale второго языка; политика и 404 включительно."""
    russian, english = site.locales
    for page_id in page_ids(site.data):
        assert alternate_og_locales(soup_of(site, russian, page_id)) == [english.og_locale], page_id
        assert alternate_og_locales(soup_of(site, english, page_id)) == [russian.og_locale], page_id
    assert (russian.og_locale, english.og_locale) == ("ru_RU", "en_GB")


def test_single_language_build_has_no_og_locale_alternate(tmp_path):
    cfg = make_config(tmp_path, "single", locale_codes=("ru",))
    build.build_site(cfg)
    for page in cfg.out_dir.rglob("*.html"):
        assert "og:locale:alternate" not in page.read_text(encoding="utf-8"), page.name
