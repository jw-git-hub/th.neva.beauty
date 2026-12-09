"""Общие фикстуры тестов: один собранный сайт на весь прогон для тестов проверок сборки."""
import pytest

from checked_site import build_checked_site


@pytest.fixture(scope="session")
def built(tmp_path_factory):
    """Русский и псевдоанглийский сайт в tmp: его читают проверки, портят — копии."""
    return build_checked_site(tmp_path_factory, "checked")
