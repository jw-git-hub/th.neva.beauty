"""Ресурсы сборки на двух языках: шрифты со знаком «·» и набор знаков проверяемого сайта.

Строке «Русский · English» нужен знак «·», а в опубликованных шрифтах его нет. Набор
со «·» лежит в sources/fonts/multilingual и ставится поверх опубликованного только
в сборке на двух языках и больше; опубликованные шрифты до запуска не меняются.
"""
import re
import sys
from pathlib import Path

import pytest
import rcssmin
from fontTools.ttLib import TTFont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build
import check_content
import make_fonts
import sitewide
from sitewide import (CSS_BUNDLE_ORDER, CSS_SOURCES, FONTS_DIR, MULTILINGUAL_FONTS_DIR,
                      MULTILINGUAL_LAYER, build_css_bundle, css_layers)

MIDDLE_DOT = "·"
BUNDLE_PATH = Path("assets") / "css" / "bundle.min.css"
SWITCHER_SELECTORS = re.compile(r"\.(lang-pill|lang-line|drawer__home-row|site-footer__langs)\b")


def cmap(path):
    with TTFont(path) as font:
        return {chr(code) for code in font.getBestCmap()}


def test_multilingual_build_gets_the_fonts_with_the_middle_dot(built):
    sources = sorted(MULTILINGUAL_FONTS_DIR.glob("*.woff2"))
    assert sources
    for source in sources:
        built_font = built.out / FONTS_DIR / source.name
        assert built_font.read_bytes() == source.read_bytes()
        assert MIDDLE_DOT in cmap(built_font)


def test_multilingual_fonts_keep_every_published_glyph():
    for published in sorted((build.OUT / FONTS_DIR).glob("*.woff2")):
        assert cmap(published) <= cmap(MULTILINGUAL_FONTS_DIR / published.name)


def test_charset_has_the_language_line_separator():
    assert MIDDLE_DOT in make_fonts.CHARSET
    assert make_fonts.OUT_DIR == sitewide.MULTILINGUAL_FONTS_DIR


def test_copy_multilingual_fonts_without_fonts_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(sitewide, "MULTILINGUAL_FONTS_DIR", tmp_path / "empty")
    with pytest.raises(FileNotFoundError, match="make_fonts.py"):
        sitewide.copy_multilingual_fonts(tmp_path / "out")


def test_font_charset_is_read_per_directory(tmp_path):
    assert "Ж" in check_content.font_charset(build.OUT / FONTS_DIR)
    assert check_content.font_charset(tmp_path) == frozenset()


def test_css_layers_add_the_multilingual_layer_last():
    assert MULTILINGUAL_LAYER == "multilingual"
    assert css_layers(False) == CSS_BUNDLE_ORDER
    assert css_layers(True) == [*CSS_BUNDLE_ORDER, MULTILINGUAL_LAYER]


def test_multilingual_bundle_carries_the_switcher(built):
    assert ".lang-pill" in (built.out / BUNDLE_PATH).read_text(encoding="utf-8")


def test_one_language_bundle_has_no_switcher(tmp_path):
    build_css_bundle(tmp_path, css_layers(False))
    assert ".lang-pill" not in (tmp_path / BUNDLE_PATH).read_text(encoding="utf-8")


@pytest.mark.parametrize("layer", CSS_BUNDLE_ORDER)
def test_switcher_css_lives_only_in_the_multilingual_layer(layer):
    source = CSS_SOURCES / f"{layer}.css"
    if not source.exists():
        pytest.skip(f"слоя {layer} нет")
    minified = rcssmin.cssmin(source.read_text(encoding="utf-8"))
    assert not SWITCHER_SELECTORS.search(minified)
