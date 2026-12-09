"""Язык сайта как сменная деталь: загрузка файла языка и строки интерфейса."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from locales import Locale, load_locale

NBSP = "\xa0"  # неразрывный пробел, как в build.py
UNSAFE_CHARS = "&<>\"'"


def make_locale(ui):
    return Locale(code="xx", html_lang="xx", og_locale="xx_XX", url_prefix="", ui=ui)


def test_t_unknown_key_raises():
    with pytest.raises(KeyError, match="nav.nope"):
        load_locale("ru").t("nav.nope")


def test_t_missing_param_raises():
    with pytest.raises(KeyError):
        make_locale({"price.from": "от {price}"}).t("price.from")


def test_load_locale_code_mismatch_raises(tmp_path):
    (tmp_path / "xx.yml").write_text(
        "code: ru\nhtml_lang: ru\nog_locale: ru_RU\nurl_prefix: \"\"\nui: {}\n",
        encoding="utf-8")
    with pytest.raises(ValueError):
        load_locale("xx", tmp_path)


def test_format_from_uses_locale_string():
    locale = make_locale({"price.from": "from {price}"})
    assert locale.format_from("4 000 ฿") == "from 4 000 ฿"


def test_ru_ui_has_no_escaped_chars():
    """Автоэкранирование Jinja превратило бы такой символ в &#34; и сдвинуло байты страниц."""
    bad = {key: text for key, text in load_locale("ru").ui.items()
           if any(char in text for char in UNSAFE_CHARS)}
    assert bad == {}


def test_ru_price_from_keeps_non_breaking_space():
    assert load_locale("ru").format_from("2500") == f"от{NBSP}2500"
