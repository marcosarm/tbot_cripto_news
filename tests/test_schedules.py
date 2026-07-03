from datetime import datetime, timezone

from tbot_cripto_news.events import DirectionHint, SourceType
from tbot_cripto_news.schedules import parse_icalendar_events, parse_static_schedule_events
from tbot_cripto_news.sources import SourceConfig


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
