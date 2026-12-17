"""Проверки качества собранных страниц.

Ловит то, что парити-тест цен не видит: следы старого бренда, битые внутренние
ссылки, отсутствующие изображения, дубли метатегов, невалидный JSON-LD.
Падает (exit 1) при любом нарушении.

Языки. Страницы языков проверяются каждая по своему языку (<html lang>): правила типографа
и написание сущностей берутся по нему, а дубли title, description, h2 и h3 ищутся внутри языка —
перевод не может «продублировать» русскую страницу. Каталог проверки задаёт --site,
языки в нём — site_languages.py.
Запуск: .venv/bin/python generator/check_content.py [--site DIR | --preview]
"""
import argparse
import json
import re
import string
import sys
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

import yaml
from bs4 import BeautifulSoup
from PIL import Image
from fontTools.ttLib import TTFont

from contacts import CHANNELS, PLACES
from lastmod import LASTMOD_PLACEHOLDER
from site_languages import (add_site_options, checked_directory, expected_locales,
                            foreign_language_error, missing_language_errors)
from sitewide import FONTS_DIR, indexnow_key_file
from typography import typograph_html
from typography_rules import RULES_BY_LANGUAGE
from unresolved_tokens import unresolved_in_page

ROOT = Path(__file__).resolve().parent
DEFAULT_SITE = ROOT.parent / "th.neva.beauty"
SITE = DEFAULT_SITE
OG_SIZE = ("1200", "630")  # формат карточки в WhatsApp, Telegram и Facebook
SITE_YML = ROOT / "data" / "site.yml"
SITE_CONFIG = yaml.safe_load(SITE_YML.read_text(encoding="utf-8"))
BASE_URL = SITE_CONFIG["base_url"]
# Мета-теги подтверждения прав: ключ в site.yml → имя тега в разметке.
VERIFICATION_TAGS = {"google": "google-site-verification", "yandex": "yandex-verification"}

# Следы старого бренда. Исключений больше нет: последним был Instagram-аккаунт
# avocado.beauty.samui, переименованный в th.neva.beauty (задача 64).
FORBIDDEN = ["Avocado", "avocado", "doctor-cosmetolog.pro", "Дананг", "Da Nang"]

# Аппараты и методики — поисковые сущности: их ищут точным написанием, и «РФ лифтинг»
# без дефиса или кириллическая «М22» для поиска и ИИ уже другие слова.
# Слева — что нашли на странице, справа — единственно верная форма. Написание марок
# латиницей («Tokyo Inkarami», «Natural Tech») одинаково ложно на любом языке — это ошибки,
# которые делает и переводчик, — поэтому оно проверяется на всех страницах. Остальное —
# таблица языка (<html lang>): кириллица и смешанное письмо, а также написание, которое
# у языков разное: «Morpheus 8» по-русски и «Morpheus8» по-английски; у языка без записи
# таблицы нет.
COMMON_ENTITY_SPELLING = {
    "М22": "M22",  # кириллическая М вместо латинской
    "Tokyo Inkarami": "Tokio Inkarami",  # марка пишется Tokio, а не как город
    "Natural Tech": "Naturaltech",
    "Lebel": "LEBEL",
    "Oreal": "L’Oréal",  # без акцента: L'Oreal, L’Oreal — ради «é» она и есть в шрифтах
    "Loreal": "L’Oréal",
}
RUSSIAN_ENTITY_SPELLING = {
    "Morpheus8": "Morpheus 8",
    "RF-лифтинг": "РФ-лифтинг",
    "RF лифтинг": "РФ-лифтинг",
    "РФ лифтинг": "РФ-лифтинг",
    "SMAS лифтинг": "SMAS-лифтинг",
    "Смас": "SMAS",
    "Морфеус": "Morpheus 8",
    "Скарлет": "Scarlet S",
    "Токио Инкарами": "Tokio Inkarami",
    "Эндосфера терапия": "Эндосфера-терапия",  # без дефиса писал старый сайт
    "эндосфера терапия": "эндосфера-терапия",
    "эндосферы терапия": "эндосфера-терапия",
    "Давинес": "Davines",
    "Лореал": "L’Oréal",  # ловит и «Лореаль»
}
ENGLISH_ENTITY_SPELLING = {
    "Morpheus 8": "Morpheus8",
}
ENTITY_SPELLING = {"ru": RUSSIAN_ENTITY_SPELLING, "en": ENGLISH_ENTITY_SPELLING}

# Правая граница латинской записи: дальше не должно идти ещё одной латинской буквы.
LATIN_LETTER_AHEAD_FORBIDDEN = "(?![A-Za-z])"

# Хосты ссылок связи: по ним проверка узнаёт ссылку, которой нужны метки для Метрики.
CONTACT_HOST_RE = re.compile(r"(^|\.)(wa\.me|t\.me|instagram\.com)$")

