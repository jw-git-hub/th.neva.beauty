"""Файлы уровня сайта: запись файла, CSS-бандл, ссылки на ассеты, манифест, ключ IndexNow.

Образец — sitewide vn.neva.beauty.
Отличия th: здесь нет sitemap.xml (его собирает lastmod.py вместе с журналом дат)
и llms.txt (llms.py); CSS-слои берутся из generator/sources/css, а не из папки сайта;
запись файла (write) общая для страниц и служебных файлов; copy_static кладёт
опубликованную статику в каталог черновика или теста; asset_url принимает
(base_path, path, out_dir) — в таком порядке; у build_manifest нет параметра
theme_color: цвет манифеста — константа THEME_COLOR; copy_multilingual_fonts кладёт
в сборку на двух языках шрифты со знаком «·» поверх опубликованных; css_layers добавляет
в бандл на двух языках последним слой multilingual.css, а build_css_bundle принимает
список слоёв.
"""
import hashlib
import json
import shutil
from collections.abc import Sequence
from pathlib import Path

import rcssmin

GENERATOR_DIR = Path(__file__).resolve().parent
REPOSITORY_ROOT = GENERATOR_DIR.parent
CSS_SOURCES = GENERATOR_DIR / "sources" / "css"
FONTS_DIR = Path("assets") / "fonts"
# Шрифты со знаком «·» — разделителем строки языков «Русский · English» в подвале.
# В опубликованных шрифтах знака нет, а они до запуска английского не меняются, поэтому
# набор лежит отдельно и ставится поверх опубликованного только в сборке на двух языках.
# Пишет его make_fonts.py.
MULTILINGUAL_FONTS_DIR = GENERATOR_DIR / "sources" / "fonts" / "multilingual"

# Цвет фона бренда (токен --bg). Один и тот же для meta theme-color и для манифеста:
# браузер красит им адресную строку и заставку, и оба должны совпадать с реальным
# фоном страницы, иначе при запуске видна цветная вспышка.
THEME_COLOR = "#FBF4F0"

# Порядок каскада для единого bundle.min.css. Все CSS сайта склеиваются в один
# минифицированный файл → один render-blocking запрос вместо шести, общий кэш на
# весь сайт. fonts первым (@font-face), затем токены/база, затем постраничные слои.
CSS_BUNDLE_ORDER = ["fonts", "tokens", "base", "components",
                    "aurora", "reveal", "home", "service", "products", "legal",
                    "narrow"]
# Слой сайта на двух языках: переключатель языка и шапка под его пилюлю. Идёт в бандл
# последним и только в сборке на двух языках — до запуска английского опубликованный
# бандл и `?v=` страниц прежние.
MULTILINGUAL_LAYER = "multilingual"
MANIFEST_ICON_SIZES = (192, 512)
# Что сборка пишет сама и потому не копирует из опубликованного сайта: страницы,
# sitemap, выжимка для ИИ и манифест.
BUILT_FILE_PATTERNS = ("*.html", "sitemap.xml", "llms.txt", "site.webmanifest")


def write(path: Path, text: str):
    """Записывает файл сайта и сообщает его путь от корня репозитория."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print("→", path.relative_to(REPOSITORY_ROOT) if path.is_relative_to(REPOSITORY_ROOT) else path)


def copy_static(src_dir, dst_dir):
    """Кладёт в dst_dir статику опубликованного сайта: картинки, шрифты, скрипты,
    иконки, robots.txt, CNAME — всё, кроме того, что сборка пишет сама
    (BUILT_FILE_PATTERNS). Сборка в другой каталог (черновик, тест) получает ту же
    статику, что и боевой сайт, и страницы с ней не расходятся. Тот же каталог —
    ничего не делает: публикуемый сайт уже лежит на месте."""
    if src_dir.resolve() == dst_dir.resolve():
        return
    shutil.copytree(src_dir, dst_dir, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns(*BUILT_FILE_PATTERNS))


def copy_multilingual_fonts(out_dir):
    """Кладёт в out_dir шрифты со знаком «·» поверх опубликованных. Нет ни одного
    файла — сборка не молчит: без них знак в подвале рисует системный шрифт."""
    fonts = sorted(MULTILINGUAL_FONTS_DIR.glob("*.woff2"))
    if not fonts:
        raise FileNotFoundError(f"В {MULTILINGUAL_FONTS_DIR} нет шрифтов со знаком «·»: "
                                "запустите generator/make_fonts.py")
    target = out_dir / FONTS_DIR
    target.mkdir(parents=True, exist_ok=True)
    for font in fonts:
        shutil.copy2(font, target / font.name)


def css_layers(multilingual):
    """Слои бандла: общие, а на двух языках и больше — ещё и слой переключателя, последним."""
    return [*CSS_BUNDLE_ORDER, MULTILINGUAL_LAYER] if multilingual else list(CSS_BUNDLE_ORDER)


def build_css_bundle(out_dir, layers: Sequence[str] = CSS_BUNDLE_ORDER):
    """Склеивает CSS-слои в порядке каскада и минифицирует в единый bundle.min.css.
    Один render-blocking запрос вместо шести; относительные url() внутри (../fonts,
    ../img) работают и на превью по подпути, и на боевом домене.

    Слои-исходники лежат в `sources/css/` и в публикуемую папку не копируются:
    страницы ссылаются только на бандл, отдельные файлы никто не запрашивает."""
    parts = [f.read_text(encoding="utf-8")
             for name in layers
             if (f := CSS_SOURCES / f"{name}.css").exists()]
    bundle = rcssmin.cssmin("\n".join(parts))
    out = out_dir / "assets" / "css" / "bundle.min.css"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(bundle, encoding="utf-8")
    print("→", out.relative_to(out_dir.parent), f"({len(bundle) // 1024} KB minified)")


def asset_url(base_path, path, out_dir):
    """Ссылка на ассет с отпечатком содержимого: `?v=1a2b3c4d`.

    Имена файлов постоянные, поэтому без отпечатка вернувшийся посетитель после
    деплоя получает из кэша старый CSS или JS. Отпечаток меняется вместе с файлом
    и заставляет браузер скачать новую версию."""
    digest = hashlib.sha1((out_dir / path.lstrip("/")).read_bytes()).hexdigest()[:8]
    return f"{base_path}{path}?v={digest}"


def build_manifest(site, base_path, url_prefix=""):
    """site.webmanifest — имя и иконка для «добавить на главный экран» на Android.
    Собирается, а не лежит статикой: пути внутри должны учитывать base_path, иначе
    на превью по подпути GitHub Pages манифест уводит на несуществующие иконки.
    purpose «any maskable» — одна иконка и как есть, и под маску адаптивных иконок:
    цветок занимает ~58 % кадра и не обрезается ни одной формой маски.
    url_prefix — префикс языка: манифест языка стартует с его главной (`/en/`), а
    иконки общие на весь сайт и лежат в корне."""
    icons = [{"src": f"{base_path}/icon-{size}.png", "sizes": f"{size}x{size}",
              "type": "image/png", "purpose": "any maskable"} for size in MANIFEST_ICON_SIZES]
    manifest = {
        "name": f"{site['brand']} — {site['tagline']}",
        "short_name": site["brand"],
        "start_url": f"{base_path}{url_prefix}/",
        "display": "standalone",
        "background_color": THEME_COLOR,
        "theme_color": THEME_COLOR,
        "icons": icons,
    }
    return json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"


def indexnow_key_file(key):
    """Имя файла с ключом IndexNow в корне сайта — по нему поисковик проверяет ключ."""
    return f"{key}.txt"
