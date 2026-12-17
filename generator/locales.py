"""Язык сайта как сменная деталь: коды, префикс адреса, строки интерфейса.

Копия модуля vn.neva.beauty: правку переносить в оба сайта.
Отличия th: автовыбора языка по браузеру нет; карточка превью языка — не поле og_image файла
языка, а адрес og_image.default в блоке site; политика — Jinja-фрагмент (PRIVACY_FILE), а не
готовый HTML; склонение (Locale.count, plural.py) и месяцы для даты (months) — только у th,
договор файла языка проверяет и их; переводимые строки site.yml — свои: слоган, локация,
часы, правило переноса, названия и страны салонов, подпись карточки превью
(SITE_TEXT_FIELDS, SITE_LOCATION_FIELDS, SITE_OG_FIELDS), описания бизнеса в site.yml нет;
адреса языка в блоке site (SITE_LANGUAGE_LINKS) — ссылка на сайт салона, карточка
превью и картинка бизнеса в разметке, у vn список пуст; запись суммы — ключ money договора
файла языка и поле Locale.money (MoneyFormat: знак валюты перед числом или после,
разделитель и порог разрядов), только у th;
строки склонения (ui `<основа>.<форма>`) перевод даёт ровно по формам своего правила
(plural.forms): ui_problems сверяет их по правилу перевода, у vn таких строк нет.

Ядро сборки не знает языков по имени. Язык описан файлом data/locales/<код>.yml;
новый язык — новый файл, без правок в коде.
"""
import copy
import re
from dataclasses import dataclass, field
from pathlib import Path
from string import Formatter

import yaml

from plural import FORMS, RULES, forms, plural_form

ROOT = Path(__file__).resolve().parent
LOCALES_DIR = ROOT / "data" / "locales"
REQUIRED_KEYS = ("code", "html_lang", "og_locale", "url_prefix", "months", "plural_rule", "money",
                 "ui")
MONEY_FIELDS = ("sign_first", "group_separator", "group_from_digits")
PRIVACY_FILE = "privacy.html.j2"  # текст политики языка: data/locales/<код>/privacy.html.j2
CONTENT_FILE = "content.yml"  # накладка текстов страниц: data/locales/<код>/content.yml
PRODUCTS_FILE = "products.yml"  # накладка витрины: data/locales/<код>/products.yml
MONTHS_IN_YEAR = 12
# Порог разрядов: меньше двух цифр группировать нечего — «1» не бывает разрядом.
MIN_GROUP_FROM_DIGITS = 2
EMPTY_VALUES = (None, [], "")  # «ничего не задано» в YAML: ключ без значения, [] и ""
# Префикс адреса языка: пусто (корень домена) или «/» и слово: строчная латиница, цифры,
# дефис, первая — буква. Без слеша в начале адрес склеился бы с доменом («beautyen»).
_URL_PREFIX_RE = re.compile(r"(/[a-z][a-z0-9-]*)?")


def _flatten(tree, prefix=""):
    """Вложенный словарь строк → плоский, с ключами через точку."""
    flat = {}
    for key, value in tree.items():
        path = f"{prefix}{key}"
        if isinstance(value, dict):
            flat.update(_flatten(value, path + "."))
        else:
            flat[path] = value
    return flat


@dataclass(frozen=True)
class MoneyFormat:
    """Запись суммы языка: «20 000 ฿» по-русски, «฿20,000» по-английски.

    sign_first — знак валюты стоит перед числом; group_separator — разделитель разрядов;
    group_from_digits — с какой разрядности число делится на разряды."""
    sign_first: bool
    group_separator: str
    group_from_digits: int


