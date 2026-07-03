from __future__ import annotations

import re
from datetime import datetime, timezone

from .events import DirectionHint


_QUOTE_ASSETS = {
    "BIDR",
    "BRL",
    "BTC",
    "ETH",
    "EUR",
    "FDUSD",
    "TRY",
    "TUSD",
    "USD",
    "USDC",
    "USDT",
}

_SYMBOL_STOPWORDS = {
    "API",
    "BEP",
    "CEO",
    "ETF",
    "FAQ",
    "NFT",
    "P2P",
    "UTC",
    "VIP",
}


def extract_asset_symbols(text: str, *, extra_assets: tuple[str, ...] = ()) -> tuple[str, ...]:
    symbols = set(extra_assets)
    for match in re.finditer(r"\(([A-Z0-9]{2,12})\)", text):
        candidate = match.group(1)
        if candidate not in _SYMBOL_STOPWORDS and candidate not in _QUOTE_ASSETS:
            symbols.add(candidate)

    for match in re.finditer(r"\b([A-Z0-9]{2,12})/(USDT|USDC|FDUSD|BTC|ETH|BNB|TRY|BRL)\b", text):
        base = match.group(1)
        if base not in _SYMBOL_STOPWORDS and base not in _QUOTE_ASSETS:
            symbols.add(base)

    for match in re.finditer(r"\b([A-Z0-9]{2,12})(USDT|USDC|FDUSD|BTC|ETH|BNB|TRY|BRL)\b", text):
        base = match.group(1)
        if base not in _SYMBOL_STOPWORDS and base not in _QUOTE_ASSETS:
            symbols.add(base)

    return tuple(sorted(symbols))


def infer_direction_hint(text: str) -> DirectionHint:
    lower = text.lower()
    if any(term in lower for term in ("delist", "delisting", "remove trading", "trading suspended")):
        return DirectionHint.BEARISH
    if any(term in lower for term in ("will list", "new listing", "launchpool", "hoddler airdrops", "seed tag")):
        return DirectionHint.VOLATILITY
    if any(term in lower for term in ("upgrade", "hard fork", "mainnet", "release", "roadmap")):
        return DirectionHint.VOLATILITY
    return DirectionHint.UNKNOWN


def extract_utc_event_time(text: str) -> tuple[datetime | None, str | None]:
    exact_patterns = (
        r"\b(20\d{2}-\d{2}-\d{2})[ T](\d{2}:\d{2})(?::\d{2})?\s*\(?UTC\)?",
        r"\b(20\d{2}/\d{2}/\d{2})[ T](\d{2}:\d{2})(?::\d{2})?\s*\(?UTC\)?",
    )
    for pattern in exact_patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            date_part = match.group(1).replace("/", "-")
            time_part = match.group(2)
            return datetime.fromisoformat(f"{date_part}T{time_part}:00+00:00").astimezone(timezone.utc), "minute"

    date_match = re.search(r"\b(20\d{2}-\d{2}-\d{2}|20\d{2}/\d{2}/\d{2})\b", text)
    if date_match:
        date_part = date_match.group(1).replace("/", "-")
        return datetime.fromisoformat(f"{date_part}T00:00:00+00:00").astimezone(timezone.utc), "day"
    return None, None
