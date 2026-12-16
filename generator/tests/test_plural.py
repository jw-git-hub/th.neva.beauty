"""Склонение слова при числе: правила языков и Locale.count."""
import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from locales import load_locale
from plural import FORMS, RULES, forms, plural_form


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


def test_forms_are_the_forms_of_the_rule():
    assert forms("east_slavic") == ("one", "few", "many")
    assert forms("english") == ("one", "many")


def test_forms_unknown_rule_raises():
    with pytest.raises(ValueError, match="klingon"):
        forms("klingon")


def test_forms_and_rules_name_the_same_rules():
    assert set(FORMS) == set(RULES)


@pytest.mark.parametrize("rule", sorted(RULES))
def test_plural_form_is_always_one_of_the_forms_of_the_rule(rule):
    assert {plural_form(count, rule) for count in range(300)} == set(forms(rule))


def test_locale_count_in_english_has_only_one_and_many(tmp_path):
    locale = replace(load_locale("ru"), plural_rule="english", ui={
        "count.position.one": "{count} item", "count.position.many": "{count} items"})
    assert [locale.count("count.position", n) for n in (1, 2, 24)] == [
        "1 item", "2 items", "24 items"]
