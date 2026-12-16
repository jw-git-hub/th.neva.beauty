"""Перевод строк прайса: заголовки разделов, названия, описания и цены-слова.

Копия модуля vn.neva.beauty: правку переносить в оба сайта.
Отличия th: валюта — ฿ и THB из business.currency_sign и business.currency, а не đ;
название позиции переводится двумя частями (название и уточнение через « - », как их
делит pricing.price_name_parts), а метка акции — слово языка ui.price.promo; части и признак
акции (из русского названия мастера) лежат в позиции под ключом name_parts для показа
(price_display.price_view), а name остаётся собранной строкой; четвёртый
словарь prices переводит цены-слова («35 ฿/минута», «бесплатно»), но перевод кладётся
в отдельный ключ price_text для показа, а price остаётся строкой мастера — по ней считаются
предложения и диапазоны; сборка получает переведённый прайс целиком (translate_prices);
цены с «от» в словаре нет — слово для них берёт показ из ui.price.from; числа масок
подставляются с разрядами языка (Locale.money, PriceTranslation принимает его третьим
параметром): «฿{0}» → «฿5,000». Разряды получает любое число маски от четырёх цифр —
год или «1064 нм» в описании стал бы «1,064» (таких чисел в описаниях сейчас нет; появятся —
маске нужен признак суммы).

Цен здесь нет по построению: ключ словаря — русская строка из prices.json, значение —
её перевод. Числа в описаниях («5 сеансов — … 2800 ฿») переводчик видит масками
{0}, {1}…, а сборка подставляет их из русской строки, поэтому новая цена в prices.json
перевод не трогает. Цифры перед валютой (฿, THB) в переводе — ошибка: так в перевод
не попадёт сумма.
Флаг combo — признак раздела: он переходит из прайса мастера как есть (translate_sections).
"""
import re
import string

from pricing import (FROM_MARK, NAME_PARTS_KEY, NAME_QUALIFIER_SEP, PRICE_TEXT_KEY, group_digits, is_from_price,
                     price_name_parts)

KINDS = ("sections", "names", "descs", "prices")
MASKED_KINDS = ("descs", "prices")
OVERRIDES = "overrides"
NUMBER_RE = re.compile(r"\d+(?: \d{3})*")
MASK_RE = re.compile(r"\{(\d+)\}")
MASK_INDEX_RE = re.compile(r"[0-9]+")
DIGIT_RE = re.compile(r"\d")
LETTER_RE = re.compile(r"[^\W\d_]")


def digits_before_currency_re(business):
    """Цифры перед обозначением валюты: «500 ฿», «500THB». Латинский код — целым словом,
    чтобы «3 thbs» не считалось ценой."""
    sign, code = re.escape(business["currency_sign"]), re.escape(business["currency"])
    return re.compile(rf"\d\s*(?:{sign}|{code}\b)", re.IGNORECASE)


def mask_numbers(text):
    numbers = NUMBER_RE.findall(text)
    counter = iter(range(len(numbers)))
    return NUMBER_RE.sub(lambda _: "{%d}" % next(counter), text), numbers


def _masks(text):
    return sorted({int(index) for index in MASK_RE.findall(text)})


def _lookup_key(kind, source):
    return mask_numbers(source)[0] if kind in MASKED_KINDS else source


def needs_price_translation(price):
    """Цена со словами, кроме «от», — «35 ฿/минута», «бесплатно». Число с валютой,
    диапазон, доплата «+500 ฿» и «от 2500 ฿» перевода не требуют."""
    body = price.strip()[len(FROM_MARK):] if is_from_price(price) else price
    return bool(LETTER_RE.search(mask_numbers(body)[0]))


def _name_keys(name):
    parts = price_name_parts(name)
    return [parts["name"]] + ([parts["note"]] if parts["note"] else [])


def _item_keys(item):
    yield "names", _name_keys(item["name"])
    if item.get("desc"):
        yield "descs", [item["desc"]]
    if needs_price_translation(item["price"]):
        yield "prices", [item["price"]]


def _section_keys(section):
    """(вид, ключ) для каждой строки раздела прайса, которой нужен перевод."""
    if section.get("section"):
        yield "sections", section["section"]
    for item in section["items"]:
        for kind, sources in _item_keys(item):
            for source in sources:
                yield kind, _lookup_key(kind, source)


def required_keys(prices):
    """(услуга, вид, ключ) для каждой строки прайса, которой нужен перевод."""
    for service_id, sections in prices.items():
        for section in sections:
            for kind, key in _section_keys(section):
                yield service_id, kind, key


def _has_only_number_masks(value):
    """Перевод разбирается как строка формата: допустимы поля-цифры {0}, {1}… без
    преобразования и формата. Одиночная скобка, пустое и именованное поле — нет."""
    try:
        fields = list(string.Formatter().parse(value))
    except ValueError:
        return False
    return all(name is None or (MASK_INDEX_RE.fullmatch(name) and not spec and conversion is None)
               for _, name, spec, conversion in fields)


