from datetime import datetime, timezone
from pathlib import Path

from tbot_cripto_news.events import DirectionHint, SourceType
from tbot_cripto_news.schedule_filter import classify_schedule_event_quality
from tbot_cripto_news.schedules import parse_icalendar_events, parse_static_schedule_events
from tbot_cripto_news.sources import SourceConfig, load_sources


def test_parse_static_schedule_events() -> None:
    source = SourceConfig(
        source_id="ethereum_roadmap_static",
        source_name="Ethereum Roadmap",
        source_type=SourceType.PROJECT_CALENDAR,
        collector="static_schedule",
        enabled=True,
        assets=("ETH",),
        homepage_url="https://ethereum.org/en/roadmap/",
        tags=("roadmap",),
        metadata={
            "schedule_items": [
                {
                    "schedule_id": "ethereum_upgrade_test",
                    "title": "Ethereum upgrade planned",
                    "description": "A roadmap upgrade item.",
                    "event_time": "2026-12-01T00:00:00+00:00",
                    "time_precision": "day",
                    "source_url": "https://ethereum.org/en/roadmap/",
                    "status": "planned",
                }
            ]
        },
    )

    events = parse_static_schedule_events(source, observed_at=datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc))

    assert len(events) == 1
    assert events[0].assets == ("ETH",)
    assert events[0].event_time == datetime(2026, 12, 1, tzinfo=timezone.utc)
    assert events[0].metadata["schedule_id"] == "ethereum_upgrade_test"
    assert events[0].direction_hint == DirectionHint.VOLATILITY


def test_parse_icalendar_events() -> None:
    source = SourceConfig(
        source_id="abc_calendar",
        source_name="ABC Calendar",
        source_type=SourceType.PROJECT_CALENDAR,
        collector="icalendar",
        enabled=True,
        assets=("ABC",),
        feed_url="https://example.test/calendar.ics",
        homepage_url="https://example.test/calendar",
        tags=("calendar",),
    )
    ics = """BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:abc-upgrade
DTSTART:20260701T120000+00:00
SUMMARY:ABC mainnet upgrade
DESCRIPTION:Client release required.
URL:https://example.test/abc-upgrade
END:VEVENT
END:VCALENDAR
"""

    events = parse_icalendar_events(ics, source, observed_at=datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc))

    assert len(events) == 1
    assert events[0].event_time == datetime(2026, 7, 1, 12, 0, tzinfo=timezone.utc)
    assert events[0].source_url == "https://example.test/abc-upgrade"
    assert events[0].metadata["calendar_uid"] == "abc-upgrade"


def test_registered_ethereum_mainnet_upgrades_are_actionable() -> None:
    sources = load_sources(Path("config/sources.json"))
    source = next(source for source in sources if source.source_id == "ethereum_mainnet_upgrades_static")

    events = parse_static_schedule_events(source, observed_at=datetime(2026, 7, 9, 12, 0, tzinfo=timezone.utc))

    assert [event.metadata["schedule_id"] for event in events] == [
        "ethereum_mainnet_byzantium_20171016",
        "ethereum_mainnet_constantinople_st_petersburg_20190228",
        "ethereum_mainnet_istanbul_20191208",
        "ethereum_mainnet_muir_glacier_20200102",
        "ethereum_mainnet_berlin_20210415",
        "ethereum_mainnet_london_20210805",
        "ethereum_mainnet_arrow_glacier_20211209",
        "ethereum_mainnet_gray_glacier_20220630",
        "ethereum_mainnet_merge_paris_20220915",
        "ethereum_mainnet_shapella_20230412",
        "ethereum_mainnet_dencun_20240313",
        "ethereum_mainnet_pectra_20250507",
    ]
    assert [event.event_time for event in events] == [
        datetime(2017, 10, 16, 5, 22, 11, tzinfo=timezone.utc),
        datetime(2019, 2, 28, 19, 52, 4, tzinfo=timezone.utc),
        datetime(2019, 12, 8, 0, 25, 9, tzinfo=timezone.utc),
        datetime(2020, 1, 2, 8, 30, 49, tzinfo=timezone.utc),
        datetime(2021, 4, 15, 10, 7, 3, tzinfo=timezone.utc),
        datetime(2021, 8, 5, 12, 33, 42, tzinfo=timezone.utc),
        datetime(2021, 12, 9, 19, 55, 23, tzinfo=timezone.utc),
        datetime(2022, 6, 30, 10, 54, 4, tzinfo=timezone.utc),
        datetime(2022, 9, 15, 6, 42, 59, tzinfo=timezone.utc),
        datetime(2023, 4, 12, 22, 27, 35, tzinfo=timezone.utc),
        datetime(2024, 3, 13, 13, 55, tzinfo=timezone.utc),
        datetime(2025, 5, 7, 10, 5, 11, tzinfo=timezone.utc),
    ]
    for event in events:
        row, kept_event = classify_schedule_event_quality(event, quote_assets=("USDT",))
        assert row["filter_reason"] == "actionable_schedule_event"
        assert row["usable_symbols"] == "ETHUSDT"
        assert event.published_at is not None
        assert event.published_at < event.event_time
        assert event.metadata["event_type"] == "upgrade"
        assert kept_event is not None


def test_registered_bnb_smart_chain_mainnet_upgrades_are_actionable() -> None:
    sources = load_sources(Path("config/sources.json"))
    source = next(source for source in sources if source.source_id == "bnb_smart_chain_mainnet_upgrades_static")

    events = parse_static_schedule_events(source, observed_at=datetime(2026, 7, 9, 12, 0, tzinfo=timezone.utc))

    assert [event.metadata["schedule_id"] for event in events] == [
        "bnb_smart_chain_kepler_20240123",
        "bnb_smart_chain_feynman_20240418",
        "bnb_smart_chain_haber_tycho_20240620",
        "bnb_smart_chain_bohr_20240926",
        "bnb_smart_chain_pascal_20250320",
        "bnb_smart_chain_lorentz_20250429",
        "bnb_smart_chain_maxwell_20250630",
        "bnb_smart_chain_fermi_20260114",
        "bnb_smart_chain_osaka_mendel_20260428",
    ]
    assert [event.event_time for event in events] == [
        datetime(2024, 1, 23, 8, 0, tzinfo=timezone.utc),
        datetime(2024, 4, 18, 5, 49, tzinfo=timezone.utc),
        datetime(2024, 6, 20, 6, 5, tzinfo=timezone.utc),
        datetime(2024, 9, 26, 2, 20, tzinfo=timezone.utc),
        datetime(2025, 3, 20, 2, 10, tzinfo=timezone.utc),
        datetime(2025, 4, 29, 5, 5, tzinfo=timezone.utc),
        datetime(2025, 6, 30, 2, 30, tzinfo=timezone.utc),
        datetime(2026, 1, 14, 2, 30, tzinfo=timezone.utc),
        datetime(2026, 4, 28, 2, 30, tzinfo=timezone.utc),
    ]
    for event in events:
        row, kept_event = classify_schedule_event_quality(event, quote_assets=("USDT",))
        assert row["filter_reason"] == "actionable_schedule_event"
        assert row["usable_symbols"] == "BNBUSDT"
        assert event.metadata["event_type"] == "upgrade"
        assert kept_event is not None
