"""Накладка перевода на русский мастер: content.yml и products.yml.

Копия модуля vn.neva.beauty: правку переносить в оба сайта.
Отличия th: список переводимых полей задаётся параметром fields — у страниц (CONTENT_FIELDS)
и у витрины (PRODUCT_FIELDS) он свой, а не одной константой; поля, которые решает мастер
(MASTER_DECIDED_PATHS — официальные названия товаров), в переводе не допускаются;
source_strings принимает список полей так же, как merge_translation, и не отдаёт ни
поля, которые решает мастер, ни пустые листья мастера (у них перевода нет); замок перевода
(translation_lock) не перенесён — он относится к этапу 12.

Перевод хранит только переводимые поля и повторяет пути мастера. Всё остальное —
идентификаторы, картинки, состав разделов, ключи позиций прайса — берётся из мастера,
поэтому структура языков не может разойтись. Проблемы собираются все сразу: список
целиком — это задание на перевод, чинить по одной ошибке за сборку нельзя.

Поле мастера, которое видно на странице, но не попало в список, — находка: страница
осталась бы с русским текстом. Сверка списков с настоящими файлами — tests/test_overlay.py.
"""
import copy

from locales import LIST_INDEX_RE

# Поля content.yml, которые видит посетитель. Из мастера без перевода остаются slug,
# services, related, icon, image, hero_image, popular[].name (ключ позиции прайса: цена
# ищется по нему, а на карточке стоит название позиции из прайса языка) и category
# (taxonomy перезаписывает его названием раздела).
CONTENT_FIELDS = (
    "seo_title", "seo_desc", "og_title", "title", "h1", "nav_label", "intro", "booking_title",
    "hero_kicker", "hero_title_lines", "hero_sub", "hero_image_alt", "image_alt", "about_lead",
    "benefits_title", "overview_title", "overview_note", "price_title", "price_note",
    "duration", "sun", "included", "course", "effect", "q", "a", "text", "label", "columns",
    "cells", "llms_description",
)
# Поля products.yml. Из мастера без перевода остаются slug, services, icon, image, name
# (бренд), volume, price, source — торговые названия, числа и адреса.
PRODUCT_FIELDS = (
    "seo_title", "seo_desc", "h1", "intro", "booking_title", "booking_lead", "booking_eyebrow",
    "booking_rule", "steps_title", "services_title", "faq_title", "title", "text", "q", "a",
    "heading", "lead", "kind", "desc", "image_alt",
)
# Список-перевод другой длины допустим только здесь: строки заголовка переносятся
# по-своему. У остальных списков (columns и cells таблицы сравнения) ячейка стоит под
# столбцом по номеру, и короткий или длинный перевод сломал бы строку таблицы.
FREE_LENGTH_FIELDS = ("hero_title_lines",)
# Пути (без номеров списков), которые решает мастер: поле называется как переводимое
# (title), но здесь это официальное название товара — как на упаковке, латиницей.
# Значение берётся из мастера, а перевод его не содержит. Другие title (шаги, FAQ) переводятся.
MASTER_DECIDED_PATHS = ("brands[].products[].title",)
LINE_SEPARATOR = "\n"  # строки заголовка в source_strings склеиваются в один текст
ROOT_NAME = "накладка"
UNTRANSLATABLE = "поле не переводится, в переводе его быть не должно"


def _join(path, key):
    return f"{path}.{key}" if path else str(key)


def is_container(value):
    """Словарь или непустой список словарей: внутрь накладка заходит по той же форме."""
    return isinstance(value, dict) or (
        isinstance(value, list) and bool(value) and all(isinstance(item, dict) for item in value))


def is_master_only(path):
    """Путь решает мастер: перевода у него нет. Номера списков в пути не учитываются."""
    return LIST_INDEX_RE.sub("[]", path) in MASTER_DECIDED_PATHS


def _is_empty(value):
    """Пустой лист: "", [] или null — ключ без значения в YAML (`booking_rule:`)."""
    return value is None or value == "" or value == []


def _is_text(value):
    return isinstance(value, str) and bool(value.strip())


def _list_problem(source, translation, path, key):
    if not (isinstance(translation, list) and translation and all(map(_is_text, translation))):
        return f"{path}: перевод должен быть непустым списком строк"
    if key not in FREE_LENGTH_FIELDS and len(translation) != len(source):
        return f"{path}: в мастере {len(source)} элементов, в переводе {len(translation)}"
    return None


