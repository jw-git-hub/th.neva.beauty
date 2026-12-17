"""IndexNow: какие адреса уходят поисковику после деплоя.

Ошибка здесь не видна ни на странице, ни в сборке: лишние адреса поисковик
со временем перестаёт принимать всерьёз, пропущенные он узнает только при
следующем обходе — у молодого сайта через месяцы.
"""
import http.client
import sys
import urllib.error
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from build import OUT
import indexnow
from indexnow import (PageMissing, SiteUnreachable, built_page_path, changed_urls,
                      payload, read_live, sitemap_urls)

BASE_URL = "https://th.neva.beauty"
SITEMAP = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://th.neva.beauty/</loc><lastmod>2026-10-11</lastmod></url>
  <url><loc>https://th.neva.beauty/volosy/</loc><lastmod>2026-10-11</lastmod></url>
</urlset>
"""


def test_sitemap_urls_are_read_in_order():
    assert sitemap_urls(SITEMAP) == [f"{BASE_URL}/", f"{BASE_URL}/volosy/"]


def test_url_maps_to_its_built_file():
    assert built_page_path(f"{BASE_URL}/") == OUT / "index.html"
    assert built_page_path(f"{BASE_URL}/volosy/") == OUT / "volosy" / "index.html"


def check(built, live):
    return changed_urls(["u"], lambda url: built, lambda url: live)


def test_same_page_is_not_sent():
    assert check("<p>Стрижка</p>", "<p>Стрижка</p>") == []


def test_changed_text_is_sent():
    assert check("<p>Стрижка и укладка</p>", "<p>Стрижка</p>") == ["u"]


def raising(error):
    def read(url):
        raise error
    return read


def test_page_missing_on_site_is_sent():
    """404 или 410: на сайте страницы нет, она новая."""
    assert changed_urls(["u"], lambda url: "<p>Стрижка</p>", raising(PageMissing())) == ["u"]


def test_site_not_answering_is_sent_with_a_warning(capsys):
    """Не ответил — лучше лишний адрес, чем пропущенный; причина — в сводку прогона."""
    result = changed_urls(["u"], lambda url: "<p>Стрижка</p>",
                          raising(SiteUnreachable("HTTP 503")))
    captured = capsys.readouterr()
    assert result == ["u"]
    assert captured.err == "::warning::u: HTTP 503\n"
    assert captured.out == ""


def test_one_failed_address_does_not_stop_the_rest():
    def read(url):
        if url == "a":
            raise SiteUnreachable("обрыв")
        return "<p>Стрижка</p>"
    assert changed_urls(["a", "b"], lambda url: "<p>Стрижка</p>", read) == ["a"]


def test_asset_version_alone_is_not_a_change():
    built = '<link href="/assets/css/bundle.min.css?v=1a2b3c4d">'
    live = '<link href="/assets/css/bundle.min.css?v=9f8e7d6c">'
    assert check(built, live) == []


def test_payload_points_to_the_key_file_at_site_root():
    assert payload([f"{BASE_URL}/volosy/"], BASE_URL, "abc123") == {
        "host": "th.neva.beauty",
        "key": "abc123",
        "keyLocation": f"{BASE_URL}/abc123.txt",
        "urlList": [f"{BASE_URL}/volosy/"],
    }


PAGE = "<p>Стрижка</p>"
LIVE_URL = f"{BASE_URL}/volosy/"


class FakeResponse:
    def __init__(self, html):
        self.html = html

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def read(self):
        return self.html.encode("utf-8")


def http_error(code):
    return urllib.error.HTTPError("u", code, "ответ", {}, None)


def scripted_opener(*steps):
    """Открытие адреса: ответы по очереди; исключение из списка — сбой этой попытки."""
    remaining = list(steps)

    def open_url(request, timeout):
        step = remaining.pop(0)
        if isinstance(step, BaseException):
            raise step
        return FakeResponse(step)
    open_url.remaining = remaining
    return open_url


def read_with(*steps):
    pauses = []
    opener = scripted_opener(*steps)
    return read_live(LIVE_URL, open_url=opener, pause=pauses.append), pauses, opener


def test_live_page_is_read():
    html, pauses, _ = read_with(PAGE)
    assert (html, pauses) == (PAGE, [])


def test_503_then_200_reads_the_page_after_one_pause():
    html, pauses, _ = read_with(http_error(503), PAGE)
    assert (html, pauses) == (PAGE, [indexnow.RETRY_PAUSE_S])


def test_503_then_200_with_same_digest_is_not_sent():
    live, _, _ = read_with(http_error(503), PAGE)
    assert check(PAGE, live) == []


@pytest.mark.parametrize("code", [404, 410])
def test_missing_page_is_not_retried(code):
    opener = scripted_opener(http_error(code))
    pauses = []
    with pytest.raises(PageMissing):
        read_live(LIVE_URL, open_url=opener, pause=pauses.append)
    assert pauses == []


@pytest.mark.parametrize("failure", [
    http_error(503),
    urllib.error.URLError("нет маршрута"),
    TimeoutError("таймаут"),
    ConnectionResetError("сброс"),
    http.client.RemoteDisconnected("обрыв"),
    http.client.IncompleteRead(b"part"),
])
def test_site_not_answering_after_all_attempts_is_unreachable(failure):
    pauses = []
    opener = scripted_opener(*[failure] * indexnow.FETCH_ATTEMPTS)
    with pytest.raises(SiteUnreachable):
        read_live(LIVE_URL, open_url=opener, pause=pauses.append)
    assert opener.remaining == []
    assert len(pauses) == indexnow.FETCH_ATTEMPTS - 1


def test_unreachable_reason_names_the_http_status():
    opener = scripted_opener(*[http_error(503)] * indexnow.FETCH_ATTEMPTS)
    with pytest.raises(SiteUnreachable, match="503"):
        read_live(LIVE_URL, open_url=opener, pause=lambda seconds: None)


def test_reset_on_every_attempt_is_sent_without_crashing(capsys):
    opener = scripted_opener(*[http.client.RemoteDisconnected("обрыв")] * indexnow.FETCH_ATTEMPTS)

    def read(url):
        return read_live(url, open_url=opener, pause=lambda seconds: None)
    assert changed_urls([LIVE_URL], lambda url: PAGE, read) == [LIVE_URL]
    assert capsys.readouterr().err.startswith(f"::warning::{LIVE_URL}: ")
