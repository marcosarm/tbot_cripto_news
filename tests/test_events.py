from datetime import datetime, timezone

import pytest

from tbot_cripto_news.events import DirectionHint, NewsEvent, SourceType


def test_news_event_create_is_stable_for_same_payload() -> None:
    payload = {
        "id": "post-1",
        "text": "Project ABC mainnet upgrade is live",
        "url": "https://example.test/post-1",
    }

    first = NewsEvent.create(
        observed_at=datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc),
        source_type=SourceType.X_POST,
        source_name="ABC Official",
        source_url="https://example.test/post-1",
        raw_text=payload["text"],
        assets=["abc"],
        raw_payload=payload,
        published_at=datetime(2026, 6, 24, 11, 59, tzinfo=timezone.utc),
        direction_hint=DirectionHint.BULLISH,
        tags=["upgrade", "mainnet"],
    )
    second = NewsEvent.create(
        observed_at=datetime(2026, 6, 24, 12, 1, tzinfo=timezone.utc),
        source_type=SourceType.X_POST,
        source_name="ABC Official",
        source_url="https://example.test/post-1",
        raw_text=payload["text"],
        assets=["ABC"],
        raw_payload=payload,
        published_at=datetime(2026, 6, 24, 11, 59, tzinfo=timezone.utc),
        direction_hint=DirectionHint.BULLISH,
        tags=["mainnet", "upgrade"],
    )

    assert first.event_id == second.event_id
    assert first.dedupe_key == second.dedupe_key
    assert first.assets == ("ABC",)
    assert first.tags == ("mainnet", "upgrade")


def test_news_event_jsonl_round_trip() -> None:
    event = NewsEvent.create(
        observed_at=datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc),
        source_type=SourceType.EXCHANGE_ANNOUNCEMENT,
        source_name="Binance",
        source_url="https://example.test/listing",
        raw_text="Binance will list XYZ.",
        assets=["XYZ"],
        raw_payload={"title": "Binance will list XYZ."},
        published_at=datetime(2026, 6, 24, 11, 0, tzinfo=timezone.utc),
        direction_hint=DirectionHint.VOLATILITY,
    )

    restored = NewsEvent.from_json_line(event.to_json_line())

    assert restored == event


def test_news_event_accepts_single_character_numeric_asset() -> None:
    event = NewsEvent.create(
        observed_at=datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc),
        source_type=SourceType.EXCHANGE_ANNOUNCEMENT,
        source_name="Binance",
        source_url="https://example.test/listing",
        raw_text="Binance Futures will launch 4USDT.",
        assets=["4"],
        raw_payload={"symbol": "4USDT"},
        published_at=datetime(2026, 6, 24, 11, 0, tzinfo=timezone.utc),
        direction_hint=DirectionHint.VOLATILITY,
    )

    assert event.assets == ("4",)


def test_news_event_rejects_naive_datetime() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        NewsEvent.create(
            observed_at=datetime(2026, 6, 24, 12, 0),
            source_type=SourceType.OFFICIAL_BLOG,
            source_name="ABC Blog",
            source_url=None,
            raw_text="Upgrade scheduled.",
            assets=["ABC"],
            raw_payload={"text": "Upgrade scheduled."},
        )
