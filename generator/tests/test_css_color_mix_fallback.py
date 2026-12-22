"""Запасной цвет перед color-mix: Safari до 16.2 смесь не понимает и оставляет место без цвета.

Объявление с color-mix() и var() внутри такой браузер принимает при разборе и лишь потом
отбрасывает, поэтому запасная строка в том же правиле его не спасает: свойство
остаётся пустым. Смесь поэтому стоит под @supports, а запасной сплошной цвет — в
правиле с тем же селектором выше: старый браузер блок @supports пропускает целиком.
"""
import re
from pathlib import Path

import pytest

CSS_SOURCES = Path(__file__).resolve().parent.parent / "sources" / "css"
COLOR_MIX = "color-mix("
COMMENT_RE = re.compile(r"/\*.*?\*/", re.S)


class Declaration:
    def __init__(self, file_name, selector, property_name, value, guards, position):
        self.where = f"{file_name}: {selector} {{{property_name}}}"
        self.selector = selector
        self.property_name = property_name
        self.uses_color_mix = COLOR_MIX in value
        self.guarded_by_supports = any(COLOR_MIX in guard for guard in guards)
        self.position = position


def _split_declarations(body):
    return [part.split(":", 1) for part in body.split(";") if ":" in part]


def _closing_brace(text, opening):
    depth = 0
    for index in range(opening, len(text)):
        depth += {"{": 1, "}": -1}.get(text[index], 0)
        if depth == 0:
            return index
    raise ValueError("не закрыта фигурная скобка")


def _walk(text, file_name, guards, offset, found):
    cursor = 0
    while (opening := text.find("{", cursor)) != -1:
        closing = _closing_brace(text, opening)
        prelude = text[cursor:opening].strip()
        body = text[opening + 1:closing]
        if prelude.startswith("@"):
            nested = guards + [prelude] if prelude.startswith("@supports") else guards
            _walk(body, file_name, nested, offset + opening + 1, found)
        else:
            for name, value in _split_declarations(body):
                found.append(Declaration(file_name, " ".join(prelude.split()), name.strip(),
                                         value, guards, offset + opening))
        cursor = closing + 1


def _read_declarations():
    found = []
    for path in sorted(CSS_SOURCES.glob("*.css")):
        text = COMMENT_RE.sub("", path.read_text(encoding="utf-8"))
        file_declarations = []
        _walk(text, path.name, [], 0, file_declarations)
        found.extend(file_declarations)
    return found


def _has_plain_declaration_before(declaration, all_declarations):
    return any(
        other.where.split(":")[0] == declaration.where.split(":")[0]
        and other.selector == declaration.selector
        and other.property_name == declaration.property_name
        and not other.uses_color_mix
        and other.position < declaration.position
        for other in all_declarations
    )


@pytest.fixture(scope="module")
def declarations():
    return _read_declarations()


def test_sources_contain_color_mix(declarations):
    assert any(item.uses_color_mix for item in declarations)


def test_every_color_mix_is_preceded_by_a_plain_declaration_of_the_same_property(declarations):
    missing = [item.where for item in declarations
               if item.uses_color_mix and not _has_plain_declaration_before(item, declarations)]
    assert missing == []


def test_every_color_mix_is_applied_only_where_the_browser_supports_it(declarations):
    unguarded = [item.where for item in declarations
                 if item.uses_color_mix and not item.guarded_by_supports]
    assert unguarded == []
