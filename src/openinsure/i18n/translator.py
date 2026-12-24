"""Translation catalog lookup and locale-aware formatting utilities."""

from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

from openinsure.i18n.context import DEFAULT_LOCALE, SUPPORTED_LOCALES, get_locale, normalize_locale

_LOCALES_DIR = Path(__file__).resolve().parent / "locales"

_CURRENCY_SYMBOLS: dict[str, tuple[str, int]] = {
    "USD": ("$", 2),
    "JPY": ("¥", 0),
    "CNY": ("CN¥", 2),
    "EUR": ("€", 2),
    "GBP": ("£", 2),
}

_EN_MONTHS: tuple[str, ...] = (
    "",
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)


def _flatten(data: dict[str, Any], prefix: str = "") -> dict[str, str]:
    flat: dict[str, str] = {}
    for key, value in data.items():
        full_key = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            flat.update(_flatten(value, full_key))
        elif isinstance(value, str):
            flat[full_key] = value
    return flat


@lru_cache(maxsize=len(SUPPORTED_LOCALES))
def _load_catalog(locale: str) -> dict[str, str]:
    normalized = normalize_locale(locale)
    path = _LOCALES_DIR / f"{normalized}.json"
    if not path.exists():
        return {}
    raw: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return _flatten(raw)


def t(key: str, *, locale: str | None = None, **kwargs: Any) -> str:
    """Translate ``key`` into the requested or active locale, falling back to ``en`` then ``key``."""
    target = normalize_locale(locale) if locale is not None else get_locale()
    catalog = _load_catalog(target)
    template = catalog.get(key)
    if template is None and target != DEFAULT_LOCALE:
        template = _load_catalog(DEFAULT_LOCALE).get(key)
    if template is None:
        return key
    if kwargs:
        try:
            return template.format(**kwargs)
        except (KeyError, ValueError):
            return template
    return template


def format_currency(
    amount: Decimal | float | int,
    currency: str = "USD",
    *,
    locale: str | None = None,  # noqa: ARG001 - reserved for locale-specific grouping
) -> str:
    """Format a monetary amount while strictly preserving its business currency."""
    code = (currency or "USD").upper()
    symbol_info = _CURRENCY_SYMBOLS.get(code)
    numeric = Decimal(str(amount))
    if symbol_info is not None:
        symbol, decimals = symbol_info
        formatted = f"{numeric:,.0f}" if decimals == 0 else f"{numeric:,.{decimals}f}"
        if numeric < 0:
            return f"-{symbol}{formatted.lstrip('-')}"
        return f"{symbol}{formatted}"
    return f"{code} {numeric:,.2f}"


def format_date(value: date | datetime | str | None, *, locale: str | None = None) -> str:
    """Format a date or ISO date string for the requested or active locale."""
    if value is None or value == "":
        return "—"
    parsed: date | None = None
    if isinstance(value, datetime):
        parsed = value.date()
    elif isinstance(value, date):
        parsed = value
    elif isinstance(value, str):
        raw = value.strip()
        if not raw:
            return "—"
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00")).date()
        except ValueError:
            try:
                parsed = date.fromisoformat(raw[:10])
            except ValueError:
                return raw

    if parsed is None:
        return "—"

    target = normalize_locale(locale) if locale is not None else get_locale()
    if target in ("ja", "zh-CN"):
        return f"{parsed.year}年{parsed.month:02d}月{parsed.day:02d}日"
    return f"{_EN_MONTHS[parsed.month]} {parsed.day:02d}, {parsed.year}"


def localize_entity(
    data: dict[str, Any],
    *,
    locale: str | None = None,
    fields: tuple[str, ...] = ("name", "description", "title"),
) -> dict[str, Any]:
    """Overlay ``translations[locale]`` onto an entity dict without mutating the original.

    Also localizes nested ``coverages`` items when present.
    """
    target = normalize_locale(locale) if locale is not None else get_locale()
    if target == DEFAULT_LOCALE:
        return data
    localized = dict(data)
    translations = data.get("translations")
    if isinstance(translations, dict):
        loc_map = translations.get(target)
        if isinstance(loc_map, dict):
            for field in fields:
                if field in loc_map and isinstance(loc_map[field], str) and loc_map[field].strip():
                    localized[field] = loc_map[field]
    if isinstance(data.get("coverages"), list):
        localized["coverages"] = [
            localize_entity(cov, locale=target, fields=fields) if isinstance(cov, dict) else cov
            for cov in data["coverages"]
        ]
    return localized
