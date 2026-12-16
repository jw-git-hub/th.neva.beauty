"""Склонение слова при числе: какая из форм («one», «few», «many») подходит числу.

Модуль только у th: в vn.neva.beauty слов при числе нет. Когда понадобится — перенести
туда как копию. Правило названо в файле языка (plural_rule); сами слова — строки ui
(`count.<слово>.<форма>`), здесь только выбор формы и список форм правила.
"""
LAST_DIGIT_ONE = 1
LAST_DIGIT_FEW = range(2, 5)
ELEVEN = 11
TWELVE_TO_FOURTEEN = range(12, 15)


def _east_slavic(count):
    """1 позиция, 2–4 позиции, 5–20 позиций, 21 позиция: форма по последней цифре,
    кроме чисел на 11–14, которые всегда «много»."""
    last_digit, last_two_digits = count % 10, count % 100
    if last_digit == LAST_DIGIT_ONE and last_two_digits != ELEVEN:
        return "one"
    if last_digit in LAST_DIGIT_FEW and last_two_digits not in TWELVE_TO_FOURTEEN:
        return "few"
    return "many"


def _english(count):
    return "one" if count == 1 else "many"


RULES = {"east_slavic": _east_slavic, "english": _english}
# Формы каждого правила: строка при числе есть ровно для них (у английского формы few нет).
FORMS = {"east_slavic": ("one", "few", "many"), "english": ("one", "many")}


def _known_rule(rule):
    if rule not in RULES:
        raise ValueError(f"Неизвестное правило склонения {rule!r}, есть {sorted(RULES)}")
    return rule


def forms(rule: str) -> tuple[str, ...]:
    """Формы слова при числе по правилу языка. Неизвестное правило — ошибка."""
    return FORMS[_known_rule(rule)]


def plural_form(count: int, rule: str) -> str:
    """Форма слова при числе по правилу языка. Неизвестное правило — ошибка:
    молча выбранная форма дала бы «24 позиций» на странице."""
    return RULES[_known_rule(rule)](count)