@dataclass(frozen=True)
class Locale:
    code: str
    html_lang: str
    og_locale: str
    url_prefix: str
    ui: dict
    money: MoneyFormat
    slugs: dict = field(default_factory=dict)
    site: dict = field(default_factory=dict)
    months: tuple = ()
    plural_rule: str = ""

    def t(self, key, **params):
        """Строка интерфейса по ключу. Неизвестный ключ — ошибка сборки:
        пустое место на странице хуже упавшей сборки."""
        if key not in self.ui:
            raise KeyError(f"Нет строки интерфейса {key!r} в locales/{self.code}.yml")
        # Формат всегда, даже без параметров: строка с {title}, которому шаблон
        # не передал значение, должна уронить сборку, а не выйти на страницу скобками.
        try:
            return self.ui[key].format(**params)
        except KeyError as error:
            raise KeyError(f"locales/{self.code}.yml ui {key}: шаблон просит параметр "
                           f"{error.args[0]!r}, передано {sorted(params)}") from error
        except IndexError as error:
            raise IndexError(f"locales/{self.code}.yml ui {key}: позиционная подстановка — "
                             f"допустимы только именованные") from error
        except ValueError as error:
            raise ValueError(f"locales/{self.code}.yml ui {key}: строка не подставляется "
                             f"({error}) — допустимы только простые именованные {{имя}}, "
                             f"буквальные {{ и }} пишутся удвоенными") from error

    def count(self, key, count):
        """Число с согласованным словом: count(«count.position», 24) → «24 позиции».
        Форму выбирает правило склонения языка, строки — ключи `<key>.<форма>` по формам этого правила."""
        return self.t(f"{key}.{plural_form(count, self.plural_rule)}", count=count)

    def format_from(self, price):
        """«от <цена>» — единая формулировка нижней границы для всех страниц и файлов."""
        return self.t("price.from", price=price)

    def slug(self, page_id):
        """Слаг страницы в этом языке. Не задан — равен идентификатору."""
        return self.slugs.get(page_id, page_id)


def _check_content(data, source):
    if not isinstance(data, dict):
        raise ValueError(f"{source}: содержимое файла должно быть словарём ключей, "
                         f"а не {data!r}")


def _check_mapping(value, source, name, empty_allowed=False):
    if isinstance(value, dict) or (empty_allowed and value in EMPTY_VALUES):
        return
    expected = "словарём или быть пустым" if empty_allowed else "словарём"
    raise ValueError(f"{source}: {name} должен быть {expected}, а не {value!r}")


def _check_slugs(slugs, source):
    for page_id, slug in slugs.items():
        if not (isinstance(page_id, str) and isinstance(slug, str)):
            raise ValueError(f"{source}: slugs — строка → строка, а тут {page_id!r}: {slug!r}")


def _check_months(months, source):
    valid = (isinstance(months, list) and len(months) == MONTHS_IN_YEAR
             and all(isinstance(month, str) and month.strip() for month in months))
    if not valid:
        raise ValueError(f"{source}: months должен быть списком из {MONTHS_IN_YEAR} непустых "
                         f"строк, с января, а не {months!r}")


def _check_plural_rule(rule, source):
    if rule not in RULES:
        raise ValueError(f"{source}: plural_rule {rule!r} неизвестно, есть {sorted(RULES)}")


def _check_money(money, source):
    """Блок money: ровно три поля нужных типов. Разделитель — не пустой, без цифр и букв
    (пробел, запятая, неразрывный пробел): цифра или буква склеилась бы с числом."""
    _check_mapping(money, source, "money")
    unknown = sorted(set(money) - set(MONEY_FIELDS))
    if unknown or not set(MONEY_FIELDS) <= set(money):
        raise ValueError(f"{source}: money — поля {list(MONEY_FIELDS)}, а тут {sorted(money)}")
    if not isinstance(money["sign_first"], bool):
        raise ValueError(f"{source}: money.sign_first должен быть true или false, "
                         f"а не {money['sign_first']!r}")
    separator = money["group_separator"]
    if not (isinstance(separator, str) and separator and not any(c.isalnum() for c in separator)):
        raise ValueError(f"{source}: money.group_separator — непустая строка без букв и цифр, "
                         f"а не {separator!r}")
    digits = money["group_from_digits"]
    if not (isinstance(digits, int) and not isinstance(digits, bool)
            and digits >= MIN_GROUP_FROM_DIGITS):
        raise ValueError(f"{source}: money.group_from_digits — целое не меньше "
                         f"{MIN_GROUP_FROM_DIGITS}, а не {digits!r}")


def _check_url_prefix(prefix, source):
    if not (isinstance(prefix, str) and _URL_PREFIX_RE.fullmatch(prefix.rstrip("/"))):
        raise ValueError(f"{source}: url_prefix должен быть пустым (корень) или вида "
                         f"\"/en\": слеш, строчная латиница, цифры, дефис, первая — буква; "
                         f"а не {prefix!r}")


