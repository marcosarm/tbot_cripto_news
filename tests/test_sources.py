import json

import pytest

from tbot_cripto_news.events import SourceType
from tbot_cripto_news.sources import SourceConfig, load_sources, select_sources


def test_source_config_normalizes_assets_and_tags() -> None:
    source = SourceConfig(
        source_id="abc_blog",
        source_name=" ABC Blog ",
        source_type=SourceType.OFFICIAL_BLOG,
        collector="rss",
        enabled=True,
        assets=("abc", "ABC"),
        feed_url="https://example.test/feed.xml",
        tags=("Official", "official", " Blog "),
    )

    assert source.source_name == "ABC Blog"
    assert source.assets == ("ABC",)
    assert source.tags == ("blog", "official")
    assert source.is_feed_source


def test_load_sources_rejects_duplicate_source_id(tmp_path) -> None:
    path = tmp_path / "sources.json"
    path.write_text(
        json.dumps(
            [
                {
                    "source_id": "abc_blog",
                    "source_name": "ABC Blog",
                    "source_type": "official_blog",
                    "collector": "rss",
                    "enabled": True,
                    "assets": ["ABC"],
                    "feed_url": "https://example.test/feed.xml",
                },
                {
                    "source_id": "abc_blog",
                    "source_name": "ABC Blog 2",
                    "source_type": "official_blog",
                    "collector": "rss",
                    "enabled": True,
                    "assets": ["ABC"],
                    "feed_url": "https://example.test/feed2.xml",
                },
            ]
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="duplicate"):
        load_sources(path)


def test_select_sources_filters_disabled_and_non_feed() -> None:
    enabled_feed = SourceConfig(
        source_id="abc_blog",
        source_name="ABC Blog",
        source_type=SourceType.OFFICIAL_BLOG,
        collector="rss",
        enabled=True,
        assets=("ABC",),
        feed_url="https://example.test/feed.xml",
    )
    disabled_feed = SourceConfig(
        source_id="xyz_blog",
        source_name="XYZ Blog",
        source_type=SourceType.OFFICIAL_BLOG,
        collector="rss",
        enabled=False,
        assets=("XYZ",),
        feed_url="https://example.test/feed.xml",
    )
    non_feed = SourceConfig(
        source_id="binance_announcements",
        source_name="Binance Announcements",
        source_type=SourceType.EXCHANGE_ANNOUNCEMENT,
        collector="binance_announcements",
        enabled=True,
    )

    assert select_sources([enabled_feed, disabled_feed, non_feed], feed_only=True) == [enabled_feed]
    assert select_sources([enabled_feed, disabled_feed, non_feed], include_disabled=True, feed_only=True) == [
        enabled_feed,
        disabled_feed,
    ]


def test_select_sources_filters_by_collector_type() -> None:
    schedule = SourceConfig(
        source_id="abc_schedule",
        source_name="ABC Schedule",
        source_type=SourceType.PROJECT_CALENDAR,
        collector="static_schedule",
        enabled=True,
        metadata={"schedule_items": [{"title": "ABC upgrade"}]},
    )
    telegram = SourceConfig(
        source_id="abc_telegram",
        source_name="ABC Telegram",
        source_type=SourceType.EXCHANGE_ANNOUNCEMENT,
        collector="telegram_public_channel",
        enabled=True,
        homepage_url="https://t.me/s/example",
    )

    assert select_sources([schedule, telegram], collector_types={"static_schedule"}) == [schedule]


def test_source_config_identifies_statuspage_source() -> None:
    source = SourceConfig(
        source_id="abc_statuspage",
        source_name="ABC Status",
        source_type=SourceType.NETWORK_INCIDENT,
        collector="statuspage_api",
        enabled=True,
        assets=("ABC",),
        homepage_url="https://status.example.test",
    )

    assert source.is_statuspage_source is True
    assert source.is_feed_source is False
