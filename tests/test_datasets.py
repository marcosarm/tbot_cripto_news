import csv
import json
from datetime import datetime, timezone

from tbot_cripto_news.datasets import (
    DATASET_COLUMNS,
    build_research_rows,
    split_research_dataset,
    split_research_rows,
    write_research_dataset,
)
from tbot_cripto_news.events import DirectionHint, NewsEvent, SourceType
from tbot_cripto_news.labels import HorizonLabel, MarketReactionLabel
from tbot_cripto_news.storage import append_events_jsonl, append_labels_jsonl


def _event() -> NewsEvent:
    return NewsEvent.create(
        observed_at=datetime(2026, 6, 24, 12, 1, tzinfo=timezone.utc),
        source_type=SourceType.EXCHANGE_ANNOUNCEMENT,
        source_name="Binance Announcements",
        source_url="https://example.test/listing",
        raw_text="Binance will list ABC at 2026-06-24 12:00 (UTC).",
        assets=["ABC"],
        raw_payload={"title": "Binance will list ABC."},
        published_at=datetime(2026, 6, 24, 11, 59, tzinfo=timezone.utc),
        event_time=datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc),
        direction_hint=DirectionHint.VOLATILITY,
        tags=["listing", "binance"],
        metadata={"source_id": "binance_announcements"},
    )


def _label(event_id: str) -> MarketReactionLabel:
    return MarketReactionLabel(
        event_id=event_id,
        symbol="ABCUSDT",
        exchange="binance",
        event_time=datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc),
        labels=(
            HorizonLabel(
                horizon_seconds=60,
                return_bps=100.0,
                max_favorable_bps=150.0,
                max_adverse_bps=-50.0,
                volume_ratio=2.0,
            ),
            HorizonLabel(
                horizon_seconds=300,
                return_bps=-25.0,
                max_favorable_bps=120.0,
                max_adverse_bps=-80.0,
            ),
        ),
        data_manifest_path="data/manifests/candles.json",
    )


def test_build_research_rows_joins_events_and_labels_by_event_id(tmp_path) -> None:
    event = _event()
    events_path = tmp_path / "events.jsonl"
    labels_path = tmp_path / "labels.jsonl"
    append_events_jsonl(events_path, [event])
    append_labels_jsonl(labels_path, [_label(event.event_id), _label("missing-event")])

    rows = build_research_rows(events_path, labels_path)

    assert len(rows) == 2
    assert rows[0]["event_id"] == event.event_id
    assert rows[0]["horizon_seconds"] == 60
    assert rows[0]["return_bps"] == 100.0
    assert rows[0]["source_id"] == "binance_announcements"
    assert rows[0]["direction_hint"] == "volatility"
    assert rows[0]["asset_count"] == 1
    assert rows[0]["assets"] == "ABC"
    assert rows[0]["tag_count"] == 2
    assert rows[0]["event_hour_utc"] == 12
    assert rows[0]["event_weekday_utc"] == 2
    assert rows[0]["observed_lag_s"] == 120
    assert rows[1]["horizon_seconds"] == 300


def test_write_research_dataset_writes_csv(tmp_path) -> None:
    event = _event()
    events_path = tmp_path / "events.jsonl"
    labels_path = tmp_path / "labels.jsonl"
    output_path = tmp_path / "dataset.csv"
    append_events_jsonl(events_path, [event])
    append_labels_jsonl(labels_path, [_label(event.event_id)])

    result = write_research_dataset(
        events_path=events_path,
        labels_path=labels_path,
        output_path=output_path,
    )

    with output_path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert result["rows"] == 2
    assert result["format"] == "csv"
    assert result["columns"] == list(DATASET_COLUMNS)
    assert rows[0]["event_id"] == event.event_id
    assert rows[0]["return_bps"] == "100.0"
    assert rows[0]["data_manifest_path"] == "data/manifests/candles.json"


def test_split_research_rows_keeps_event_horizons_in_same_temporal_split() -> None:
    rows = [
        {"event_id": "event-3", "event_time": "2026-06-24T12:02:00+00:00", "horizon_seconds": 60},
        {"event_id": "event-1", "event_time": "2026-06-24T12:00:00+00:00", "horizon_seconds": 60},
        {"event_id": "event-1", "event_time": "2026-06-24T12:00:00+00:00", "horizon_seconds": 300},
        {"event_id": "event-4", "event_time": "2026-06-24T12:03:00+00:00", "horizon_seconds": 60},
        {"event_id": "event-2", "event_time": "2026-06-24T12:01:00+00:00", "horizon_seconds": 60},
    ]

    splits = split_research_rows(rows, train_ratio=0.50, validation_ratio=0.25)

    assert [row["event_id"] for row in splits["train"]] == ["event-1", "event-1", "event-2"]
    assert {row["event_id"] for row in splits["validation"]} == {"event-3"}
    assert {row["event_id"] for row in splits["test"]} == {"event-4"}


def test_split_research_dataset_writes_jsonl_splits(tmp_path) -> None:
    input_path = tmp_path / "dataset.jsonl"
    output_dir = tmp_path / "splits"
    rows = [
        {"event_id": "event-1", "event_time": "2026-06-24T12:00:00+00:00", "horizon_seconds": 60},
        {"event_id": "event-1", "event_time": "2026-06-24T12:00:00+00:00", "horizon_seconds": 300},
        {"event_id": "event-2", "event_time": "2026-06-24T12:01:00+00:00", "horizon_seconds": 60},
        {"event_id": "event-3", "event_time": "2026-06-24T12:02:00+00:00", "horizon_seconds": 60},
        {"event_id": "event-4", "event_time": "2026-06-24T12:03:00+00:00", "horizon_seconds": 60},
    ]
    input_path.write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows),
        encoding="utf-8",
    )

    result = split_research_dataset(
        input_path=input_path,
        output_dir=output_dir,
        input_format="jsonl",
        output_format="jsonl",
        train_ratio=0.50,
        validation_ratio=0.25,
    )

    train_rows = [
        json.loads(line)
        for line in (output_dir / "train.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    validation_rows = [
        json.loads(line)
        for line in (output_dir / "validation.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    test_rows = [
        json.loads(line)
        for line in (output_dir / "test.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    assert result["total_events"] == 4
    assert result["splits"]["train"]["events"] == 2
    assert result["splits"]["train"]["rows"] == 3
    assert [row["event_id"] for row in train_rows] == ["event-1", "event-1", "event-2"]
    assert [row["event_id"] for row in validation_rows] == ["event-3"]
    assert [row["event_id"] for row in test_rows] == ["event-4"]
