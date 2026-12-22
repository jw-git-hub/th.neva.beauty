"""Типограф: неразрывные пробелы там, где перенос строки портит чтение.

Браузер переносит строку по любому пробелу: предлог остаётся в конце строки,
тире уезжает в начало следующей, число отрывается от слова. На телефоне таких
мест сотни — 621 перенос после короткого слова на ширине 390 px (замер задачи
141). Шаг работает по готовой разметке страницы и трогает только текст между
тегами: атрибуты, <head>, скрипты и JSON-LD остаются как есть, поэтому поиск,
превью ссылок и разметка читают прежние строки. llms.txt типограф не проходит.

Диапазон «3–5» держится вместе не символом, а разметкой: обёртка
<span class="nw"> с white-space:nowrap (base.css). Невидимый символ после тире
попал бы в скопированный текст, поиск по странице и озвучку; обёртка текста не
меняет. Работает она только там, где типограф видит текст между тегами.
"""
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional

from typography_rules import RULES_BY_LANGUAGE

NBSP = "\u00a0"

# Элементы, чьё содержимое не текст для чтения: служебная часть документа, код,
# иконки. <time> здесь из-за сборки: в нём стоит заглушка даты, которую подменяют
# уже после типографа, и склеенную заглушку подмена бы не нашла.
PROTECTED_TAGS = ("head", "script", "style", "pre", "code", "textarea", "time", "svg")
# Строчные теги: слово перед таким тегом и слово внутри него стоят в одной строке.
INLINE_TAGS = frozenset(("a", "strong", "em", "b", "i", "span"))

_BEFORE_DASH_RE = re.compile(r" (?=—)")
_NUMBER_WORD_RE = re.compile(r"(?<=\d) (?=[^\W\d_])")
# Число само по себе (10 sessions, 1.5 ml): без числа на конце слова (M22, Morpheus8).
# Часть выражения — слово, перед которым склейки нет: служебное слово держится за свой
# следующий сосед, а не за число («฿15,000 on Morpheus8.» иначе одна цепочка в 25 знаков).
_STANDALONE_NUMBER_WORD = r"\b(\d+(?:[.,]\d+)*) (?=(?!(?:{short})(?![\w-]))[^\W\d_])"

# Диапазон «3 to 6»: первое число держит слово диапазона, если за ним снова число.
# Слово после него к этому моменту уже склеено с числом (пробел или NBSP).
_RANGE_NUMBER_WORD = r"\b(\d+(?:[.,]\d+)*) (?=(?:{words})[ \u00a0]\d)"

# Диапазон чисел через короткое тире без пробелов: «3–5», «1,5–2», «10:00–18:00»,
# «฿400–฿2,100». Слева и справа число, у каждого может стоять знак валюты. Длинное
# тире и тире с пробелами — другие знаки, их перенос допустим.
NO_BREAK_CLASS = "nw"
_NO_BREAK_OPEN = f'<span class="{NO_BREAK_CLASS}">'
_CURRENCY = "฿$€£₽¥"
_RANGE_NUMBER = rf"[{_CURRENCY}]?\d+(?:[.,:]\d+)*"
_RANGE_RE = re.compile(rf"(?<![\w.,:]){_RANGE_NUMBER}–{_RANGE_NUMBER}(?!\w)")

_PROTECTED_RE = re.compile(
    rf"<!--.*?-->|<({'|'.join(PROTECTED_TAGS)})\b[^>]*>.*?</\1\s*>",
    re.DOTALL | re.IGNORECASE)
_TAG_RE = re.compile(r"(<[^>]+>)")
_OPENING_TAG_NAME_RE = re.compile(r"<([a-zA-Z][a-zA-Z0-9]*)")


@dataclass(frozen=True)
class _LanguagePatterns:
    """Выражения языка; None — у языка нет такого правила."""
    after_short: Optional[re.Pattern]
    short_at_end: Optional[re.Pattern]
    before_particle: Optional[re.Pattern]
    number_word: tuple  # (выражение, замена) склейки числа со словом
    number_range: Optional[re.Pattern]
    after_abbreviation: Optional[re.Pattern]


def _alternation(words):
    return "|".join(re.escape(word) for word in words)


