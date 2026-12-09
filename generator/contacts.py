"""Ссылки связи: адрес мессенджера с текстом обращения и метки для статистики.

Все ссылки связи в шаблонах собираются здесь (contact_link): адрес, новая вкладка
и метки. Текст обращения шаблон берёт из языка (ui.contact в locales/<код>.yml) и
передаёт готовой строкой — модуль только кладёт его в адрес. Владелец видит в
Яндекс.Метрике, с какой страницы и какой кнопкой гость пошёл в мессенджер: каждая
ссылка помечена каналом (data-contact) и местом кнопки (data-place), а обработчик в
partials/metrika.html.j2 читает эти метки при клике и отправляет цель contact.
Ссылка без метки в Метрике не видна: check_content.py ловит такую в готовых страницах.
Ссылки политики и ссылки из текстов yml (fill_contact_links) несут только метки.

Образец — contacts.py vn.neva.beauty (contact_url, link_attrs).
Отличия th: места кнопок свои (PLACES); текст обращения только у WhatsApp, флага
telegram_prefill в site.yml нет; текст приходит в contact_link готовой строкой message,
а не берётся из данных страницы; адрес с текстом кодирует quote, как прежний фильтр urlencode.
"""
import urllib.parse

from markupsafe import Markup, escape

CHANNELS = ("whatsapp", "telegram", "instagram")
PLACES = ("header", "hero", "strip", "booking", "inline", "drawer", "footer",
          "faq", "text", "product", "privacy")
# Текст обращения мессенджер получает только от WhatsApp: Telegram и Instagram
# открываются голым адресом.
PREFILLED_CHANNELS = ("whatsapp",)
PREFILL_PARAM = "text"  # параметр адреса, в котором мессенджер получает текст обращения
CHANNEL_URL_KEY = "{channel}_url"  # ключ адреса канала в contacts site.yml


def _check(channel, place):
    if channel not in CHANNELS:
        raise ValueError(f"Неизвестный канал связи {channel!r}, ожидался один из {CHANNELS}")
    if place not in PLACES:
        raise ValueError(f"Неизвестное место кнопки {place!r}, ожидалось одно из {PLACES}")


def _attrs(channel, place):
    return f'data-contact="{channel}" data-place="{place}"'


def tracking_attrs(channel, place):
    """Метки ссылки связи для шаблона: канал и место кнопки."""
    _check(channel, place)
    return Markup(_attrs(channel, place))


def fill_contact_links(html, contacts, place):
    """Ссылки на мессенджеры в HTML из yml: href="{whatsapp}" получает адрес
    и метки. Плейсхолдер вне href не трогается."""
    for channel in CHANNELS:
        _check(channel, place)
        url = escape(contact_url(contacts, channel))
        html = html.replace(f'href="{{{channel}}}"',
                            f'href="{url}" {_attrs(channel, place)}')
    return html


def contact_url(contacts, channel, message=None):
    """Адрес канала; с текстом обращения — только у каналов, которые его принимают."""
    base = contacts[CHANNEL_URL_KEY.format(channel=channel)]
    if message is None:
        return base
    if channel not in PREFILLED_CHANNELS:
        raise ValueError(f"Канал {channel!r} не принимает текст обращения: "
                         f"он есть только у {PREFILLED_CHANNELS}")
    return f"{base}?{PREFILL_PARAM}={urllib.parse.quote(message)}"


def contact_link(contacts, channel, place, message=None):
    """Атрибуты ссылки связи для шаблона: адрес, новая вкладка, метки канала и места."""
    _check(channel, place)
    url = escape(contact_url(contacts, channel, message))
    return Markup(f'href="{url}" target="_blank" rel="noopener" {_attrs(channel, place)}')
