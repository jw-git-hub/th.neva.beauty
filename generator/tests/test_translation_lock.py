"""Замок перевода: отпечатки русских строк, сообщения с файлом для правки, перезапирание,
сборка языка с замком и консольная команда lock_translation.

Образец — test_translation_lock vn.neva.beauty (там unittest). Готовый перевод здесь —
псевдоанглийский во временном каталоге: настоящего английского в репозитории нет.
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build
import lock_translation
import translation
import translation_lock as lock
import translation_problem
import translation_status
from locales import PRIVACY_FILE, load_locale
from tests.pseudo_translation import copy_locales, write_pseudo_locale

SITE = {"tagline": "Центр красоты", "location": "Самуи", "hours": "По записи",
        "locations": [{"city": "Самуи", "country": "Таиланд", "url": "https://th"}]}
CONTENT = {"home": {"seo_title": "Главная", "faq": [{"q": "Вопрос?", "a": "Ответ."}]}}
PRODUCTS = {"page": {"seo_title": "Витрина", "booking_rule": ""},
            "brands": [{"products": [{"title": "Official Name", "desc": "Описание"}]}]}
PRIVACY_TEXT = "<p>Политика {{ site.name }}</p>"
EXPECTED_HELP = """Русский текст поменялся, а английский перевод — нет. Замок перевода (generator/data/locales/en/content.lock.json) не пускает такую сборку: шаг «Check English draft» в CI падает, и русский сайт не выкладывается, пока перевод не догонит.
Что сделать в той же правке:
1. Перевести строки из списка ниже — в файле, который назван в строке; строки прайса (prices …) — в generator/data/locales/en/prices.yml. Переводит Opus (xhigh) по глоссарию generator/data/locales/en/glossary.yml; факты — только из русского текста.
2. .venv/bin/python generator/translation_status.py en — проблем 0.
3. .venv/bin/python generator/lock_translation.py en — замок заново.
4. Русская правка, перевод и замок — одним коммитом.
"""
CHANGED_FAQ = "content.home.faq[0].q"


@pytest.fixture(scope="module")
def data():
    return build.load()


@pytest.fixture(scope="module")
def main():
    return load_locale("ru")


@pytest.fixture
def synthetic():
    return build.SiteData(SITE, CONTENT, {}, PRODUCTS)


@pytest.fixture
def current(synthetic, main):
    return lock.source_fingerprints(synthetic, main, PRIVACY_TEXT)


@pytest.fixture
def directory(tmp_path, data):
    return write_pseudo_locale(copy_locales(tmp_path), data)


def locked_directory(directory):
    """Каталог готового перевода с уже поставленным замком."""
    lock_translation.main("en", directory)
    return directory


def test_paths_cover_content_products_site_ui_and_privacy(current):
    assert "content.home.faq[0].q" in current
    assert "products.page.seo_title" in current
    assert "site.tagline" in current
    assert "site.locations[0].city" in current
    assert "ui.nav.home" in current
    assert "privacy" in current


def test_official_product_title_is_not_locked(current):
    assert "products.brands[0].products[0].title" not in current
    assert "products.brands[0].products[0].desc" in current


def test_empty_master_leaf_is_not_locked(current):
    assert "products.page.booking_rule" not in current


def test_leaf_filled_after_locking_is_a_new_path(synthetic, main, current):
    products = {**PRODUCTS, "page": {**PRODUCTS["page"], "booking_rule": "Запись заранее"}}
    filled = lock.source_fingerprints(synthetic._replace(products=products), main, PRIVACY_TEXT)
    assert lock.lock_problems(current, filled, "en") == [
        "замок products.page.booking_rule: строки нет в замке — переведите в "
        "generator/data/locales/en/products.yml и поставьте замок заново"]


def test_same_source_has_no_problems(current):
    assert lock.lock_problems(current, dict(current), "en") == []


def test_changed_content_names_the_content_file(current):
    changed = dict(current, **{CHANGED_FAQ: lock.fingerprint("Другой?")})
    assert lock.lock_problems(current, changed, "en") == [
        f"замок {CHANGED_FAQ}: русский текст изменился — "
        "обновите перевод в generator/data/locales/en/content.yml и поставьте замок заново"]


@pytest.mark.parametrize("path, file", [
    ("products.page.seo_title", "generator/data/locales/en/products.yml"),
    ("site.tagline", "generator/data/locales/en.yml"),
    ("ui.nav.home", "generator/data/locales/en.yml"),
    ("privacy", "generator/data/locales/en/privacy.html.j2"),
])
def test_changed_string_names_its_file(current, path, file):
    changed = dict(current, **{path: lock.fingerprint("Новое")})
    assert lock.lock_problems(current, changed, "en") == [
        f"замок {path}: русский текст изменился — обновите перевод в {file} "
        "и поставьте замок заново"]


def test_other_language_code_goes_into_the_file_name(current):
    changed = dict(current, **{"ui.nav.home": lock.fingerprint("Новое")})
    assert "generator/data/locales/de.yml" in lock.lock_problems(current, changed, "de")[0]


def test_new_and_removed_strings_are_named(current):
    new = dict(current, **{"content.home.new": lock.fingerprint("Новое")})
    del new["privacy"]
    assert lock.lock_problems(current, new, "en") == [
        "замок content.home.new: строки нет в замке — переведите в "
        "generator/data/locales/en/content.yml и поставьте замок заново",
        "замок privacy: в мастере строки больше нет — удалите перевод в "
        "generator/data/locales/en/privacy.html.j2 и поставьте замок заново"]


def test_relocking_lists_changed_added_and_removed_paths(current):
    new = dict(current, **{"content.home.new": lock.fingerprint("Новое"),
                           "privacy": lock.fingerprint("Другая политика")})
    del new["ui.nav.home"]
    assert lock.lock_changes(current, new) == [
        "изменён privacy", "добавлен content.home.new", "удалён ui.nav.home"]


def test_relocking_unchanged_source_lists_nothing(current):
    assert lock.lock_changes(current, dict(current)) == []


def test_first_lock_lists_nothing(current):
    assert lock.lock_changes(None, current) == []


def test_write_and_load_roundtrip(tmp_path, current):
    lock.write_lock("en", current, tmp_path)
    assert lock.load_lock("en", tmp_path) == current
    written = json.loads((tmp_path / "en" / lock.LOCK_FILE).read_text(encoding="utf-8"))
    assert written == dict(sorted(current.items()))


def test_missing_lock_is_none(tmp_path):
    assert lock.load_lock("en", tmp_path) is None


def test_lock_help_is_the_agreed_text():
    assert lock.lock_help("en") == EXPECTED_HELP


def test_privacy_source_is_the_raw_main_template(tmp_path):
    (tmp_path / "ru").mkdir()
    (tmp_path / "ru" / PRIVACY_FILE).write_text(PRIVACY_TEXT, encoding="utf-8")
    assert lock.load_privacy_source("ru", tmp_path) == PRIVACY_TEXT


def test_ready_translation_has_no_lock_problems_without_a_lock(data, main, directory):
    english = load_locale("en", directory)
    _, problems = translation.translation_problems(english, main, data, directory)
    assert problems == []


def test_translation_ignores_lock_check_when_asked(data, main, directory):
    lock.write_lock("en", {"content.stale": "0" * 16}, directory)
    english = load_locale("en", directory)
    _, problems = translation.translation_problems(english, main, data, directory,
                                                   check_lock=False)
    assert problems == []


def test_locked_ready_translation_builds(data, main, directory):
    locked_directory(directory)
    english = load_locale("en", directory)
    assert translation.prepare(english, main, data, directory).content


def edited_lock(directory, path):
    """Замок, в котором отпечаток строки не совпадает с текущим: «русский текст изменился»."""
    fingerprints = lock.load_lock("en", directory)
    fingerprints[path] = "0" * lock.FINGERPRINT_LENGTH
    lock.write_lock("en", fingerprints, directory)


def test_prepare_with_changed_string_starts_with_the_help(data, main, directory):
    locked_directory(directory)
    edited_lock(directory, next(path for path in lock.load_lock("en", directory)
                                if path.startswith("content.")))
    english = load_locale("en", directory)
    with pytest.raises(ValueError) as error:
        translation.prepare(english, main, data, directory)
    message = str(error.value)
    assert message.startswith(lock.lock_help("en"))
    assert "русский текст изменился — обновите перевод в generator/data/locales/en/content.yml" in message


def test_prepare_with_lock_and_foreign_failure_still_starts_with_the_help(data, main, directory):
    locked_directory(directory)
    (directory / "en" / PRIVACY_FILE).unlink()
    english = load_locale("en", directory)
    with pytest.raises(ValueError) as error:
        translation.prepare(english, main, data, directory)
    assert str(error.value).startswith(lock.lock_help("en"))
    assert "privacy: нет перевода политики" in str(error.value)


def test_prepare_without_lock_has_no_help(data, main, directory):
    (directory / "en" / PRIVACY_FILE).unlink()
    english = load_locale("en", directory)
    with pytest.raises(ValueError) as error:
        translation.prepare(english, main, data, directory)
    assert lock.lock_help("en") not in str(error.value)


def test_lock_problems_are_in_their_own_group(data, main, directory):
    locked_directory(directory)
    edited_lock(directory, "ui.nav.home")
    english = load_locale("en", directory)
    _, problems = translation.translation_problems(english, main, data, directory)
    assert {problem.group for problem in problems} == {translation_problem.LOCK}
    assert translation_status.grouped(problems).keys() == {translation_problem.LOCK}


def test_status_prints_the_lock_group(directory, capsys):
    locked_directory(directory)
    edited_lock(directory, "ui.nav.home")
    with pytest.raises(SystemExit):
        translation_status.main("en", directory)
    assert "## lock: 1" in capsys.readouterr().out


def test_locking_unready_translation_refuses_and_writes_nothing(directory):
    (directory / "en" / PRIVACY_FILE).unlink()
    with pytest.raises(SystemExit) as error:
        lock_translation.main("en", directory)
    assert "замок не ставлю" in str(error.value)
    assert "privacy" in str(error.value)
    assert not (directory / "en" / lock.LOCK_FILE).exists()


def test_locking_ready_translation_writes_the_lock_once(directory, capsys):
    lock_translation.main("en", directory)
    written = lock.load_lock("en", directory)
    first = capsys.readouterr().out
    assert first.strip() == f"Замок en: строк {len(written)}"
    lock_translation.main("en", directory)
    second = capsys.readouterr().out
    assert second == first
    assert lock.load_lock("en", directory) == written


def test_relocking_prints_changed_paths_before_the_count(directory, capsys):
    lock_translation.main("en", directory)
    capsys.readouterr()
    edited_lock(directory, "privacy")
    lock_translation.main("en", directory)
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "Перезаперто, изменилось путей: 1"
    assert lines[1] == "изменён privacy"
    assert lines[2].startswith("Замок en: строк ")
