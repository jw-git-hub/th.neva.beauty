"""Где в разметке страницы услуги стоят строки и цены прайса — общее для проверок.

Строка прайса — строка таблицы раздела, а набор (сет) — карточка списка над таблицей:
для проверок это одна последовательность «позиция → цена» в порядке страницы.
"""
PRICE_ROW = "tr.pricelist__row"
PRICE_VALUE = ".pricelist__price"
COMBO_ITEM = "li.combo"
COMBO_VALUE = ".combo__price"
PRICE_ROW_SELECTOR = f"{PRICE_ROW}, {COMBO_ITEM}"
PRICE_CELL_SELECTOR = f"{PRICE_ROW} {PRICE_VALUE}, {COMBO_ITEM} {COMBO_VALUE}"