def _check_contract(data, source):
    _check_content(data, source)
    missing = [key for key in REQUIRED_KEYS if key not in data]
    if missing:
        raise ValueError(f"{source}: нет обязательных ключей {missing}")
    _check_mapping(data["ui"], source, "ui")
    for name in ("site", "slugs"):
        _check_mapping(data.get(name), source, name, empty_allowed=True)
    _check_slugs(data.get("slugs") or {}, source)
    _check_months(data["months"], source)
    _check_plural_rule(data["plural_rule"], source)
    _check_money(data["money"], source)
    _check_url_prefix(data["url_prefix"], source)


def parse_locale(data, source):
    _check_contract(data, source)
    return Locale(
        code=data["code"], html_lang=data["html_lang"], og_locale=data["og_locale"],
        url_prefix=data["url_prefix"].rstrip("/"), ui=_flatten(data["ui"]),
        money=MoneyFormat(**data["money"]),
        slugs=data.get("slugs") or {}, site=data.get("site") or {},
        months=tuple(data["months"]), plural_rule=data["plural_rule"],
    )


def load_locale(code, directory=LOCALES_DIR):
    path = directory / f"{code}.yml"
    locale = parse_locale(yaml.safe_load(path.read_text(encoding="utf-8")), path.name)
    if locale.code != code:
        raise ValueError(f"{path.name}: code = {locale.code!r}, ожидался {code!r}")
    return locale


_KIND_NAMES = {dict: "словарь", list: "список"}


def _kind(value):
    return _KIND_NAMES.get(type(value), "значение")


def _check_same_container(base, override, path):
    """Словарь или список из site.yml нельзя молча заменить чем-то другим
    (`business: ~` в файле языка стёр бы весь блок)."""
    if isinstance(base, (dict, list)) and type(base) is not type(override):
        raise ValueError(f"{path}: в site.yml {_kind(base)}, в языке {_kind(override)}")


def _merge_dicts(base, override, path):
    merged = copy.deepcopy(base)
    for key, value in override.items():
        key_path = f"{path}.{key}" if path else key
        if key not in base:
            raise ValueError(f"В настройках языка нет такого поля в site.yml: {key_path}")
        merged[key] = merge_overrides(base[key], value, key_path)
    return merged


def _merge_lists(base, override, path):
    both_of_dicts = all(isinstance(item, dict) for item in base + override)
    if not both_of_dicts or not base:
        return copy.deepcopy(override)
    if len(base) != len(override):
        raise ValueError(f"{path}: в site.yml {len(base)} элементов, в языке {len(override)}")
    return [merge_overrides(item, patch, f"{path}[{index}]")
            for index, (item, patch) in enumerate(zip(base, override))]


def merge_overrides(base, override, path=""):
    """Накладывает настройки языка на site.yml, не копируя его целиком.

    Словари сливаются по ключам, списки словарей — поэлементно, остальное
    заменяется. Ключ, которого нет в основе, — ошибка: опечатка в en.yml не должна
    молча добавлять лишнее поле. Исходные данные не меняются."""
    _check_same_container(base, override, path)
    if isinstance(base, dict) and isinstance(override, dict):
        return _merge_dicts(base, override, path)
    if isinstance(base, list) and isinstance(override, list):
        return _merge_lists(base, override, path)
    return copy.deepcopy(override)


def localized_site(site, locale):
    """site.yml с переопределениями языка: слоган, локация, названия салонов."""
    return merge_overrides(site, locale.site, f"locales/{locale.code}.yml site")


# Строки site.yml на языке сайта. Пути, а не имена полей: locations[].country —
# название страны, а business.address.country — код страны, его не переводят.
SITE_TEXT_FIELDS = ("tagline", "location", "hours", "booking_rule")
SITE_LOCATION_FIELDS = ("city", "country")
SITE_OG_FIELDS = ("default_alt",)
# Поля, у которых язык может иметь свой адрес (необязательны; сравнение по пути без номеров
# списков). Ссылка на сайт салона на своём языке — этап 5: Дананг → vn.neva.beauty/en/;
# карточка превью языка — этап 8: og-cover-en.jpg; картинка бизнеса в разметке
# (BeautySalon.image) — этап 8: og-cover-en.jpg. Остальное в блоке site файла языка —
# только переводимые строки: валюта, телефон, мессенджеры и прочее берутся из site.yml.
SITE_LANGUAGE_LINKS = ("locations[].url", "og_image.default", "business.image")


