"""Сборка циклом по языкам в заданный каталог и черновик --preview.

Главное, что здесь стережётся: сборка в другой каталог не трогает ни опубликованный
сайт th.neva.beauty/, ни боевой журнал дат generator/data/lastmod.json (иначе у всех
страниц окажется сегодняшняя дата), язык не получает данных, уже раскрытых предыдущим,
а черновик не попадает в публикацию. Все сборки пишут только в tmp_path;
опубликованный сайт и журнал тесты только читают.
"""
import copy
import dataclasses
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build
from lastmod import LASTMOD_PATH
from locales import load_locale
from sitewide import build_css_bundle, copy_static
from tests.pseudo_translation import copy_locales, write_pseudo_locale

PUBLISHED = build.OUT
STUB_CODE = "xx"
STUB_PRIVACY_MARK = "stub-privacy-text"  # текст без тега: порядок тегов политики сверяет автотест пар
VERIFICATION_TAGS = ("google-site-verification", "yandex-verification")


def fingerprint(directory):
    """{путь: (отпечаток, mtime)} всех файлов каталога: меняется и от записи тех же байтов."""
    return {path.relative_to(directory).as_posix():
            (hashlib.sha1(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns)
            for path in sorted(directory.rglob("*")) if path.is_file()}


def stamp(path):
    """Отпечаток и mtime одного файла."""
    return hashlib.sha1(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns


def contents(directory):
    """{путь: байты} всех файлов каталога — для сравнения двух сборок."""
    return {path.relative_to(directory).as_posix(): path.read_bytes()
            for path in sorted(directory.rglob("*")) if path.is_file()}


def make_config(tmp_path, name="site", **overrides):
    """Боевая сборка в tmp_path: языки и base_path берутся из site.yml (published_config),
    журнал читается из копии боевого и пишется рядом."""
    history = tmp_path / f"{name}-history.json"
    shutil.copy(LASTMOD_PATH, history)
    published = build.published_config(build.load().site)
    return dataclasses.replace(published, out_dir=tmp_path / name, history_path=history,
                               journal_path=tmp_path / f"{name}-journal.json", **overrides)


def make_locales_dir(tmp_path):
    """Каталог языков с заглушкой второго языка: ru как есть и xx — полный псевдоперевод
    (tests/pseudo_translation.py) с другими кодами. Файлы под generator/data/locales/
    тест не создаёт."""
    directory = write_pseudo_locale(copy_locales(tmp_path), build.load(), code=STUB_CODE,
                                    html_lang=STUB_CODE, og_locale="xx_XX")
    privacy = directory / STUB_CODE / "privacy.html.j2"
    privacy.write_text(privacy.read_text(encoding="utf-8") + STUB_PRIVACY_MARK, encoding="utf-8")
    return directory


@pytest.fixture(scope="module")
def two_languages(tmp_path_factory):
    """Сборка двух языков (ru и заглушка xx) в tmp: общий результат для проверок второго языка."""
    tmp_path = tmp_path_factory.mktemp("two-languages")
    cfg = make_config(tmp_path, locale_codes=("ru", STUB_CODE),
                      locales_dir=make_locales_dir(tmp_path))
    build.build_site(cfg)
    return cfg


def test_build_to_tmp_leaves_published_and_journal(tmp_path):
    published_before = fingerprint(PUBLISHED)
    journal_before = stamp(LASTMOD_PATH)
    cfg = make_config(tmp_path)
    build.build_site(cfg)
    assert (cfg.out_dir / "index.html").exists()
    assert fingerprint(PUBLISHED) == published_before
    assert stamp(LASTMOD_PATH) == journal_before


def test_build_to_tmp_reproduces_published_bytes(tmp_path):
    """Сборка в другой каталог даёт тот же сайт, что опубликован, до байта: статика
    приезжает копией, страницы собираются заново."""
    cfg = make_config(tmp_path)
    build.build_site(cfg)
    assert contents(cfg.out_dir) == contents(PUBLISHED)
    assert cfg.journal_path.read_bytes() == LASTMOD_PATH.read_bytes()


def test_build_is_idempotent(tmp_path):
    first, second = make_config(tmp_path, "first"), make_config(tmp_path, "second")
    build.build_site(first)
    build.build_site(second)
    assert contents(first.out_dir) == contents(second.out_dir)


def test_build_locale_keeps_loaded_data_and_repeats(tmp_path):
    """site, content, prices, products после сборки языка равны загруженным, а повторная
    сборка того же языка из тех же данных даёт те же страницы: второй язык не получает
    плейсхолдеров цен и FAQ, уже раскрытых первым."""
    cfg = make_config(tmp_path, locale_codes=("ru", STUB_CODE),
                      locales_dir=make_locales_dir(tmp_path))
    copy_static(cfg.static_dir, cfg.out_dir)  # страницы хешируют файлы каталога сборки
    build_css_bundle(cfg.out_dir)
    data = build.load()
    before = copy.deepcopy(tuple(data))
    locales = [load_locale(code, cfg.locales_dir) for code in cfg.locale_codes]
    routes = build.make_routes(cfg, data, locales)
    first = [build.build_locale(cfg, locale, data, routes) for locale in locales]
    assert tuple(data) == before
    second = [build.build_locale(cfg, locale, data, routes) for locale in locales]
    assert second == first


def test_preview_without_extra_locales_equals_published(tmp_path, monkeypatch):
    """--preview при пустом preview_locales даёт те же байты, что опубликованный сайт,
    а боевой журнал и опубликованная папка остаются как были."""
    preview_root = tmp_path / ".preview"
    monkeypatch.setattr(build, "PREVIEW_DIR", preview_root / "th.neva.beauty")
    monkeypatch.setattr(build, "PREVIEW_JOURNAL", preview_root / "lastmod.json")
    # Предусловие теста задаёт он сам: в site.yml черновые языки могут появиться.
    real_preview_config = build.preview_config
    monkeypatch.setattr(build, "preview_config",
                        lambda site: real_preview_config({**site, "preview_locales": []}))
    stale = build.PREVIEW_DIR / "stale-page" / "index.html"
    stale.parent.mkdir(parents=True)
    stale.write_text("прошлый черновик", encoding="utf-8")
    published_before = fingerprint(PUBLISHED)
    journal_before = stamp(LASTMOD_PATH)
    build.main(["--preview"])
    assert contents(build.PREVIEW_DIR) == contents(PUBLISHED)
    assert (preview_root / "lastmod.json").read_bytes() == LASTMOD_PATH.read_bytes()
    assert fingerprint(PUBLISHED) == published_before
    assert stamp(LASTMOD_PATH) == journal_before


@pytest.fixture
def recorded_builds(tmp_path, monkeypatch):
    """Конфиги, с которыми main() вызывает build_site; сама сборка не идёт, а каталог
    черновика — в tmp_path, чтобы main() не стёр настоящий .preview/."""
    monkeypatch.setattr(build, "PREVIEW_DIR", tmp_path / ".preview" / "th.neva.beauty")
    monkeypatch.setattr(build, "PREVIEW_JOURNAL", tmp_path / ".preview" / "lastmod.json")
    configs = []
    monkeypatch.setattr(build, "build_site", configs.append)
    return configs


def test_main_builds_the_published_config(recorded_builds):
    build.main([])
    assert recorded_builds == [build.published_config(build.load().site)]


def test_main_with_preview_builds_the_preview_config(recorded_builds):
    build.main(["--preview"])
    assert recorded_builds == [build.preview_config(build.load().site)]


def test_preview_config_without_preview_locales_key_builds_only_the_main_locales():
    """После запуска английского ключ preview_locales из site.yml убирают: черновик собирает
    тогда только языки locales, а не падает с KeyError (шаг CI «Check English draft»)."""
    site = {key: value for key, value in build.load().site.items() if key != "preview_locales"}
    assert build.preview_config(site).locale_codes == tuple(site["locales"])


def test_preview_does_not_swallow_a_real_error_of_clearing_the_old_draft(recorded_builds):
    """Каталог черновика, который не удаётся стереть, — ошибка, а не молчание."""
    build.PREVIEW_DIR.parent.mkdir(parents=True)
    build.PREVIEW_DIR.write_text("не каталог", encoding="utf-8")
    with pytest.raises(OSError):
        build.main(["--preview"])
    assert recorded_builds == []


def test_publish_writes_only_published_locales(tmp_path):
    """Черновой язык в preview_locales в публикацию не попадает: боевой набор — только locales."""
    site = {**build.load().site, "preview_locales": [STUB_CODE]}
    assert build.published_config(site).locale_codes == tuple(site["locales"])
    assert build.preview_config(site).locale_codes == (*site["locales"], STUB_CODE)
    cfg = make_config(tmp_path, locale_codes=build.published_config(site).locale_codes,
                      locales_dir=make_locales_dir(tmp_path))
    build.build_site(cfg)
    assert not (cfg.out_dir / STUB_CODE).exists()


def stub_routes(cfg):
    """(таблица маршрутов, заглушка второго языка) сборки cfg."""
    locales = [load_locale(code, cfg.locales_dir) for code in cfg.locale_codes]
    return build.make_routes(cfg, build.load(), locales), locales[1]


def test_second_language_builds_under_its_prefix(two_languages):
    out = two_languages.out_dir
    routes, stub = stub_routes(two_languages)
    assert (out / STUB_CODE / "index.html").exists()
    assert (out / routes.out_file(stub, "massazh")).exists()
    assert (out / STUB_CODE / "404.html").exists()
    assert (out / STUB_CODE / "site.webmanifest").exists()
    sitemap = (out / "sitemap.xml").read_text(encoding="utf-8")
    assert routes.url(stub, "massazh") in sitemap
    assert "https://th.neva.beauty/xx/privacy/" not in sitemap


def test_verification_tags_only_on_primary_home(two_languages):
    """Мета-теги подтверждения прав — только на главной основного языка."""
    primary = (two_languages.out_dir / "index.html").read_text(encoding="utf-8")
    secondary = (two_languages.out_dir / STUB_CODE / "index.html").read_text(encoding="utf-8")
    for tag in VERIFICATION_TAGS:
        assert tag in primary
        assert tag not in secondary


def test_privacy_text_resolves_through_real_loader(two_languages):
    """Фрагмент политики подключается по коду языка через настоящий загрузчик шаблонов."""
    secondary = (two_languages.out_dir / STUB_CODE / "privacy" / "index.html").read_text(
        encoding="utf-8")
    assert STUB_PRIVACY_MARK in secondary
    assert STUB_PRIVACY_MARK not in (two_languages.out_dir / "privacy" / "index.html").read_text(
        encoding="utf-8")


def test_json_ld_lists_languages_of_the_build(two_languages):
    """inLanguage сайта — html_lang всех языков сборки: у одного языка строка, у двух список."""
    home = (two_languages.out_dir / "index.html").read_text(encoding="utf-8")
    graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>',
                                 home, re.S).group(1))["@graph"]
    website = next(node for node in graph if node["@type"] == "WebSite")
    assert website["inLanguage"] == ["ru", STUB_CODE]