# Слово, повторённое подряд через пробел (обычный или неразрывный).
DOUBLED_WORD_RE = re.compile(r"\b(\w+)[  ]+\1\b", re.IGNORECASE)

TITLE_MIN, TITLE_MAX = 45, 65
TITLE_PREFIX = 20  # по такому началу заголовка поиск схлопывает похожие страницы
# Связка названия салона с заголовком: одна на язык страницы.
BRAND_SUFFIX = {"ru": " — Neva Beauty", "en": " | Neva Beauty"}
DESC_MIN, DESC_MAX = 120, 170

# Знаки, которых нет ни в Manrope, ни в Cormorant, — их рисует системный шрифт.
# Бат в обеих гарнитурах отсутствует, а валюта салона именно тайская.
FONT_FALLBACK_CHARS = {"฿"}

problems = []


@lru_cache(maxsize=None)
def font_charset(fonts_dir):
    """Объединённый набор знаков всех шрифтов каталога. Читается один раз на каталог:
    проверки разных сайтов в одном процессе не делят набор."""
    charset = set()
    for font_path in sorted(fonts_dir.glob("*.woff2")):
        with TTFont(font_path) as font:
            charset.update(chr(code) for code in font.getBestCmap())
    return frozenset(charset)


NBSP = "\u00a0"


def plain(text):
    """Текст страницы с обычными пробелами. Типограф сборки ставит неразрывные
    после предлогов и перед тире; для сверки со строкой из данных это тот же пробел."""
    return text.replace(NBSP, " ")


def report(page, message):
    problems.append(f"{page}: {message}")


def pages():
    return sorted(SITE.rglob("*.html"))


def rel(path):
    return str(path.relative_to(SITE))


# Переключатель салонов в шапке и строки «Наши салоны» в подвале называют второй
# город бренда по делу: сайты Самуи и Дананга ссылаются друг на друга. Разметка
# этих двух блоков вырезается перед проверкой, чтобы FORBIDDEN продолжал ловить
# «Дананг», случайно оставшийся в тексте от донорского репозитория.
LOCATION_MARKUP = re.compile(
    r'<div class="loc__menu">.*?</div>|<div class="site-footer__places">.*?</div>',
    re.DOTALL)


def check_forbidden(path, text):
    text = LOCATION_MARKUP.sub("", text)
    for needle in FORBIDDEN:
        if needle in text:
            report(rel(path), f"след старого бренда или города: {needle!r}")


def entity_pattern(wrong):
    """Где искать неверное написание: латинское, кончающееся буквой, — целым словом
    («Natural Tech» не в «Natural Texture», «Lebel» не в «Lebelle»); кириллическое —
    подстрокой без границы слева и справа, чтобы «Лореал» ловил и «Лореаль»."""
    pattern = re.escape(wrong)
    if wrong[-1] in string.ascii_letters:
        pattern += LATIN_LETTER_AHEAD_FORBIDDEN
    return re.compile(pattern)


def check_entity_spelling(path, text, lang):
    """Написание аппаратов и методик — одно на весь сайт: общие правила и правила языка страницы.

    Разнобой рассыпает одну поисковую сущность на несколько: «M22» латиницей
    и «М22» кириллицей для поиска и ИИ — разные слова."""
    for wrong, right in {**COMMON_ENTITY_SPELLING, **ENTITY_SPELLING.get(lang, {})}.items():
        if entity_pattern(wrong).search(text):
            report(rel(path), f"написание сущности: {wrong!r} → нужно {right!r}")


def check_placeholders(path, text):
    """Нераскрытый плейсхолдер — это цена или ссылка, которых посетитель не увидит.

    Опечатка в имени позиции прайса или в токене оставляет «{price:...}» или «{whatsap}»
    прямо в тексте страницы и в JSON-LD, а сборка при этом проходит молча. Определение
    нераскрытого — то же, что у сборки (unresolved_tokens.py)."""
    for token in unresolved_in_page(text):
        report(rel(path), f"нераскрытый плейсхолдер в тексте: {token}")


def page_language(soup):
    """Язык страницы по <html lang>; пустая строка — язык не указан."""
    return soup.html.get("lang", "") if soup.html else ""


def check_typography(path, text, lang):
    """Страница прошла типограф: повторный проход ничего в ней не меняет.
    Правила берутся по языку страницы (<html lang>).

    Страница, собранная в обход BuildContext.render (pages.py), выходит с обычными пробелами —
    предлоги снова повисают в конце строк, а глазами в коде этого не видно.

    Страница без <html lang> или с языком без правил типографа — тоже находка: типограф
    такую страницу не трогает, и проверка «ничего не меняется» прошла бы вхолостую."""
    if lang not in RULES_BY_LANGUAGE:
        report(rel(path), f"типограф не проверен: язык страницы {lang!r} "
                          f"без правил в typography_rules.py (нет <html lang> или он чужой)")
        return
    if typograph_html(text, lang) != text:
        report(rel(path), "страница не прошла типограф: остались обычные пробелы "
                          "после предлогов, перед тире или после чисел")


