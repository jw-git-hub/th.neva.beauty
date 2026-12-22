"""Подпись над сроком носки в полоске фактов услуги.

У биозавивки, кератина и игольчатого РФ-лифтинга значение полоски — сколько держится
результат; подпись «Когда виден результат» над ним читалась как «виден через 3–6 месяцев».
У этих услуг срок носки лежит в поле lasts под подписью «Сколько держится» /
«How long it lasts»; у остальных услуг поле effect и прежняя подпись.
"""
import sys
from pathlib import Path

import pytest
import yaml
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build
from locales import LOCALES_DIR, load_locale
from test_build import make_config

LASTING_SERVICES = ["biozavivka-volos", "keratinovoe-vypryamlenie-volos", "igolchatyj-rf-lifting"]
RESULT_SERVICES = ["botulinoterapiya", "smas-lifting"]
LANGUAGE_CODES = ["ru", "en"]
FACT_ROW_SELECTOR = ".svc-facts__row"
TERM_SELECTOR = ".svc-facts__term"
VALUE_SELECTOR = ".svc-facts__value"
LASTS_LABELS = {"ru": "Сколько держится", "en": "How long it lasts"}
EFFECT_LABELS = {"ru": "Когда виден результат", "en": "When you'll see results"}


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("service-facts")
    cfg = make_config(tmp_path)
    build.build_site(cfg)
    data = build.load()
    locales = [load_locale(code) for code in cfg.locale_codes]
    routes = build.make_routes(cfg, data, locales)
    return cfg, routes, {locale.code: locale for locale in locales}


def service_values(code, service_id, field):
    path = LOCALES_DIR / "en" / "content.yml" if code == "en" else LOCALES_DIR.parent / "content.yml"
    content = yaml.safe_load(path.read_text(encoding="utf-8"))
    return content["services"][service_id].get(field)


def fact_rows(site, code, service_id):
    cfg, routes, locales = site
    html = (cfg.out_dir / routes.out_file(locales[code], service_id)).read_text(encoding="utf-8")
    soup = BeautifulSoup(html, "html.parser")
    return [(squeeze(row.select_one(TERM_SELECTOR).get_text()),
             squeeze(row.select_one(VALUE_SELECTOR).get_text()))
            for row in soup.select(FACT_ROW_SELECTOR)]


def squeeze(text):
    return " ".join(text.split())


@pytest.mark.parametrize("code", LANGUAGE_CODES)
@pytest.mark.parametrize("service_id", LASTING_SERVICES)
def test_lasting_service_labels_its_value_as_how_long_it_lasts(site, code, service_id):
    value = squeeze(service_values(code, service_id, "lasts"))
    rows = fact_rows(site, code, service_id)
    assert (LASTS_LABELS[code], value) in rows


@pytest.mark.parametrize("code", LANGUAGE_CODES)
@pytest.mark.parametrize("service_id", LASTING_SERVICES)
def test_lasting_service_has_no_when_you_see_results_row(site, code, service_id):
    terms = [term for term, _ in fact_rows(site, code, service_id)]
    assert EFFECT_LABELS[code] not in terms


@pytest.mark.parametrize("code", LANGUAGE_CODES)
@pytest.mark.parametrize("service_id", RESULT_SERVICES)
def test_result_service_keeps_when_you_see_results_label(site, code, service_id):
    value = squeeze(service_values(code, service_id, "effect"))
    rows = fact_rows(site, code, service_id)
    assert (EFFECT_LABELS[code], value) in rows
    assert LASTS_LABELS[code] not in [term for term, _ in rows]
