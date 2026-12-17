"""Шаблоны не содержат слов языка: строки берутся из файла языка, текст политики — из locales/<код>."""
import re
import sys
from pathlib import Path

from jinja2 import DictLoader, Environment

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from build import bind_locale
from locales import load_locale

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
# Карточку превью рендерит make_brand_assets.py вручную, а не сборка языка.
EXEMPT_TEMPLATES = {"og-card.html.j2"}
CYRILLIC = re.compile("[А-Яа-яЁё]")
JINJA_COMMENT = re.compile(r"\{#.*?#\}", re.S)
# Вывод только одноязычной сборки — прежние байты опубликованного русского сайта до запуска
# (шлюз A); уходит вместе с этими блоками после запуска.
SINGLE_LANGUAGE_BLOCK = re.compile(r"\{%-?\s*if not multilingual\s*-?%\}.*?\{%-?\s*endif\s*-?%\}", re.S)
T_CALL = re.compile(r"""\bt\(\s*['"]([\w.]+)['"]""")


def template_files():
    return sorted(path for path in TEMPLATES_DIR.rglob("*.j2") if path.name not in EXEMPT_TEMPLATES)


def visible_source(path):
    """Шаблон без комментариев Jinja и вывода только одноязычной сборки: то, что видит английская страница."""
    source = JINJA_COMMENT.sub("", path.read_text(encoding="utf-8"))
    return SINGLE_LANGUAGE_BLOCK.sub("", source)


def cyrillic_lines(path):
    return [line.strip() for line in visible_source(path).splitlines() if CYRILLIC.search(line)]


def test_templates_have_no_cyrillic():
    offenders = {path.relative_to(TEMPLATES_DIR).as_posix(): lines
                 for path in template_files() if (lines := cyrillic_lines(path))}
    assert offenders == {}


def cyrillic_lines_of(tmp_path, source):
    template = tmp_path / "probe.html.j2"
    template.write_text(source, encoding="utf-8")
    return cyrillic_lines(template)


def test_cyrillic_in_a_script_body_is_found(tmp_path):
    assert cyrillic_lines_of(tmp_path, "<script>// проверка</script>") == ["<script>// проверка</script>"]


def test_cyrillic_inside_a_single_language_block_is_not_found(tmp_path):
    source = "<script>{% if not multilingual %}// проверка{% endif %}</script>"
    assert cyrillic_lines_of(tmp_path, source) == []


def missing_keys(path, ui):
    """Ключи t('…') шаблона, которых нет в файле языка, — отсортированным списком."""
    return sorted(key for key in set(T_CALL.findall(path.read_text(encoding="utf-8")))
                  if key not in ui)


def test_template_keys_exist():
    ui = load_locale("ru").ui
    missing = {path.relative_to(TEMPLATES_DIR).as_posix(): keys
               for path in template_files() if (keys := missing_keys(path, ui))}
    assert missing == {}


def test_bind_locale_gives_templates_t_and_locale():
    environment = Environment(loader=DictLoader(
        {"probe": "{{ t('nav.home') }}|{{ locale.html_lang }}|{{ locale.og_locale }}"}))
    bind_locale(environment, load_locale("ru"))
    assert environment.get_template("probe").render() == "Главная|ru|ru_RU"
