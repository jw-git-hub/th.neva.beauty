"""Нераскрытая подстановка в готовой странице: одно определение для сборки и проверки.

Тексты страниц пишутся с подстановками — {whatsapp}, {telegram}, {instagram},
{price:слаг:позиция}, — которые сборка раскрывает. Подстановка, которую никто не
раскрыл, уезжает на страницу скобками, и посетитель видит её как текст. Определение
широкое намеренно: любая оставшаяся «{…}» без вложенных скобок и перевода строки —
находка, в том числе опечатка вроде {whatsap}, которую узкий список имён не поймал бы.
"""
import json
import re

UNRESOLVED_RE = re.compile(r"\{[^{}\n]*\}")
# В теле <script> и <style> фигурные скобки — синтаксис кода, а не подстановка.
_CODE_RE = re.compile(r"<(script|style)\b.*?</\1\s*>", re.DOTALL | re.IGNORECASE)
_JSON_LD_RE = re.compile(r"<script\b[^>]*application/ld\+json[^>]*>(.*?)</script\s*>",
                         re.DOTALL | re.IGNORECASE)


def _strings_of(data):
    """Все строки вложенной структуры JSON."""
    if isinstance(data, str):
        return [data]
    values = data.values() if isinstance(data, dict) else data if isinstance(data, list) else []
    return [text for value in values for text in _strings_of(value)]


def _json_ld_tokens(html):
    """Подстановки в строках JSON-LD: скобки самого JSON подстановкой не считаются.
    Невалидный JSON-LD не разбирается: его замечание — у проверки разметки."""
    tokens = []
    for body in _JSON_LD_RE.findall(html):
        try:
            tokens += [token for text in _strings_of(json.loads(body))
                       for token in UNRESOLVED_RE.findall(text)]
        except ValueError:
            continue
    return tokens


def unresolved_in_page(html):
    """Нераскрытые подстановки страницы, без повторов: в тексте и атрибутах разметки
    (вне <script> и <style>) и в строках JSON-LD."""
    markup_tokens = UNRESOLVED_RE.findall(_CODE_RE.sub("", html))
    return sorted(set(markup_tokens + _json_ld_tokens(html)))
