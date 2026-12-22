"""Проверка шапки на границе меню и бургера: с 1200 px полное меню, ниже бургер
(multilingual.css: с пилюлей языка русская шапка в 1160–1199 px не помещается).

Замер лежит в check_header_fit.js, здесь — решение по нему. Состояния страницы:
  • бургер — на HEADER_DESKTOP_WIDTH − 1 виден бургер, меню, переключателя языка и кнопки
    записи в шапке нет;
  • шапка — на HEADER_DESKTOP_WIDTH меню в один ряд, шапка не шире контейнера, зазоры между
    логотипом, меню, переключателем языка и кнопкой не меньше заданных стилями, знак логотипа
    почти не сжат, страница не едет вбок.
Запаса на ещё один пункт меню не требуется: в меню th семь пунктов, восьмой владелец не
заказывал (у vn.neva.beauty запас проверяется под их седьмой пункт).
Граница проверяется с двух сторон: сдвиг правил CSS в любую сторону ломает одно из состояний.
Запускает check_layout.py."""
from pathlib import Path

HEADER_DESKTOP_WIDTH = 1200
BURGER_WIDTH = HEADER_DESKTOP_WIDTH - 1
# check_header_fit.js общий с vn.neva.beauty и умеет добавлять в меню копии пунктов; здесь — без них.
MEASURE_AS_BUILT = {"extraItems": 0, "withDropdown": False}
MEASURE_FILE = Path(__file__).resolve().parent / "check_header_fit.js"

STATE_BURGER = "бургер"
STATE_DESKTOP = "шапка"

EDGE_TOLERANCE = 0.5
GAP_TOLERANCE = 0.5
# Знак логотипа ужимается, когда места мало; доля пикселя — округление, не нехватка места.
MAX_LOGO_SQUEEZE = 2
NAV_ROW_TOLERANCE = 1

LOGO = "logo"
NAV = "nav"
LANG_PILL = "langPill"
CTA = "cta"
ITEM_LABELS = {LOGO: "логотип", NAV: "меню", LANG_PILL: "переключатель языка", CTA: "кнопка записи"}
ITEM_ORDER = (LOGO, NAV, LANG_PILL, CTA)
DESKTOP_ONLY_ITEMS = (NAV, LANG_PILL, CTA)


def hidden_items(measured, items):
    """Подписи элементов из items, которые на странице не видны."""
    return [ITEM_LABELS[name] for name in items if not measured["items"][name]["visible"]]


def visible_items(measured, items):
    """Подписи элементов из items, которые на странице видны."""
    return [ITEM_LABELS[name] for name in items if measured["items"][name]["visible"]]


def gap_findings(measured):
    """Зазор между соседями шапки меньше минимального, заложенного в стилях."""
    findings = []
    for left_name, right_name in zip(ITEM_ORDER, ITEM_ORDER[1:]):
        gap = measured["items"][right_name]["left"] - measured["items"][left_name]["right"]
        if gap < measured["minGap"] - GAP_TOLERANCE:
            findings.append(f"зазор «{ITEM_LABELS[left_name]} — {ITEM_LABELS[right_name]}» "
                            f"{gap:.1f} px, меньше {measured['minGap']:.0f} px")
    return findings


def overflow_findings(measured):
    """Шапка вылезает за контейнер или тянет страницу вбок, меню в несколько рядов."""
    findings = []
    overflow = measured["items"][CTA]["right"] - measured["contentRight"]
    if overflow > EDGE_TOLERANCE:
        findings.append(f"кнопка записи вылезает за контейнер на {overflow:.1f} px")
    if measured["navHeight"] > measured["tallestNavItemHeight"] + NAV_ROW_TOLERANCE:
        findings.append(f"меню не в один ряд (высота {measured['navHeight']:.0f} px)")
    if measured["documentOverflow"] > 0:
        findings.append(f"страница шире окна на {measured['documentOverflow']} px")
    return findings


def desktop_findings(measured):
    """Находки состояния «шапка»."""
    findings = []
    missing = hidden_items(measured, ITEM_ORDER)
    if missing:
        findings.append("не видно: " + ", ".join(missing))
    if measured["burgerVisible"]:
        findings.append("бургер виден вместе с меню")
    if measured["logoSqueeze"] > MAX_LOGO_SQUEEZE:
        findings.append(f"знак логотипа сжат на {measured['logoSqueeze']:.1f} px")
    if missing:
        return findings
    return findings + gap_findings(measured) + overflow_findings(measured)


def burger_findings(measured):
    """Находки состояния «бургер»: кнопка видна, десктопной шапки нет, страница не едет вбок."""
    findings = []
    if not measured["burgerVisible"]:
        findings.append("бургер не виден")
    shown = visible_items(measured, DESKTOP_ONLY_ITEMS)
    if shown:
        findings.append("в шапке видно то, что должно быть только в меню: " + ", ".join(shown))
    if measured["documentOverflow"] > 0:
        findings.append(f"страница шире окна на {measured['documentOverflow']} px")
    return findings


def header_errors(url, width, state, measured):
    """Строки ошибок одной страницы в одном состоянии шапки."""
    if not measured["hasHeader"]:
        return [f"{url} {width} px [{state}]: на странице нет шапки (.site-header)"]
    find = burger_findings if state == STATE_BURGER else desktop_findings
    return [f"{url} {width} px [{state}]: {finding}" for finding in find(measured)]


def read_measure_script():
    """Текст замера шапки для page.evaluate."""
    return MEASURE_FILE.read_text(encoding="utf-8")
