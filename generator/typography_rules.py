"""Правила типографа по языкам страницы: какие слова держатся за соседей.

Движок (typography.py) один на все языки; здесь только слова. Язык без записи
в RULES_BY_LANGUAGE типограф не трогает: чужие правила испортили бы его текст.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class LanguageRules:
    short_words: tuple      # слова, за которыми строка не заканчивается
    trailing_particles: tuple  # частицы, которыми строка не начинается
    # Число на конце слова (M22, Morpheus8) держится за следующее слово: в русском
    # да, так собран опубликованный сайт; в английском нет — иначе склейка шире
    # экрана 250 px.
    word_number_glue: bool = True
    # Слова диапазона между числами («3 to 6»): число перед ними держится за слово.
    # Русскому не нужны: «от 3 до 6» склеено правилом числа со словом.
    range_words: tuple = ()
    # Сокращения, за которыми строка не заканчивается, если дальше слово с заглавной
    # буквы: «о. Самуи» не рвётся после «о.». Перед строчной буквой «о.» — конец
    # предложения, склейки нет.
    abbreviations: tuple = ()


# Короткие предлоги, союзы и частицы: строка не должна на них заканчиваться.
RUSSIAN_SHORT_WORDS = (
    "в", "во", "с", "со", "к", "ко", "о", "об", "у", "и", "а", "но",
    "на", "по", "за", "из", "от", "до", "не", "ни",
    "для", "при", "без", "над", "под", "про", "или", "что", "как", "то",
)
# Частицы, которые держатся за слово перед собой.
RUSSIAN_TRAILING_PARTICLES = ("же", "ли", "бы")
# Список взят из ENGLISH_LEADING в typography_rules.py сайта vn.neva.beauty:
# правку переносить в оба сайта.
ENGLISH_SHORT_WORDS = (
    "a", "an", "the", "in", "on", "at", "to", "of", "by", "for", "and", "or",
    "but", "as", "if", "so", "up", "is", "i", "with", "from", "&amp;",
)

# Сокращение «остров» в «(о. Самуи, Таиланд)»; «О.» — то же в начале предложения.
RUSSIAN_ABBREVIATIONS = ("о.", "О.")

ENGLISH_RANGE_WORDS = ("to",)

RULES_BY_LANGUAGE = {
    "ru": LanguageRules(
        RUSSIAN_SHORT_WORDS, RUSSIAN_TRAILING_PARTICLES, abbreviations=RUSSIAN_ABBREVIATIONS),
    "en": LanguageRules(
        ENGLISH_SHORT_WORDS, (), word_number_glue=False, range_words=ENGLISH_RANGE_WORDS),
}
