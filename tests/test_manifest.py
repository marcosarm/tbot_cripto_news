from argparse import Namespace
from datetime import datetime, timezone
import json

from tbot_cripto_news.cli import build_manifest_command
from tbot_cripto_news.events import DirectionHint, NewsEvent, SourceType
from tbot_cripto_news.manifest import build_dataset_manifest, write_manifest_outputs
from tbot_cripto_news.storage import append_events_jsonl


def _sample_events() -> list[NewsEvent]:
    return [
        NewsEvent.create(
            observed_at=datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc),
            source_type=SourceType.EXCHANGE_ANNOUNCEMENT,
            source_name="Binance Announcements",
            source_url="https://www.binance.com/en/support/announcement/detail/abc",
            raw_text="Binance Will List ABC (ABC) at 2026-06-24 14:00 (UTC).",
            assets=["ABC"],
            raw_payload={"id": "abc"},
            published_at=datetime(2026, 6, 24, 11, 0, tzinfo=timezone.utc),
            event_time=datetime(2026, 6, 24, 14, 0, tzinfo=timezone.utc),
            direction_hint=DirectionHint.VOLATILITY,
            metadata={"source_id": "binance_announcements"},
        ),
        NewsEvent.create(
            observed_at=datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc),
            source_type=SourceType.PROJECT_CALENDAR,
            source_name="Ethereum Roadmap",
            source_url="https://ethereum.org/en/roadmap/",
            raw_text="Ethereum roadmap item.",
            assets=["ETH"],
            raw_payload={"id": "eth-roadmap"},
            direction_hint=DirectionHint.VOLATILITY,
            metadata={"source_id": "ethereum_roadmap_static"},
        ),
    ]


def test_build_dataset_manifest_summarizes_events(tmp_path) -> None:
    path = tmp_path / "events.jsonl"
    append_events_jsonl(path, _sample_events())

    manifest = build_dataset_manifest(path, generated_at=datetime(2026, 6, 24, 15, 0, tzinfo=timezone.utc))

    assert manifest.data["total_events"] == 2
    assert manifest.data["unique_event_ids"] == 2
    assert manifest.data["duplicate_event_ids"] == 0
    assert manifest.data["published_at_min"] == "2026-06-24T11:00:00+00:00"
    assert manifest.data["event_time_max"] == "2026-06-24T14:00:00+00:00"
    assert manifest.data["by_asset"] == [{"asset": "ABC", "events": 1}, {"asset": "ETH", "events": 1}]
    assert manifest.data["quality_flags"]["missing_published_at"] == 1
    assert manifest.data["quality_flags"]["missing_event_time"] == 1


def test_write_manifest_outputs(tmp_path) -> None:
    events_path = tmp_path / "events.jsonl"
    append_events_jsonl(events_path, _sample_events())
    manifest = build_dataset_manifest(events_path)
    manifest_path = tmp_path / "manifest.json"
    report_path = tmp_path / "coverage.md"

    outputs = write_manifest_outputs(manifest, manifest_path=manifest_path, report_path=report_path)

    assert outputs == {"manifest_path": str(manifest_path), "report_path": str(report_path)}
    assert json.loads(manifest_path.read_text(encoding="utf-8"))["total_events"] == 2
    assert "# News Dataset Coverage" in report_path.read_text(encoding="utf-8")


def test_build_manifest_command(tmp_path) -> None:
    events_path = tmp_path / "events.jsonl"
    manifest_path = tmp_path / "manifest.json"
    report_path = tmp_path / "coverage.md"
    append_events_jsonl(events_path, _sample_events())

    result = build_manifest_command(
        Namespace(
            input=str(events_path),
            manifest_output=str(manifest_path),
            report_output=str(report_path),
        )
    )

    assert result["total_events"] == 2
    assert result["manifest_path"] == str(manifest_path)
    assert manifest_path.exists()
    assert report_path.exists()
