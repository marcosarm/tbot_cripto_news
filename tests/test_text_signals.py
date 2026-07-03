from datetime import datetime, timezone

from tbot_cripto_news.events import DirectionHint
from tbot_cripto_news.text_signals import extract_asset_symbols, extract_utc_event_time, infer_direction_hint


def test_extract_asset_symbols_from_listing_text() -> None:
    text = "Binance Will List Re (RE). Trading pairs: RE/USDT, REUSDC at 2026-06-18 14:00 (UTC)."

    assert extract_asset_symbols(text) == ("RE",)


def test_extract_utc_event_time_minute_precision() -> None:
    event_time, precision = extract_utc_event_time("Trading starts at 2026-06-18 14:00 (UTC).")

    assert event_time == datetime(2026, 6, 18, 14, 0, tzinfo=timezone.utc)
    assert precision == "minute"


def test_infer_direction_hint_for_delisting() -> None:
    assert infer_direction_hint("Binance will delist ABC and remove trading pairs.") == DirectionHint.BEARISH
