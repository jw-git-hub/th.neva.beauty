"""check_i18n: проверки языков по собранным страницам.

Собранные в tmp_path русский и псевдоанглийский сайты проходят проверку без замечаний,
а каждая порча — потерянная пара, взаимность hreflang, лишняя ссылка, кириллица,
sitemap — даёт замечание со своим текстом. Порчу страницы проверяют на её тексте в памяти,
порчу состава каталога — на копии сайта.
"""
import re
import shutil
import sys
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build
import check_i18n
import llms
import site_languages
from checked_site import copy_site, edit_file, english_page, use_pseudo_english
from routes import HOME, NOT_FOUND, SHOP

PAGE = "massazh"
PAGE_WITH_PRICES = "elektroepilyaciya"
BASE_URL = "https://th.neva.beauty"


def setup_of(site, directory, locales=None):
    return check_i18n.make_setup(site.data.site, site.data.content,
                                 locales or site.locales, directory)


def errors_of(site, directory):
    return check_i18n.check_site(setup_of(site, directory)).errors


# ── Страница в памяти: порча текста английской страницы ───────────────────────

def english_html(site, page_id):
    return english_page(site.out, page_id, site).read_text(encoding="utf-8")


def page_problems(site, page_id, change):
    """Замечания к английской странице, текст которой изменён функцией change."""
    html = change(english_html(site, page_id))
    return check_i18n.page_errors(BeautifulSoup(html, "html.parser"), f"en/{page_id}",
                                  page_id, site.english, setup_of(site, site.out))


def signature_problems(site, page_id, change):
    """Замечания к отпечатку пары: русская страница против изменённой английской."""
    russian = (site.out / site.routes.out_file(site.locales[0], page_id)).read_text(encoding="utf-8")
    signatures = {code: check_i18n.signature(BeautifulSoup(html, "html.parser"))
                  for code, html in (("ru", russian), ("en", change(english_html(site, page_id))))}
    return check_i18n.signature_errors(page_id, signatures, "ru")


def append_to_main(markup):
    return lambda html: html.replace("</main>", f"{markup}</main>", 1)


def without_link(pattern):
    return lambda html: re.sub(pattern, "", html)


def test_untouched_english_pages_have_no_page_problems(built):
    for page_id in (HOME, SHOP, PAGE, PAGE_WITH_PRICES):
        assert page_problems(built, page_id, lambda html: html) == []


def test_missing_hreflang_of_russian_on_the_english_page_is_reported(built):
    problems = page_problems(built, PAGE, without_link(r'<link rel="alternate" hreflang="ru"[^>]*>'))
    assert any("hreflang" in problem and PAGE in problem and "[en]" in problem
               for problem in problems), problems


def test_missing_x_default_is_reported(built):
    problems = page_problems(built, HOME,
                             without_link(r'<link rel="alternate" hreflang="x-default"[^>]*>'))
    assert any("hreflang" in problem and HOME in problem for problem in problems)


def test_missing_self_reference_is_reported(built):
    problems = page_problems(built, SHOP,
                             without_link(r'<link rel="alternate" hreflang="en"[^>]*>'))
    assert any("hreflang" in problem and SHOP in problem for problem in problems)


def test_repeated_hreflang_is_reported(built):
    english = re.search(r'<link rel="alternate" hreflang="en"[^>]*>', english_html(built, HOME))[0]
    problems = page_problems(built, HOME, lambda html: html.replace(english, english * 2, 1))
    assert any("hreflang" in problem for problem in problems)


def test_hreflang_on_a_closed_page_of_a_multilingual_site_is_reported(built):
    link = '<link rel="alternate" hreflang="ru" href="https://th.neva.beauty/">'
    problems = page_problems(built, NOT_FOUND,
                             lambda html: html.replace("</head>", f"{link}</head>", 1))
    assert any("hreflang на странице noindex" in problem and NOT_FOUND in problem
               and "[en]" in problem for problem in problems), problems


def test_foreign_canonical_is_reported(built):
    problems = page_problems(
        built, PAGE, lambda html: re.sub(r'<link rel="canonical" href="[^"]*"',
                                         f'<link rel="canonical" href="{BASE_URL}/{PAGE}/"', html))
    assert any("canonical" in problem and PAGE in problem for problem in problems)


def test_link_leaving_en_is_reported(built):
    problems = page_problems(built, HOME, append_to_main(f'<a href="/{PAGE}/">x</a>'))
    assert any("ведёт за пределы /en/" in problem and f"/{PAGE}/" in problem
               for problem in problems), problems


