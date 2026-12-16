"""Автотест пар «русская — английская строка»: числа, подстановки, ссылки, теги, термины,
исключения и сбор пар из данных.

Образец — test_translation_pairs vn.neva.beauty (там unittest). Глоссарий здесь — маленький
файл во временном каталоге: настоящего glossary.yml английского в репозитории нет.
"""
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pair_exceptions
import pair_terms
import translation_pairs as tp
from locales import LOCALES_DIR

REAL_LOCALES = LOCALES_DIR  # настоящие файлы языка: проверки ниже идут, когда перевод установлен
MIN_REQUIRED_TERMS = 60  # как у vn; в глоссарии th 62 обязательных термина
NBSP = " "
NARROW_NBSP = " "
THIN = " "
GLOSSARY = {"terms": [
    {"ru": "Консультация", "required": "consultation"},
    {"ru": "Осмотр", "required": "assessment"},
    {"ru": "LPG-массаж", "required": "LPG"},
    {"ru": "Противопоказания", "required": "contraindication"},
    {"ru": "Целлюлит", "required": "cellulite"},
    {"ru": "Лёгкое покалывание", "required": "tingling"},
    {"ru": "RF", "required": "RF"},
    {"ru": "Рубцы", "required": "scar"},
    {"ru": "Безболезненно", "required": "painless"},
    {"ru": "Лимфодренаж", "required": "lymphatic drainage"},
    {"ru": "Вьетнам", "required": "Vietnam", "ru_match": "вьетнам(?!ск)"},
]}


@pytest.fixture(scope="module")
def terms(tmp_path_factory):
    directory = tmp_path_factory.mktemp("locales")
    (directory / "en").mkdir()
    (directory / "en" / pair_terms.GLOSSARY_FILE).write_text(
        yaml.safe_dump(GLOSSARY, allow_unicode=True), encoding="utf-8")
    return pair_terms.load_terms("en", directory)


def page(path, ru, en):
    return tp.Pair(path, ru, en, tp._page_checks(path))


def exception(path, check, reason="намеренно", **extra):
    return {"path": path, "check": check, "reason": reason, **extra}


def numbers_only(ru, en, path="x"):
    return tp.Pair(path, ru, en, (tp.CHECK_NUMBERS,))


def test_lost_number_is_named(terms):
    pair = tp.Pair("x", "6 сеансов за 8 недель", "6 sessions", tp.CHECKS_OF_SITE)
    assert tp.pair_problems([pair], terms, []) == ["x: числа: в русском [6, 8], в переводе [6]"]


def test_reordered_numbers_pass(terms):
    pair = tp.Pair("x", "6 сеансов за 8 недель", "within 8 weeks, 6 sessions", tp.CHECKS_OF_SITE)
    assert tp.pair_problems([pair], terms, []) == []


def test_decimal_comma_equals_point(terms):
    assert tp.pair_problems([numbers_only("1,5 часа", "1.5 hours")], terms, []) == []
    assert tp.pair_problems([numbers_only("0,5 мл", "0.5 ml")], terms, []) == []


@pytest.mark.parametrize("separator", [" ", NBSP, NARROW_NBSP, THIN])
def test_russian_thousand_groups_are_one_number(terms, separator):
    pair = numbers_only(f"10{separator}000 импульсов", "10,000 pulses")
    assert tp.pair_problems([pair], terms, []) == []


def test_english_groups_are_comma_separated(terms):
    assert tp.pair_problems([numbers_only("4 000 000", "4,000,000")], terms, []) == []
    assert tp.pair_problems([numbers_only("10000 импульсов", "10,000 pulses")], terms, []) == []


def test_space_is_not_a_group_separator_in_english(terms):
    problems = tp.pair_problems([numbers_only("10 000 импульсов", "10 000 pulses")], terms, [])
    assert problems == ["x: числа: в русском [10000], в переводе [000, 10]"]