def _location_strings(places):
    return {f"locations[{index}].{field}": place[field]
            for index, place in enumerate(places or []) if isinstance(place, dict)
            for field in SITE_LOCATION_FIELDS if field in place}


def _og_strings(og_image):
    return {f"og_image.{field}": og_image[field]
            for field in SITE_OG_FIELDS if field in (og_image or {})}


def site_strings(site):
    """Строки site.yml, которые язык переводит: {путь: текст}."""
    strings = {field: site[field] for field in SITE_TEXT_FIELDS if field in site}
    strings.update(_location_strings(site.get("locations")))
    strings.update(_og_strings(site.get("og_image")))
    return strings


LIST_INDEX_RE = re.compile(r"\[\d+\]")


def _leaf_paths(node, path=""):
    """Пути листьев дерева в форме site_strings: «locations[1].city». Пустой словарь или
    список не в корне — лист: иначе он прошёл бы мимо белого списка, а merge_overrides
    подменил бы им значение мастера (`same_as: []` стёр бы ссылки)."""
    if isinstance(node, (dict, list)) and not node and path:
        return [path]
    if isinstance(node, dict):
        children = [(f"{path}.{key}" if path else str(key), value) for key, value in node.items()]
    elif isinstance(node, list):
        children = [(f"{path}[{index}]", value) for index, value in enumerate(node)]
    else:
        return [path]
    return [leaf for child_path, value in children for leaf in _leaf_paths(value, child_path)]


def _untranslatable_problems(site, locale):
    allowed = set(site_strings(site))
    return [f"site {path}: поле не переводится — значение берётся из site.yml"
            for path in _leaf_paths(locale.site)
            if path not in allowed and LIST_INDEX_RE.sub("[]", path) not in SITE_LANGUAGE_LINKS]


def site_problems(site, locale):
    """Блок site файла языка: каждая строка site_strings переведена (пустая строка мастера
    допускает пустой перевод), а лишнего нет — кроме адресов из SITE_LANGUAGE_LINKS."""
    provided = site_strings(locale.site)
    missing = [f"site {path}: нет перевода" for path, source in site_strings(site).items()
               if source and not (isinstance(provided.get(path), str) and provided[path].strip())]
    return missing + _untranslatable_problems(site, locale)


# Параметры, которые шаблон передаёт строке ui сверх параметров русской строки: перевод
# может ими пользоваться, любой другой лишний параметр — проблема (перевод не добавляет
# того, чего нет в русском). Ключ строки → имена параметров.
UI_EXTRA_PARAMS = {}


def _fields(text):
    """Поля строки как написано, (имя, преобразование, формат): «от {price}» →
    [("price", None, "")], «{}» → [("", None, "")]. Удвоенные скобки — не поле.
    Непарная скобка — ValueError."""
    return [(name, conversion, spec)
            for _, name, spec, conversion in Formatter().parse(text) if name is not None]


def _field_text(name, conversion, spec):
    """Поле, как оно записано в строке: «price!s:>10»."""
    return name + (f"!{conversion}" if conversion else "") + (f":{spec}" if spec else "")


def _is_positional(name):
    """Поле без имени или с номером: «{}», «{0}», «{0.title}», «{[0]}»."""
    head = re.split(r"[.\[]", name, maxsplit=1)[0]
    return head == "" or head.isdigit()


def _params(text):
    """Имена параметров строки: «от {price}» → {"price"}."""
    return {name for name, _, _ in _fields(text) if name}


def _syntax_problem(fields, key):
    """Подстановка не простая именованная: позиционная или с преобразованием/форматом."""
    positional = [name for name, _, _ in fields if _is_positional(name)]
    if positional:
        return (f"ui {key}: позиционная подстановка {{{positional[0]}}} — "
                f"допустимы только именованные, как в русской строке")
    decorated = [_field_text(*field) for field in fields if field[1] or field[2]]
    if decorated:
        return (f"ui {key}: подстановка {{{decorated[0]}}} с преобразованием или форматом — "
                f"допустимы только простые именованные, как в русской строке")
    return None