def test_link_with_hreflang_of_another_language_is_a_language_switch(built):
    problems = page_problems(built, HOME,
                             append_to_main('<a href="/privacy/" hreflang="ru">x</a>'))
    assert not any("/privacy/" in problem for problem in problems), problems


def test_link_out_of_en_without_hreflang_is_still_reported(built):
    problems = page_problems(built, HOME, append_to_main('<a href="/privacy/">x</a>'))
    assert any("ведёт за пределы /en/" in problem and "/privacy/" in problem
               for problem in problems), problems


def test_link_with_hreflang_of_its_own_language_out_of_en_is_reported(built):
    problems = page_problems(built, HOME,
                             append_to_main('<a href="/privacy/" hreflang="en">x</a>'))
    assert any("ведёт за пределы /en/" in problem and "/privacy/" in problem
               for problem in problems), problems


@pytest.mark.parametrize("hreflang", ["", "de"])
def test_link_with_an_empty_or_unknown_hreflang_out_of_en_is_reported(built, hreflang):
    problems = page_problems(built, HOME,
                             append_to_main(f'<a href="/privacy/" hreflang="{hreflang}">x</a>'))
    assert any("ведёт за пределы /en/" in problem and "/privacy/" in problem
               for problem in problems), problems


def test_language_switch_to_a_missing_file_is_reported(built):
    problems = page_problems(built, HOME,
                             append_to_main('<a href="/no-such-page/" hreflang="ru">x</a>'))
    assert any("нет файла /no-such-page/" in problem for problem in problems), problems


def test_link_to_a_missing_file_is_reported(built):
    problems = page_problems(built, HOME, append_to_main('<a href="/en/no-such-page/">x</a>'))
    assert any("нет файла /en/no-such-page/" in problem for problem in problems)


def test_missing_image_file_is_reported(built):
    problems = page_problems(built, HOME, append_to_main('<img src="/assets/img/none.jpg">'))
    assert any("нет файла /assets/img/none.jpg" in problem for problem in problems)


def test_russian_word_in_an_english_paragraph_is_reported(built):
    problems = page_problems(built, PAGE, append_to_main("<p>Привет</p>"))
    assert any("кириллица" in problem and "Привет" in problem and f"en/{PAGE}" in problem
               for problem in problems), problems


def test_russian_in_an_attribute_is_reported(built):
    problems = page_problems(built, PAGE, append_to_main('<img src="/favicon.svg" alt="Салон">'))
    assert any("кириллица" in problem and "Салон" in problem for problem in problems)


def test_russian_in_an_english_json_ld_is_reported(built):
    problems = page_problems(
        built, PAGE, lambda html: html.replace('"@type": "WebPage"',
                                               '"@type": "WebPage", "name": "Массаж"', 1))
    assert any("кириллица" in problem and "Массаж" in problem for problem in problems)


def test_russian_in_a_whatsapp_link_text_is_reported(built):
    problems = page_problems(
        built, HOME, lambda html: re.sub(r"(wa\.me/\d+\?text=)[^\"]*",
                                         r"\1%D0%97%D0%B4%D1%80", html, count=1))
    assert any("?text=" in problem and "кириллица" in problem and "Здр" in problem
               for problem in problems), problems


def test_russian_in_a_script_body_or_style_is_reported(built):
    markup = "<script>var note = 1; // проверка</script><style>/* стиль */</style>"
    problems = [problem for problem in page_problems(built, HOME, append_to_main(markup))
                if "кириллица" in problem]
    assert any("проверка" in problem for problem in problems), problems
    assert any("стиль" in problem for problem in problems), problems


def cyrillic_problems(built, markup):
    """Находки о кириллице на английской странице с добавленной в main разметкой."""
    problems = page_problems(built, PAGE, append_to_main(markup))
    return [problem for problem in problems if "кириллица" in problem]


def test_russian_inside_an_element_marked_russian_is_not_reported(built):
    markup = ('<a href="/massazh/" hreflang="ru" lang="ru" aria-label="RU — русская версия">RU</a>'
              '<p lang="ru">Русский</p>')
    assert cyrillic_problems(built, markup) == []


def test_russian_inside_a_regional_english_element_is_reported(built):
    problems = cyrillic_problems(built, '<p lang="en-GB">Привет</p>')
    assert any("Привет" in problem for problem in problems), problems


