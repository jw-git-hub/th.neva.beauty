"""Ссылки на ту же страницу на каждом языке сайта: пилюля в шапке, строка в меню
и подвале. Подписи берутся из языка цели: «EN — English version» по-английски,
«RU — русская версия» по-русски — так гость узнаёт свой язык, не зная чужого.

Копия модуля vn.neva.beauty: правку переносить в оба сайта.
Отличия th: сайт с одним языком переключателя не показывает — is_multilingual
и пустой список ссылок. До запуска английского опубликованная сборка
(locales: [ru]) остаётся побайтно прежней."""
from dataclasses import dataclass

# Переключатель нужен, когда есть из чего выбирать: два языка и больше.
MIN_SWITCH_LANGUAGES = 2


@dataclass(frozen=True)
class LanguageLink:
    code: str
    html_lang: str
    short: str
    name: str
    label: str
    href: str
    is_current: bool


def is_multilingual(language_count):
    return language_count >= MIN_SWITCH_LANGUAGES


def language_links(routes, current, page_id):
    if not is_multilingual(len(routes.locales)):
        return []
    return [LanguageLink(code=locale.code, html_lang=locale.html_lang,
                         short=locale.t("language.short"), name=locale.t("language.name"),
                         label=locale.t("language.switch_label"),
                         href=routes.href(locale, page_id),
                         is_current=locale.code == current.code)
            for locale in routes.locales]
