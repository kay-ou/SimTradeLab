"""
simtradelab i18n — 线程安全的翻译模块

使用方式:
    from simtradelab.i18n import set_locale, t
    set_locale("en")
    log.info(t("bt.start", strategy="my_strategy"))
"""

import json
import locale
import os
import sys
import threading
from pathlib import Path

_locales: dict[str, dict[str, str]] = {}
_thread_local = threading.local()
_SUPPORTED_LOCALES = {"zh", "en", "de", "zh-TW", "zh-HK"}


def normalize_locale(value: str) -> str:
    """Normalize language tags and OS locale names without losing Chinese regions."""
    parts = value.split(".")[0].split("@")[0].replace("_", "-").lower().split("-")
    if parts[0] == "zh":
        if "hk" in parts:
            return "zh-HK"
        if "tw" in parts:
            return "zh-TW"
        if "hant" in parts:
            return "zh-TW"
        return "zh"
    if parts[0] in _SUPPORTED_LOCALES:
        return parts[0]
    return value


def _detect_locale() -> str:
    for env in ("LC_ALL", "LC_MESSAGES", "LANG"):
        val = os.environ.get(env, "")
        if val:
            lang = normalize_locale(val)
            if lang in _SUPPORTED_LOCALES:
                return lang
            break
    try:
        lang = normalize_locale(locale.getlocale()[0] or "")
        if lang in _SUPPORTED_LOCALES:
            return lang
    except Exception:
        pass
    return "en"


_DEFAULT_LOCALE = _detect_locale()


def _load_locales() -> None:
    base = getattr(sys, "_MEIPASS", None)
    locales_dir = Path(base) / "simtradelab" / "locales" if base else Path(__file__).parent / "locales"
    for path in locales_dir.glob("*.json"):
        with open(path, encoding="utf-8") as f:
            _locales[path.stem] = json.load(f)


def set_locale(locale: str) -> None:
    _thread_local.locale = normalize_locale(locale)


def get_locale() -> str:
    return getattr(_thread_local, "locale", _DEFAULT_LOCALE)


def t(key: str, **params: object) -> str:
    locale = get_locale()
    translations = _locales.get(locale) or _locales.get(_DEFAULT_LOCALE, {})
    template = translations.get(key)
    if template is None:
        template = _locales.get(_DEFAULT_LOCALE, {}).get(key, key)
    return template.format(**params) if params else template


_load_locales()
