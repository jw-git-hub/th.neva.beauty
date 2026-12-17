"""check_content по языкам и общее определение нераскрытой подстановки.

Страницы разных языков не мешают друг другу: дубли ищутся внутри языка, правила написания
и типографа берутся по <html lang>, заглушка даты — у каждого языка своя. Нераскрытой
считается любая оставшаяся «{…}» вне кода страницы, в том числе опечатка в имени.
"""
import shutil
import sys
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import check_content
import rich_text
import unresolved_tokens
from checked_site import copy_site, use_pseudo_english

PAGE = "massazh"


@pytest.fixture(autouse=True)
def clear_problems():
    check_content.problems.clear()
    yield
    check_content.problems.clear()


def page_path(name="index.html"):
    return check_content.SITE / name


def json_ld(data):
    return f'<script type="application/ld+json">{data}</script>'


# ── Нераскрытые подстановки ───────────────────────────────────────────────────

@pytest.mark.parametrize("text", [
    "{whatsapp}", "{telegram}", "{instagram}", "{price:massazh:Массаж}", "{whatsap}",
    "{Price:massazh}", "{title}", "{}",
])
def test_any_leftover_braces_are_unresolved(text):
    assert unresolved_tokens.UNRESOLVED_RE.search(f"абзац {text} конец")


@pytest.mark.parametrize("text", ["{{a}", "a } b", "{ a\nb }", "{a{b}c"])
def test_braces_with_nesting_or_a_line_break_do_not_form_one_token(text):
    assert not unresolved_tokens.UNRESOLVED_RE.fullmatch(text)


def test_build_and_check_share_one_definition():
    assert rich_text.UNRESOLVED_RE is unresolved_tokens.UNRESOLVED_RE


def test_build_fails_on_a_misspelled_token(built):
    text = '<p><a href="{whatsap}">Написать</a></p>'
    with pytest.raises(ValueError, match="whatsap"):
        rich_text.render_rich_text(text, built.data.site["contacts"], "faq", built.locales[0],
                                   built.routes)


def test_misspelled_token_in_the_page_is_reported():
    check_content.check_placeholders(page_path(), "<p>Пишите в {whatsap}</p>")
    assert len(check_content.problems) == 1
    assert "{whatsap}" in check_content.problems[0]


def test_unresolved_price_in_the_page_is_reported():
    check_content.check_placeholders(page_path(), "<p>от {price:massazh:Массаж}</p>")
    assert "{price:massazh:Массаж}" in check_content.problems[0]


def test_braces_in_scripts_and_styles_are_code_not_tokens():
    html = ("<style>.a{color:red}</style>"
            "<script>function f(){return {a: 1}}</script><p>текст</p>")
    check_content.check_placeholders(page_path(), html)
    assert check_content.problems == []


def test_token_inside_json_ld_text_is_reported():
    html = json_ld('{"@graph": [{"@type": "Offer", "description": "от {price:massazh:Массаж}"}]}')
    check_content.check_placeholders(page_path(), html)
    assert any("{price:massazh:Массаж}" in problem for problem in check_content.problems)


def test_json_ld_objects_are_not_tokens():
    check_content.check_placeholders(page_path(), json_ld('{"@graph": [{"@type": "Offer"}]}'))
    assert check_content.problems == []


def test_clean_russian_site_has_no_unresolved_tokens():
    for path in sorted(check_content.DEFAULT_SITE.rglob("*.html")):
        assert unresolved_tokens.unresolved_in_page(path.read_text(encoding="utf-8")) == []


# ── Типограф ──────────────────────────────────────────────────────────────────

def test_page_without_html_lang_is_a_typography_problem():
    check_content.check_typography(page_path(), "<p>a b</p>", "")
    assert len(check_content.problems) == 1
    assert "html lang" in check_content.problems[0]