def _value_problems(kind, key, value, currency_re):
    label = f"prices {kind} «{key}»"
    if not (isinstance(value, str) and value.strip()):
        return [f"{label}: перевод должен быть непустой строкой"]
    if currency_re.search(value):
        return [f"{label}: в переводе цифры перед валютой (฿, THB) — цены в переводе нет"]
    if kind == "names" and NAME_QUALIFIER_SEP in value:
        return [f"{label}: в переводе «{NAME_QUALIFIER_SEP}» — так название разделится "
                "на название и уточнение"]
    if kind not in MASKED_KINDS:
        return []
    if not _has_only_number_masks(value):
        return [f"{label}: допустимы только маски {{0}}, {{1}}…"]
    if DIGIT_RE.search(MASK_RE.sub("", value)):
        return [f"{label}: в переводе цифры — числа подставляются масками {{0}}, {{1}}…"]
    if _masks(value) != _masks(key):
        return [f"{label}: маски перевода {_masks(value)} не совпадают с масками ключа {_masks(key)}"]
    return []


def _clean_map(value):
    """Словарь «русская строка: перевод» без ключей-не-строк; не словарь — пустой."""
    return {key: text for key, text in value.items() if isinstance(key, str)} \
        if isinstance(value, dict) else {}


def _clean_kinds(kinds):
    """Переопределения одной услуги: виды чистятся, неизвестный вид остаётся — его называет
    _structure_problems."""
    unknown = {kind: value for kind, value in kinds.items() if kind not in KINDS}
    return {**unknown, **{kind: _clean_map(kinds.get(kind)) for kind in KINDS}}


def sanitized(catalog):
    """Словарь перевода только из верных частей: кривая часть (список вместо словаря,
    ключ-число) выпадает, а catalog_problems называет её отдельной строкой. Дальше
    сборка и проверки работают с чистым словарём и не падают трейсбеком."""
    if not isinstance(catalog, dict):
        return {}
    cleaned = {kind: _clean_map(catalog.get(kind)) for kind in KINDS}
    overrides = catalog.get(OVERRIDES)
    cleaned[OVERRIDES] = {service_id: _clean_kinds(kinds)
                          for service_id, kinds in (overrides.items() if isinstance(overrides, dict) else ())
                          if isinstance(kinds, dict)}
    unknown = {key: value for key, value in catalog.items() if key not in cleaned}
    return {**unknown, **cleaned}


def _bad_map(label, value):
    """Строка о значении, которое должно быть словарём «русская строка: перевод»."""
    if value is None or isinstance(value, dict):
        return []
    return [f"{label}: должен быть словарём «русская строка: перевод», а не {_kind_name(value)}"]


def _kind_name(value):
    return {list: "списком", str: "строкой"}.get(type(value), type(value).__name__)


def _shape_problems(catalog):
    """Форма файла prices.yml: словари там, где нужны словари, и строковые ключи."""
    if not isinstance(catalog, dict):
        return [f"prices: файл должен быть словарём с ключами {', '.join(KINDS)}, а не "
                f"{_kind_name(catalog)}"]
    problems = []
    for kind in KINDS:
        problems += _bad_map(f"prices {kind}", catalog.get(kind))
    overrides = catalog.get(OVERRIDES)
    problems += _bad_map(f"prices {OVERRIDES}", overrides)
    for service_id, kinds in sorted((overrides if isinstance(overrides, dict) else {}).items(),
                                    key=lambda pair: str(pair[0])):
        problems += _bad_map(f"prices {OVERRIDES} «{service_id}»", kinds)
        for kind in KINDS:
            problems += _bad_map(f"prices {OVERRIDES} «{service_id}» {kind}",
                                 kinds.get(kind) if isinstance(kinds, dict) else None)
    return problems


def _dictionaries(catalog, prices):
    """[(название для сообщений, вид, словарь)] — общие словари и переопределения услуг."""
    found = [(None, kind, catalog.get(kind) or {}) for kind in KINDS]
    for service_id, kinds in (catalog.get(OVERRIDES) or {}).items():
        if service_id in prices:
            found += [(service_id, kind, kinds.get(kind) or {}) for kind in KINDS]
    return found


def _structure_problems(prices, catalog):
    problems = [f"prices «{key}»: неизвестный раздел словаря"
                for key in sorted(set(catalog) - set(KINDS) - {OVERRIDES})]
    for service_id, kinds in sorted((catalog.get(OVERRIDES) or {}).items()):
        if service_id not in prices:
            problems.append(f"prices overrides «{service_id}»: такой услуги в прайсе нет")
            continue
        problems += [f"prices overrides «{service_id}» «{kind}»: неизвестный вид, ожидался один из {KINDS}"
                     for kind in sorted(set(kinds) - set(KINDS))]
    return problems


