"""Собранные в tmp_path русский и псевдоанглийский сайты для тестов проверок сборки.

Проверки читают готовые файлы, поэтому тесту нужен настоящий сайт на диске. Сборка
одна на модуль тестов, а ломается её копия: каждый тест портит свою.
"""
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build
import site_languages
from test_english_build import ENGLISH, build_both


def build_checked_site(tmp_path_factory, name):
    """Русский и псевдоанглийский сайт в tmp: то, что проверки CI видят в .preview/."""
    return build_both(tmp_path_factory.mktemp(name))


ASSETS = "assets"


def copy_site(site, tmp_path):
    """Копия собранного сайта в tmp_path — её можно портить. Страницы и служебные файлы
    скопированы, статика (assets/) — ссылка на исходную: проверки её только читают."""
    target = tmp_path / "damaged"
    shutil.copytree(site.out, target, ignore=shutil.ignore_patterns(ASSETS))
    (target / ASSETS).symlink_to(site.out / ASSETS)
    return target


def english_page(directory, page_id, site):
    """Файл английской страницы в каталоге сайта."""
    return directory / site.routes.out_file(site.english, page_id)


def edit_file(path, change):
    """Переписывает файл результатом change(текст)."""
    path.write_text(change(path.read_text(encoding="utf-8")), encoding="utf-8")


def use_pseudo_english(monkeypatch, config, site, directory=None):
    """Проверки видят английский как черновой язык сайта, что бы ни стояло в site.yml:
    боевой язык — только основной (locales), английский назван в preview_locales один раз.
    Файл языка лежит в каталоге теста, а каталог черновика (--preview) — собранный сайт
    или его копия directory."""
    monkeypatch.setitem(config, "locales", config["locales"][:1])
    monkeypatch.setitem(config, "preview_locales", [ENGLISH])
    monkeypatch.setattr(site_languages, "LOCALES_DIR", site.cfg.locales_dir)
    monkeypatch.setattr(build, "PREVIEW_DIR", directory or site.out)