def check_doubled_words(path, soup):
    """Слово, повторённое подряд: «от от 3000 ฿», «в в салоне».

    Такое рождается при подстановке цен и правке фраз: в прайсе «от 3000 ฿»,
    а в тексте перед плейсхолдером уже написано «от». Глазами в длинном ответе
    FAQ это не видно. Проверяется внутри одного текстового узла — соседние
    подписи в меню и в дровере законно повторяют друг друга."""
    for node in soup.stripped_strings:
        for match in DOUBLED_WORD_RE.finditer(node):
            report(rel(path), f"слово повторено дважды: {match.group(0)!r}")


def check_headings(path, soup):
    h1s = soup.select("main h1")
    if len(h1s) != 1:
        report(rel(path), f"заголовков h1 в main: {len(h1s)}, нужен ровно один")


def squeeze(text):
    """Текст с одиночными обычными пробелами: неразрывные и переносы не отличают заголовки."""
    return " ".join(text.split())


def content_h3(soup):
    """h3 внутри <main>, кроме заголовков карточек-ссылок. h3 внутри <a href> — название
    страницы, куда ведёт карточка («Что выбирают вместе…» на услугах, разделы на главной):
    оно стоит на каждой странице со ссылкой и, как подвал для h2, это навигация.
    Остальные h3 — заголовки содержания: карточки преимуществ услуг и главной."""
    return [squeeze(h3.get_text()) for h3 in soup.select("main h3")
            if not h3.find_parent("a", href=True)]


def collect_headings(path, soup, headings):
    """Копит h2 и h3 содержания страницы как (страница, язык, [тексты]) —
    повторы ловит repeated_headings()."""
    lang = page_language(soup)
    page = rel(path)
    headings["h2"].append((page, lang, [squeeze(h2.get_text()) for h2 in soup.select("main h2")]))
    headings["h3"].append((page, lang, content_h3(soup)))


def repeat_error(tag, lang, text, where):
    """Строка находки о повторе: каждая страница названа один раз, показаны первые три."""
    distinct = list(dict.fromkeys(where))
    if len(distinct) == 1:
        return f"{distinct[0]}: {tag} «{text}» повторяется на одной странице [{lang}]"
    shown = ", ".join(distinct[:3]) + ("…" if len(distinct) > 3 else "")
    return f"один и тот же {tag} на {len(distinct)} страницах [{lang}] ({shown}): «{text}»"


def repeated_headings(tag, found):
    """Повторы заголовка tag («h2», «h3») в одном языке: на разных страницах или на одной.

    «Запишитесь на консультацию» стояло на 23 страницах из 23, «Почему это работает» —
    на 17: такой заголовок не говорит ни клиенту, ни роботу, что именно под ним, и место
    в структуре страницы тратится впустую. found — [(страница, язык, [тексты])]; язык —
    <html lang> страницы: перевод того же заголовка на другом языке повтором не считается."""
    seen = defaultdict(list)
    for page, lang, texts in found:
        for text in texts:
            seen[(lang, text)].append(page)
    return [repeat_error(tag, lang, text, where)
            for (lang, text), where in sorted(seen.items()) if len(where) > 1]


def check_brand_in_title(path, soup, lang):
    """Название салона обязано быть в title каждой индексируемой страницы.

    Без него страница выглядит в выдаче чужой: человек видит запрос и не видит,
    чей это сайт. Связка одна на язык страницы: « — Neva Beauty» по-русски,
    « | Neva Beauty» по-английски; язык без связки — находка."""
    if soup.select_one('meta[name="robots"][content*="noindex"]'):
        return
    suffix = BRAND_SUFFIX.get(lang)
    if suffix is None:
        report(rel(path), f"суффикс title для языка {lang!r} не задан")
        return
    title_el = soup.select_one("title")
    title = title_el.get_text(strip=True) if title_el else ""
    if not title.endswith(suffix):
        report(rel(path), f"title не заканчивается на {suffix!r}: {title!r}")


def check_brand_in_lead(path, soup, brand_full):
    """Первый абзац после h1 называет салон полным именем.

    Верх страницы попадает в ответы ИИ чаще всего, и цитируют его без страницы
    вокруг: «мастера салона» в отрыве от шапки — ничьи мастера. Витрина прожила
    так с запуска до задачи 141: в её тексте название не встречалось ни разу."""
    if soup.select_one('meta[name="robots"][content*="noindex"]'):
        return
    h1 = soup.select_one("main h1")
    lead = h1.find_next("p") if h1 else None
    if not lead or brand_full not in plain(lead.get_text(" ", strip=True)):
        report(rel(path), f"первый абзац после h1 не называет салон: нет {brand_full!r}")


