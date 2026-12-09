"""Язык сайта как сменная деталь: коды, префикс адреса, строки интерфейса.

Копия модуля vn.neva.beauty: правку переносить в оба сайта.
Отличия th: взято только то, что вызывается сборкой сейчас (класс Locale и загрузка
файла языка); автовыбора языка по браузеру и карточки превью языка нет, а политика —
Jinja-фрагмент, а не файл языка. Склонение (Locale.count, plural.py) и месяцы
для даты (months) — только у th.

Ядро сборки не знает языков по имени. Язык описан файлом data/locales/<код>.yml;
новый язык — новый файл, без правок в коде.
"""
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from plural import plural_form

ROOT = Path(__file__).resolve().parent
LOCALES_DIR = ROOT / "data" / "locales"
REQUIRED_KEYS = ("code", "html_lang", "og_locale", "url_prefix", "months", "plural_rule", "ui")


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
class Locale:
    code: str
    html_lang: str
    og_locale: str
    url_prefix: str
    ui: dict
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
        return self.ui[key].format(**params)

    def count(self, key, count):
        """Число с согласованным словом: count(«count.position», 24) → «24 позиции».
        Форму выбирает правило склонения языка, строки — ключи `<key>.one|few|many`."""
        return self.t(f"{key}.{plural_form(count, self.plural_rule)}", count=count)

    def format_from(self, price):
        """«от <цена>» — единая формулировка нижней границы для всех страниц и файлов."""
        return self.t("price.from", price=price)

    def slug(self, page_id):
        """Слаг страницы в этом языке. Не задан — равен идентификатору."""
        return self.slugs.get(page_id, page_id)


def parse_locale(data, source):
    missing = [key for key in REQUIRED_KEYS if key not in data]
    if missing:
        raise ValueError(f"{source}: нет обязательных ключей {missing}")
    if not isinstance(data["url_prefix"], str):
        raise ValueError(f"{source}: url_prefix должен быть строкой (\"\" для корня), "
                         f"а не {data['url_prefix']!r}")
    return Locale(
        code=data["code"], html_lang=data["html_lang"], og_locale=data["og_locale"],
        url_prefix=data["url_prefix"].rstrip("/"), ui=_flatten(data["ui"]),
        slugs=data.get("slugs") or {}, site=data.get("site") or {},
        months=tuple(data["months"]), plural_rule=data["plural_rule"],
    )


def load_locale(code, directory=LOCALES_DIR):
    path = directory / f"{code}.yml"
    locale = parse_locale(yaml.safe_load(path.read_text(encoding="utf-8")), path.name)
    if locale.code != code:
        raise ValueError(f"{path.name}: code = {locale.code!r}, ожидался {code!r}")
    return locale
