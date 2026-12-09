"""Таксономия: разделы, связанные услуги и меню строятся из одного content.yml."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import taxonomy
from locales import load_locale
from routes import Routes

RU = load_locale("ru")


def make_content():
    return {
        "categories": [
            {"slug": "volosy", "title": "Волосы", "nav_label": "Волосы и уход",
             "services": ["uhod-za-volosami", "biozavivka-volos"]},
            {"slug": "kosmetologiya", "title": "Косметология",
             "services": ["uhodovaya-kosmetologiya"]},
        ],
        "services": {
            "uhod-za-volosami": {"title": "Уход за волосами", "related": ["biozavivka-volos"]},
            "biozavivka-volos": {"title": "Биозавивка"},
            "uhodovaya-kosmetologiya": {"title": "Уходовая косметология"},
        },
    }


def enriched_with_routes():
    content = make_content()
    routes = Routes([RU], taxonomy.page_ids(content), "https://th.neva.beauty", "ru")
    taxonomy.enrich_categories(content, routes, RU)
    return content, routes


def test_page_ids_skip_single_service_category():
    assert sorted(taxonomy.page_ids(make_content())) == [
        "biozavivka-volos", "uhod-za-volosami", "uhodovaya-kosmetologiya", "volosy"]


def test_single_service_category_links_to_service():
    single = enriched_with_routes()[0]["categories"][1]
    assert single["is_page"] is False
    assert single["page_id"] == "uhodovaya-kosmetologiya"
    assert single["url"] == "/uhodovaya-kosmetologiya/"
    assert single["href"] == "/uhodovaya-kosmetologiya/"


def test_multi_service_category_is_a_page():
    page = enriched_with_routes()[0]["categories"][0]
    assert page["is_page"] is True
    assert (page["page_id"], page["url"]) == ("volosy", "/volosy/")


def test_service_gets_category_title():
    services = enriched_with_routes()[0]["services"]
    assert services["biozavivka-volos"]["category"] == "Волосы"


def test_related_count_is_three():
    content = make_content()
    taxonomy.fill_related(content)
    related = content["services"]["uhod-za-volosami"]["related"]
    assert related == ["biozavivka-volos", "uhodovaya-kosmetologiya"]
    content["services"].update({"a": {"title": "A"}, "b": {"title": "B"}})
    content["categories"][1]["services"] += ["a", "b"]
    taxonomy.fill_related(content)
    assert all(len(svc["related"]) == taxonomy.RELATED_COUNT == 3
               for svc in content["services"].values())


def test_fill_related_drops_self_link_and_unknown_service():
    content = make_content()
    content["services"]["uhod-za-volosami"]["related"] = [
        "uhod-za-volosami", "net-takoy-uslugi", "biozavivka-volos"]
    taxonomy.fill_related(content)
    assert content["services"]["uhod-za-volosami"]["related"] == [
        "biozavivka-volos", "uhodovaya-kosmetologiya"]


def test_fill_related_counts_a_repeated_curated_item_once():
    content = make_content()
    content["services"]["uhod-za-volosami"]["related"] = ["biozavivka-volos", "biozavivka-volos"]
    taxonomy.fill_related(content)
    assert content["services"]["uhod-za-volosami"]["related"] == [
        "biozavivka-volos", "uhodovaya-kosmetologiya"]


def test_nav_has_shop_second():
    nav = taxonomy.build_nav(*enriched_with_routes(), RU)
    assert [item["label"] for item in nav] == [
        "Главная", "Косметика", "Волосы и уход", "Косметология"]
    assert nav[0]["is_home"] and not nav[0]["is_shop"]
    assert nav[1]["is_shop"] and not nav[1]["is_home"]
    assert nav[1]["href"] == "/kosmetika/"
    assert nav[1]["title"] == "Косметика для дома"


def test_nav_category_children_carry_href():
    nav = taxonomy.build_nav(*enriched_with_routes(), RU)
    assert nav[2]["href"] == "/volosy/"
    assert nav[2]["children"] == [
        {"label": "Уход за волосами", "href": "/uhod-za-volosami/"},
        {"label": "Биозавивка", "href": "/biozavivka-volos/"}]
    assert "children" not in nav[3]


def test_nav_category_items_are_neither_home_nor_shop():
    nav = taxonomy.build_nav(*enriched_with_routes(), RU)
    assert not any(item["is_home"] or item["is_shop"] for item in nav[2:])
