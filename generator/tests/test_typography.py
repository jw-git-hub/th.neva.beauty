"""Типограф: где ставится неразрывный пробел и что он обязан не тронуть.

Шаг идёт по готовой разметке всех страниц, и ошибается он тихо: склеенный
атрибут или JSON-LD глазами не видно, а поиск и превью ссылок читают именно их.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

import typography
from typography import NBSP, typograph_html
from typography_rules import RULES_BY_LANGUAGE, LanguageRules

RUSSIAN = "ru"
ENGLISH = "en"
WITHOUT_SHORT_WORDS = "xx"


def glued(text, language):
    """Текст абзаца после типографа: так склеивает страницу сборка."""
    return typograph_html(f"<p>{text}</p>", language)[len("<p>"):-len("</p>")]


def test_short_word_holds_the_next_one():
    assert glued("Запись в салон", RUSSIAN) == f"Запись в{NBSP}салон"


def test_short_words_in_a_row_are_all_glued():
    assert glued("и в салоне, и на дому", RUSSIAN) == f"и{NBSP}в{NBSP}салоне, и{NBSP}на{NBSP}дому"


def test_capital_letter_at_sentence_start_counts():
    assert glued("У нас. С поправкой", RUSSIAN) == f"У{NBSP}нас. С{NBSP}поправкой"


def test_part_of_a_longer_word_is_left_alone():
    """«то» в «что-то» и «на» в «она» — не предлоги."""
    assert glued("что-то она знает", RUSSIAN) == "что-то она знает"


def test_dash_stays_with_the_previous_word():
    assert glued("Neva Beauty — Koh Samui", RUSSIAN) == f"Neva Beauty{NBSP}— Koh Samui"


def test_number_stays_with_its_word():
    assert glued("курс 10 процедур, 250 ml", RUSSIAN) == f"курс 10{NBSP}процедур, 250{NBSP}ml"


def test_number_is_not_glued_to_another_number():
    assert glued("с 2025 2026", RUSSIAN) == f"с{NBSP}2025 2026"


def test_particle_stays_with_the_word_before_it():
    assert glued("тот же состав, если бы", RUSSIAN) == f"тот{NBSP}же состав, если{NBSP}бы"


def test_result_is_stable_on_second_pass():
    once = glued("и в то же время — 2 часа", RUSSIAN)
    assert glued(once, RUSSIAN) == once


def test_attributes_keep_plain_spaces():
    html = '<img alt="Мастер в салоне на Самуи"><p>Мастер в салоне</p>'
    assert typograph_html(html, RUSSIAN) == (
        f'<img alt="Мастер в салоне на Самуи"><p>Мастер в{NBSP}салоне</p>')


def test_head_and_json_ld_are_untouched():
    html = ('<head><title>Салон на Самуи — Neva Beauty</title></head>'
            '<body><script type="application/ld+json">{"name": "Уход и стрижка"}</script>'
            '<p>Уход и стрижка</p></body>')
    assert typograph_html(html, RUSSIAN) == html.replace("<p>Уход и стрижка", f"<p>Уход и{NBSP}стрижка")


def test_header_is_not_mistaken_for_head():
    assert typograph_html("<header><p>Запись в салон</p></header>", RUSSIAN) == (
        f"<header><p>Запись в{NBSP}салон</p></header>")


def test_date_placeholder_inside_time_survives():
    """Заглушку даты сборка подменяет после типографа — склеенную она бы не нашла."""
    html = '<span>Обновлена <time datetime="0000-00-00">00 месяца 0000 года</time></span>'
    assert typograph_html(html, RUSSIAN) == html


def test_comment_is_untouched():
    html = "<!-- запись в салон --><p>ok</p>"
    assert typograph_html(html, RUSSIAN) == html


def test_short_word_before_a_link_holds_the_link_text():
    html = '<p>в WhatsApp или <a href="#">Instagram</a></p>'
    assert typograph_html(html, RUSSIAN) == (
        f'<p>в{NBSP}WhatsApp или{NBSP}<a href="#">Instagram</a></p>')


def test_short_word_before_a_block_tag_is_not_glued():
    html = "<p>Запись и </p><div>блок</div>"
    assert typograph_html(html, RUSSIAN) == html


def test_english_short_words_glue():
    assert glued("a day to relax in Samui", ENGLISH) == (
        f"a{NBSP}day to{NBSP}relax in{NBSP}Samui")


def test_russian_prepositions_are_not_glued_in_english():
    assert glued("Запись в салон", ENGLISH) == "Запись в салон"


def test_unknown_language_unchanged():
    html = "<p>Запись в салон — и a day to relax</p>"
    assert typograph_html(html, "xx") == html


def test_empty_particles_do_not_glue_spaces():
    """Пустой список частиц не строит правило: пустая альтернатива склеила бы пробелы
    перед знаками препинания, сущностями и любым тегом."""
    assert glued("one (two) three", ENGLISH) == "one (two) three"
    html = "<p>Book <b>now</b></p>"
    assert typograph_html(html, ENGLISH) == html


@pytest.fixture
def language_without_short_words(monkeypatch):
    monkeypatch.setitem(RULES_BY_LANGUAGE, WITHOUT_SHORT_WORDS, LanguageRules((), ("ли",)))
    typography._patterns_for.cache_clear()
    yield WITHOUT_SHORT_WORDS
    typography._patterns_for.cache_clear()


def test_empty_short_words_do_not_glue_spaces(language_without_short_words):
    """Пустой список коротких слов не строит правило: пустая альтернатива склеила бы
    пробел после любого знака препинания. Остальные правила языка работают."""
    assert glued("Да, нет ли — так", language_without_short_words) == (
        f"Да, нет{NBSP}ли{NBSP}— так")
    html = "<p>Да, <b>нет</b> &amp; так</p>"
    assert typograph_html(html, language_without_short_words) == html


def test_number_ending_a_word_does_not_hold_the_next_english_word():
    """«with the Morpheus8 and Scarlet» одним куском шире колонки на 250 px."""
    assert glued("with the Morpheus8 and Scarlet S", ENGLISH) == (
        f"with{NBSP}the{NBSP}Morpheus8 and{NBSP}Scarlet S")
    assert glued("M22 photorejuvenation", ENGLISH) == "M22 photorejuvenation"


def test_standalone_english_number_holds_its_word():
    assert glued("course of 10 sessions, 1.5 ml, 2,500 pulses", ENGLISH) == (
        f"course of{NBSP}10{NBSP}sessions, 1.5{NBSP}ml, 2,500{NBSP}pulses")


def test_standalone_english_number_does_not_hold_a_short_word():
    """«and ฿15,000 on Morpheus8.» одним куском — 25 знаков, шире ответа FAQ на 250 px."""
    assert glued("and ฿15,000 on Morpheus8.", ENGLISH) == (
        f"and{NBSP}฿15,000 on{NBSP}Morpheus8.")
    assert glued("10 and 20, 15,000 On", ENGLISH) == f"10 and{NBSP}20, 15,000 On"


def test_standalone_english_number_still_holds_a_word_starting_like_a_short_word():
    """«only» и «inches» начинаются с «on» и «in», но это не служебные слова."""
    assert glued("15,000 only, 10 inches, 3 ifs", ENGLISH) == (
        f"15,000{NBSP}only, 10{NBSP}inches, 3{NBSP}ifs")


def test_russian_number_still_holds_a_short_word():
    assert glued("15 000 в салоне, 10 и 20", RUSSIAN) == f"15 000{NBSP}в{NBSP}салоне, 10{NBSP}и{NBSP}20"


def test_russian_number_ending_a_word_still_holds_the_next_word():
    assert glued("M22 и Morpheus 8 в салоне", RUSSIAN) == (
        f"M22{NBSP}и{NBSP}Morpheus 8{NBSP}в{NBSP}салоне")


def test_english_result_is_stable_on_second_pass():
    once = glued("with the Morpheus8 and Scarlet S", ENGLISH)
    assert glued(once, ENGLISH) == once


def test_english_range_is_glued_whole():
    """«bio perm lasts 3 to 6 months» не рвётся после первого числа."""
    assert glued("lasts 3 to 6 months", ENGLISH) == f"lasts 3{NBSP}to{NBSP}6{NBSP}months"
    assert glued("From 30 to 90 Minutes", ENGLISH) == f"From{NBSP}30{NBSP}to{NBSP}90{NBSP}Minutes"
    assert glued("to last 1.5 to 3 years", ENGLISH) == f"to{NBSP}last 1.5{NBSP}to{NBSP}3{NBSP}years"


def test_english_range_glues_only_a_number_before_to_and_a_number():
    assert glued("10 sessions to 20 days, 5 to relax", ENGLISH) == (
        f"10{NBSP}sessions to{NBSP}20{NBSP}days, 5 to{NBSP}relax")
    assert glued("with Morpheus8 to 5 areas", ENGLISH) == f"with{NBSP}Morpheus8 to{NBSP}5{NBSP}areas"


def test_english_range_result_is_stable_on_second_pass():
    once = glued("lasts 3 to 6 months", ENGLISH)
    assert glued(once, ENGLISH) == once


def test_russian_range_is_unchanged_by_the_english_rule():
    assert glued("от 3 до 6 месяцев", RUSSIAN) == f"от{NBSP}3{NBSP}до{NBSP}6{NBSP}месяцев"
    assert glued("lasts 3 to 6 months", RUSSIAN) == f"lasts 3{NBSP}to 6{NBSP}months"
