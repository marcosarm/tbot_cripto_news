from argparse import Namespace
from datetime import datetime, timezone

from tbot_cripto_news.cli import (
    build_dataset_command,
    build_labels_command,
    build_btengine_backtests_command,
    collect_binance_announcements_command,
    collect_rss_command,
    collect_schedules_command,
    split_dataset_command,
)
from tbot_cripto_news.events import NewsEvent, SourceType
from tbot_cripto_news.labels import HorizonLabel, MarketReactionLabel
from tbot_cripto_news.storage import append_events_jsonl, append_labels_jsonl, iter_labels_jsonl


def test_collect_rss_command_deduplicates_existing_events(tmp_path, monkeypatch) -> None:
    sources_path = tmp_path / "sources.json"
    output_path = tmp_path / "events.jsonl"
    sources_path.write_text(
        """
        [
          {
            "source_id": "abc_blog",
            "source_name": "ABC Blog",
            "source_type": "official_blog",
            "collector": "rss",
            "enabled": true,
            "assets": ["ABC"],
            "feed_url": "https://example.test/feed.xml"
          }
        ]
        """,
        encoding="utf-8",
    )
    xml = """<?xml version="1.0"?>
    <rss version="2.0">
      <channel>
        <item>
          <title>ABC upgrade</title>
          <link>https://example.test/abc-upgrade</link>
          <guid>abc-upgrade</guid>
          <pubDate>Wed, 24 Jun 2026 12:00:00 GMT</pubDate>
          <description>Upgrade schedule published.</description>
        </item>
      </channel>
    </rss>
    """

    monkeypatch.setattr("tbot_cripto_news.feeds.fetch_feed_text", lambda _url: xml)
    monkeypatch.setattr("tbot_cripto_news.cli.collect_feed_source", _collect_feed_source_with_xml(xml))
    args = Namespace(
        sources=str(sources_path),
        output=str(output_path),
        source_id=None,
        article_code=None,
        article_url=None,
        include_disabled=False,
        limit_per_source=None,
        dry_run=False,
    )

    first = collect_rss_command(args)
    second = collect_rss_command(args)

    assert first["written"] == 1
    assert first["new_events"] == 1
    assert second["written"] == 0
    assert second["new_events"] == 0
    assert output_path.read_text(encoding="utf-8").count("\n") == 1


def _collect_feed_source_with_xml(xml: str):
    from tbot_cripto_news.feeds import parse_feed_events

    def collect(source, *, observed_at=None, limit=None):
        events = parse_feed_events(xml, source, observed_at=observed_at)
        return events[:limit] if limit is not None else events

    return collect


def test_collect_schedules_command_writes_static_schedule(tmp_path) -> None:
    sources_path = tmp_path / "sources.json"
    output_path = tmp_path / "events.jsonl"
    sources_path.write_text(
        """
        [
          {
            "source_id": "abc_schedule",
            "source_name": "ABC Schedule",
            "source_type": "project_calendar",
            "collector": "static_schedule",
            "enabled": true,
            "assets": ["ABC"],
            "metadata": {
              "schedule_items": [
                {"schedule_id": "abc-upgrade", "title": "ABC upgrade planned"}
              ]
            }
          }
        ]
        """,
        encoding="utf-8",
    )
    args = Namespace(
        sources=str(sources_path),
        output=str(output_path),
        source_id=None,
        include_disabled=False,
        limit_per_source=None,
        dry_run=False,
    )

    result = collect_schedules_command(args)

    assert result["written"] == 1
    assert output_path.read_text(encoding="utf-8").count("\n") == 1