def test_number_written_as_a_word_is_caught(terms):
    problems = tp.pair_problems([numbers_only("6 сеансов", "six sessions")], terms, [])
    assert problems == ["x: числа: в русском [6], в переводе []"]


def test_glued_unit_is_caught(terms):
    glued = numbers_only("Курс 500000 THB", "Course 500000THB", "prices names «Курс»")
    assert tp.pair_problems([glued], terms, []) == []
    lost = numbers_only("Курс 500 000 THB", "Course THB", "prices names «Курс»")
    assert tp.pair_problems([lost], terms, []) == [
        "prices names «Курс»: числа: в русском [500000], в переводе []"]


def test_numbers_in_href_placeholder_and_attributes_do_not_count(terms):
    ru = '<a href="/page-2/" title="3 шага">ссылка</a> {price2} и 5 дней'
    en = '<a href="/page-2/">link</a> {price2} and 5 days'
    assert tp.pair_problems([page("home.intro", ru, en)], terms, []) == []


def test_digits_inside_price_placeholder_do_not_count(terms):
    pair = numbers_only("{price:x:Лицо|Morpheus 8} и {price:y:Тату - 3x5 см} от 5 дней",
                        "{price:x:Лицо|Morpheus 8} and {price:y:Тату - 3x5 см} from 5 days")
    assert tp.pair_problems([pair], terms, []) == []
    lost = numbers_only("{price:x:Лицо|Morpheus 8} от 5 дней", "{price:x:Face} from days")
    assert tp.pair_problems([lost], terms, []) == ["x: числа: в русском [5], в переводе []"]


PRICE_PLACEHOLDER = "{price:biozavivka-volos:Длинные волосы со стрижкой|До поясницы}"


def test_identical_price_placeholder_has_no_findings(terms):
    pair = page("services.x.faq[0].a", f"Укладка — {PRICE_PLACEHOLDER}.",
                f"Styling is {PRICE_PLACEHOLDER}.")
    assert tp.pair_problems([pair], terms, []) == []


def test_lost_price_placeholder_is_a_placeholders_finding(terms):
    pair = page("services.x.faq[0].a", f"Укладка — {PRICE_PLACEHOLDER}.", "Styling is extra.")
    problems = tp.pair_problems([pair], terms, [])
    assert problems == [f"services.x.faq[0].a: плейсхолдеры: в русском [{PRICE_PLACEHOLDER}], "
                        "в переводе []"]


def test_russian_term_inside_placeholder_needs_no_english_word(terms):
    ru, en = "{price:x:Консультация|Лицо}", "{price:x:Консультация|Лицо}"
    pair = tp.Pair("a.b", ru, en, (tp.CHECK_TERMS,))
    assert tp.pair_problems([pair], terms, []) == []
    outside = tp.Pair("a.b", "Консультация {price:x:Лицо}", "Booking {price:x:Лицо}", (tp.CHECK_TERMS,))
    assert len(tp.pair_problems([outside], terms, [])) == 1


def test_lost_placeholder_is_named(terms):
    pair = tp.Pair("site tagline", "от {price}, {price}", "from {price}", tp.CHECKS_OF_SITE)
    assert tp.pair_problems([pair], terms, []) == [
        "site tagline: плейсхолдеры: в русском [{price}, {price}], в переводе [{price}]"]


def test_same_placeholders_in_other_order_pass(terms):
    pair = tp.Pair("x", "{a} и {b}", "{b} and {a}", tp.CHECKS_OF_SITE)
    assert tp.pair_problems([pair], terms, []) == []


def test_each_differing_placeholder_is_its_own_finding(terms):
    pair = tp.Pair("x", "{a} {b} {c}", "{c}", tp.CHECKS_OF_SITE)
    problems = tp.pair_problems([pair], terms, [])
    assert len(problems) == 2
    assert problems[0].endswith("— {a}") and problems[1].endswith("— {b}")


LINKS_RU = 'Запись в <a href="{whatsapp}">WhatsApp</a>, <a href="/lpg-massazh/">LPG</a>.'