def _coverage_problems(prices, catalog):
    """Недостающие и лишние ключи. Ключ переопределения услуги закрывает строку только в ней."""
    problems, used = [], set()
    overrides = catalog.get(OVERRIDES) or {}
    for service_id, kind, key in required_keys(prices):
        if key in ((overrides.get(service_id) or {}).get(kind) or {}):
            used.add((service_id, kind, key))
        elif key in (catalog.get(kind) or {}):
            used.add((None, kind, key))
        else:
            problems.append(f"prices {kind} «{key}»: нет перевода ({service_id})")
    for owner, kind, dictionary in _dictionaries(catalog, prices):
        problems += [f"prices {kind} «{key}»: лишний ключ — в прайсе такой строки нет"
                     + (f" ({owner})" if owner else "")
                     for key in dictionary if (owner, kind, key) not in used]
    return problems


def catalog_problems(prices, raw_catalog, business):
    """Все проблемы словаря перевода прайса — одним списком. Принимает словарь как он
    прочитан из файла: кривую форму называет строкой, остальное проверяет по чистой части.
    business — блок site.yml с валютой: цифры перед её знаком и кодом в переводе — ошибка."""
    catalog = sanitized(raw_catalog)
    currency_re = digits_before_currency_re(business)
    problems = _shape_problems(raw_catalog)
    problems += _structure_problems(prices, catalog)
    problems += list(dict.fromkeys(_coverage_problems(prices, catalog)))  # без повторов
    for _, kind, dictionary in _dictionaries(catalog, prices):
        for key, value in dictionary.items():
            problems += _value_problems(kind, key, value, currency_re)
    return problems


class PriceTranslation:
    """Переводчик строк прайса одного языка. promo_word — слово языка вместо «Акция»,
    money — запись суммы языка (Locale.money): по ней числа масок получают разряды."""

    def __init__(self, catalog, promo_word, money):
        self._catalog = catalog
        self._promo_word = promo_word
        self._money = money

    def _lookup(self, service_id, kind, key):
        override = ((self._catalog.get(OVERRIDES) or {}).get(service_id) or {}).get(kind) or {}
        if key in override:
            return override[key]
        return self._catalog[kind][key]

    def text(self, service_id, kind, source):
        """Перевод одной строки прайса. Пустая строка — как есть."""
        if not source:
            return source
        if kind not in MASKED_KINDS:
            return self._lookup(service_id, kind, source)
        masked, numbers = mask_numbers(source)
        grouped = [group_digits(number, self._money) for number in numbers]
        return self._lookup(service_id, kind, masked).format(*grouped)

    def _name_parts(self, service_id, name):
        """Части названия на языке: название, уточнение и признак акции — из русского
        названия мастера. «Женская - Длинные волосы» → {Women's, Long hair, False}."""
        parts = price_name_parts(name)
        note = self.text(service_id, "names", parts["note"]) if parts["note"] else ""
        return {"name": self.text(service_id, "names", parts["name"]), "note": note,
                "promo": parts["promo"]}

    def _name(self, parts):
        """Название позиции из переведённых частей: «Women's - Long hair»; у акции
        вместо «Акция» стоит слово языка."""
        if parts["promo"]:
            return f"{self._promo_word}{NAME_QUALIFIER_SEP}{parts['name']}"
        if parts["note"]:
            return f"{parts['name']}{NAME_QUALIFIER_SEP}{parts['note']}"
        return parts["name"]

    def _price_text(self, service_id, price):
        """Перевод цены-слова — отдельным ключом для показа; сама цена остаётся русской
        строкой мастера, по ней считаются предложения, диапазоны и «от»."""
        if not needs_price_translation(price):
            return {}
        return {PRICE_TEXT_KEY: self.text(service_id, "prices", price)}

    def _item(self, service_id, item):
        parts = self._name_parts(service_id, item["name"])
        return {**item, "name": self._name(parts), NAME_PARTS_KEY: parts,
                "desc": self.text(service_id, "descs", item["desc"]),
                **self._price_text(service_id, item["price"])}

    def translate_sections(self, service_id, sections):
        """Разделы прайса с переведёнными строками; числа, флаги и порядок — как в источнике."""
        return [{**sec, **({"section": self.text(service_id, "sections", sec["section"])}
                           if sec.get("section") else {}),
                 "items": [self._item(service_id, item) for item in sec["items"]]}
                for sec in sections]

    def translate_prices(self, prices):
        """Весь прайс языка: {услуга: разделы}. Исходный прайс не меняется."""
        return {service_id: self.translate_sections(service_id, sections)
                for service_id, sections in prices.items()}
