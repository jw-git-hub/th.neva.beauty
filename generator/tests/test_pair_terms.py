"""Обязательные термины глоссария: каждому русскому термину — своё вхождение слова required,
дефис и пробел внутри слова-фразы равны, окончания допустимы у каждого её слова.

Образец — test_pair_terms_count vn.neva.beauty (там unittest и настоящий глоссарий).
Здесь глоссарий — маленький файл во временном каталоге.
"""
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pair_terms
import translation_pairs as tp

GLOSSARY = {"terms": [
    {"ru": "Коррекция фигуры", "required": "non-surgical", "section": "Услуги"},
    {"ru": "Лифтинг и омоложение", "required": "non-surgical", "section": "Услуги"},
    {"ru": "безоперационный", "required": "non-surgical", "section": "Тексты"},
    {"ru": "Восстановление", "required": "recovery"},
    {"ru": "Длительное восстановление", "required": "recovery"},
    {"ru": "Эндосфера-терапия", "required": "Endosphere", "section": "Услуги"},
    {"ru": "Эндосфера-терапия", "required": "Endosphere", "section": "Тексты"},
    {"ru": "LPG-массаж", "required": "LPG"},
    {"ru": "Игольчатый RF-лифтинг", "required": "RF"},
    {"ru": "Игольчатый RF-лифтинг Morpheus 8", "required": "Morpheus8"},
    {"ru": "Очно", "required": "in person"},
    {"ru": "Наращивание", "required": "build up"},
    {"ru": "Без операции", "required": "non-surgical"},
    {"ru": "консультация специалиста", "required": "consultation",
     "ru_match": r"консультац\S*\s+специалист"},
    {"ru": "Ёмкость", "required": "capacity", "ru_match": "Ёмкост"},
]}
PATH = "services.x.faq[0].a"
TWO_TERMS = "Коррекция фигуры, лифтинг и омоложение — в Neva Beauty."
ONE_NON_SURGICAL = "Non-surgical body contouring, face lift and rejuvenation."


@pytest.fixture(scope="module")
def terms(tmp_path_factory):
    directory = tmp_path_factory.mktemp("locales")
    (directory / "en").mkdir()
    (directory / "en" / pair_terms.GLOSSARY_FILE).write_text(
        yaml.safe_dump(GLOSSARY, allow_unicode=True), encoding="utf-8")
    return pair_terms.load_terms("en", directory)


def problems_of(terms, ru, en, exceptions=()):
    return tp.pair_problems([tp.Pair(PATH, ru, en, tp.CHECKS_OF_PAGE)], terms, list(exceptions))


def counted(terms, ru, word):
    return [term.ru for term, _ in pair_terms.required_terms(ru, terms) if term.required == word]


def test_no_glossary_means_no_required_terms(tmp_path):
    assert pair_terms.load_terms("en", tmp_path) == ()


def test_only_entries_with_required_are_loaded(tmp_path):
    (tmp_path / "en").mkdir()
    (tmp_path / "en" / pair_terms.GLOSSARY_FILE).write_text(
        "terms:\n  - {ru: Лицо, en: face}\n  - {ru: Тело, en: body, required: body}\n",
        encoding="utf-8")
    assert [term.ru for term in pair_terms.load_terms("en", tmp_path)] == ["Тело"]


def test_second_term_needs_its_own_occurrence(terms):
    assert problems_of(terms, TWO_TERMS, ONE_NON_SURGICAL) == [
        f"{PATH}: термины: в русском «коррекция фигуры» (термин «Коррекция фигуры»), "
        "«лифтинг и омоложение» (термин «Лифтинг и омоложение»), "
        "в переводе «non-surgical» только 1 из 2 — по одному на термин"]


def test_two_occurrences_pass(terms):
    english = "Non-surgical body contouring and a non-surgical face lift & rejuvenation."
    assert problems_of(terms, TWO_TERMS, english) == []


def test_no_occurrence_names_every_term(terms):
    assert problems_of(terms, TWO_TERMS, "Body contouring, face lift and rejuvenation.") == [
        f"{PATH}: термины: в русском «коррекция фигуры» (термин «Коррекция фигуры»), "
        "«лифтинг и омоложение» (термин «Лифтинг и омоложение»), в переводе нет «non-surgical»"]