def check_og_title(path, soup):
    """og:title — заголовок карточки в мессенджере, он есть всегда."""
    if not og_content(soup, "og:title"):
        report(rel(path), "нет og:title")


def check_heading_order(path, soup):
    """Уровни заголовков в <main> идут без пропусков: h1 → h2 → h3.

    Прыжок h1 → h3 робот и скринридер читают как пропущенный раздел: список
    оказывается вложен в заголовок, которого на странице нет."""
    previous = 0
    for heading in soup.select("main h1, main h2, main h3, main h4, main h5, main h6"):
        level = int(heading.name[1])
        if previous and level > previous + 1:
            report(rel(path), f"пропуск уровня заголовка: h{previous} → h{level}")
        previous = level


def check_preloaded_image(path, soup):
    """У предзагруженной картинки первого экрана есть fetchpriority="high",
    а её набор ширин совпадает с набором в разметке.

    preload поднимает приоритет самой загрузки, но встреченная ниже <img> без
    приоритета всё равно встаёт в общую очередь отрисовки — LCP-кадр появляется
    позже. Атрибут легко потерять при правке шаблона, а в вёрстке это не видно.
    Расхождение imagesrcset и srcset тише и дороже: браузер скачивает один файл
    по предзагрузке и второй по разметке — вместо ускорения выходит лишний вес."""
    preload = soup.select_one('link[rel="preload"][as="image"]')
    if not preload:
        return
    href = preload.get("href", "")
    img = soup.select_one(f'main img[src="{href}"]')
    if img is None:
        report(rel(path), f"предзагружено изображение, которого нет в main: {href}")
        return
    if img.get("fetchpriority") != "high":
        report(rel(path), f'у предзагруженного изображения нет fetchpriority="high": {href}')
    for preload_attr, img_attr in (("imagesrcset", "srcset"), ("imagesizes", "sizes")):
        if preload.get(preload_attr, "") != img.get(img_attr, ""):
            report(rel(path), f"{preload_attr} предзагрузки не совпадает с {img_attr} картинки: {href}")


# Сколько байт документа может стоять перед ссылкой на стили. HTML приезжает
# порциями, и всё, что лежит перед ней, отодвигает первую отрисовку; сейчас
# перед ссылкой только doctype, <html>, charset и viewport — около 140 байт.
STYLESHEET_WITHIN_BYTES = 200


def check_stylesheet_first(path, text):
    """Ссылка на CSS стоит в первых байтах документа, раньше метатегов и JSON-LD."""
    offset = text.encode("utf-8").find(b'<link rel="stylesheet"')
    if not 0 <= offset <= STYLESHEET_WITHIN_BYTES:
        report(rel(path), f"ссылка на CSS на байте {offset}, "
                          f"должна быть в первых {STYLESHEET_WITHIN_BYTES}")


def check_reveal_fallback(path, soup):
    """Появления не должны прятать страницу, если их скрипт не загрузился.

    Блоки скрывает стиль, а показывает reveal.js. Без onerror у его тега сорванная
    загрузка оставляет контент невидимым: на витрине так пропадало 97 % текста."""
    hidden_by_style = soup.select_one("[data-reveal], [data-reveal-children]")
    script = soup.select_one("script#reveal-js")
    if hidden_by_style and not (script and script.get("onerror")):
        report(rel(path), "у тега reveal.js нет onerror: без скрипта блоки останутся скрытыми")


def check_h1_shown_at_once(path, soup):
    """Заголовок страницы не ждёт reveal.js: первый экран и так перед глазами.

    Пока скрипт не загрузился и не сработал наблюдатель, блок с атрибутом появления
    прозрачен — на разделах это откладывало отрисовку h1 на 0,5 с (задача 141)."""
    h1 = soup.find("h1")
    if h1 and h1.find_parent(attrs={"data-reveal": True}):
        report(rel(path), "h1 внутри блока с data-reveal — первый экран ждёт скрипт появлений")

def check_srcset(path, soup):
    """Каждый файл из srcset существует, а ширина в дескрипторе — настоящая.

    Набор ширин собирается из имён файлов, поэтому опечатка в лестнице ширин
    или незапущенный make_images.py дают 404 ровно на тех экранах, где браузер
    выберет пропавший вариант, — на своём мониторе этого не увидишь."""
    for img in soup.select("img[srcset]"):
        for candidate in img["srcset"].split(","):
            src, _, descriptor = candidate.strip().rpartition(" ")
            target = SITE / src.lstrip("/")
            if not target.exists():
                report(rel(path), f"нет файла из srcset: {src}")
                continue
            with Image.open(target) as frame:
                if f"{frame.width}w" != descriptor:
                    report(rel(path), f"ширина в srcset ({descriptor}) не совпадает"
                                      f" с файлом ({frame.width}w): {src}")