def _leaf_problem(source, translation, path, key):
    if isinstance(source, list):
        return _list_problem(source, translation, path, key)
    return None if _is_text(translation) else f"{path}: перевод должен быть непустой строкой"


def _merge_empty_leaf(source, overlay, key, path, problems):
    """Лист, пустой в мастере: ключ необязателен, а текст в переводе — проблема."""
    if key in overlay and not _is_empty(overlay[key]):
        problems.append(f"{path}: в мастере пусто — перевод тоже пустой")
    return copy.deepcopy(source)


def _merge_leaf(source, overlay, key, path, problems):
    if _is_empty(source):
        return _merge_empty_leaf(source, overlay, key, path, problems)
    if key not in overlay:
        problems.append(f"{path}: нет перевода")
        return copy.deepcopy(source)
    problem = _leaf_problem(source, overlay[key], path, key)
    if problem:
        problems.append(problem)
        return copy.deepcopy(source)
    return copy.deepcopy(overlay[key])


def _merge_untranslated(value, overlay, key, path, problems):
    if key in overlay:
        problems.append(f"{path}: {UNTRANSLATABLE}")
    return copy.deepcopy(value)


def _merge_field(key, value, overlay, path, problems, fields):
    if is_master_only(path):
        return _merge_untranslated(value, overlay, key, path, problems)
    if key in fields:
        return _merge_leaf(value, overlay, key, path, problems)
    if is_container(value):
        return _merge_node(value, overlay.get(key), path, problems, fields)
    return _merge_untranslated(value, overlay, key, path, problems)


def _merge_dict(master, overlay, path, problems, fields):
    if not isinstance(overlay, dict):
        if overlay is not None:
            problems.append(f"{path}: в переводе должен быть словарь")
        overlay = {}
    problems += [f"{_join(path, key)}: лишний ключ — в мастере его нет"
                 for key in sorted(set(overlay) - set(master), key=str)]
    return {key: _merge_field(key, value, overlay, _join(path, key), problems, fields)
            for key, value in master.items()}


def _merge_list(master, overlay, path, problems, fields):
    if overlay is None:
        overlay = [None] * len(master)
    elif not isinstance(overlay, list) or len(overlay) != len(master):
        size = len(overlay) if isinstance(overlay, list) else "не список"
        problems.append(f"{path}: в мастере {len(master)} элементов, в переводе {size}")
        return copy.deepcopy(master)  # элементы без пары не разбираются: проблема уже названа
    return [_merge_node(item, patch, f"{path}[{index}]", problems, fields)
            for index, (item, patch) in enumerate(zip(master, overlay))]


def _merge_node(master, overlay, path, problems, fields):
    if isinstance(master, list):
        return _merge_list(master, overlay, path, problems, fields)
    return _merge_dict(master, overlay, path, problems, fields)


def merge_translation(master, overlay, fields, source=ROOT_NAME):
    """Мастер + накладка → (тексты языка, все проблемы перевода). Мастер не меняется.
    fields — переводимые поля этого мастера (CONTENT_FIELDS или PRODUCT_FIELDS); source —
    как назвать накладку в сообщении о её корне (файл языка)."""
    problems = []
    if not isinstance(overlay, dict) and overlay is not None:
        problems.append(f"{source}: в переводе должен быть словарь")
        overlay = {}
    merged = _merge_node(master, overlay, "", problems, fields)
    return merged, problems


def _source_text(value):
    return LINE_SEPARATOR.join(value) if isinstance(value, list) else value


def _collect_sources(node, path, fields, result):
    items = node.items() if isinstance(node, dict) else enumerate(node)
    for key, value in items:
        key_path = _join(path, key) if isinstance(node, dict) else f"{path}[{key}]"
        if is_master_only(key_path):
            continue
        if isinstance(node, dict) and key in fields:
            if not _is_empty(value):
                result[key_path] = _source_text(value)
        elif is_container(value):
            _collect_sources(value, key_path, fields, result)


def source_strings(master, fields):
    """Русские тексты всех переводимых полей мастера: {путь: текст}, путь как у проблем
    накладки. Поля, которые решает мастер, и пустые листья в список не входят."""
    result = {}
    _collect_sources(master, "", fields, result)
    return result