def _number_word_rule(rules):
    """(выражение, замена) склейки числа со словом: в языке с флагом
    word_number_glue число на конце слова (M22) тоже держит следующее слово."""
    if rules.word_number_glue:
        return _NUMBER_WORD_RE, NBSP
    short = _alternation(rules.short_words) or "(?!)"
    standalone = re.compile(_STANDALONE_NUMBER_WORD.format(short=short), re.IGNORECASE)
    return standalone, rf"\1{NBSP}"


def _number_range_rule(rules):
    """Выражение склейки первого числа диапазона со словом; None — у языка слов диапазона нет."""
    if not rules.range_words:
        return None
    return re.compile(_RANGE_NUMBER_WORD.format(words=_alternation(rules.range_words)), re.IGNORECASE)


def _abbreviation_rule(rules):
    """Сокращение и слово с заглавной буквы после него; без IGNORECASE — заглавная
    буква здесь и есть признак, что предложение продолжается."""
    if not rules.abbreviations:
        return None
    return re.compile(rf"(?<![\w-])({_alternation(rules.abbreviations)}) (?=[A-ZА-ЯЁ])")


def _build_patterns(rules):
    """Пустой список слов не строит правило: пустая альтернатива «(?:)»
    склеила бы пробелы перед знаками препинания, сущностями и любым тегом."""
    after_short = short_at_end = before_particle = None
    if rules.short_words:
        short = _alternation(rules.short_words)
        # Слово целиком: перед ним не буква и не дефис («что-то» — не союз «то»).
        after_short = re.compile(rf"(?<![\w-])({short}) (?=\S)", re.IGNORECASE)
        short_at_end = re.compile(rf"(?<![\w-])({short}) $", re.IGNORECASE)
    if rules.trailing_particles:
        particles = _alternation(rules.trailing_particles)
        before_particle = re.compile(rf" (?=(?:{particles})(?![\w-]))", re.IGNORECASE)
    number_word = _number_word_rule(rules)
    number_range = _number_range_rule(rules)
    return _LanguagePatterns(
        after_short, short_at_end, before_particle, number_word, number_range,
        _abbreviation_rule(rules))


@lru_cache(maxsize=None)
def _patterns_for(lang):
    """Выражения языка страницы; None — правил языка нет, текст не трогаем."""
    rules = RULES_BY_LANGUAGE.get(lang)
    return _build_patterns(rules) if rules else None


def _glue_rule(pattern, text):
    return pattern.sub(rf"\1{NBSP}", text) if pattern else text


def _glue_with(patterns, text):
    text = _glue_rule(patterns.after_short, text)
    text = _BEFORE_DASH_RE.sub(NBSP, text)
    number_pattern, number_replacement = patterns.number_word
    text = number_pattern.sub(number_replacement, text)
    text = _glue_rule(patterns.number_range, text)
    if patterns.before_particle:
        text = patterns.before_particle.sub(NBSP, text)
    return _glue_rule(patterns.after_abbreviation, text)


def _wrap_ranges(text):
    return _RANGE_RE.sub(lambda match: f"{_NO_BREAK_OPEN}{match.group(0)}</span>", text)


def _opens_inline(tag):
    name = _OPENING_TAG_NAME_RE.match(tag)
    return bool(name) and name.group(1).lower() in INLINE_TAGS


def _glue_markup(markup, patterns):
    """Кусок разметки без защищённых элементов: теги как есть, текст склеен."""
    tokens = _TAG_RE.split(markup)  # чётные — текст, нечётные — теги
    for index in range(0, len(tokens), 2):
        text = _glue_with(patterns, tokens[index])
        previous_tag = tokens[index - 1] if index else ""
        if previous_tag != _NO_BREAK_OPEN:  # диапазон в обёртке уже обёрнут
            text = _wrap_ranges(text)
        next_tag = tokens[index + 1] if index + 1 < len(tokens) else ""
        if _opens_inline(next_tag):
            # «или <a>Instagram</a>»: слово после предлога уже внутри тега.
            text = _glue_rule(patterns.short_at_end, text)
        tokens[index] = text
    return "".join(tokens)


def typograph_html(html, lang):
    """Страница с типографикой по правилам языка lang: текст между тегами склеен,
    защищённое не тронуто. Язык без правил — страница без изменений."""
    patterns = _patterns_for(lang)
    if patterns is None:
        return html
    parts, position = [], 0
    for protected in _PROTECTED_RE.finditer(html):
        parts.append(_glue_markup(html[position:protected.start()], patterns))
        parts.append(protected.group(0))
        position = protected.end()
    parts.append(_glue_markup(html[position:], patterns))
    return "".join(parts)