def test_russian_inside_another_language_with_a_region_is_not_reported(built):
    assert cyrillic_problems(built, '<p lang="RU-ru">Привет</p>') == []


@pytest.mark.parametrize("lang", ["", "None", "EN-gb", "xx"])
def test_russian_inside_an_element_with_an_empty_or_unknown_lang_is_reported(built, lang):
    problems = cyrillic_problems(built, f'<p lang="{lang}">Привет</p>')
    assert any("Привет" in problem for problem in problems), problems


def test_russian_switch_with_an_empty_lang_is_reported(built):
    markup = '<a href="/massazh/" hreflang="" lang="" aria-label="RU — русская версия">RU</a>'
    problems = cyrillic_problems(built, markup)
    assert any("русская версия" in problem for problem in problems), problems


def test_russian_aria_label_without_lang_is_reported(built):
    markup = '<a href="/en/" hreflang="ru" aria-label="русская версия">RU</a>'
    problems = cyrillic_problems(built, markup)
    assert any("русская версия" in problem for problem in problems), problems


def test_language_check_keeps_the_page_soup(built):
    html = english_html(built, PAGE).replace("</main>", '<p lang="ru">Русский</p></main>', 1)
    soup = BeautifulSoup(html, "html.parser")
    check_i18n.page_errors(soup, f"en/{PAGE}", PAGE, built.english, setup_of(built, built.out))
    assert soup.find("p", lang="ru") is not None


def test_fewer_price_rows_on_the_english_page_is_reported(built):
    problems = signature_problems(
        built, PAGE_WITH_PRICES,
        lambda html: re.sub(r'<tr class="pricelist__row.*?</tr>', "", html, count=1, flags=re.S))
    assert any("строк прайса" in problem and PAGE_WITH_PRICES in problem for problem in problems)


def test_other_heading_level_on_the_english_page_is_reported(built):
    problems = signature_problems(
        built, PAGE, lambda html: html.replace("<h2", "<h3", 1).replace("</h2>", "</h3>", 1))
    assert any("уровни заголовков" in problem and PAGE in problem for problem in problems)


def test_other_faq_question_count_is_reported(built):
    problems = signature_problems(
        built, HOME, lambda html: html.replace('"@type": "Question"', '"@type": "Answer"', 1))
    assert any("вопросов FAQ" in problem and HOME in problem for problem in problems)


# ── Каталог: состав страниц, служебные файлы, sitemap ─────────────────────────

def test_clean_ru_and_pseudo_english_build_passes(built):
    report = check_i18n.check_site(setup_of(built, built.out))
    assert report.errors == []
    assert report.checked == 50


def test_published_site_passes_with_its_published_languages():
    site, content, _, _ = build.load()
    locales, report = check_i18n.check_directory(build.OUT, site, content, preview=False)
    assert [locale.code for locale in locales] == site["locales"]
    assert report.errors == []


def draft_config(built, monkeypatch, preview_locales):
    """Настройки сайта, где английский назван (или не назван) черновым, и файл языка в tmp.
    Боевой язык — только основной: состав языков не зависит от site.yml."""
    monkeypatch.setattr(site_languages, "LOCALES_DIR", built.cfg.locales_dir)
    return {**built.data.site, "locales": built.data.site["locales"][:1],
            "preview_locales": preview_locales}


def test_english_pages_in_the_published_directory_are_reported(built, monkeypatch):
    """Английский назван только черновым, а его страницы лежат в боевом каталоге."""
    site = draft_config(built, monkeypatch, ["en"])
    _, report = check_i18n.check_directory(built.out, site, built.data.content, preview=False)
    assert any("язык страницы 'en' вне ожидаемых (ru)" in error and "en/index.html" in error
               for error in report.errors), report.errors
    assert any("лишняя страница" in error and "en/" in error for error in report.errors)


def test_russian_html_lang_under_the_english_folder_is_reported(built, tmp_path):
    directory = copy_site(built, tmp_path)
    edit_file(directory / "en" / "index.html",
              lambda text: text.replace('<html lang="en"', '<html lang="ru"', 1))
    errors = errors_of(built, directory)
    assert any("en/index.html" in error and "'ru'" in error and "для en ожидается 'en'" in error
               for error in errors), errors


def test_english_html_lang_in_the_russian_root_is_reported(built, tmp_path):
    directory = copy_site(built, tmp_path)
    edit_file(directory / "index.html",
              lambda text: text.replace('<html lang="ru"', '<html lang="en"', 1))
    errors = errors_of(built, directory)
    assert any(error.startswith("index.html") and "'en'" in error and "для ru ожидается 'ru'" in error
               for error in errors), errors