def check_font_coverage(path, soup):
    """Каждый знак страницы есть в самохостовых шрифтах.

    Шрифты подрезаны под нужный сайту набор знаков (make_fonts.py), поэтому
    новая буква в тексте — например латинская «z» в названии аппарата —
    отрисуется системным шрифтом. В вёрстке это выглядит как одна буква не в
    ту гарнитуру: заметно, только если знать, куда смотреть."""
    visible = (node for node in soup.find_all(string=True)
               if node.parent.name not in ("script", "style"))
    used = {c for text in visible for c in text if c.isprintable() and not c.isspace()}
    missing = sorted(used - font_charset(SITE / FONTS_DIR) - FONT_FALLBACK_CHARS)
    if missing:
        report(rel(path), f"знаков нет в шрифтах сайта: {''.join(missing)}")


_KEYFRAMES_RE = re.compile(r"@keyframes[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}")
_VISIBLE_RULE_RE = re.compile(r"([^{}]+)\{[^{}]*visibility\s*:\s*visible")


def check_no_visibility_visible():
    """В собранном CSS нет `visibility:visible` — показывают через `inherit`.

    Потомок с `visible` виден, даже когда предок спрятан через `hidden`: значок
    из закрытого меню светится посреди страницы, и мышью его в инструментах не
    выбрать. `inherit` слушается того, в чём лежит. Внутри @keyframes значение
    допустимо — там оно часть анимации, а не способ показать."""
    bundle = SITE / "assets" / "css" / "bundle.min.css"
    css = _KEYFRAMES_RE.sub("", bundle.read_text(encoding="utf-8"))
    for selector in _VISIBLE_RULE_RE.findall(css):
        report("bundle.min.css", f"visibility:visible у {selector.strip()!r} — нужно inherit")


def check_css_variables():
    """Каждая var(--x) без запасного значения объявлена в CSS сайта.

    Опечатка в имени переменной не ломает сборку и не видна в исходнике: браузер
    молча выбрасывает всё свойство. Так `gap:var(--sp-10)` при отсутствующем
    токене давал не 2,5rem, а ноль — зазор между колонками первого экрана
    пропадал на планшете, и заметить это можно было только замером."""
    declared, used = set(), {}
    for css in sorted((ROOT / "sources/css").glob("*.css")):
        text = re.sub(r"/\*.*?\*/", "", css.read_text(encoding="utf-8"), flags=re.S)
        declared.update(re.findall(r"(--[\w-]+)\s*:", text))
        # var(--x) без запятой внутри: с запятой есть запасное значение
        used.update({name: css.name for name in re.findall(r"var\(\s*(--[\w-]+)\s*\)", text)})
    # Часть переменных приходит из разметки и из JS, а не из CSS-файлов.
    inline = "".join(path.read_text(encoding="utf-8") for path in pages())
    inline += "".join(js.read_text(encoding="utf-8") for js in (SITE / "assets/js").glob("*.js"))
    declared.update(re.findall(r"(--[\w-]+)\s*:", inline))
    declared.update(re.findall(r'setProperty\(\s*["\'](--[\w-]+)', inline))
    for name, where in sorted(used.items()):
        if name not in declared:
            problems.append(f"sources/css/{where}: переменная {name} не объявлена — свойство не применится")


def check_images(path, soup):
    for img in soup.select("img"):
        src = img.get("src", "")
        if not src or src.startswith(("http://", "https://", "data:")):
            continue
        target = SITE / src.lstrip("/")
        if not target.exists():
            report(rel(path), f"нет файла изображения: {src}")
        if not img.get("alt", "").strip():
            report(rel(path), f"изображение без alt: {src}")
        if not (img.get("width") and img.get("height")):
            report(rel(path), f"изображение без width/height: {src}")


def check_brand_assets(path, soup):
    """Фавиконы, иконка iOS и манифест лежат на диске.

    check_images смотрит только <img>, поэтому битая ссылка на иконку проходила молча —
    именно так буква-заглушка в favicon.svg дожила до задачи 95. Ошибка тихая по своей
    природе: вкладка просто показывает пустой лист, и на странице ничего не ломается.
    """
    for link in soup.select('link[rel~="icon"], link[rel="apple-touch-icon"], link[rel="manifest"]'):
        href = link.get("href", "")
        if not href.startswith("/"):
            report(rel(path), f"ссылка на брендовый ассет не от корня: {href!r}")
            continue
        if not (SITE / href.lstrip("/")).exists():
            report(rel(path), f"нет файла брендового ассета: {href}")


def check_links(path, soup):
    for a in soup.select("a[href]"):
        href = a["href"]
        if href.startswith(("http://", "https://", "mailto:", "tel:", "#")):
            continue
        target_path = urlsplit(href).path
        if not target_path.startswith("/"):
            continue
        target = SITE / target_path.lstrip("/")
        if target.is_dir():
            target = target / "index.html"
        elif not target.suffix:
            target = target.with_suffix(".html")
        if not target.exists():
            report(rel(path), f"битая внутренняя ссылка: {href}")