def test_lost_and_extra_links_are_named(terms):
    en = 'Book via <a href="/lpg-massage/">LPG</a>, <a href="/lpg-massazh/">LPG</a>.'
    assert tp.pair_problems([page("home.faq[0].a", LINKS_RU, en)], terms, []) == [
        "home.faq[0].a: плейсхолдеры: в русском [{whatsapp}], в переводе []",
        "home.faq[0].a: ссылки: нет в переводе [{whatsapp}]; лишнее в переводе [/lpg-massage/]"]


def test_internal_links_keep_russian_identifier(terms):
    en = 'Book via <a href="{whatsapp}">WhatsApp</a>, <a href="/lpg-massazh/">LPG</a>.'
    assert tp.pair_problems([page("home.faq[0].a", LINKS_RU, en)], terms, []) == []


def test_links_in_other_order_pass(terms):
    en = '<a href="/lpg-massazh/">LPG</a> and <a href="{whatsapp}">WhatsApp</a>'
    assert tp.pair_problems([page("home.faq[0].a", LINKS_RU, en)], terms, []) == []


def test_lost_and_extra_tags_are_named(terms):
    ru = "<p>Один</p><p>Два</p><strong>важно</strong>"
    en = "<p>One</p><em>important</em>"
    assert tp.pair_problems([page("home.intro", ru, en)], terms, []) == [
        "home.intro: теги: нет в переводе [p, strong]; лишнее в переводе [em]"]


def test_same_tags_in_other_order_pass(terms):
    pair = page("home.intro", "<b>а</b> <i>б</i>", "<i>b</i> <b>a</b>")
    assert tp.pair_problems([pair], terms, []) == []


def test_plain_text_has_no_tags(terms):
    assert tp.pair_problems([page("home.title", "Заголовок", "Title")], terms, []) == []


POLICY_RU = ("<section><h1>Политика</h1><p>1. Текст <a href='https://a'>сайт</a></p>"
             "<ul><li>раз</li></ul></section>")
DISCLAIMER = ('<p>Перевод для удобства. Русская версия: '
              '<a href="https://th.neva.beauty/privacy/" hreflang="ru">здесь</a></p>')


def policy(russian, english):
    return tp.privacy_pairs((russian, english))[0]


def test_disclaimer_paragraph_is_ignored(terms):
    english = ("<section><h1>Policy</h1>" + DISCLAIMER +
               "<p>1. Text <a href='https://a'>site</a></p><ul><li>one</li></ul></section>")
    assert tp.pair_problems([policy(POLICY_RU, english)], terms, []) == []


def test_tag_order_matters_in_document(terms):
    english = ("<section><h1>Policy</h1><ul><li>one</li></ul>"
               "<p>1. Text <a href='https://a'>site</a></p></section>")
    message = tp.pair_problems([policy(POLICY_RU, english)], terms, [])[0]
    assert message.startswith("privacy: теги: порядок расходится на позиции 3 "), message
    assert "в русском <p>, в переводе <ul>" in message


def test_lost_policy_link_is_named(terms):
    english = "<section><h1>Policy</h1><p>1. Text site</p><ul><li>one</li></ul></section>"
    assert "privacy: ссылки: нет в переводе [https://a]" in tp.pair_problems(
        [policy(POLICY_RU, english)], terms, [])


def test_link_is_checked_without_disclaimer_link(terms):
    english = ("<section><h1>Policy</h1>" + DISCLAIMER +
               "<p>1. Text <a href='https://b'>site</a></p><ul><li>one</li></ul></section>")
    assert tp.pair_problems([policy(POLICY_RU, english)], terms, []) == [
        "privacy: ссылки: нет в переводе [https://a]; лишнее в переводе [https://b]"]


