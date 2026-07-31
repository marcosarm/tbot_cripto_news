from datetime import datetime, timezone

from tbot_cripto_news.events import NewsEvent, SourceType
from tbot_cripto_news.schedule_filter import (
    build_schedule_event_filter_report,
    classify_schedule_event_quality,
    extract_schedule_usable_symbols,
)
from tbot_cripto_news.storage import iter_events_jsonl, write_events_jsonl


def _schedule_event(
    raw_text: str,
    *,
    assets: list[str] | None = None,
    event_time: datetime | None = None,
    source_type: SourceType = SourceType.PROJECT_CALENDAR,
    precision: str = "day",
    status: str = "planned",
    tags: list[str] | None = None,
) -> NewsEvent:
    return NewsEvent.create(
        observed_at=datetime(2026, 7, 9, 12, 0, tzinfo=timezone.utc),
        source_type=source_type,
        source_name="ABC Official Calendar",
        source_url="https://example.test/calendar",
        raw_text=raw_text,
        assets=assets or [],
        raw_payload={"title": raw_text},
        event_time=event_time,
        tags=tags or ["official", "calendar"],
        metadata={
            "collector": "static_schedule",
            "source_id": "abc_calendar",
            "schedule_id": "abc-upgrade",
            "status": status,
            "event_time_precision": precision,
        },
    )


def test_extract_schedule_usable_symbols_from_assets_and_metadata() -> None:
    event = _schedule_event(
        "ABC mainnet upgrade",
        assets=["ABC"],
        event_time=datetime(2026, 7, 15, tzinfo=timezone.utc),
    )

    assert extract_schedule_usable_symbols(event, quote_assets=("USDT", "USDC")) == ("ABCUSDT", "ABCUSDC")


def test_classify_keeps_actionable_schedule_event() -> None:
    event = _schedule_event(
        "ETH protocol upgrade activation",
        assets=["ETH"],
        event_time=datetime(2026, 12, 1, tzinfo=timezone.utc),
        precision="day",
    )

    row, kept_event = classify_schedule_event_quality(event, quote_assets=("USDT",))

    assert row["filter_status"] == "kept"
    assert row["filter_reason"] == "actionable_schedule_event"
    assert row["usable_symbols"] == "ETHUSDT"
    assert kept_event is not None
    assert kept_event.metadata["symbols"] == ["ETHUSDT"]
    assert kept_event.metadata["schedule_filter_status"] == "kept"


def test_classify_rejects_roadmap_context_without_event_time() -> None:
    event = _schedule_event(
        "Ethereum Prague/Osaka roadmap item",
        assets=["ETH"],
        event_time=None,
        precision="unknown",
        status="roadmap",
        tags=["official", "roadmap"],
    )

    row, kept_event = classify_schedule_event_quality(event)

    assert kept_event is None
    assert row["filter_status"] == "rejected"
    assert row["filter_reason"] == "roadmap_context_only"


def test_classify_rejects_unknown_time_precision_by_default() -> None:
    event = _schedule_event(
        "ABC upgrade window",
        assets=["ABC"],
        event_time=datetime(2026, 7, 15, tzinfo=timezone.utc),
        precision="unknown",
    )

    row, kept_event = classify_schedule_event_quality(event)

    assert kept_event is None
    assert row["filter_status"] == "rejected"
    assert row["filter_reason"] == "unknown_time_precision"


def test_build_schedule_event_filter_report_writes_outputs(tmp_path) -> None:
    input_path = tmp_path / "schedule.jsonl"
    events_output = tmp_path / "filtered.jsonl"
    audit_output = tmp_path / "audit.csv"
    report_output = tmp_path / "report.md"
    kept = _schedule_event(
        "ETH protocol upgrade activation",
        assets=["ETH"],
        event_time=datetime(2026, 12, 1, tzinfo=timezone.utc),
    )
    rejected = _schedule_event(
        "Ethereum roadmap context",
        assets=["ETH"],
        event_time=None,
        precision="unknown",
        status="roadmap",
        tags=["roadmap"],
    )
    write_events_jsonl(input_path, [kept, rejected])

    result = build_schedule_event_filter_report(
        input_path=input_path,
        events_output_path=events_output,
        audit_output_path=audit_output,
        report_output_path=report_output,
        quote_assets=("USDT",),
    )

    filtered_events = list(iter_events_jsonl(events_output))
    assert result["scanned_events"] == 2
    assert result["kept_events"] == 1
    assert result["rejection_reasons"] == {"roadmap_context_only": 1}
    assert result["research_boundary"]["real_trading"] is False
    assert filtered_events[0].metadata["symbols"] == ["ETHUSDT"]
    assert "roadmap_context_only" in audit_output.read_text(encoding="utf-8")
    assert "Schedule Event Filter" in report_output.read_text(encoding="utf-8")