def test_adjective_and_section_name_are_two_terms(terms):
    assert counted(terms, "Все они безоперационные. Коррекция фигуры.", "non-surgical") == [
        "Коррекция фигуры", "безоперационный"]


def test_term_inside_longer_term_counts_once(terms):
    ru = "Не требует длительного восстановления."
    assert counted(terms, ru, "recovery") == ["Длительное восстановление"]
    assert problems_of(terms, ru, "No lengthy recovery is needed.") == []


def test_term_apart_from_longer_term_counts_separately(terms):
    ru = "Восстановление быстрое, без длительного восстановления."
    assert counted(terms, ru, "recovery") == ["Восстановление", "Длительное восстановление"]
    assert len(problems_of(terms, ru, "A quick recovery, no lengthy downtime.")) == 1


def test_same_term_in_two_glossary_sections_counts_once(terms):
    assert problems_of(terms, "Эндосфера-терапия", "Endosphere therapy") == []


def test_repeated_term_counts_once(terms):
    ru = "LPG-массаж для тела. LPG-массаж для лица."
    assert problems_of(terms, ru, "LPG massage for the body and for the face.") == []


def test_term_inside_term_of_other_word_still_counts(terms):
    ru = "Игольчатый RF-лифтинг Morpheus 8"
    assert counted(terms, ru, "RF") == ["Игольчатый RF-лифтинг"]
    assert counted(terms, ru, "Morpheus8") == ["Игольчатый RF-лифтинг Morpheus 8"]
    assert problems_of(terms, ru, "Morpheus8 RF microneedling") == []
    assert len(problems_of(terms, ru, "Morpheus8 microneedling")) == 1


def test_term_exception_lifts_count_finding(terms):
    exception = {"path": PATH, "check": "terms", "term": "non-surgical", "reason": "намеренно"}
    assert problems_of(terms, TWO_TERMS, ONE_NON_SURGICAL, [exception]) == []


def test_shortfall_is_terms_minus_present(terms):
    missing = pair_terms.missing_words(TWO_TERMS, ONE_NON_SURGICAL, terms)
    assert [(item.required, item.present, item.shortfall) for item in missing] == [
        ("non-surgical", 1, 1)]


def test_enough_occurrences_give_nothing(terms):
    assert pair_terms.missing_words(TWO_TERMS, "non-surgical, Non-Surgical rejuvenation", terms) == []


@pytest.mark.parametrize("english", [
    "A visit in person.", "An in-person visit.", "IN  PERSON only.", "Come in person.",
    "An in‑person visit."])
def test_hyphen_and_space_between_words_of_a_phrase_are_equal(terms, english):
    assert problems_of(terms, "Очно", english) == []


@pytest.mark.parametrize("english", ["A visit inperson.", "In the person.", "A person in."])
def test_phrase_words_stay_separate_words(terms, english):
    assert len(problems_of(terms, "Очно", english)) == 1


@pytest.mark.parametrize("english", ["It builds up.", "Building up fast.", "build-up", "Builds-up"])
def test_endings_are_allowed_on_every_word_of_a_phrase(terms, english):
    assert problems_of(terms, "Наращивание", english) == []


@pytest.mark.parametrize("english", ["A buildup of tension.", "It was built up."])
def test_ending_does_not_glue_a_phrase_into_other_word(terms, english):
    assert len(problems_of(terms, "Наращивание", english)) == 1


def test_non_surgical_matches_spaced_and_hyphenated(terms):
    for english in ("non surgical", "Non-Surgical", "non-surgically done"):
        assert problems_of(terms, "Без операции", english) == [], english
    assert len(problems_of(terms, "Без операции", "nonsurgical")) == 1


def test_ru_match_keeps_the_meaning_of_non_space_class(terms):
    assert counted(terms, "Консультация специалиста", "consultation") == ["консультация специалиста"]


def test_missing_word_is_named_for_ru_match_term(terms):
    missing = pair_terms.missing_words("Консультация специалиста", "A visit to a specialist.", terms)
    assert [word.required for word in missing] == ["consultation"]


def test_ru_match_with_capital_yo_recognises_text_with_ye(terms):
    assert counted(terms, "Емкость", "capacity") == ["Ёмкость"]
