from datetime import datetime, timezone

from tbot_cripto_news.events import NewsEvent, SourceType
from tbot_cripto_news.labels import HorizonLabel, MarketReactionLabel
from tbot_cripto_news.storage import (
    append_events_jsonl,
    filter_events_jsonl,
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


def test_event_jsonl_storage_reads_utf8_bom(tmp_path) -> None:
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
    path.write_text(event.to_json_line(), encoding="utf-8-sig")

    assert list(iter_events_jsonl(path)) == [event]


def test_filter_events_jsonl_by_source_symbol_and_event_type(tmp_path) -> None:
    sol_commit = NewsEvent.create(
        observed_at=datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc),
        source_type=SourceType.GITHUB_COMMIT,
        source_name="Solana Agave GitHub",
        source_url="https://example.test/commit",
        raw_text="runtime commit",
        assets=["SOL"],
        raw_payload={"sha": "abc"},
        metadata={
            "source_id": "solana_agave_github",
            "event_type": "github_commit",
            "symbols": ["SOLUSDT"],
        },
    )
    sol_release = NewsEvent.create(
        observed_at=datetime(2026, 6, 24, 13, 0, tzinfo=timezone.utc),
        source_type=SourceType.GITHUB_RELEASE,
        source_name="Solana Agave GitHub",
        source_url="https://example.test/release",
        raw_text="release",
        assets=["SOL"],
        raw_payload={"tag": "v1"},
        metadata={
            "source_id": "solana_agave_github",
            "event_type": "github_release",
            "symbols": ["SOLUSDT"],
        },
    )
    eth_commit = NewsEvent.create(
        observed_at=datetime(2026, 6, 24, 14, 0, tzinfo=timezone.utc),
        source_type=SourceType.GITHUB_COMMIT,
        source_name="Go Ethereum GitHub",
        source_url="https://example.test/eth-commit",
        raw_text="eth commit",
        assets=["ETH"],
        raw_payload={"sha": "def"},
        metadata={
            "source_id": "go_ethereum_github_commits",
            "event_type": "github_commit",
            "symbols": ["ETHUSDT"],
        },
    )
    input_path = tmp_path / "events.jsonl"
    output_path = tmp_path / "filtered.jsonl"
    append_events_jsonl(input_path, [sol_commit, sol_release, eth_commit])

    result = filter_events_jsonl(
        input_path=input_path,
        output_path=output_path,
        source_ids={"solana_agave_github"},
        symbols={"SOLUSDT"},
        event_types={"github_commit"},
    )

    assert result["scanned"] == 3
    assert result["matched"] == 1
    assert list(iter_events_jsonl(output_path)) == [sol_commit]


def test_filter_events_jsonl_by_binance_event_kind(tmp_path) -> None:
    listing = NewsEvent.create(
        observed_at=datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc),
        source_type=SourceType.EXCHANGE_ANNOUNCEMENT,
        source_name="Binance Announcements",
        source_url="https://example.test/listing",
        raw_text="Binance Will List ABC (ABC) with Seed Tag Applied",
        assets=["ABC"],
        raw_payload={"title": "Binance Will List ABC (ABC) with Seed Tag Applied"},
        metadata={
            "source_id": "binance_announcements",
            "binance_event_kind": "listing",
            "event_type": "binance_listing",
        },
    )
    delisting = NewsEvent.create(
        observed_at=datetime(2026, 6, 24, 13, 0, tzinfo=timezone.utc),
        source_type=SourceType.EXCHANGE_ANNOUNCEMENT,
        source_name="Binance Announcements",
        source_url="https://example.test/delisting",
        raw_text="Binance Will Delist DEF and Remove Trading Pairs",
        assets=["DEF"],
        raw_payload={"title": "Binance Will Delist DEF and Remove Trading Pairs"},
        metadata={
            "source_id": "binance_announcements",
            "binance_event_kind": "delisting",
            "event_type": "binance_delisting",
        },
    )
    input_path = tmp_path / "events.jsonl"
    output_path = tmp_path / "filtered.jsonl"
    append_events_jsonl(input_path, [listing, delisting])

    result = filter_events_jsonl(
        input_path=input_path,
        output_path=output_path,
        event_types={"binance_listing"},
    )

    assert result["matched"] == 1
    assert list(iter_events_jsonl(output_path)) == [listing]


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


def test_label_jsonl_storage_reads_utf8_bom(tmp_path) -> None:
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
    path.write_text(label.to_json_line(), encoding="utf-8-sig")

    assert list(iter_labels_jsonl(path)) == [label]