def _names_problem(main_params, other_params, key):
    lost = sorted(main_params - other_params)
    if lost:
        return f"ui {key}: потерян параметр {{{lost[0]}}}"
    extra = sorted(other_params - main_params - set(UI_EXTRA_PARAMS.get(key, ())))
    if extra:
        return (f"ui {key}: лишний параметр {{{extra[0]}}} — в русской строке его нет; "
                f"намеренный — в UI_EXTRA_PARAMS")
    return None


def _params_problem(main_text, other_text, key):
    try:
        fields = _fields(other_text)
    except ValueError:
        return (f"ui {key}: непарная фигурная скобка — "
                f"буквальные {{ и }} пишутся удвоенными")
    return (_syntax_problem(fields, key)
            or _names_problem(_params(main_text), {name for name, _, _ in fields}, key))


def _key_problem(main_text, other, key):
    """Проблема одной строки перевода; main_text — строка основного языка, с которой её сверять."""
    if key not in other.ui:
        return f"ui {key}: нет перевода"
    if not isinstance(other.ui[key], str):
        return f"ui {key}: перевод должен быть строкой, а не {type(other.ui[key]).__name__}"
    if main_text.strip() and not other.ui[key].strip():
        return f"ui {key}: пустой перевод"
    return _params_problem(main_text, other.ui[key], key)


ALL_FORMS = {form for rule_forms in FORMS.values() for form in rule_forms}
# Форма основного языка, с которой сверяется форма перевода, которой у основного нет.
FALLBACK_FORM = "many"


def _split_form(key):
    """«count.position.few» → («count.position», «few»); не форма склонения → (key, None)."""
    stem, _, form = key.rpartition(".")
    return (stem, form) if form in ALL_FORMS else (key, None)


def _plural_stems(main):
    """Основы строк склонения: у них в основном языке есть ключи <основа>.<форма> по всем
    формам его правила. Одинокий «reviews.many» — обычный ключ, не склонение."""
    stems = {stem for stem, form in map(_split_form, main.ui) if form}
    return {stem for stem in stems
            if all(f"{stem}.{form}" in main.ui for form in forms(main.plural_rule))}


def _is_plural_key(key, stems):
    stem, form = _split_form(key)
    return bool(form) and stem in stems


def _expected_keys(main, other):
    """Строки, которые перевод обязан дать: обычные ключи основного языка и строки склонения
    по формам правила самого перевода."""
    stems = _plural_stems(main)
    ordinary = [key for key in main.ui if not _is_plural_key(key, stems)]
    return ordinary + [f"{stem}.{form}" for stem in sorted(stems) for form in forms(other.plural_rule)]


def _main_key(main, key):
    """Строка основного языка для сверки параметров: та же форма, а если такой формы у основного
    языка нет, — FALLBACK_FORM."""
    if key in main.ui:
        return key
    return f"{_split_form(key)[0]}.{FALLBACK_FORM}"


def _extra_problem(main, other, key):
    if _is_plural_key(key, _plural_stems(main)):
        form = _split_form(key)[1]
        return f"ui {key}: лишний ключ — у правила {other.plural_rule} формы {form} нет"
    return f"ui {key}: лишний ключ — в основном языке его нет"


def ui_problems(main, other):
    """Строки интерфейса перевода против основного языка. Ключи совпадают, перевод не пуст,
    параметры те же, что в русской строке (лишние — только из UI_EXTRA_PARAMS), подстановки
    простые именованные: «from» вместо «от {price}» молча убрал бы цену, а позиционная или
    непарная скобка уронила бы страницу при отрисовке. Строки склонения (`<основа>.<форма>`)
    перевод даёт по формам своего правила: у английского one и many, без few."""
    expected = _expected_keys(main, other)
    problems = [problem for key in sorted(expected)
                if (problem := _key_problem(main.ui[_main_key(main, key)], other, key))]
    problems += [_extra_problem(main, other, key) for key in sorted(set(other.ui) - set(expected))]
    return problems
