"""Ставит замок перевода языка: python generator/lock_translation.py <код>.

Копия модуля vn.neva.beauty: правку переносить в оба сайта.
Отличия th: данные — SiteData сборки (build.load()); каталог языков (directory) — параметр;
в замок входят тексты витрины, а политика — сырой шаблон основного языка.

Запускается после одобрения перевода и после каждой правки русского текста вместе
с переводом. Незаконченный перевод не запирается: сначала translation_status.py
должен показать ноль проблем."""
import sys

import build
import translation
import translation_lock
from locales import LOCALES_DIR, load_locale


def _refuse_unready(code, problems):
    sys.exit(f"Перевод {code} не готов, проблем: {len(problems)} — замок не ставлю.\n"
             + "\n".join(problems))


def _report(code, changes, fingerprints):
    if changes:
        print(f"Перезаперто, изменилось путей: {len(changes)}\n" + "\n".join(changes))
    print(f"Замок {code}: строк {len(fingerprints)}")


def main(code, directory=LOCALES_DIR):
    data = build.load()
    main_locale = load_locale(data.site["locales"][0], directory)
    _, problems = translation.translation_problems(load_locale(code, directory), main_locale,
                                                   data, directory, check_lock=False)
    if problems:
        _refuse_unready(code, problems)
    fingerprints = translation_lock.source_fingerprints(
        data, main_locale, translation_lock.load_privacy_source(main_locale.code, directory))
    changes = translation_lock.lock_changes(translation_lock.load_lock(code, directory),
                                            fingerprints)
    translation_lock.write_lock(code, fingerprints, directory)
    _report(code, changes, fingerprints)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Использование: python generator/lock_translation.py <код языка>")
    main(sys.argv[1])