def test_jinja_policy_fragments_are_compared_like_html(terms):
    ru = '<p>{{ site.brand_full }} — <a href="{{ url(\'privacy\') }}" {{ marks(\'a\') }}>ссылка</a></p>'
    en = '<p>{{ site.brand_full }} — <a href="{{ url(\'privacy\') }}" {{ marks(\'a\') }}>link</a></p>'
    assert tp.pair_problems([policy(ru, en)], terms, []) == []


def test_policy_pair_has_privacy_group_and_no_pair_without_translation():
    assert policy(POLICY_RU, POLICY_RU).group == "privacy"
    assert tp.privacy_pairs(None) == []


def check(terms, ru, en, path="services.x.faq[0].a"):
    return tp.pair_problems([page(path, ru, en)], terms, [])


def test_missing_required_word_is_named(terms):
    assert check(terms, "Подбирается на консультации.", "Chosen individually.") == [
        "services.x.faq[0].a: термины: в русском «консультации» (термин «Консультация»), "
        "в переводе нет «consultation»"]


def test_present_word_passes_in_any_case(terms):
    assert check(terms, "Подбирается на консультации.", "Chosen at the CONSULTATION.") == []


@pytest.mark.parametrize("ru, word", [
    ("Подходит для LPG-массажа.", "LPG"),
    ("Есть противопоказания.", "contraindication"),
    ("О противопоказаниях скажем.", "contraindication"),
    ("Лечение целлюлита", "cellulite")])
def test_stem_finds_case_forms(terms, ru, word):
    assert len([problem for problem in check(terms, ru, "Text.") if f"«{word}»" in problem]) == 1


def test_stem_does_not_fire_on_other_word(terms):
    assert check(terms, "Процедура противоядие и консервация.", "Text.") == []


def test_yo_and_ye_are_the_same(terms):
    assert len(check(terms, "Тепло и лёгкое покалывание.", "Warm.")) == 1
    assert len(check(terms, "Тепло и легкое покалывание.", "Warm.")) == 1


def test_words_of_term_must_follow_each_other(terms):
    assert check(terms, "Лёгкое тепло, а ещё покалывание.", "Warm.") == []


def test_latin_word_needs_word_boundary(terms):
    assert check(terms, "Метод XRFX", "Text.") == []
    assert len(check(terms, "Метод RF", "Text.")) == 1


def test_required_word_takes_english_endings_only(terms):
    assert check(terms, "Рубцы", "Scars are visible.") == []
    assert check(terms, "Проводится безболезненно", "Done painlessly.") == []
    assert len(check(terms, "Рубцы", "Scarcity.")) == 1


def test_required_phrase_and_non_ascii_symbols(terms):
    assert check(terms, "Лимфодренаж", "Lymphatic drainage.") == []
    assert len(check(terms, "Лимфодренаж", "Drainage of lymph.")) == 1


def test_tags_are_not_text(terms):
    ru = '<a href="/lpg-massazh/" title="консультация">LPG-массаж</a>'
    assert check(terms, ru, '<a href="/lpg-massazh/">LPG massage</a>') == []


def test_seo_fields_skip_terms(terms):
    for path in ("home.seo_title", "home.seo_desc", "home.og_title", "page.seo_title"):
        assert check(terms, "Консультация", "Booking", path=path) == [], path
    assert len(check(terms, "Консультация", "Booking", path="home.title")) == 1


def test_ru_match_replaces_stems(terms):
    own = pair_terms._term_of({"ru": "Вьетнам", "required": "Vietnam", "ru_match": "вьетнам(?!ск)"})
    stems = pair_terms._term_of({"ru": "Вьетнам", "required": "Vietnam"})
    assert tp.pair_problems([page("a.b", "Цены во вьетнамских донгах", "dong")], (own,), []) == []
    assert len(tp.pair_problems([page("a.b", "Отдых во Вьетнаме", "rest")], (own,), [])) == 1
    assert len(tp.pair_problems([page("a.b", "во вьетнамских донгах", "dong")], (stems,), [])) == 1


PAIR = page("home.faq[0].a", "6 сеансов", "sessions")
NUMBERS_EXCEPTION = exception("home.faq[0].a", "numbers")