def test_language_without_rules_is_a_typography_problem():
    check_content.check_typography(page_path(), "<p>a b</p>", "xx")
    assert len(check_content.problems) == 1
    assert "'xx'" in check_content.problems[0]


def test_typographed_english_page_passes():
    check_content.check_typography(page_path(), "<p>a\u00a0cat</p>", "en")
    assert check_content.problems == []


def test_unglued_english_page_is_reported():
    check_content.check_typography(page_path(), "<p>a cat</p>", "en")
    assert len(check_content.problems) == 1


# ── Написание сущностей по языку ──────────────────────────────────────────────

def test_russian_entity_spelling_is_checked_on_russian_pages():
    check_content.check_entity_spelling(page_path(), "аппарат М22", "ru")
    assert len(check_content.problems) == 1


@pytest.mark.parametrize("wrong, right", [
    ("Tokyo Inkarami", "Tokio Inkarami"),
    ("Natural Tech", "Naturaltech"),
    ("Lebel", "LEBEL"),
    ("Oreal", "L’Oréal"),
    ("Loreal", "L’Oréal"),
    ("М22", "M22"),
    ("Morpheus 8", "Morpheus8"),
])
def test_latin_brand_spelling_is_checked_on_english_pages(wrong, right):
    check_content.check_entity_spelling(page_path(), f"The {wrong} treatment", "en")
    assert len(check_content.problems) == 1
    assert f"нужно {right!r}" in check_content.problems[0]


def test_correct_brand_spelling_passes_on_english_pages():
    text = "Morpheus8, Tokio Inkarami, Naturaltech, LEBEL, L’Oréal, Davines, Scarlet S, M22"
    check_content.check_entity_spelling(page_path(), text, "en")
    assert check_content.problems == []


def test_english_morpheus_is_written_together():
    check_content.check_entity_spelling(page_path(), "Morpheus8 and Scarlet S", "en")
    assert check_content.problems == []


def test_english_morpheus_with_a_space_is_reported():
    check_content.check_entity_spelling(page_path(), "Morpheus 8 and Scarlet S", "en")
    assert len(check_content.problems) == 1
    assert "нужно 'Morpheus8'" in check_content.problems[0]


def test_russian_morpheus_is_written_with_a_space():
    check_content.check_entity_spelling(page_path(), "аппарат Morpheus 8", "ru")
    assert check_content.problems == []


def test_russian_morpheus_written_together_is_reported():
    check_content.check_entity_spelling(page_path(), "аппарат Morpheus8", "ru")
    assert len(check_content.problems) == 1
    assert "нужно 'Morpheus 8'" in check_content.problems[0]


@pytest.mark.parametrize("text", ["Natural Texture", "natural techniques", "Lebelle shampoo"])
@pytest.mark.parametrize("lang", ["ru", "en"])
def test_latin_entity_is_matched_as_a_whole_word(text, lang):
    check_content.check_entity_spelling(page_path(), text, lang)
    assert check_content.problems == []


@pytest.mark.parametrize("text", ["Natural Tech serum", "the Natural Tech", "Lebel, Davines"])
def test_latin_entity_as_a_whole_word_is_found(text):
    check_content.check_entity_spelling(page_path(), text, "en")
    assert len(check_content.problems) == 1


def test_cyrillic_entity_keeps_prefix_matching():
    check_content.check_entity_spelling(page_path(), "краска Лореаль", "ru")
    assert len(check_content.problems) == 1


def test_russian_spelling_rules_do_not_apply_to_other_languages():
    check_content.check_entity_spelling(page_path(), "аппарат Морфеус, Скарлет", "en")
    assert check_content.problems == []


def test_russian_pages_keep_all_their_spelling_rules():
    check_content.check_entity_spelling(page_path(), "Morpheus8 и Морфеус", "ru")
    assert len(check_content.problems) == 2


# ── Суффикс title по языку ────────────────────────────────────────────────────

