"""Помощник псевдоперевода: копия каталога языков не тащит настоящий перевод."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests.pseudo_translation import copy_locales, main_language_code


def fake_source(tmp_path):
    """Каталог данных с основным языком ru и «настоящим» английским рядом."""
    source = tmp_path / "data" / "locales"
    (source / "ru").mkdir(parents=True)
    (source / "en").mkdir()
    (tmp_path / "data" / "site.yml").write_text("locales: [ru, en]\n", encoding="utf-8")
    (source / "ru.yml").write_text("code: ru\n", encoding="utf-8")
    (source / "ru" / "privacy.html.j2").write_text("политика", encoding="utf-8")
    (source / "en.yml").write_text("code: en\n", encoding="utf-8")
    (source / "en" / "glossary.yml").write_text("terms: []\n", encoding="utf-8")
    return source


def test_main_language_is_the_first_of_site_yml(tmp_path):
    assert main_language_code(fake_source(tmp_path)) == "ru"


def test_copy_keeps_the_main_language_only(tmp_path):
    copy = copy_locales(tmp_path / "work", fake_source(tmp_path))
    names = sorted(path.relative_to(copy).as_posix() for path in copy.rglob("*"))
    assert names == ["ru", "ru.yml", "ru/privacy.html.j2"]