def test_exception_removes_one_check_of_one_string(terms):
    assert tp.pair_problems([PAIR], terms, [NUMBERS_EXCEPTION]) == []


def test_exception_for_other_check_keeps_finding(terms):
    problems = tp.pair_problems([PAIR], terms, [exception("home.faq[0].a", "tags")])
    assert problems[0] == "home.faq[0].a: числа: в русском [6], в переводе []"
    assert "исключение ничего не снимает" in problems[1]


def test_exception_for_term_removes_only_that_term(terms):
    pair = page("home.faq[0].a", "Консультация и осмотр", "Text")
    problems = tp.pair_problems([pair], terms, [exception("home.faq[0].a", "terms", term="consultation")])
    assert len(problems) == 1
    assert "«assessment»" in problems[0]


def test_terms_exception_needs_term(terms):
    pair = page("home.faq[0].a", "Консультация", "Text")
    problems = tp.pair_problems([pair], terms, [exception("home.faq[0].a", "terms")])
    assert any("нужно поле term" in problem for problem in problems)
    assert any(problem.endswith("в переводе нет «consultation»") for problem in problems)


def test_exception_for_placeholder_removes_only_that_placeholder(terms):
    pair = page("home.faq[1].a", "{consultation_price}, дерматолога — {dermatology_price}",
                "A consultation")
    problems = tp.pair_problems([pair], terms, [
        exception("home.faq[1].a", "placeholders", placeholder="{dermatology_price}")])
    assert len(problems) == 1
    assert "{consultation_price}" in problems[0]


def test_lost_whatsapp_placeholder_is_still_caught_next_to_exception(terms):
    ru = 'Запись в <a href="{whatsapp}">WhatsApp</a>, дерматолога — {dermatology_price}'
    en = 'Booking by <a href="https://wa.me/1">WhatsApp</a>'
    problems = tp.pair_problems([page("home.faq[1].a", ru, en)], terms, [
        exception("home.faq[1].a", "placeholders", placeholder="{dermatology_price}")])
    assert any("плейсхолдеры" in problem and "{whatsapp}" in problem for problem in problems)
    assert not any("{dermatology_price}" in problem and "исключение" in problem for problem in problems)


def test_placeholders_exception_needs_placeholder(terms):
    problems = tp.pair_problems([page("home.faq[1].a", "{a}", "text")], terms,
                                [exception("home.faq[1].a", "placeholders")])
    assert any("нужно поле placeholder" in problem for problem in problems)
    assert any(problem.startswith("home.faq[1].a: плейсхолдеры") for problem in problems)


def test_stale_placeholder_exception_is_a_problem(terms):
    problems = tp.pair_problems([page("home.faq[1].a", "{a}", "{a}")], terms, [
        exception("home.faq[1].a", "placeholders", placeholder="{a}")])
    assert "исключение ничего не снимает" in problems[0]


def test_stale_exception_is_a_problem(terms):
    fixed = page("home.faq[0].a", "6 сеансов", "6 sessions")
    assert tp.pair_problems([fixed], terms, [NUMBERS_EXCEPTION]) == [
        "pair_exceptions «home.faq[0].a» numbers: исключение ничего не снимает — "
        "устарело, удалите его"]


def test_exception_without_reason_is_a_problem_and_removes_nothing(terms):
    problems = tp.pair_problems([PAIR], terms, [exception("home.faq[0].a", "numbers", reason=" ")])
    assert problems == ["home.faq[0].a: числа: в русском [6], в переводе []",
                        "pair_exceptions «home.faq[0].a» numbers: нет причины (reason)"]


def test_unknown_check_is_a_problem(terms):
    problems = tp.pair_problems([PAIR], terms, [exception("home.faq[0].a", "spelling")])
    assert any("неизвестная проверка" in problem for problem in problems)


