from datetime import datetime, timezone

from tbot_cripto_news.events import NewsEvent, SourceType
from tbot_cripto_news.labels import HorizonLabel, MarketReactionLabel
from tbot_cripto_news.storage import (
    append_events_jsonl,
    append_labels_jsonl,
    iter_events_jsonl,
    iter_labels_jsonl,
)


def test_event_jsonl_storage_round_trip(tmp_path) -> None:
    event = NewsEvent.create(
        observed_at=datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc),
        source_type=SourceType.OFFICIAL_BLOG,
        source_name="ABC Blog",
        source_url="https://example.test/blog",
        raw_text="ABC protocol upgrade schedule published.",
        assets=["ABC"],
        raw_payload={"title": "ABC protocol upgrade schedule published."},
    )
    path = tmp_path / "events.jsonl"

    assert append_events_jsonl(path, [event]) == 1

    assert list(iter_events_jsonl(path)) == [event]


def test_label_jsonl_storage_round_trip(tmp_path) -> None:
    label = MarketReactionLabel(
        event_id="event-1",
        symbol="ABCUSDT",
        exchange="binance",
        event_time=datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc),
        labels=(
            HorizonLabel(
                horizon_seconds=300,
                return_bps=15.0,
                max_favorable_bps=22.0,
                max_adverse_bps=-6.0,
            ),
        ),
    )
    path = tmp_path / "labels.jsonl"

    assert append_labels_jsonl(path, [label]) == 1

    assert list(iter_labels_jsonl(path)) == [label]