def check_contact_marks(path, soup):
    """Каждая ссылка связи несёт метки для Метрики (contacts.py).

    Ссылка без data-contact и data-place в статистике не видна: клик по ней
    не станет целью contact. Ссылка, собранная мимо contact_marks или
    fill_contact_links, остаётся такой молча."""
    for a in soup.select("a[href]"):
        if not CONTACT_HOST_RE.search(urlsplit(a["href"]).hostname or ""):
            continue
        if a.get("data-contact") not in CHANNELS or a.get("data-place") not in PLACES:
            report(rel(path), f"ссылка связи без меток для Метрики: {a['href']}")


def check_schema(path, soup):
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            json.loads(script.string or "")
        except (json.JSONDecodeError, TypeError) as exc:
            report(rel(path), f"невалидный JSON-LD: {exc}")


def check_faq(path, soup):
    """Вопросы из FAQPage должны быть на странице заголовками, слово в слово.

    Разметка без видимого вопроса — обещание поиску, которого страница не держит;
    вопрос не заголовком ИИ и поиск за вопрос не считают."""
    marked = []
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            graph = json.loads(script.string or "").get("@graph", [])
        except (json.JSONDecodeError, TypeError, AttributeError):
            return
        for node in graph:
            if node.get("@type") == "FAQPage":
                marked += [q["name"] for q in node["mainEntity"]]
    visible = [plain(h.get_text(strip=True)) for h in soup.select(".faq__q h3")]
    if marked != visible:
        report(rel(path), f"вопросы FAQ в разметке {marked} ≠ заголовки на странице {visible}")


def og_content(soup, prop):
    tag = soup.select_one(f'meta[property="{prop}"]') or soup.select_one(f'meta[name="{prop}"]')
    return tag.get("content", "").strip() if tag else ""


def check_open_graph(path, soup):
    """Превью ссылки в мессенджерах: картинка на месте и заявленного размера.

    Карточку рисует краулер, который читает только <head>: файла нет или размер
    в разметке разошёлся с настоящим — и вместо превью придёт пустая рамка."""
    canonical = soup.select_one('link[rel="canonical"]')
    if canonical and og_content(soup, "og:url") != canonical.get("href", ""):
        report(rel(path), "og:url не совпадает с canonical")
    image = og_content(soup, "og:image")
    if not image.startswith(BASE_URL + "/"):
        report(rel(path), f"og:image не абсолютный: {image!r}")
        return
    if og_content(soup, "twitter:image") != image:
        report(rel(path), "twitter:image не совпадает с og:image")
    if not og_content(soup, "og:image:alt"):
        report(rel(path), "нет og:image:alt")
    target = SITE / image[len(BASE_URL) + 1:]
    if not target.exists():
        report(rel(path), f"нет файла превью: {image}")
        return
    declared = (og_content(soup, "og:image:width"), og_content(soup, "og:image:height"))
    with Image.open(target) as im:
        real = tuple(str(side) for side in im.size)
    if declared != real:
        report(rel(path), f"размер превью в разметке {declared}, у файла {real}")
    if real != OG_SIZE:
        report(rel(path), f"превью {real}, соцсети ждут {OG_SIZE}")


def check_meta(path, soup, titles, descriptions):
    title_el = soup.select_one("title")
    title = title_el.get_text(strip=True) if title_el else ""
    if not title:
        report(rel(path), "нет title")
    elif len(title) > TITLE_MAX:
        report(rel(path), f"title длиной {len(title)}, максимум {TITLE_MAX}")
    titles[title].append(rel(path))

    desc_el = soup.select_one('meta[name="description"]')
    desc = desc_el.get("content", "").strip() if desc_el else ""
    noindex = soup.select_one('meta[name="robots"][content*="noindex"]') is not None
    if noindex:
        return
    # Нижняя граница только для индексируемых страниц: в выдаче под заголовок
    # отведено около 60 знаков, и короткий title отдаёт это место впустую —
    # страница отвечает ровно на один запрос там, где могла бы на два.
    if title and len(title) < TITLE_MIN:
        report(rel(path), f"title длиной {len(title)}, минимум {TITLE_MIN}")
    if not desc:
        report(rel(path), "нет meta description")
    elif not DESC_MIN <= len(desc) <= DESC_MAX:
        report(rel(path), f"meta description длиной {len(desc)}, нужно {DESC_MIN}–{DESC_MAX}")
    descriptions[desc].append(rel(path))