def test_exception_for_missing_string_is_a_problem(terms):
    problems = tp.pair_problems([PAIR], terms, [NUMBERS_EXCEPTION, exception("home.nothing", "numbers")])
    assert problems == ["pair_exceptions «home.nothing» numbers: такой строки среди пар нет"]


def test_exception_of_untranslated_string_is_not_stale(terms):
    pair = tp.Pair("home.faq[0].a", "6 сеансов", None, tp.CHECKS_OF_PAGE)
    assert tp.pair_problems([pair], terms, [NUMBERS_EXCEPTION]) == []


def test_problems_of_exceptions_form_their_own_group(terms):
    problems = tp.pair_problems([PAIR], terms, [exception("home.faq[0].a", "numbers", reason="")])
    assert {problem.group for problem in problems if "pair_exceptions" in problem} == {"pair_exceptions"}


def test_findings_take_the_group_of_their_pair(terms):
    pair = tp.Pair("site tagline", "5 сеансов", "Sessions", tp.CHECKS_OF_SITE, group="site")
    assert [problem.group for problem in tp.pair_problems([pair], terms, [])] == ["site"]


def test_missing_and_empty_exceptions_file_give_no_exceptions(tmp_path):
    assert pair_exceptions.load_exceptions("en", tmp_path) == []
    (tmp_path / "en").mkdir()
    (tmp_path / "en" / pair_exceptions.EXCEPTIONS_FILE).write_text("exceptions: []\n")
    assert pair_exceptions.load_exceptions("en", tmp_path) == []


def test_exceptions_are_read_from_the_language_directory(tmp_path):
    (tmp_path / "en").mkdir()
    (tmp_path / "en" / pair_exceptions.EXCEPTIONS_FILE).write_text(
        "exceptions:\n  - {path: home.title, check: numbers, reason: намеренно}\n", encoding="utf-8")
    assert pair_exceptions.load_exceptions("en", tmp_path) == [exception("home.title", "numbers")]


CONTENT = {"home": {"seo_title": "Главная", "faq": [{"q": "Что?", "a": "От 2 до 3"}]}}


def test_untranslated_paths_have_no_english_side():
    merged = {"home": {"seo_title": "Home", "faq": [{"q": "What?", "a": "От 2 до 3"}]}}
    pairs = tp.content_pairs(CONTENT, merged, {"home.faq[0].a"})
    assert [(pair.path, pair.en) for pair in pairs] == [
        ("home.seo_title", "Home"), ("home.faq[0].q", "What?"), ("home.faq[0].a", None)]
    assert {pair.group for pair in pairs} == {"content"}


def test_path_under_untranslated_list_has_no_english_side():
    merged = {"home": {"seo_title": "Home", "faq": [{"q": "Что?", "a": "От 2 до 3"}]}}
    pairs = tp.content_pairs(CONTENT, merged, ["home.faq"])
    assert [pair.en for pair in pairs] == ["Home", None, None]


def test_title_lines_are_one_text():
    content = {"home": {"hero_title_lines": ["Красота", "на Самуи"]}}
    merged = {"home": {"hero_title_lines": ["Beauty on Samui"]}}
    assert [(pair.ru, pair.en) for pair in tp.content_pairs(content, merged, [])] == [
        ("Красота\nна Самуи", "Beauty on Samui")]


PRODUCTS = {"page": {"h1": "Косметика"},
            "brands": [{"name": "Brand", "products": [
                {"title": "Official Name", "desc": "Объём 50 мл", "volume": "50 мл"}]}]}


def test_product_pairs_use_overlay_paths_and_products_group():
    merged = {"page": {"h1": "Cosmetics"},
              "brands": [{"name": "Brand", "products": [
                  {"title": "Official Name", "desc": "Volume 50 ml", "volume": "50 мл"}]}]}
    pairs = tp.product_pairs(PRODUCTS, merged, [])
    assert [(pair.path, pair.en) for pair in pairs] == [
        ("page.h1", "Cosmetics"), ("brands[0].products[0].desc", "Volume 50 ml")]
    assert {pair.group for pair in pairs} == {"products"}