def titled_page(title, robots=""):
    meta = f'<meta name="robots" content="{robots}">' if robots else ""
    return BeautifulSoup(f"<html><head>{meta}<title>{title}</title></head></html>", "html.parser")


@pytest.mark.parametrize("lang, title", [
    ("en", "Laser Hair Removal on Koh Samui: Prices | Neva Beauty"),
    ("ru", "Лазерная эпиляция на Самуи: цены — Neva Beauty"),
])
def test_title_with_the_suffix_of_its_language_passes(lang, title):
    check_content.check_brand_in_title(page_path(), titled_page(title), lang)
    assert check_content.problems == []


@pytest.mark.parametrize("lang, title", [
    ("en", "Laser Hair Removal on Koh Samui: Prices — Neva Beauty"),
    ("ru", "Лазерная эпиляция на Самуи: цены | Neva Beauty"),
    ("en", "Laser Hair Removal on Koh Samui: Prices"),
])
def test_title_with_the_suffix_of_another_language_is_reported(lang, title):
    check_content.check_brand_in_title(page_path(), titled_page(title), lang)
    assert len(check_content.problems) == 1
    assert "title не заканчивается на" in check_content.problems[0]


def test_page_in_a_language_without_a_suffix_is_reported():
    check_content.check_brand_in_title(page_path(), titled_page("Title — Neva Beauty"), "de")
    assert len(check_content.problems) == 1
    assert "суффикс title для языка 'de' не задан" in check_content.problems[0]


def test_noindex_page_needs_no_title_suffix():
    soup = titled_page("Thanks", robots="noindex")
    check_content.check_brand_in_title(page_path(), soup, "en")
    assert check_content.problems == []


# ── Заглушка даты каждого языка ───────────────────────────────────────────────

def test_placeholders_come_from_every_built_language(built):
    placeholders = check_content.lastmod_placeholders(built.locales)
    assert "0000-00-00" in placeholders
    assert all(locale.t("date.placeholder") in placeholders for locale in built.locales)
    assert len(placeholders) == 3


def test_english_placeholder_leaking_into_a_page_is_reported(built):
    placeholders = check_content.lastmod_placeholders(built.locales)
    english = built.english.t("date.placeholder")
    check_content.check_placeholder_leak(page_path(), f"<time>{english}</time>", placeholders)
    assert len(check_content.problems) == 1


# ── Подтверждение прав только на корне основного языка ────────────────────────

TOKEN = "token-123"
GOOGLE_TAG = '<meta name="google-site-verification" content="token-123">'


@pytest.fixture
def verified_site(tmp_path, monkeypatch):
    monkeypatch.setattr(check_content, "SITE", tmp_path)
    monkeypatch.setitem(check_content.SITE_CONFIG, "verification", {"google": TOKEN})
    (tmp_path / "en").mkdir()
    (tmp_path / "index.html").write_text(f"<html><head>{GOOGLE_TAG}</head></html>",
                                         encoding="utf-8")
    (tmp_path / "en" / "index.html").write_text("<html><head></head></html>", encoding="utf-8")
    return tmp_path


def test_tag_on_the_primary_root_only_passes(verified_site):
    check_content.check_verification(sorted(verified_site.rglob("*.html")))
    assert check_content.problems == []


def test_tag_on_the_english_home_is_reported(verified_site):
    (verified_site / "en" / "index.html").write_text(
        f"<html><head>{GOOGLE_TAG}</head></html>", encoding="utf-8")
    check_content.check_verification(sorted(verified_site.rglob("*.html")))
    assert len(check_content.problems) == 1
    assert "en/index.html" in check_content.problems[0]


def test_missing_tag_on_the_primary_root_is_reported(verified_site):
    (verified_site / "index.html").write_text("<html><head></head></html>", encoding="utf-8")
    check_content.check_verification(sorted(verified_site.rglob("*.html")))
    assert len(check_content.problems) == 1


# ── Дубли внутри языка ────────────────────────────────────────────────────────

