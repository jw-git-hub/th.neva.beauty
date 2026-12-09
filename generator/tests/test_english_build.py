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
import taxonomy
from locales import load_locale
from price_display import item_price_label
from routes import HOME, NOT_FOUND, PRIVACY, SHOP
from test_build import contents, make_config
from tests.pseudo_translation import PREFIX, copy_locales, write_pseudo_locale

ENGLISH = "en"
CYRILLIC_RE = re.compile("[А-Яа-яЁё]")
SCRIPT_RE = re.compile(r"<script\b.*?</script>", re.S)
NBSP = "\xa0"
BASE_URL = "https://th.neva.beauty"
SERVICE_WITH_PROMO = "smas-lifting"
SERVICE_WITH_WORD_PRICES = "elektroepilyaciya"
SERVICE_WITH_OPEN_PRICES = "tokio-inkarami"
OPEN_ENDED_ITEM = "Короткие волосы"
LD_JSON = "application/ld+json"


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


def indexable_ids(data):
    return [HOME, SHOP, *taxonomy.page_ids(data.content)]


def read_page(site, locale, page_id):
    return (site.out / site.routes.out_file(locale, page_id)).read_text(encoding="utf-8")


def soup_of(site, locale, page_id):
    return BeautifulSoup(read_page(site, locale, page_id), "html.parser")


def test_every_page_exists_under_en(site):
    missing = [page_id for page_id in page_ids(site.data)
               if not (site.out / site.routes.out_file(site.english, page_id)).exists()]
    assert missing == []
    assert (site.out / ENGLISH / "index.html").exists()


def test_pages_carry_the_language_codes(site):
    html = soup_of(site, site.english, HOME)
    assert html.html["lang"] == "en"
    assert html.find("meta", property="og:locale")["content"] == "en_GB"


def internal_links(soup):
    return [link["href"] for link in soup.find_all("a", href=True)
            if link["href"].startswith("/") and not link["href"].startswith("//")]


def test_links_of_en_pages_stay_in_en(site):
    for page_id in page_ids(site.data):
        for href in internal_links(soup_of(site, site.english, page_id)):
            assert href == f"/{ENGLISH}/" or href.startswith(f"/{ENGLISH}/"), (page_id, href)


def test_russian_pages_do_not_link_into_en(site):
    for page_id in page_ids(site.data):
        for href in internal_links(soup_of(site, site.locales[0], page_id)):
            assert not href.startswith(f"/{ENGLISH}/"), (page_id, href)


def alternates_of(soup):
    return {link["hreflang"]: link["href"]
            for link in soup.find_all("link", rel="alternate", hreflang=True)}


def test_hreflang_is_reciprocal(site):
    russian, english = site.locales
    for page_id in indexable_ids(site.data):
        from_ru = alternates_of(soup_of(site, russian, page_id))
        from_en = alternates_of(soup_of(site, english, page_id))
        assert from_ru == from_en, page_id
        assert from_ru["ru"] == site.routes.url(russian, page_id)
        assert from_ru["en"] == site.routes.url(english, page_id)
        assert page_canonical(soup_of(site, english, page_id)) == from_en["en"]


def page_canonical(soup):
    return soup.find("link", rel="canonical")["href"]


def test_manifest_of_en_starts_on_the_english_home_with_the_english_tagline(site):
    manifest = json.loads((site.out / ENGLISH / "site.webmanifest").read_text(encoding="utf-8"))
    assert manifest["start_url"] == f"/{ENGLISH}/"
    assert manifest["name"] == f"{site.data.site['brand']} — " + site.english.site["tagline"]
    assert manifest["name"].split(" — ", 1)[1].startswith(PREFIX)


def test_manifest_of_ru_keeps_the_russian_tagline(site):
    manifest = json.loads((site.out / "site.webmanifest").read_text(encoding="utf-8"))
    assert manifest["name"].endswith(site.data.site["tagline"])


def english_llms_block(site):
    text = (site.out / "llms.txt").read_text(encoding="utf-8")
    return text[text.index(f"{PREFIX}# "):]


def test_llms_addresses_of_the_english_block_are_under_en(site):
    block = english_llms_block(site)
    addresses = re.findall(re.escape(BASE_URL) + r"[^)\s]*", block)
    assert addresses
    assert all(address.startswith(f"{BASE_URL}/{ENGLISH}/") for address in addresses), addresses
    for page_id in (HOME, SHOP, "massazh", "volosy"):
        assert site.routes.url(site.english, page_id) in addresses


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
    assert cells[0] == "from 4000 ฿"
    assert not any("от" in cell for cell in cells)


def test_open_ended_price_in_the_item_label_reads_from(site):
    label = item_price_label(site.data.prices, SERVICE_WITH_OPEN_PRICES, OPEN_ENDED_ITEM,
                             "฿", site.english)
    assert label == f"from{NBSP}4000{NBSP}฿"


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


def test_word_price_translation_without_slash_keeps_the_english_llms_spans(natural):
    text = (natural.out / "llms.txt").read_text(encoding="utf-8")
    english_block = text[text.index(f"{PREFIX}# "):]
    for page_id in (SERVICE_WITH_WORD_PRICES, "massazh"):
        ru = service_llms_line(text, natural.routes.url(natural.locales[0], page_id))
        en = service_llms_line(english_block, natural.routes.url(natural.english, page_id))
        assert re.search(r"\d[\d\xa0 –]*\xa0?฿", ru).group(0) == re.search(
            r"\d[\d\xa0 –]*\xa0?฿", en).group(0)


def test_word_price_cell_shows_the_translated_text(natural):
    cells = price_cells(natural, SERVICE_WITH_WORD_PRICES)
    assert "35 ฿ per minute" in cells and "free" in cells


def test_promo_row_wears_the_english_badge(site):
    soup = soup_of(site, site.english, SERVICE_WITH_PROMO)
    badges = [badge.get_text() for badge in soup.select(".pricelist__badge")]
    assert badges and all(badge == site.english.t("price.promo") for badge in badges)


def cyrillic_outside_scripts(html):
    """Русские буквы в разметке страницы — и в тексте, и в атрибутах, — кроме тел <script>:
    русские комментарии встроенных скриптов уйдут на этапе 8 (шлюз B)."""
    return sorted(set(CYRILLIC_RE.findall(SCRIPT_RE.sub("", html))))


def test_no_cyrillic_outside_scripts_on_english_pages(site):
    leaks = {page_id: cyrillic_outside_scripts(read_page(site, site.english, page_id))
             for page_id in page_ids(site.data)}
    assert {page_id: letters for page_id, letters in leaks.items() if letters} == {}


def test_no_cyrillic_in_the_english_files_of_the_site(site):
    manifest = (site.out / ENGLISH / "site.webmanifest").read_text(encoding="utf-8")
    assert not CYRILLIC_RE.search(manifest)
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
