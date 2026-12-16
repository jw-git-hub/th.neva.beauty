"""Настоящие переводы из generator/data/locales/: готовы ли они к сборке.

Тот же список проблем, на котором падает сборка языка и печатает translation_status.py.
Без этого теста правка русского текста после замка проходит локальные проверки и падает
только в CI («Check English draft»): русский сайт тогда не выкладывается. Пока
настоящих переводов в каталоге нет, тест пропускается.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build
import translation
import translation_lock
from locales import LOCALES_DIR, load_locale

MAIN_CODE = build.load().site["locales"][0]
TRANSLATED_CODES = sorted(path.stem for path in LOCALES_DIR.glob("*.yml")
                          if path.stem != MAIN_CODE)


def failure_message(code, problems, directory):
    """Инструкция замка (если у языка он есть) и затем список проблем."""
    has_lock = translation_lock.load_lock(code, directory) is not None
    header = translation_lock.lock_help(code) if has_lock else ""
    return header + f"Перевод {code}, проблем: {len(problems)}\n" + "\n".join(problems)


@pytest.mark.skipif(not TRANSLATED_CODES, reason="настоящих переводов в data/locales/ нет")
@pytest.mark.parametrize("code", TRANSLATED_CODES)
def test_real_translation_has_no_problems(code):
    data = build.load()
    _, problems = translation.translation_problems(
        load_locale(code), load_locale(MAIN_CODE), data, LOCALES_DIR)
    assert not problems, failure_message(code, problems, LOCALES_DIR)


def test_failure_message_puts_the_lock_instruction_first(tmp_path):
    directory = tmp_path / "locales"
    translation_lock.write_lock("en", {"ui.nav.home": "0" * 16}, directory)
    message = failure_message("en", ["замок ui.nav.home: русский текст изменился"], directory)
    assert message.startswith(translation_lock.lock_help("en"))
    assert message.endswith("замок ui.nav.home: русский текст изменился")


def test_failure_message_without_a_lock_has_the_list_only(tmp_path):
    message = failure_message("en", ["ui: нет перевода"], tmp_path)
    assert message == "Перевод en, проблем: 1\nui: нет перевода"