def test_copy_static_skips_files_the_build_writes(tmp_path):
    source, target = tmp_path / "published", tmp_path / "draft"
    for name in ("index.html", "volosy/index.html", "sitemap.xml", "llms.txt",
                 "site.webmanifest", "robots.txt", "assets/img/hero.webp", "CNAME"):
        (source / name).parent.mkdir(parents=True, exist_ok=True)
        (source / name).write_text(name, encoding="utf-8")
    copy_static(source, target)
    assert sorted(contents(target)) == ["CNAME", "assets/img/hero.webp", "robots.txt"]


def test_copy_static_into_itself_changes_nothing(tmp_path):
    (tmp_path / "robots.txt").write_text("User-agent: *", encoding="utf-8")
    before = fingerprint(tmp_path)
    copy_static(tmp_path, tmp_path)
    assert fingerprint(tmp_path) == before


# ── x-default: английская версия, когда она в сборке ──────────────────────────

DRAFT_ENGLISH_SITE = {"locales": ["ru"], "preview_locales": ["en"], "x_default_locale": "en"}


def test_x_default_falls_back_to_the_main_language_without_english_in_the_build():
    assert build.x_default_code(DRAFT_ENGLISH_SITE, ["ru"]) == "ru"


def test_x_default_is_english_when_the_build_has_it():
    assert build.x_default_code(DRAFT_ENGLISH_SITE, ["ru", "en"]) == "en"


def test_x_default_language_unknown_to_the_site_is_an_error():
    with pytest.raises(ValueError, match="'de'"):
        build.x_default_code({**DRAFT_ENGLISH_SITE, "x_default_locale": "de"}, ["ru"])


def test_x_default_works_once_preview_locales_is_removed():
    site = {"locales": ["ru", "en"], "x_default_locale": "en"}
    assert build.x_default_code(site, ["ru", "en"]) == "en"