def check_verification(files):
    """Мета-теги подтверждения прав стоят на главной основного языка и только на ней.

    Панель вебмастера снимает подтверждение, если тег пропал, — а пропасть он может
    молча при любой правке шаблонов. На внутренних страницах тег бесполезен и
    выдаёт токен лишний раз, поэтому лишние вхождения тоже считаем ошибкой; главная
    переводного языка (/en/) к ним относится: подтверждён домен, а не язык.
    Основной язык живёт в корне домена, поэтому его главная — SITE/index.html.
    """
    tokens = SITE_CONFIG.get("verification") or {}
    for key, tag in VERIFICATION_TAGS.items():
        token = (tokens.get(key) or "").strip()
        for path in files:
            el = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser").select_one(
                f'meta[name="{tag}"]')
            found = el.get("content", "").strip() if el else ""
            on_home = path.name == "index.html" and path.parent == SITE
            if on_home and token and found != token:
                report(rel(path), f"мета-тег {tag}: ожидался {token!r}, найдено {found!r}")
            elif not on_home and found:
                report(rel(path), f"мета-тег {tag} вне главной страницы")


def check_indexnow_key():
    """Файл ключа IndexNow лежит в корне сайта и содержит ровно ключ из site.yml.

    Без него Bing и Яндекс отклоняют сообщения деплоя об изменённых страницах,
    а сайт при этом выкладывается как обычно — сбой видно только в задаче отправки.
    """
    key = (SITE_CONFIG.get("indexnow_key") or "").strip()
    key_file = SITE / indexnow_key_file(key)
    if not key or not key_file.is_file() or key_file.read_text(encoding="utf-8") != key:
        report(key_file.name, "нет файла ключа IndexNow с ключом из site.yml")

def check_page_dates():
    """dateModified в разметке совпадает с lastmod той же страницы в sitemap.

    Дата живёт в двух местах: в sitemap её читает краулер до захода на страницу,
    в JSON-LD — поиск и ИИ уже на странице. Разойтись они могут молча (заглушка
    не заменилась, страница выпала из журнала), а расхождение дат поиск читает
    как повод не доверять ни одной из них."""
    sitemap = (SITE / "sitemap.xml").read_text(encoding="utf-8")
    lastmod = dict(re.findall(r"<loc>([^<]+)</loc><lastmod>([^<]+)</lastmod>", sitemap))
    if not lastmod:
        problems.append("sitemap.xml: не разобрана ни одна запись")
    for url, date in lastmod.items():
        path = SITE / (url[len(BASE_URL):].strip("/") or ".") / "index.html"
        if not path.exists():
            problems.append(f"sitemap.xml: нет файла страницы {url}")
            continue
        soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
        marked = [node.get("dateModified")
                  for script in soup.select('script[type="application/ld+json"]')
                  for node in json.loads(script.string or "{}").get("@graph", [])
                  if node.get("@type") == "WebPage"]
        if marked != [date]:
            report(rel(path), f"dateModified {marked} ≠ lastmod в sitemap {date!r}")


def check_visible_date(path, soup):
    """У индексируемой страницы дата обновления видна человеку, а не только роботу.

    dateModified в JSON-LD отвечает поиску, но ИИ цитирует то, что читает
    в тексте. Косметология — YMYL-тема: страница без видимой даты выглядит
    недатированной. Дата совпадает с dateModified, это сверяет check_page_dates."""
    if soup.select_one('meta[name="robots"][content*="noindex"]'):
        return
    stamp = soup.select_one(".site-footer__bottom time")
    if not stamp or not stamp.get("datetime"):
        report(rel(path), "нет видимой даты обновления страницы в подвале")


def check_price_question(path, soup):
    """Заголовок блока цен — вопрос, которым аудитория ищет цену.

    «Сколько стоит» — самый частый запрос аудитории, и отвечает на него прайс
    прямо под заголовком. Абзаца, который пересказывал прайс словами, над ним
    нет: заказчик снял его как повтор тех же сумм (задача 122)."""
    block = soup.select_one(".pricelist-section")
    if not block:
        return  # страница без цен — служебная
    heading = block.select_one("h2")
    if not heading or not heading.get_text(strip=True).endswith("?"):
        report(rel(path), f"заголовок блока цен не вопрос: "
                          f"{heading.get_text(strip=True) if heading else None!r}")


def lastmod_placeholders(locales):
    """Заглушки даты изменения: общая для разметки и по одной видимой у каждого языка."""
    return (LASTMOD_PLACEHOLDER, *(locale.t("date.placeholder") for locale in locales))


def check_placeholder_leak(path, text, placeholders):
    """Заглушка даты не должна доехать до страницы.

    Настоящую дату подставляет write_page уже в готовый HTML. Страница, собранная
    мимо него (служебная, новая), унесла бы в прод «0000-00-00» видимым текстом
    или заглушку своего языка — «00 месяца 0000 года»."""
    for placeholder in placeholders:
        if placeholder in text:
            report(rel(path), f"незаменённая заглушка даты {placeholder!r}")