def test_lost_number_of_a_product_is_named_with_its_path_and_group(terms):
    merged = {"page": {"h1": "Cosmetics"},
              "brands": [{"products": [{"desc": "Large volume"}]}]}
    pairs = tp.product_pairs(PRODUCTS, merged, [])
    problems = tp.pair_problems(pairs, terms, [])
    assert problems == ["brands[0].products[0].desc: числа: в русском [50], в переводе []"]
    assert problems[0].group == "products"


def test_untranslated_product_has_no_english_side():
    pairs = tp.product_pairs(PRODUCTS, PRODUCTS, ["brands[0].products[0].desc"])
    assert [pair.en for pair in pairs if pair.path.endswith(".desc")] == [None]


def test_site_pairs_use_site_paths():
    site = {"tagline": "Центр", "locations": [{"city": "Самуи", "country": "Таиланд"}]}
    pairs = tp.site_pairs(site, {"tagline": "Center"})
    assert [(pair.path, pair.en) for pair in pairs] == [
        ("site tagline", "Center"), ("site locations[0].city", None),
        ("site locations[0].country", None)]
    assert {pair.group for pair in pairs} == {"site"}


def test_price_pairs_cover_sections_and_name_parts_not_descs():
    prices = {"lpg": [{"section": "Цены", "items": [
        {"name": "Лицо - Morpheus 8", "desc": "5 сеансов", "price": "1000 ฿"}]}]}
    catalog = {"sections": {"Цены": "Prices"}, "names": {"Лицо": "Face"},
               "descs": {"{0} сеансов": "{0} sessions"}}
    pairs = tp.price_pairs(prices, catalog)
    assert [(pair.path, pair.en) for pair in pairs] == [
        ("prices sections «Цены»", "Prices"), ("prices names «Лицо»", "Face"),
        ("prices names «Morpheus 8»", None)]
    assert {pair.group for pair in pairs} == {"prices"}


def test_price_override_gets_service_suffix():
    pairs = tp.price_pairs({}, {"overrides": {"lpg": {"names": {"Лицо": "Face"}}}})
    assert [pair.path for pair in pairs] == ["prices names «Лицо» (lpg)"]


def test_pair_paths_of_content_and_products_never_meet():
    """Исключения и группы ищут пару по пути: у страниц и витрины он не должен совпасть."""
    import build
    import overlay
    data = build.load()
    content = set(overlay.source_strings(data.content, overlay.CONTENT_FIELDS))
    products = set(overlay.source_strings(data.products, overlay.PRODUCT_FIELDS))
    assert content and products and not content & products


def real_file_present(name):
    return (REAL_LOCALES / "en" / name).exists()


@pytest.mark.skipif(not real_file_present(pair_exceptions.EXCEPTIONS_FILE),
                    reason="pair_exceptions.yml английского не установлен")
def test_real_exceptions_file_has_only_valid_shape():
    entries = pair_exceptions.load_exceptions("en", REAL_LOCALES)
    assert all(isinstance(entry, dict) for entry in entries)


@pytest.mark.skipif(not real_file_present(pair_terms.GLOSSARY_FILE),
                    reason="glossary.yml английского не установлен")
def test_every_required_term_is_recognised_in_its_own_russian_term():
    """Основа каждого термина находит сам термин: иначе проверка молча пропускала бы его."""
    entries = yaml.safe_load((REAL_LOCALES / "en" / pair_terms.GLOSSARY_FILE).read_text(
        encoding="utf-8"))["terms"]
    required = [entry for entry in entries if entry.get("required")]
    assert len(required) > MIN_REQUIRED_TERMS
    real_terms = pair_terms.load_terms("en", REAL_LOCALES)
    for entry in required:
        found = pair_terms.required_terms(entry["ru"], real_terms)
        assert entry["required"] in [term.required for term, _ in found], entry["ru"]
