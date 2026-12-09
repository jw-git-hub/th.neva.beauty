"""Плейсхолдеры {price:...} в текстах: указатель позиций прайса и подстановка цены.

Модуль знает только сам плейсхолдер и указатель позиций; разбор строки цены
и её вид на странице — в pricing.py и price_display.py.
"""
import re

from price_display import paired_items, shown_price
from typography import NBSP

# Цена позиции прайса прямо в тексте: {price:слаг-услуги:Точное название позиции}.
# Цифры в content.yml не дублируются — их подставляет сборка из prices.json,
# поэтому текст не может разойтись с прайсом.
# Позицию с неуникальным названием уточняют секцией прайса или подписью строки
# после «|»: {price:biozavivka-volos:Длинные волосы со стрижкой|До поясницы}.
# Разделитель не двоеточие: в названиях позиций оно встречается — «Диспорт (1:3)».
_PRICE_TOKEN_RE = re.compile(r"\{price:([a-z0-9-]+):([^}|]+)(?:\|([^}]+))?\}")


AMBIGUOUS_PRICE = None  # название позиции встречается у услуги дважды — цену не выбрать


def _index_keys(slug, master_section, master_item):
    """Ключи позиции: по названию, затем с уточнением — секцией или подписью строки."""
    keys = [(slug, master_item["name"])]
    for qualifier in (master_section["section"], master_item["desc"]):
        if qualifier:
            keys.append((slug, master_item["name"], qualifier))
    return keys


def price_index(master_prices, prices, locale):
    """Указатель «слаг услуги + название позиции → цена строкой» по всему прайсу.

    Одно название в двух секциях прайса (зоны РФ-лифтинга у Morpheus 8 и Scarlet S,
    чистка спины для женщин и мужчин) — цены разные, и выбрать за автора текста
    нельзя. Такой ключ помечается и роняет сборку при обращении к нему, а адресовать
    строку можно уточнённым ключом «название + секция» или «название + подпись».

    Ключи — русский мастер (master_prices): плейсхолдеры в переводе несут русские названия
    позиций. Показ — прайс языка (prices): слово-цена переведена только в нём. Слово «от»
    открытой цены берётся из языка страницы (locale)."""
    index = {}
    for slug in master_prices:
        for master_section, master_item, item in paired_items(master_prices, prices, slug):
            # Та же типографика, что в таблице: иначе одна сумма выглядит
            # «30 000 ฿» в прайсе и «30000 ฿» в тексте на той же странице.
            price = shown_price(item, locale)
            for key in _index_keys(slug, master_section, master_item):
                index[key] = AMBIGUOUS_PRICE if key in index else price
    return index


def render_prices(text, index):
    """Подставляет цены вместо {price:...}.

    Неизвестная или неоднозначная позиция роняет сборку: молча оставленный
    плейсхолдер ушёл бы и в текст страницы, и в JSON-LD, а молча выбранная
    цена разошлась бы с прайсом."""
    def replace(match):
        slug, name, qualifier = match.group(1), match.group(2), match.group(3)
        key = (slug, name, qualifier) if qualifier else (slug, name)
        label = f"{name}|{qualifier}" if qualifier else name
        if key not in index:
            raise KeyError(f"нет позиции прайса {label!r} у услуги {slug!r}")
        if index[key] is AMBIGUOUS_PRICE:
            raise KeyError(f"позиция прайса {label!r} у услуги {slug!r} встречается "
                           "дважды с разными ценами — уточните строку секцией прайса "
                           "или подписью: {price:слаг:Название|Уточнение}")
        # Пробелы внутри цены — неразрывные: в потоке текста «2000 ฿» иначе
        # разрывается переносом строки и знак бата уезжает на следующую строку.
        return index[key].replace(" ", NBSP)
    return _PRICE_TOKEN_RE.sub(replace, text)


def render_page_prices(entry, index):
    """Подставляет цены в тексты страницы — лид первого экрана и описание для поиска.

    Оба уходят дальше по сборке: лид — в описание Service, описание — в сниппет
    и Open Graph. Цены подставляются здесь, до сборки графа, чтобы во всех трёх
    местах стояла одна цифра из прайса."""
    for field in ("intro", "seo_desc"):
        entry[field] = render_prices(entry[field], index)