def check_title_prefixes(titles):
    """Два title с одинаковым началом — заявка на каннибализацию.

    Поиск показывает по запросу одну страницу из пары и выбирает её сам;
    так раздел и его услуга отбирают друг у друга показы."""
    seen = {}
    for title, where in titles.items():
        if not title:
            continue
        prefix = title[:TITLE_PREFIX].lower()
        if prefix in seen:
            problems.append(
                f"одинаковое начало title у {seen[prefix]} и {where[0]}: {prefix!r}")
        seen[prefix] = where[0]


def check_duplicates(label, groups):
    for value, where in groups.items():
        if value and len(where) > 1:
            problems.append(f"дубль {label} на страницах {', '.join(where)}: {value!r}")


def language_groups():
    """Накопитель «язык → значение → страницы»: дубли ищутся внутри языка."""
    return defaultdict(lambda: defaultdict(list))


def check_language_duplicates(titles, descriptions, headings):
    """Дубли title, description, h2, h3 и начал title — по каждому языку отдельно.
    headings — {"h2": found, "h3": found}, found — [(страница, язык, [тексты])]."""
    for lang in sorted(set(titles) | set(descriptions)):
        check_duplicates("title", titles[lang])
        check_title_prefixes(titles[lang])
        check_duplicates("meta description", descriptions[lang])
    for tag, found in headings.items():
        problems.extend(repeated_headings(tag, found))


def check_language_rules(path, text, soup, lang, placeholders):
    """Проверки текста страницы: правила берутся по языку страницы."""
    check_forbidden(path, plain(text))
    check_entity_spelling(path, plain(text), lang)
    check_placeholders(path, text)
    check_placeholder_leak(path, text, placeholders)
    check_typography(path, text, lang)
    check_doubled_words(path, soup)


def check_structure(path, text, soup, brand_full, lang):
    """Проверки разметки страницы: заголовки, картинки, ссылки, метатеги, дата."""
    check_headings(path, soup)
    check_heading_order(path, soup)
    check_brand_in_title(path, soup, lang)
    check_brand_in_lead(path, soup, brand_full)
    check_og_title(path, soup)
    check_images(path, soup)
    check_brand_assets(path, soup)
    check_srcset(path, soup)
    check_stylesheet_first(path, text)
    check_reveal_fallback(path, soup)
    check_h1_shown_at_once(path, soup)
    check_font_coverage(path, soup)
    check_preloaded_image(path, soup)
    check_links(path, soup)
    check_contact_marks(path, soup)
    check_schema(path, soup)
    check_open_graph(path, soup)
    check_faq(path, soup)
    check_visible_date(path, soup)
    check_price_question(path, soup)


def check_expected_language(path, lang, locales):
    """Язык страницы — один из ожидаемых по настройкам; иначе это черновик в боевом каталоге."""
    error = foreign_language_error(rel(path), lang, locales)
    if error:
        problems.append(error)


def check_pages(files, locales):
    """Все страницы: проверки каждой и накопленные по языкам title, description, h2 и h3.
    Страница на языке вне ожидаемых locales — находка."""
    placeholders = lastmod_placeholders(locales)
    titles, descriptions = language_groups(), language_groups()
    headings = {"h2": [], "h3": []}
    for path in files:
        text = path.read_text(encoding="utf-8")
        soup = BeautifulSoup(text, "html.parser")
        lang = page_language(soup)
        check_expected_language(path, lang, locales)
        check_language_rules(path, text, soup, lang, placeholders)
        check_structure(path, text, soup, SITE_CONFIG["brand_full"], lang)
        collect_headings(path, soup, headings)
        check_meta(path, soup, titles[lang], descriptions[lang])
    check_language_duplicates(titles, descriptions, headings)


def use_site(path):
    """Каталог проверки: SITE читают почти все проверки модуля."""
    global SITE
    SITE = path


def parse_args(argv):
    parser = argparse.ArgumentParser(description="Проверки качества собранных страниц")
    add_site_options(parser, DEFAULT_SITE)
    return parser.parse_args(argv)


def main(argv=None):
    problems.clear()  # находки прошлого запуска в этом же процессе — не наши
    args = parse_args(argv)
    use_site(checked_directory(args))
    locales = expected_locales(SITE_CONFIG, args.preview)
    print(f"языки: {', '.join(locale.code for locale in locales)}")
    files = pages()
    if not files:
        print("Сайт не собран — нечего проверять. Запустите generator/build.py")
        return 1
    problems.extend(missing_language_errors(SITE, locales))
    check_pages(files, locales)
    check_css_variables()
    check_no_visibility_visible()
    check_verification(files)
    check_indexnow_key()
    check_page_dates()

    if problems:
        print(f"НАЙДЕНО ПРОБЛЕМ: {len(problems)}")
        for line in problems:
            print(" ", line)
        return 1
    print(f"проверено страниц: {len(files)}")
    print("CONTENT CHECKS OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