def test_html_lang_that_matches_its_folder_has_no_such_error(built):
    assert not [error for error in errors_of(built, built.out) if "язык страницы" in error]


def test_expected_language_without_a_folder_is_reported(built, tmp_path, monkeypatch):
    """preview_locales: [en], а в каталоге черновика английской папки нет."""
    site = draft_config(built, monkeypatch, ["en"])
    directory = copy_site(built, tmp_path)
    shutil.rmtree(directory / "en")
    _, report = check_i18n.check_directory(directory, site, built.data.content, preview=True)
    assert any(error.startswith("язык en: ожидается по настройкам, но папки en/")
               for error in report.errors), report.errors


def test_language_file_not_named_in_the_settings_is_reported(built, monkeypatch):
    """Есть en.yml (по нему включается шаг CI), а preview_locales пуст."""
    site = {**draft_config(built, monkeypatch, []), "x_default_locale": "ru"}
    _, report = check_i18n.check_directory(built.out, site, built.data.content, preview=True)
    assert any(error.startswith("язык en: есть файл en.yml, но в site.yml язык не назван")
               for error in report.errors), report.errors


def test_missing_pages_of_the_pair_are_reported(built, tmp_path):
    directory = copy_site(built, tmp_path)
    english_page(directory, PAGE, built).unlink()
    (directory / "en" / "404.html").unlink()
    errors = errors_of(built, directory)
    missing_file = built.routes.out_file(built.english, PAGE)
    assert any(error.startswith("нет пары") and missing_file in error
               for error in errors), errors
    assert any(error.startswith("нет пары") and "en/404.html" in error for error in errors)


def test_page_without_a_route_under_en_is_reported(tmp_path):
    (tmp_path / "en" / "old-address").mkdir(parents=True)
    stale = tmp_path / "en" / "old-address" / "index.html"
    stale.write_text("<html></html>", encoding="utf-8")
    known = tmp_path / "index.html"
    known.write_text("<html></html>", encoding="utf-8")
    errors = check_i18n.stale_page_errors(tmp_path, {known})
    assert errors == ["лишняя страница: en/old-address/index.html"]


def test_russian_in_the_english_manifest_is_reported(built, tmp_path):
    (tmp_path / "en").mkdir()
    (tmp_path / "en" / "site.webmanifest").write_text('{"name": "Салон"}', encoding="utf-8")
    errors = check_i18n.language_file_errors(tmp_path, built.locales)
    assert len(errors) == 1
    assert "en/site.webmanifest" in errors[0] and "кириллица" in errors[0]


def llms_errors_of(built, directory):
    return check_i18n.llms_errors(directory, built.data.site, built.locales)


def test_clean_llms_of_two_languages_has_no_errors(built):
    assert llms_errors_of(built, built.out) == []


def test_russian_in_the_english_block_of_llms_is_reported(built, tmp_path):
    directory = copy_site(built, tmp_path)
    edit_file(directory / "llms.txt", lambda text: f"{text}\nЦена\n")
    errors = llms_errors_of(built, directory)
    assert len(errors) == 1
    assert errors[0].startswith("llms.txt [en]: кириллица") and "Цена" in errors[0]


def test_russian_in_the_russian_block_of_llms_is_not_reported(built, tmp_path):
    directory = copy_site(built, tmp_path)
    heading = llms.heading(built.data.site, built.english)
    edit_file(directory / "llms.txt", lambda text: text.replace(heading, f"Цена\n{heading}", 1))
    assert llms_errors_of(built, directory) == []


def test_missing_llms_file_of_two_languages_is_reported(built, tmp_path):
    assert check_i18n.llms_errors(tmp_path, built.data.site, built.locales) == ["нет файла llms.txt"]


def test_llms_without_the_english_block_is_reported(built, tmp_path):
    directory = copy_site(built, tmp_path)
    heading = llms.heading(built.data.site, built.english)
    edit_file(directory / "llms.txt", lambda text: text[:text.index(heading)])
    assert llms_errors_of(built, directory) == ["llms.txt: нет блока языка en"]
    assert any("нет блока языка en" in error for error in errors_of(built, directory))


