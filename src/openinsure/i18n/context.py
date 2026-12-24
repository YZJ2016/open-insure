"""Request-scoped locale context and Accept-Language parsing for OpenInsure."""

from __future__ import annotations

from contextvars import ContextVar, Token

SUPPORTED_LOCALES: tuple[str, ...] = ("en", "ja", "zh-CN")
DEFAULT_LOCALE: str = "en"

_locale_var: ContextVar[str] = ContextVar("openinsure_locale", default=DEFAULT_LOCALE)

# Mapping from lowercased language tags/prefixes to canonical supported locales
_LOCALE_ALIASES: dict[str, str] = {
    "en": "en",
    "ja": "ja",
    "zh": "zh-CN",
    "zh-cn": "zh-CN",
    "zh-hans": "zh-CN",
    "zh-hans-cn": "zh-CN",
    "zh-sg": "zh-CN",
}


def normalize_locale(raw: str | None) -> str:
    """Normalize a raw language tag to a supported canonical locale, or fallback to ``en``."""
    if not raw:
        return DEFAULT_LOCALE
    cleaned = raw.strip().replace("_", "-").lower()
    if not cleaned:
        return DEFAULT_LOCALE
    if cleaned in _LOCALE_ALIASES:
        return _LOCALE_ALIASES[cleaned]
    primary = cleaned.split("-", 1)[0]
    return _LOCALE_ALIASES.get(primary, DEFAULT_LOCALE)


def parse_accept_language(header: str | None) -> str:
    """Parse an HTTP ``Accept-Language`` header and return the highest-priority supported locale."""
    if not header or not header.strip():
        return DEFAULT_LOCALE

    candidates: list[tuple[float, int, str]] = []
    for idx, part in enumerate(header.split(",")):
        item = part.strip()
        if not item:
            continue
        segments = [seg.strip() for seg in item.split(";")]
        lang_tag = segments[0]
        if not lang_tag or lang_tag == "*":
            continue
        q = 1.0
        for param in segments[1:]:
            if param.lower().startswith("q="):
                try:
                    q = float(param[2:])
                except ValueError:
                    q = 0.0
        if q <= 0.0:
            continue
        cleaned = lang_tag.replace("_", "-").lower()
        primary = cleaned.split("-", 1)[0]
        matched = _LOCALE_ALIASES.get(cleaned) or _LOCALE_ALIASES.get(primary)
        if matched is not None:
            candidates.append((q, -idx, matched))

    if not candidates:
        return DEFAULT_LOCALE
    candidates.sort(reverse=True)
    return candidates[0][2]


def get_locale() -> str:
    """Return the active locale for the current async context."""
    return _locale_var.get()


def set_locale(locale: str | None) -> Token[str]:
    """Set the active locale for the current async context and return its reset token."""
    return _locale_var.set(normalize_locale(locale))


def reset_locale(token: Token[str]) -> None:
    """Restore the previous locale using the token returned by :func:`set_locale`."""
    _locale_var.reset(token)
