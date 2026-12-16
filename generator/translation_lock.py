"""Замок перевода: отпечатки русских строк, с которых сделан перевод.

Копия модуля vn.neva.beauty: правку переносить в оба сайта.
Отличия th: source_fingerprints принимает SiteData сборки (а не site и content); в замок
входит и витрина (products.*, накладка products.yml), политика — сырой текст
Jinja-шаблона основного языка (load_privacy_source); каталог языков (directory)
передаётся параметром; translation_file называет файл, где править перевод, и каждое
сообщение lock_problems его содержит; lock_help — готовая инструкция для сессий, которые
правят русский текст; пустой лист мастера в замок не входит (overlay.source_strings),
поэтому лист, в который позже вписали текст, появляется как новый путь — «строки нет
в замке».

После одобрения перевода lock_translation.py записывает
generator/data/locales/<код>/content.lock.json.
Дальше сборка сверяет отпечатки с текущим мастером и падает, называя путь строки: русский
текст поправили — перевод нужно обновить. Порядок правки: русский текст → перевод →
python generator/lock_translation.py <код> → один коммит. Цены в замок не входят: в
переводе их нет, а ключи прайса — сами русские строки.
"""
import hashlib
import json

import overlay
from locales import CONTENT_FILE, LOCALES_DIR, PRIVACY_FILE, PRODUCTS_FILE, site_strings

LOCK_FILE = "content.lock.json"
FINGERPRINT_LENGTH = 16
CHANGED, ADDED, REMOVED = "изменён", "добавлен", "удалён"
PRIVACY_PATH = "privacy"
CONTENT_PREFIX, PRODUCTS_PREFIX, SITE_PREFIX, UI_PREFIX = "content", "products", "site", "ui"
LOCALES_PATH = "generator/data/locales"  # каталог языков от корня репозитория: путь, который открывает сессия
LOCK_HELP = """Русский текст поменялся, а английский перевод — нет. Замок перевода (generator/data/locales/{code}/content.lock.json) не пускает такую сборку: шаг «Check English draft» в CI падает, и русский сайт не выкладывается, пока перевод не догонит.
Что сделать в той же правке:
1. Перевести строки из списка ниже — в файле, который назван в строке; строки прайса (prices …) — в generator/data/locales/{code}/prices.yml. Переводит Opus (xhigh) по глоссарию generator/data/locales/{code}/glossary.yml; факты — только из русского текста.
2. .venv/bin/python generator/translation_status.py {code} — проблем 0.
3. .venv/bin/python generator/lock_translation.py {code} — замок заново.
4. Русская правка, перевод и замок — одним коммитом.
"""


def fingerprint(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:FINGERPRINT_LENGTH]


def lock_help(code):
    """Что делать, когда замок не пускает сборку: текст для сессий, правящих русский сайт."""
    return LOCK_HELP.format(code=code)


def load_privacy_source(main_code, directory=LOCALES_DIR):
    """Сырой текст политики основного языка: шаблон Jinja, как он лежит в файле."""
    return (directory / main_code / PRIVACY_FILE).read_text(encoding="utf-8")


def _prefixed(prefix, strings):
    return {f"{prefix}.{path}": text for path, text in strings.items()}


def source_fingerprints(data, main_locale, privacy_text):
    """Отпечатки всех русских строк, которые переводятся: тексты страниц, витрина,
    интерфейс, site, политика."""
    strings = _prefixed(CONTENT_PREFIX, overlay.source_strings(data.content, overlay.CONTENT_FIELDS))
    strings.update(_prefixed(PRODUCTS_PREFIX,
                             overlay.source_strings(data.products, overlay.PRODUCT_FIELDS)))
    strings.update(_prefixed(SITE_PREFIX, site_strings(data.site)))
    strings.update(_prefixed(UI_PREFIX, main_locale.ui))
    strings[PRIVACY_PATH] = str(privacy_text)
    return {path: fingerprint(text) for path, text in strings.items()}


def translation_file(path, code):
    """Файл языка, в котором переводится строка замка: generator/data/locales/<код>…"""
    root = f"{LOCALES_PATH}/{code}"
    files = {CONTENT_PREFIX: f"{root}/{CONTENT_FILE}", PRODUCTS_PREFIX: f"{root}/{PRODUCTS_FILE}",
             PRIVACY_PATH: f"{root}/{PRIVACY_FILE}"}
    return files.get(path.split(".", 1)[0], f"{root}.yml")


def _problem(path, locked, current, code):
    file = translation_file(path, code)
    if path not in current:
        return (f"замок {path}: в мастере строки больше нет — "
                f"удалите перевод в {file} и поставьте замок заново")
    if path not in locked:
        return f"замок {path}: строки нет в замке — переведите в {file} и поставьте замок заново"
    if locked[path] != current[path]:
        return (f"замок {path}: русский текст изменился — "
                f"обновите перевод в {file} и поставьте замок заново")
    return None


def lock_problems(locked, current, code):
    problems = (_problem(path, locked, current, code) for path in sorted(set(locked) | set(current)))
    return [problem for problem in problems if problem]


def lock_changes(previous, current):
    """Что перезапирание меняет в замке: строки «изменён/добавлен/удалён <путь>».
    Нет прежнего замка — язык запирается впервые, список пуст."""
    if previous is None:
        return []
    changes = [f"{CHANGED} {path}" for path in sorted(set(previous) & set(current))
               if previous[path] != current[path]]
    changes += [f"{ADDED} {path}" for path in sorted(set(current) - set(previous))]
    changes += [f"{REMOVED} {path}" for path in sorted(set(previous) - set(current))]
    return changes


def load_lock(code, directory=LOCALES_DIR):
    path = directory / code / LOCK_FILE
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def write_lock(code, fingerprints, directory=LOCALES_DIR):
    path = directory / code / LOCK_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(sorted(fingerprints.items())), ensure_ascii=False, indent=2)
                    + "\n", encoding="utf-8")