def test_sitemap_without_an_english_page_is_reported(built, tmp_path):
    directory = copy_site(built, tmp_path)
    address = built.routes.url(built.english, PAGE)
    edit_file(directory / "sitemap.xml",
              lambda text: re.sub(rf"<url><loc>{re.escape(address)}</loc>.*?</url>\n", "", text))
    assert any("sitemap: нет адреса" in error and address in error
               for error in errors_of(built, directory))


def test_sitemap_with_an_unknown_address_is_reported():
    sitemap = f"<loc>{BASE_URL}/</loc><loc>{BASE_URL}/en/privacy/</loc>"
    assert check_i18n.sitemap_errors(sitemap, [f"{BASE_URL}/"]) == [
        f"sitemap: лишний адрес {BASE_URL}/en/privacy/"]


def test_sitemap_with_a_repeated_address_is_reported():
    sitemap = f"<loc>{BASE_URL}/</loc><loc>{BASE_URL}/</loc>"
    assert check_i18n.sitemap_errors(sitemap, [f"{BASE_URL}/"]) == [
        f"sitemap: адрес {BASE_URL}/ повторён 2 раз"]


def test_missing_sitemap_is_reported(built, tmp_path):
    errors = check_i18n.sitemap_report(setup_of(built, tmp_path), [])
    assert errors == ["нет файла sitemap.xml"]


def test_main_checks_the_preview_directory_with_its_languages(built, monkeypatch, capsys):
    monkeypatch.setattr(check_i18n, "load", lambda: built.data)
    use_pseudo_english(monkeypatch, built.data.site, built)
    assert check_i18n.main(["--preview"]) == 0
    output = capsys.readouterr().out
    assert "языки: ru, en; страниц проверено: 50" in output and "I18N OK" in output


def test_site_argument_expects_only_the_published_languages(built, monkeypatch, capsys):
    monkeypatch.setattr(check_i18n, "load", lambda: built.data)
    use_pseudo_english(monkeypatch, built.data.site, built)
    assert check_i18n.main(["--site", str(built.out)]) == 1
    assert "языки: ru;" in capsys.readouterr().out


def test_site_and_preview_arguments_exclude_each_other():
    with pytest.raises(SystemExit):
        check_i18n.parse_args(["--site", "x", "--preview"])


def test_main_fails_on_a_damaged_site(built, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(check_i18n, "load", lambda: built.data)
    use_pseudo_english(monkeypatch, built.data.site, built)
    directory = copy_site(built, tmp_path)
    english_page(directory, PAGE, built).unlink()
    monkeypatch.setattr(build, "PREVIEW_DIR", directory)
    assert check_i18n.main(["--preview"]) == 1
    assert "нет пары" in capsys.readouterr().out


def test_default_site_is_the_published_one():
    assert check_i18n.parse_args([]).site == build.OUT


# ── Разбор адресов и состав языков ────────────────────────────────────────────

@pytest.mark.parametrize("address, expected", [
    ("/en/massage/", "/en/massage/"),
    (f"{BASE_URL}/en/massage/?x=1#top", "/en/massage/"),
    ("/en/%D0%B0/", "/en/а/"),
    ("https://wa.me/79990289115", None),
    ("//cdn.example/x.js", None),
    ("#top", None),
    ("mailto:a@b.c", None),
])
def test_site_path(address, expected):
    assert check_i18n.site_path(address, BASE_URL, "") == expected


def test_site_path_drops_the_base_path():
    assert check_i18n.site_path("/th.neva.beauty/en/x/", BASE_URL, "/th.neva.beauty") == "/en/x/"


def test_pseudo_english_names_english_once(built, monkeypatch):
    """Настройки «после запуска» (en уже в locales): черновые языки не дублируют английский."""
    site = {"locales": ["ru", "en"], "preview_locales": []}
    monkeypatch.setattr(build, "PREVIEW_DIR", built.out)
    use_pseudo_english(monkeypatch, site, built)
    published = site_languages.expected_locales(site, False, built.cfg.locales_dir)
    preview = site_languages.expected_locales(site, True, built.cfg.locales_dir)
    assert [locale.code for locale in published] == ["ru"]
    assert [locale.code for locale in preview] == ["ru", "en"]


def test_expected_languages_come_from_the_settings(built):
    site = {"locales": ["ru"], "preview_locales": ["en"]}
    published = site_languages.expected_locales(site, False, built.cfg.locales_dir)
    preview = site_languages.expected_locales(site, True, built.cfg.locales_dir)
    assert [locale.code for locale in published] == ["ru"]
    assert [locale.code for locale in preview] == ["ru", "en"]
