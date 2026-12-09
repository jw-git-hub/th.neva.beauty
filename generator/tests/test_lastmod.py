"""Журнал дат изменения страниц: отпечаток, дата, запись страницы и sitemap.

Дата стоит в самой странице (заглушка, которую write_page заменяет после отпечатка),
поэтому ошибка здесь переписывает даты всего сайта разом. Тесты пишут только в tmp_path:
боевой журнал generator/data/lastmod.json они не трогают.
"""
import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lastmod import (LASTMOD_PLACEHOLDER, build_sitemap, format_date, lastmod_history,
                     page_date, page_digest, save_lastmod, write_page)
from locales import load_locale

LOCALE = load_locale("ru")
TODAY = "2026-08-31"
NBSP = "\u00a0"
HUMAN_TODAY = f"31{NBSP}августа 2026{NBSP}года"


def test_page_digest_ignores_asset_fingerprints():
    """Правка CSS меняет ?v= на всех страницах, но текст страницы не трогает."""
    before = '<link href="/a.css?v=1a2b3c4d"><p>Текст</p>'
    after = '<link href="/a.css?v=99887766"><p>Текст</p>'
    assert page_digest(before) == page_digest(after)


def test_page_digest_reacts_to_content():
    assert page_digest("<p>Было</p>") != page_digest("<p>Стало</p>")


def test_page_date_keeps_date_while_page_unchanged():
    """Пересборка без правок не двигает дату: отпечаток тот же — дата прежняя."""
    history = {"/massazh/": {"hash": "abc", "date": "2026-08-01"}}
    assert page_date("/massazh/", "abc", history, TODAY) == "2026-08-01"


def test_page_date_bumps_on_change_and_for_new_page():
    history = {"/massazh/": {"hash": "abc", "date": "2026-08-01"}}
    assert page_date("/massazh/", "zzz", history, TODAY) == TODAY
    assert page_date("/novaya/", "abc", history, TODAY) == TODAY


def test_page_digest_ignores_lastmod_placeholder():
    """Дата рендерится заглушкой, поэтому подстановка даты не делает страницу изменённой."""
    page = f'<p>Текст</p><script>{{"dateModified": "{LASTMOD_PLACEHOLDER}"}}</script>'
    assert LASTMOD_PLACEHOLDER in page
    assert page_digest(page) != page_digest(page.replace(LASTMOD_PLACEHOLDER, TODAY))


def test_format_date_renders_visible_stamp():
    """Число не отрывается от месяца, год — от слова «года»: пробелы неразрывные."""
    assert format_date("2026-08-31", LOCALE) == HUMAN_TODAY


def test_russian_date_placeholder_is_unchanged():
    """Эти байты входят в отпечаток страницы: другая заглушка перепишет даты всех страниц."""
    assert LOCALE.t("date.placeholder") == "00 месяца 0000 года"


def test_write_page_stamps_both_dates_and_records_journal(tmp_path):
    html = (f"<p>Обновлено {LOCALE.t('date.placeholder')}</p>"
            f'<script>{{"dateModified": "{LASTMOD_PLACEHOLDER}"}}</script>')
    journal = {}
    path = tmp_path / "massazh" / "index.html"
    write_page(path, "/massazh/", html, journal, {}, TODAY, LOCALE)
    written = path.read_text(encoding="utf-8")
    assert f"Обновлено {HUMAN_TODAY}" in written
    assert f'"dateModified": "{TODAY}"' in written
    assert journal["/massazh/"] == {"hash": page_digest(html), "date": TODAY}


def test_write_page_keeps_old_date_for_unchanged_page(tmp_path):
    html = (f"<time>{LOCALE.t('date.placeholder')}</time>"
            f'<script>{{"dateModified": "{LASTMOD_PLACEHOLDER}"}}</script>')
    history = {"/massazh/": {"hash": page_digest(html), "date": "2026-08-01"}}
    journal = {}
    write_page(tmp_path / "index.html", "/massazh/", html, journal, history, TODAY, LOCALE)
    assert journal["/massazh/"]["date"] == "2026-08-01"


def with_placeholder(placeholder):
    return replace(LOCALE, ui={**LOCALE.ui, "date.placeholder": placeholder})


def write_with_placeholder(tmp_path, placeholder, html):
    write_page(tmp_path / "index.html", "/massazh/", html, {}, {}, TODAY,
               with_placeholder(placeholder))


def test_write_page_empty_placeholder_is_error(tmp_path):
    with pytest.raises(ValueError, match=r"/massazh/.*''.*0"):
        write_with_placeholder(tmp_path, "", "<time></time>")


def test_write_page_placeholder_the_template_escapes_is_not_found(tmp_path):
    """Шаблон экранирует «'» в «&#39;»: заглушка с кавычкой на странице не встретится."""
    with pytest.raises(ValueError, match=r"/massazh/.*Date 'x'.*0"):
        write_with_placeholder(tmp_path, "Date 'x'", "<time>Date &#39;x&#39;</time>")


def test_write_page_placeholder_found_twice_is_error(tmp_path):
    with pytest.raises(ValueError, match=r"/massazh/.*Updated.*2"):
        write_with_placeholder(tmp_path, "Updated", "<time>Updated</time><p>Updated</p>")


def test_write_page_placeholder_found_once_is_replaced(tmp_path):
    write_with_placeholder(tmp_path, "Updated", "<time>Updated</time>")
    written = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert written == f"<time>{format_date(TODAY, LOCALE)}</time>"


def test_journal_survives_save_and_load(tmp_path):
    path = tmp_path / "lastmod.json"
    journal = {"/b/": {"hash": "2", "date": "2026-08-02"}, "/a/": {"hash": "1", "date": "2026-08-01"}}
    save_lastmod(journal, path)
    assert lastmod_history(path) == journal


def test_missing_journal_is_empty_history(tmp_path):
    assert lastmod_history(tmp_path / "absent.json") == {}


def test_sitemap_takes_dates_from_journal():
    journal = {"/": {"hash": "1", "date": "2026-08-01"}, "/a/": {"hash": "2", "date": "2026-08-02"}}
    sitemap = build_sitemap(["/", "/a/"], "https://th.neva.beauty", journal)
    assert "<loc>https://th.neva.beauty/a/</loc><lastmod>2026-08-02</lastmod>" in sitemap
    assert sitemap.startswith('<?xml version="1.0" encoding="UTF-8"?>\n')