def groups(**by_language):
    result = check_content.language_groups()
    for language, values in by_language.items():
        for value, pages in values.items():
            result[language][value] = pages
    return result


def test_same_title_in_two_languages_is_not_a_duplicate():
    titles = groups(ru={"Массаж — Neva Beauty": ["massazh/index.html"]},
                    en={"Массаж — Neva Beauty": ["en/massazh/index.html"]})
    check_content.check_language_duplicates(titles, check_content.language_groups(),
                                            check_content.language_groups())
    assert check_content.problems == []


def test_same_title_on_two_pages_of_a_language_is_a_duplicate():
    titles = groups(en={"Massage — Neva Beauty": ["en/a/index.html", "en/b/index.html"]})
    check_content.check_language_duplicates(titles, check_content.language_groups(),
                                            check_content.language_groups())
    assert len(check_content.problems) == 1
    assert "en/a/index.html" in check_content.problems[0]


def test_same_h2_on_two_pages_of_a_language_is_reported():
    headings = {"h2": [("en/a/index.html", "en", ["Frequently asked"]),
                       ("en/b/index.html", "en", ["Frequently asked"])], "h3": []}
    check_content.check_language_duplicates(check_content.language_groups(),
                                            check_content.language_groups(), headings)
    assert check_content.problems == [
        "один и тот же h2 на 2 страницах [en] (en/a/index.html, en/b/index.html): "
        "«Frequently asked»"]


def test_title_beginnings_are_compared_inside_a_language():
    titles = groups(ru={"Массаж лица и тела — A": ["a"]},
                    en={"Массаж лица и тела — B": ["b"]})
    check_content.check_language_duplicates(titles, check_content.language_groups(),
                                            check_content.language_groups())
    assert check_content.problems == []


# ── Прогон целиком ────────────────────────────────────────────────────────────

def test_main_passes_on_the_ru_and_english_build(built, monkeypatch, capsys):
    monkeypatch.setattr(check_content, "SITE", check_content.SITE)
    use_pseudo_english(monkeypatch, check_content.SITE_CONFIG, built)
    assert check_content.main(["--preview"]) == 0
    output = capsys.readouterr().out
    assert "языки: ru, en" in output and "CONTENT CHECKS OK" in output


def test_english_pages_are_a_finding_when_only_the_published_languages_are_expected(
        built, monkeypatch, capsys):
    monkeypatch.setattr(check_content, "SITE", check_content.SITE)
    use_pseudo_english(monkeypatch, check_content.SITE_CONFIG, built)
    assert check_content.main(["--site", str(built.out)]) == 1
    output = capsys.readouterr().out
    assert "языки: ru" in output and "язык страницы 'en' вне ожидаемых (ru)" in output


def test_second_run_in_one_process_does_not_inherit_the_first_findings(built, monkeypatch):
    monkeypatch.setattr(check_content, "SITE", check_content.SITE)
    use_pseudo_english(monkeypatch, check_content.SITE_CONFIG, built)
    assert check_content.main(["--site", str(built.out)]) == 1
    assert check_content.main(["--preview"]) == 0


def test_expected_language_without_a_folder_is_reported(built, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(check_content, "SITE", check_content.SITE)
    directory = copy_site(built, tmp_path)
    shutil.rmtree(directory / "en")
    use_pseudo_english(monkeypatch, check_content.SITE_CONFIG, built, directory)
    assert check_content.main(["--preview"]) == 1
    assert "язык en: ожидается по настройкам, но папки en/" in capsys.readouterr().out


def test_site_and_preview_arguments_exclude_each_other():
    with pytest.raises(SystemExit):
        check_content.parse_args(["--site", "x", "--preview"])


def test_default_site_is_the_published_one():
    assert check_content.parse_args([]).site == check_content.DEFAULT_SITE
    assert check_content.DEFAULT_SITE.name == "th.neva.beauty"
