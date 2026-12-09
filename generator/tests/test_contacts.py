"""Метки ссылок связи: что ставит contacts.py и на что он падает."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from contacts import CHANNELS, PLACES, contact_link, fill_contact_links, tracking_attrs
from locales import load_locale

CONTACTS = {"whatsapp_url": "https://wa.me/1", "telegram_url": "https://t.me/x",
            "instagram_url": "https://www.instagram.com/x/"}
SITE_CONTACTS = {"whatsapp_url": "https://wa.me/79990289115", "telegram_url": "https://t.me/shyrakras",
                 "instagram_url": "https://www.instagram.com/th.neva.beauty/"}
NEW_TAB = 'target="_blank" rel="noopener"'
GENERIC_TEXT = "Здравствуйте! Хочу записаться"
GENERIC_QUERY = ("%D0%97%D0%B4%D1%80%D0%B0%D0%B2%D1%81%D1%82%D0%B2%D1%83%D0%B9%D1%82%D0%B5%21"
                 "%20%D0%A5%D0%BE%D1%87%D1%83%20%D0%B7%D0%B0%D0%BF%D0%B8%D1%81%D0%B0%D1%82%D1%8C%D1%81%D1%8F")
PAGE_QUERY_EPILATION = (GENERIC_QUERY + "%20%D0%BD%D0%B0%3A%20%D0%9B%D0%B0%D0%B7%D0%B5%D1%80%D0%BD%D0%B0%D1%8F"
                        "%20%D1%8D%D0%BF%D0%B8%D0%BB%D1%8F%D1%86%D0%B8%D1%8F")
SHOP_QUERY = ("%D0%97%D0%B4%D1%80%D0%B0%D0%B2%D1%81%D1%82%D0%B2%D1%83%D0%B9%D1%82%D0%B5%21"
              "%20%D0%A5%D0%BE%D1%87%D1%83%20%D0%BA%D1%83%D0%BF%D0%B8%D1%82%D1%8C"
              "%20%D0%BA%D0%BE%D1%81%D0%BC%D0%B5%D1%82%D0%B8%D0%BA%D1%83")
PRODUCT_QUERY = ("%D0%97%D0%B4%D1%80%D0%B0%D0%B2%D1%81%D1%82%D0%B2%D1%83%D0%B9%D1%82%D0%B5%21"
                 "%20%D0%98%D0%BD%D1%82%D0%B5%D1%80%D0%B5%D1%81%D1%83%D0%B5%D1%82"
                 "%20Davines%20OI%20Oil%2C%2050%20ml")
PAGE_TEXT_EPILATION = GENERIC_TEXT + " на: Лазерная эпиляция"
SHOP_TEXT = "Здравствуйте! Хочу купить косметику"
PRODUCT_TEXT = "Здравствуйте! Интересует Davines OI Oil, 50 ml"

# Строки атрибутов — с опубликованных страниц th.neva.beauty (index.html, lazernaya-epilyaciya,
# kosmetika, volosy): место, текст обращения, query адреса.
WHATSAPP_WITH_TEXT = [
    ("hero", GENERIC_TEXT, GENERIC_QUERY),
    ("strip", GENERIC_TEXT, GENERIC_QUERY),
    ("header", GENERIC_TEXT, GENERIC_QUERY),
    ("drawer", GENERIC_TEXT, GENERIC_QUERY),
    ("booking", GENERIC_TEXT, GENERIC_QUERY),
    ("inline", GENERIC_TEXT, GENERIC_QUERY),
    ("booking", PAGE_TEXT_EPILATION, PAGE_QUERY_EPILATION),
    ("hero", PAGE_TEXT_EPILATION, PAGE_QUERY_EPILATION),
    ("hero", SHOP_TEXT, SHOP_QUERY),
    ("product", PRODUCT_TEXT, PRODUCT_QUERY),
]
WITHOUT_TEXT = [
    ("whatsapp", "footer", 'href="https://wa.me/79990289115"'),
    ("telegram", "footer", 'href="https://t.me/shyrakras"'),
    ("instagram", "footer", 'href="https://www.instagram.com/th.neva.beauty/"'),
    ("whatsapp", "drawer", 'href="https://wa.me/79990289115"'),
    ("telegram", "drawer", 'href="https://t.me/shyrakras"'),
    ("instagram", "drawer", 'href="https://www.instagram.com/th.neva.beauty/"'),
    ("telegram", "strip", 'href="https://t.me/shyrakras"'),
    ("telegram", "booking", 'href="https://t.me/shyrakras"'),
    ("instagram", "booking", 'href="https://www.instagram.com/th.neva.beauty/"'),
]


class TrackingAttrsTest(unittest.TestCase):
    def test_gives_channel_and_place_marks(self):
        self.assertEqual(tracking_attrs("whatsapp", "hero"),
                         'data-contact="whatsapp" data-place="hero"')

    def test_every_channel_and_place_is_accepted(self):
        for channel in CHANNELS:
            for place in PLACES:
                tracking_attrs(channel, place)

    def test_unknown_channel_fails(self):
        with self.assertRaisesRegex(ValueError, "Неизвестный канал связи"):
            tracking_attrs("viber", "hero")

    def test_unknown_place_fails(self):
        with self.assertRaisesRegex(ValueError, "Неизвестное место кнопки"):
            tracking_attrs("whatsapp", "sidebar")


class FillContactLinksTest(unittest.TestCase):
    def test_href_placeholder_gets_url_and_marks(self):
        html = '<a href="{telegram}" rel="noopener">TG</a>'
        self.assertEqual(
            fill_contact_links(html, CONTACTS, "faq"),
            '<a href="https://t.me/x" data-contact="telegram" data-place="faq" rel="noopener">TG</a>')

    def test_every_channel_is_filled(self):
        html = " ".join(f'<a href="{{{channel}}}">x</a>' for channel in CHANNELS)
        result = fill_contact_links(html, CONTACTS, "text")
        for channel in CHANNELS:
            self.assertIn(f'data-contact="{channel}" data-place="text"', result)

    def test_placeholder_outside_href_is_left_alone(self):
        html = "Пишите: {whatsapp}"
        self.assertEqual(fill_contact_links(html, CONTACTS, "faq"), html)

    def test_unknown_place_fails(self):
        with self.assertRaises(ValueError):
            fill_contact_links("<a>x</a>", CONTACTS, "sidebar")


class ContactLinkTest(unittest.TestCase):
    def test_contact_attrs_match_current_markup(self):
        for place, text, query in WHATSAPP_WITH_TEXT:
            with self.subTest(place=place, query=query):
                self.assertEqual(
                    contact_link(SITE_CONTACTS, "whatsapp", place, text),
                    f'href="https://wa.me/79990289115?text={query}" {NEW_TAB} '
                    f'data-contact="whatsapp" data-place="{place}"')

    def test_contact_without_text_matches_current_markup(self):
        for channel, place, href in WITHOUT_TEXT:
            with self.subTest(channel=channel, place=place):
                self.assertEqual(
                    contact_link(SITE_CONTACTS, channel, place),
                    f'{href} {NEW_TAB} data-contact="{channel}" data-place="{place}"')

    def test_whatsapp_without_message_has_bare_address(self):
        self.assertEqual(
            contact_link(SITE_CONTACTS, "whatsapp", "footer"),
            f'href="https://wa.me/79990289115" {NEW_TAB} data-contact="whatsapp" data-place="footer"')

    def test_telegram_message_raises(self):
        with self.assertRaisesRegex(ValueError, "не принимает текст"):
            contact_link(SITE_CONTACTS, "telegram", "booking", GENERIC_TEXT)

    def test_instagram_message_raises(self):
        with self.assertRaises(ValueError):
            contact_link(SITE_CONTACTS, "instagram", "booking", GENERIC_TEXT)

    def test_unknown_place_fails(self):
        with self.assertRaisesRegex(ValueError, "Неизвестное место кнопки"):
            contact_link(SITE_CONTACTS, "whatsapp", "sidebar")

    def test_result_is_markup_so_template_does_not_escape_it(self):
        self.assertTrue(hasattr(contact_link(SITE_CONTACTS, "telegram", "footer"), "__html__"))


class RussianContactTextTest(unittest.TestCase):
    """Тексты обращения в ru.yml — те самые строки, что стояли в шаблонах."""

    def setUp(self):
        self.locale = load_locale("ru")

    def test_generic_text(self):
        self.assertEqual(self.locale.t("contact.text_generic"), GENERIC_TEXT)

    def test_page_text(self):
        self.assertEqual(self.locale.t("contact.text_page", title="Лазерная эпиляция"),
                         PAGE_TEXT_EPILATION)

    def test_shop_text(self):
        self.assertEqual(self.locale.t("contact.text_shop"), SHOP_TEXT)

    def test_product_text(self):
        self.assertEqual(self.locale.t("contact.text_product", product="Davines OI Oil, 50 ml"),
                         PRODUCT_TEXT)


if __name__ == "__main__":
    unittest.main()
