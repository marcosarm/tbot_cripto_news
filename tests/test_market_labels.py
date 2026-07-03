from datetime import datetime, timezone

from tbot_cripto_news.events import NewsEvent, SourceType
from tbot_cripto_news.market_labels import Candle, build_market_reaction_label, build_labels_from_events
from tbot_cripto_news.storage import append_events_jsonl, iter_labels_jsonl


def _event(*, event_time: datetime | None = datetime(2026, 6, 24, 12, 0, 30, tzinfo=timezone.utc)) -> NewsEvent:
    return NewsEvent.create(
        observed_at=datetime(2026, 6, 24, 11, 59, tzinfo=timezone.utc),
        source_type=SourceType.EXCHANGE_ANNOUNCEMENT,
        source_name="Binance Announcements",
        source_url="https://example.test/listing",
        raw_text="Binance will list ABC.",
        assets=["ABC"],
        raw_payload={"title": "Binance will list ABC."},
        published_at=datetime(2026, 6, 24, 11, 59, tzinfo=timezone.utc),
        event_time=event_time,
        metadata={"source_id": "binance_announcements"},
    )


def _candles() -> tuple[Candle, ...]:
    return (
        Candle(
            open_time=datetime(2026, 6, 24, 11, 59, tzinfo=timezone.utc),
            close_time=datetime(2026, 6, 24, 11, 59, 59, tzinfo=timezone.utc),
            open=90,
            high=92,
            low=89,
            close=91,
            volume=100,
        ),
        Candle(
            open_time=datetime(2026, 6, 24, 12, 1, tzinfo=timezone.utc),
            close_time=datetime(2026, 6, 24, 12, 1, 59, tzinfo=timezone.utc),
            open=100,
            high=110,
            low=95,
            close=105,
            volume=200,
        ),
        Candle(
            open_time=datetime(2026, 6, 24, 12, 2, tzinfo=timezone.utc),
            close_time=datetime(2026, 6, 24, 12, 2, 59, tzinfo=timezone.utc),
            open=105,
            high=112,
            low=99,
            close=108,
            volume=300,
        ),
    )


def test_build_market_reaction_label_uses_next_candle_open() -> None:
    label = build_market_reaction_label(
        _event(),
        candles=_candles(),
        horizons_s=(180,),
        symbol="ABCUSDT",
        exchange="BINANCE",
    )

    assert label is not None
    assert label.symbol == "ABCUSDT"
    assert label.exchange == "binance"
    assert label.metadata["entry_price"] == 100
    assert label.metadata["entry_price_source"] == "next_candle_open"
    assert label.labels[0].return_bps == 800.0
    assert label.labels[0].max_favorable_bps == 1200.0
    assert label.labels[0].max_adverse_bps == -500.0
    assert label.labels[0].volume_ratio == 5.0


def test_build_labels_from_events_writes_jsonl_and_skips_missing_event_time(tmp_path) -> None:
    events_path = tmp_path / "events.jsonl"
    candles_path = tmp_path / "candles.csv"
    output_path = tmp_path / "labels.jsonl"
    append_events_jsonl(events_path, [_event(), _event(event_time=None)])
    candles_path.write_text(
        "\n".join(
            [
                "open_time,close_time,open,high,low,close,volume",
                "2026-06-24T11:59:00+00:00,2026-06-24T11:59:59+00:00,90,92,89,91,100",
                "2026-06-24T12:01:00+00:00,2026-06-24T12:01:59+00:00,100,110,95,105,200",
                "2026-06-24T12:02:00+00:00,2026-06-24T12:02:59+00:00,105,112,99,108,300",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    result = build_labels_from_events(
        events_path=events_path,
        candles_path=candles_path,
        output_path=output_path,
        horizons_s=(180, 60, 180),
        exchange="binance_spot",
        default_quote_asset="USDC",
        data_manifest_path="data/manifests/candles.json",
    )

    labels = list(iter_labels_jsonl(output_path))
    assert result["events"] == 2
    assert result["candles"] == 3
    assert result["labels"] == 1
    assert result["written"] == 1
    assert result["horizons_s"] == [60, 180]
    assert result["skipped"]["missing_event_time"] == 1
    assert labels[0].symbol == "ABCUSDC"
    assert labels[0].data_manifest_path == "data/manifests/candles.json"
    assert [item.horizon_seconds for item in labels[0].labels] == [180]
