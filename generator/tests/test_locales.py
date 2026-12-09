"""Язык сайта как сменная деталь: загрузка файла языка и строки интерфейса."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from locales import Locale, load_locale

NBSP = "\xa0"  # неразрывный пробел, как в build.py
UNSAFE_CHARS = "&<>\"'"
MINIMAL_LOCALE_YAML = (
    "code: {code}\nhtml_lang: ru\nog_locale: ru_RU\nurl_prefix: \"\"\n"
    "months: [a, b, c, d, e, f, g, h, i, j, k, l]\nplural_rule: east_slavic\nui: {{}}\n")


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
        MINIMAL_LOCALE_YAML.format(code="ru"), encoding="utf-8")
    with pytest.raises(ValueError, match="ожидался 'xx'"):
        load_locale("xx", tmp_path)


def test_load_locale_without_months_raises(tmp_path):
    (tmp_path / "xx.yml").write_text(
        "code: xx\nhtml_lang: xx\nog_locale: xx_XX\nurl_prefix: \"\"\nui: {}\n",
        encoding="utf-8")
    with pytest.raises(ValueError, match="months"):
        load_locale("xx", tmp_path)


def test_ru_locale_carries_months_and_plural_rule():
    locale = load_locale("ru")
    assert len(locale.months) == 12
    assert locale.months[7] == "августа"
    assert locale.plural_rule == "east_slavic"


def test_format_from_uses_locale_string():
    locale = make_locale({"price.from": "from {price}"})
    assert locale.format_from("4 000 ฿") == "from 4 000 ฿"


def test_ru_ui_has_no_escaped_chars():
    """Автоэкранирование Jinja превратило бы такой символ в &#34; и сдвинуло байты страниц."""
    # llms.txt — простой текст, шаблон его не экранирует: markdown-цитата «> » там законна.
    bad = {key: text for key, text in load_locale("ru").ui.items()
           if not key.startswith("llms.") and any(char in text for char in UNSAFE_CHARS)}
    assert bad == {}


def test_ru_price_from_keeps_non_breaking_space():
    assert load_locale("ru").format_from("2500") == f"от{NBSP}2500"
