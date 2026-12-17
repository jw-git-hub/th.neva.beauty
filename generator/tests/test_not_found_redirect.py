"""Корневая 404 отправляет неизвестный адрес под /en/ на английскую 404: скрипт в её head."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

NODE = shutil.which("node")
HARNESS = Path(__file__).resolve().parent / "js" / "not_found_redirect.js"
SCRIPT_RE = re.compile(r"<script>\s*(\(function \(R\)[\s\S]*?)</script>")
CYRILLIC_RE = re.compile("[а-яА-ЯёЁ]")
ROOT_NOT_FOUND = "404.html"
ENGLISH_NOT_FOUND = "/en/404.html"
STYLESHEET_LIMIT = 200


def read_pages(site):
    """Все страницы собранного сайта: путь от корня → разметка."""
    return {path.relative_to(site.out).as_posix(): path.read_text(encoding="utf-8")
            for path in site.out.rglob("*.html")}


@pytest.fixture(scope="module")
def pages(built):
    return read_pages(built)


@pytest.fixture(scope="module")
def script(pages):
    return SCRIPT_RE.search(pages[ROOT_NOT_FOUND]).group(1)


def redirects(script, pathnames):
    payload = json.dumps({"script": script, "pathnames": pathnames})
    output = subprocess.run([NODE, str(HARNESS)], input=payload, capture_output=True,
                            text=True, check=True).stdout
    return json.loads(output)


def test_script_is_only_on_root_not_found(pages):
    assert "location.replace" in pages[ROOT_NOT_FOUND]
    others = [path for path, html in pages.items()
              if path != ROOT_NOT_FOUND and SCRIPT_RE.search(html)]
    assert others == []


def test_english_not_found_has_no_script(pages):
    assert "location.replace" not in pages["en/404.html"]


def test_script_has_no_cyrillic(script):
    assert CYRILLIC_RE.search(script) is None


def test_stylesheet_stays_within_first_bytes_of_root_not_found(pages):
    html = pages[ROOT_NOT_FOUND]
    assert html.index('rel="stylesheet"') < STYLESHEET_LIMIT
    assert html.index('rel="stylesheet"') < html.index("location.replace")


@pytest.mark.skipif(not NODE, reason="нужен node: логика строчного скрипта проверяется в нём")
@pytest.mark.parametrize("pathname, target", [
    ("/en/no-such-page/", ENGLISH_NOT_FOUND),
    ("/en/laser-hair-removal/x", ENGLISH_NOT_FOUND),
    (ENGLISH_NOT_FOUND, None),
    ("/no-such-page/", None),
    ("/english/", None),
])
def test_script_redirects_by_language_prefix(script, pathname, target):
    assert redirects(script, [pathname]) == [target]