def test_collect_binance_announcements_command_uses_telegram_source(tmp_path, monkeypatch) -> None:
    sources_path = tmp_path / "sources.json"
    output_path = tmp_path / "events.jsonl"
    sources_path.write_text(
        """
        [
          {
            "source_id": "binance_announcements",
            "source_name": "Binance Announcements",
            "source_type": "exchange_announcement",
            "collector": "telegram_public_channel",
            "enabled": true,
            "homepage_url": "https://t.me/s/binance_announcements",
            "metadata": {"channel_url": "https://t.me/s/binance_announcements"}
          }
        ]
        """,
        encoding="utf-8",
    )

    def fake_collect(source, *, observed_at=None, limit=None):
        from tbot_cripto_news.telegram import parse_telegram_channel_events

        html = """
        <div class="tgme_widget_message_wrap js-widget_message_wrap">
          <div class="tgme_widget_message text_not_supported_wrap js-widget_message" data-post="binance_announcements/1">
            <div class="tgme_widget_message_text js-message_text" dir="auto">Binance Will List ABC (ABC)</div>
            <time datetime="2026-06-18T09:54:53+00:00" class="time">09:54</time>
          </div>
        </div>
        """
        events = parse_telegram_channel_events(html, source, observed_at=observed_at)
        return events[:limit] if limit is not None else events

    monkeypatch.setattr("tbot_cripto_news.cli.collect_telegram_source", fake_collect)
    args = Namespace(
        sources=str(sources_path),
        output=str(output_path),
        source_id=None,
        include_disabled=False,
        limit_per_source=None,
        dry_run=False,
    )

    result = collect_binance_announcements_command(args)

    assert result["written"] == 1
    assert result["sources"][0]["source_id"] == "binance_announcements"


def test_collect_binance_announcements_command_uses_article_code_backfill(tmp_path, monkeypatch) -> None:
    sources_path = tmp_path / "sources.json"
    output_path = tmp_path / "events.jsonl"
    sources_path.write_text(
        """
        [
          {
            "source_id": "binance_announcements",
            "source_name": "Binance Announcements",
            "source_type": "exchange_announcement",
            "collector": "binance_announcements",
            "enabled": true,
            "homepage_url": "https://www.binance.com/en/support/announcement",
            "metadata": {"official_reference_url": "https://www.binance.com/en/support/announcement"}
          }
        ]
        """,
        encoding="utf-8",
    )
    article_code = "62a6eb8ae962461abea07b371ee51b9d"

    def fake_collect(source, *, article_codes, observed_at=None, limit=None):
        from tbot_cripto_news.binance_announcements import parse_binance_article_detail_event

        payload = {
            "code": "000000",
            "data": {
                "id": 243726,
                "code": article_codes[0],
                "title": "Binance Launches Zero Fee Promotion on XRP/USDC Trading Pair",
                "publishDate": 1754380817834,
                "body": {
                    "node": "root",
                    "child": [
                        {
                            "node": "element",
                            "tag": "p",
                            "child": [
                                {
                                    "node": "text",
                                    "text": "Promotion Period: 2025-08-12 00:00 (UTC) - 2025-10-11 23:59 (UTC)",
                                }
                            ],
                        }
                    ],
                },
            },
        }
        events = [parse_binance_article_detail_event(payload, source, observed_at=observed_at)]
        return events[:limit] if limit is not None else events

    monkeypatch.setattr("tbot_cripto_news.cli.collect_binance_article_detail_source", fake_collect)
    args = Namespace(
        sources=str(sources_path),
        output=str(output_path),
        source_id=None,
        article_code=[article_code],
        article_url=None,
        include_disabled=False,
        limit_per_source=None,
        dry_run=False,
    )

    result = collect_binance_announcements_command(args)

    assert result["written"] == 1
    assert result["article_codes"] == [article_code]
    assert output_path.read_text(encoding="utf-8").count("\n") == 1


