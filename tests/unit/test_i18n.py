"""Regional Chinese translations, locale detection and thread isolation."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from string import Formatter
from threading import Barrier

import pytest

from simtradelab import i18n
from simtradelab.backtest.config import BacktestConfig

LOCALES = Path(__file__).resolve().parents[2] / "src/simtradelab/locales"


@pytest.fixture(autouse=True)
def restore_locale():
    previous = i18n.get_locale()
    yield
    i18n.set_locale(previous)


@pytest.mark.parametrize("locale,expected", [
    ("zh-TW", "開始執行回測，策略名稱：example"),
    ("zh-HK", "開始執行回測，策略名稱：example"),
])
def test_regional_chinese_translations_format_runtime_messages(locale, expected):
    i18n.set_locale(locale)
    assert i18n.t("bt.start", strategy="example") == expected
    assert "回測報告" in i18n.t("report.header", start="20250102", end="20250106", days=2, time="1s")
    market_label = "市場：HK | 金額幣別：HKD" if locale == "zh-TW" else "市場：HK | 金額貨幣：HKD"
    assert i18n.t("report.market", market="HK", currency="HKD") == market_label


def test_tw_and_hk_use_distinct_financial_terms():
    i18n.set_locale("zh-TW")
    assert i18n.t("deps.price") == "價格"
    assert i18n.t("data.lazy_mode") == "延遲載入"
    assert "賣出" in i18n.t("api.order_sell", order_id="1", stock="2330.TW", amount=100)
    i18n.set_locale("zh-HK")
    assert i18n.t("deps.price") == "股價"
    assert i18n.t("data.lazy_mode") == "按需載入"
    assert "沽出" in i18n.t("api.order_sell", order_id="1", stock="0700.HK", amount=100)


@pytest.mark.parametrize("tag,canonical", [
    ("zh_TW.UTF-8", "zh-TW"), ("zh-Hant-TW", "zh-TW"),
    ("zh_HK.UTF-8", "zh-HK"), ("zh-Hant-HK", "zh-HK"),
    ("zh_CN.UTF-8", "zh"), ("en_US.UTF-8", "en"), ("de_DE.UTF-8", "de"),
])
def test_system_locale_detection_preserves_chinese_region(monkeypatch, tag, canonical):
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LANG", tag)
    assert i18n._detect_locale() == canonical
    i18n.set_locale(tag)
    assert i18n.get_locale() == canonical


def test_lc_all_overrides_lang_and_system_locale(monkeypatch):
    monkeypatch.setenv("LC_ALL", "zh_HK.UTF-8")
    monkeypatch.setenv("LC_MESSAGES", "de_DE.UTF-8")
    monkeypatch.setenv("LANG", "zh_TW.UTF-8")
    assert i18n._detect_locale() == "zh-HK"
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        monkeypatch.delenv(name)
    monkeypatch.setattr(i18n.locale, "getlocale", lambda: ("zh_TW", "UTF-8"))
    assert i18n._detect_locale() == "zh-TW"


@pytest.mark.parametrize("market,expected", [("CN", "zh"), ("US", "en"), ("DE", "de"),
                                             ("TW", "zh-TW"), ("HK", "zh-HK")])
def test_backtest_auto_locale_follows_market_and_explicit_choice_wins(market, expected):
    kwargs = dict(strategy_name="example", market=market, start_date="2025-01-02", end_date="2025-01-06")
    assert BacktestConfig(**kwargs).locale == expected
    assert BacktestConfig(**kwargs, locale="auto").locale == expected
    assert BacktestConfig(**kwargs, locale="zh_HK").locale == "zh-HK"
    assert BacktestConfig(**kwargs, locale="en").locale == "en"


@pytest.mark.parametrize("locale", ["zh-TW", "zh-HK"])
def test_regional_resources_cover_all_keys_and_preserve_format_fields(locale):
    original = json.loads((LOCALES / "zh.json").read_text(encoding="utf-8"))
    translated = json.loads((LOCALES / (locale + ".json")).read_text(encoding="utf-8"))
    assert translated.keys() == original.keys()
    formatter = Formatter()
    for key, value in translated.items():
        fields = {field for _, field, _, _ in formatter.parse(value) if field is not None}
        original_fields = {field for _, field, _, _ in formatter.parse(original[key]) if field is not None}
        assert fields == original_fields, key
        assert value.strip(), key
        value.format(**dict.fromkeys(fields, "test"))


def test_unknown_locale_and_missing_key_keep_existing_fallback(monkeypatch):
    monkeypatch.setattr(i18n, "_DEFAULT_LOCALE", "en")
    i18n.set_locale("unknown")
    assert i18n.t("deps.price") == "Price"
    assert i18n.t("missing.translation") == "missing.translation"


def test_locale_selection_is_isolated_between_threads():
    i18n.set_locale("en")
    barrier = Barrier(2)

    def translate(locale):
        i18n.set_locale(locale)
        barrier.wait(timeout=5)
        return i18n.get_locale(), i18n.t("deps.price")

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(translate, ["zh-TW", "zh-HK"]))
    assert results == [("zh-TW", "價格"), ("zh-HK", "股價")]
    assert i18n.get_locale() == "en"
