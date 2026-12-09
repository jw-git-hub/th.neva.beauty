"""Склонение слова при числе: правила языков и Locale.count."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from locales import load_locale
from plural import plural_form


@pytest.mark.parametrize("count, form", [
    (0, "many"), (1, "one"), (2, "few"), (4, "few"), (5, "many"), (11, "many"), (12, "many"),
    (14, "many"), (21, "one"), (24, "few"), (25, "many"), (111, "many"), (112, "many"),
])
def test_plural_east_slavic(count, form):
    assert plural_form(count, "east_slavic") == form


@pytest.mark.parametrize("count, form", [(0, "many"), (1, "one"), (2, "many"), (11, "many"), (21, "many")])
def test_plural_english(count, form):
    assert plural_form(count, "english") == form


def test_plural_unknown_rule_raises():
    with pytest.raises(ValueError, match="klingon"):
        plural_form(1, "klingon")


def test_locale_count_agrees_word_with_number():
    """«24 позиций» — ошибка согласования, которую видно в первой же строке раздела."""
    locale = load_locale("ru")
    assert [locale.count("count.position", n) for n in (1, 2, 5, 11, 12, 18, 21, 24, 25, 111, 112)] == [
        "1 позиция", "2 позиции", "5 позиций", "11 позиций", "12 позиций", "18 позиций",
        "21 позиция", "24 позиции", "25 позиций", "111 позиций", "112 позиций"]