def test_build_labels_command_writes_market_reaction_labels(tmp_path) -> None:
    events_path = tmp_path / "events.jsonl"
    candles_path = tmp_path / "candles.csv"
    output_path = tmp_path / "labels.jsonl"
    event = NewsEvent.create(
        observed_at=datetime(2026, 6, 24, 11, 59, tzinfo=timezone.utc),
        source_type=SourceType.EXCHANGE_ANNOUNCEMENT,
        source_name="Binance Announcements",
        source_url="https://example.test/listing",
        raw_text="Binance will list ABC.",
        assets=["ABC"],
        raw_payload={"title": "Binance will list ABC."},
        published_at=datetime(2026, 6, 24, 11, 59, tzinfo=timezone.utc),
        event_time=datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc),
    )
    append_events_jsonl(events_path, [event])
    candles_path.write_text(
        "\n".join(
            [
                "open_time,close_time,open,high,low,close,volume",
                "2026-06-24T12:00:00+00:00,2026-06-24T12:00:59+00:00,100,104,98,102,10",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    args = Namespace(
        input=str(events_path),
        candles=str(candles_path),
        output=str(output_path),
        horizon_s=[60],
        exchange="binance",
        symbol="ABCUSDT",
        default_quote_asset="USDT",
        data_manifest_path=None,
        append=False,
    )

    result = build_labels_command(args)

    labels = list(iter_labels_jsonl(output_path))
    assert result["written"] == 1
    assert labels[0].symbol == "ABCUSDT"
    assert labels[0].labels[0].return_bps == 200.0


def test_build_dataset_command_writes_research_dataset(tmp_path) -> None:
    events_path = tmp_path / "events.jsonl"
    labels_path = tmp_path / "labels.jsonl"
    output_path = tmp_path / "dataset.jsonl"
    event = NewsEvent.create(
        observed_at=datetime(2026, 6, 24, 11, 59, tzinfo=timezone.utc),
        source_type=SourceType.EXCHANGE_ANNOUNCEMENT,
        source_name="Binance Announcements",
        source_url="https://example.test/listing",
        raw_text="Binance will list ABC.",
        assets=["ABC"],
        raw_payload={"title": "Binance will list ABC."},
        event_time=datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc),
    )
    append_events_jsonl(events_path, [event])
    append_labels_jsonl(
        labels_path,
        [
            MarketReactionLabel(
                event_id=event.event_id,
                symbol="ABCUSDT",
                exchange="binance",
                event_time=datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc),
                labels=(HorizonLabel(horizon_seconds=60, return_bps=1.0, max_favorable_bps=2.0, max_adverse_bps=-1.0),),
            )
        ],
    )

    result = build_dataset_command(
        Namespace(
            input=str(events_path),
            labels=str(labels_path),
            output=str(output_path),
            format="jsonl",
        )
    )

    assert result["rows"] == 1
    assert result["format"] == "jsonl"
    assert '"return_bps": 1.0' in output_path.read_text(encoding="utf-8")


def test_split_dataset_command_writes_temporal_split_files(tmp_path) -> None:
    input_path = tmp_path / "dataset.csv"
    output_dir = tmp_path / "splits"
    input_path.write_text(
        "\n".join(
            [
                "event_id,event_time,horizon_seconds,return_bps",
                "event-1,2026-06-24T12:00:00+00:00,60,1.0",
                "event-2,2026-06-24T12:01:00+00:00,60,2.0",
                "event-3,2026-06-24T12:02:00+00:00,60,3.0",
                "event-4,2026-06-24T12:03:00+00:00,60,4.0",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    result = split_dataset_command(
        Namespace(
            input=str(input_path),
            output_dir=str(output_dir),
            input_format="csv",
            output_format="csv",
            train_ratio=0.50,
            validation_ratio=0.25,
        )
    )

    assert result["splits"]["train"]["events"] == 2
    assert result["splits"]["validation"]["events"] == 1
    assert result["splits"]["test"]["events"] == 1
    assert "event-1" in (output_dir / "train.csv").read_text(encoding="utf-8")
    assert "event-3" in (output_dir / "validation.csv").read_text(encoding="utf-8")
    assert "event-4" in (output_dir / "test.csv").read_text(encoding="utf-8")
