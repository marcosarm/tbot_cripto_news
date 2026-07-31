from argparse import Namespace
from datetime import datetime, timezone

from tbot_cripto_news.cli import (
    audit_event_candle_coverage_command,
    build_dataset_command,
    build_publication_cohort_sensitivity_command,
    filter_binance_announcements_command,
    filter_schedule_events_command,
    filter_github_impact_command,
    filter_events_command,
    build_labels_command,
    build_btengine_backtests_command,
    collect_binance_announcements_command,
    collect_github_command,
    collect_rss_command,
    collect_schedules_command,
    collect_statuspage_command,
    split_dataset_command,
)
from tbot_cripto_news.events import NewsEvent, SourceType
from tbot_cripto_news.labels import HorizonLabel, MarketReactionLabel
from tbot_cripto_news.storage import append_events_jsonl, append_labels_jsonl, iter_events_jsonl, iter_labels_jsonl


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


def test_collect_statuspage_command_deduplicates_events(tmp_path, monkeypatch) -> None:
    sources_path = tmp_path / "sources.json"
    output_path = tmp_path / "events.jsonl"
    sources_path.write_text(
        """
        [
          {
            "source_id": "abc_statuspage",
            "source_name": "ABC Status",
            "source_type": "network_incident",
            "collector": "statuspage_api",
            "enabled": true,
            "assets": ["ABC"],
            "homepage_url": "https://status.example.test"
          }
        ]
        """,
        encoding="utf-8",
    )
    event_time = datetime(2026, 7, 6, 12, 0, tzinfo=timezone.utc)
    event = NewsEvent.create(
        observed_at=event_time,
        source_type=SourceType.NETWORK_INCIDENT,
        source_name="ABC Status",
        source_url="https://status.example.test/incidents/1",
        raw_text="ABC network incident",
        assets=["ABC"],
        raw_payload={"id": "1"},
        published_at=event_time,
        event_time=event_time,
        metadata={"source_id": "abc_statuspage", "event_type": "network_incident"},
    )

    monkeypatch.setattr("tbot_cripto_news.cli.collect_statuspage_source", lambda *args, **kwargs: [event])
    args = Namespace(
        sources=str(sources_path),
        output=str(output_path),
        source_id=None,
        include_disabled=False,
        limit_per_source=None,
        timeout_s=20.0,
        dry_run=False,
    )

    first = collect_statuspage_command(args)
    second = collect_statuspage_command(args)

    assert first["written"] == 1
    assert second["written"] == 0
    assert first["research_boundary"]["real_trading"] is False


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
        article_code=None,
        article_url=None,
        cms_list=False,
        page_size=50,
        max_pages=1,
        timeout_s=20.0,
        include_disabled=False,
        limit_per_source=None,
        dry_run=False,
    )

    result = collect_schedules_command(args)

    assert result["written"] == 1
    assert output_path.read_text(encoding="utf-8").count("\n") == 1


def test_collect_github_command_deduplicates_events(tmp_path, monkeypatch) -> None:
    sources_path = tmp_path / "sources.json"
    output_path = tmp_path / "events.jsonl"
    sources_path.write_text(
        """
        [
          {
            "source_id": "abc_core_github",
            "source_name": "ABC Core GitHub",
            "source_type": "github_release",
            "collector": "github_api",
            "enabled": true,
            "assets": ["ABC"],
            "metadata": {
              "github_owner": "example",
              "github_repo": "abc",
              "github_event_types": ["commit"]
            }
          }
        ]
        """,
        encoding="utf-8",
    )
    event = NewsEvent.create(
        observed_at=datetime(2026, 7, 6, 12, 0, tzinfo=timezone.utc),
        source_type=SourceType.GITHUB_COMMIT,
        source_name="ABC Core GitHub",
        source_url="https://github.com/example/abc/commit/abcdef",
        raw_text="ABC commit",
        assets=["ABC"],
        raw_payload={"sha": "abcdef"},
        published_at=datetime(2026, 7, 6, 11, 0, tzinfo=timezone.utc),
        event_time=datetime(2026, 7, 6, 11, 0, tzinfo=timezone.utc),
        tags=["github", "commit"],
        metadata={"source_id": "abc_core_github", "event_type": "github_commit"},
    )

    calls = []

    def fake_collect(
        source,
        *,
        observed_at=None,
        limit=None,
        timeout_seconds=20.0,
        token=None,
        since=None,
        until=None,
        per_event_limit=None,
        max_pages=None,
    ):
        calls.append(
            {
                "since": since,
                "until": until,
                "per_event_limit": per_event_limit,
                "max_pages": max_pages,
            }
        )
        return [event]

    monkeypatch.setattr("tbot_cripto_news.cli.collect_github_source", fake_collect)
    args = Namespace(
        sources=str(sources_path),
        output=str(output_path),
        source_id=None,
        include_disabled=False,
        limit_per_source=None,
        timeout_s=20.0,
        github_token=None,
        github_since="2026-06-01T00:00:00Z",
        github_until="2026-07-01T00:00:00Z",
        per_event_limit=25,
        max_pages=2,
        fail_fast=False,
        dry_run=False,
    )

    first = collect_github_command(args)
    second = collect_github_command(args)

    assert first["written"] == 1
    assert second["written"] == 0
    assert first["research_boundary"]["real_trading"] is False
    assert first["github_since"] == "2026-06-01T00:00:00+00:00"
    assert calls[0]["since"] == datetime(2026, 6, 1, tzinfo=timezone.utc)
    assert calls[0]["until"] == datetime(2026, 7, 1, tzinfo=timezone.utc)
    assert calls[0]["per_event_limit"] == 25
    assert calls[0]["max_pages"] == 2
    assert output_path.read_text(encoding="utf-8").count("\n") == 1


def test_collect_github_command_reports_partial_source_errors(tmp_path, monkeypatch) -> None:
    sources_path = tmp_path / "sources.json"
    output_path = tmp_path / "events.jsonl"
    sources_path.write_text(
        """
        [
          {
            "source_id": "abc_core_github",
            "source_name": "ABC Core GitHub",
            "source_type": "github_release",
            "collector": "github_api",
            "enabled": true,
            "assets": ["ABC"],
            "metadata": {
              "github_owner": "example",
              "github_repo": "abc",
              "github_event_types": ["release"]
            }
          }
        ]
        """,
        encoding="utf-8",
    )

    def fake_collect(
        source,
        *,
        observed_at=None,
        limit=None,
        timeout_seconds=20.0,
        token=None,
        since=None,
        until=None,
        per_event_limit=None,
        max_pages=None,
    ):
        raise RuntimeError("rate limit exceeded")

    monkeypatch.setattr("tbot_cripto_news.cli.collect_github_source", fake_collect)
    args = Namespace(
        sources=str(sources_path),
        output=str(output_path),
        source_id=None,
        include_disabled=False,
        limit_per_source=None,
        timeout_s=20.0,
        github_token=None,
        github_since=None,
        github_until=None,
        per_event_limit=None,
        max_pages=None,
        fail_fast=False,
        dry_run=False,
    )

    result = collect_github_command(args)

    assert result["written"] == 0
    assert result["failed_sources"] == 1
    assert result["source_errors"][0]["source_id"] == "abc_core_github"
    assert result["source_errors"][0]["error_type"] == "RuntimeError"


def test_filter_github_impact_command_writes_filtered_events(tmp_path) -> None:
    events_path = tmp_path / "github.jsonl"
    score_output = tmp_path / "impact.csv"
    events_output = tmp_path / "filtered.jsonl"
    report_output = tmp_path / "impact.md"
    event_time = datetime(2026, 7, 6, 12, 0, tzinfo=timezone.utc)
    event = NewsEvent.create(
        observed_at=event_time,
        source_type=SourceType.GITHUB_COMMIT,
        source_name="Solana Agave GitHub",
        source_url="https://github.com/anza-xyz/agave/commit/abcdef",
        raw_text="votor: improve validator consensus performance",
        assets=["SOL"],
        raw_payload={"sha": "abcdef"},
        published_at=event_time,
        event_time=event_time,
        tags=["github", "official", "commit"],
        metadata={
            "collector": "github_api",
            "source_id": "solana_agave_github",
            "event_type": "github_commit",
            "github_event_type": "commit",
            "github_owner": "anza-xyz",
            "github_repo": "agave",
            "github_sha": "abcdef",
            "symbols": ["SOLUSDT"],
        },
    )
    append_events_jsonl(events_path, [event])

    result = filter_github_impact_command(
        Namespace(
            input=str(events_path),
            score_output=str(score_output),
            events_output=str(events_output),
            report_output=str(report_output),
            min_impact_score=3,
            asset=["SOL"],
            symbol=["SOLUSDT"],
            event_type=["github_commit"],
        )
    )

    assert result["kept_events"] == 1
    assert score_output.exists()
    assert events_output.exists()
    assert report_output.exists()
    assert list(iter_events_jsonl(events_output))[0].event_id == event.event_id


def test_filter_binance_announcements_command_writes_filtered_events(tmp_path) -> None:
    events_path = tmp_path / "binance.jsonl"
    audit_output = tmp_path / "audit.csv"
    events_output = tmp_path / "filtered.jsonl"
    report_output = tmp_path / "report.md"
    event_time = datetime(2026, 7, 3, 6, 45, tzinfo=timezone.utc)
    event = NewsEvent.create(
        observed_at=event_time,
        source_type=SourceType.EXCHANGE_ANNOUNCEMENT,
        source_name="Binance Announcements",
        source_url="https://www.binance.com/en/support/announcement/detail/futures-code",
        raw_text="Binance Futures Will Launch USD-Margined DATAIPUSDT Perpetual Contract.",
        assets=["DATAIP"],
        raw_payload={"code": "futures-code"},
        published_at=event_time,
        event_time=event_time,
        tags=["binance", "futures_listing"],
        metadata={
            "collector": "binance_announcements",
            "source_id": "binance_announcements",
            "event_type": "binance_futures_listing",
        },
    )
    append_events_jsonl(events_path, [event])

    result = filter_binance_announcements_command(
        Namespace(
            input=str(events_path),
            events_output=str(events_output),
            audit_output=str(audit_output),
            report_output=str(report_output),
            event_type=["binance_futures_listing"],
            quote_asset=["USDT", "USDC"],
            reject_retrospective_event_time=True,
        )
    )

    assert result["kept_events"] == 1
    assert result["research_boundary"]["real_trading"] is False
    assert list(iter_events_jsonl(events_output))[0].metadata["symbols"] == ["DATAIPUSDT"]
    assert audit_output.exists()
    assert report_output.exists()


def test_filter_schedule_events_command_writes_filtered_events(tmp_path) -> None:
    events_path = tmp_path / "schedule.jsonl"
    audit_output = tmp_path / "audit.csv"
    events_output = tmp_path / "filtered.jsonl"
    report_output = tmp_path / "report.md"
    event_time = datetime(2026, 12, 1, tzinfo=timezone.utc)
    event = NewsEvent.create(
        observed_at=datetime(2026, 7, 9, 12, 0, tzinfo=timezone.utc),
        source_type=SourceType.PROJECT_CALENDAR,
        source_name="Ethereum Roadmap",
        source_url="https://ethereum.org/en/roadmap/",
        raw_text="Ethereum protocol upgrade activation",
        assets=["ETH"],
        raw_payload={"schedule_id": "eth-upgrade"},
        event_time=event_time,
        tags=["official", "calendar", "upgrade"],
        metadata={
            "collector": "static_schedule",
            "source_id": "ethereum_roadmap_static",
            "schedule_id": "eth-upgrade",
            "status": "planned",
            "event_time_precision": "day",
        },
    )
    append_events_jsonl(events_path, [event])

    result = filter_schedule_events_command(
        Namespace(
            input=str(events_path),
            events_output=str(events_output),
            audit_output=str(audit_output),
            report_output=str(report_output),
            source_type=None,
            allowed_time_precision=None,
            quote_asset=["USDT"],
        )
    )

    assert result["kept_events"] == 1
    assert result["research_boundary"]["real_trading"] is False
    assert list(iter_events_jsonl(events_output))[0].metadata["symbols"] == ["ETHUSDT"]
    assert audit_output.exists()
    assert report_output.exists()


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


def test_collect_binance_announcements_command_uses_cms_list(tmp_path, monkeypatch) -> None:
    sources_path = tmp_path / "sources.json"
    output_path = tmp_path / "events.jsonl"
    exclude_path = tmp_path / "exclude_codes.txt"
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
    existing_event = NewsEvent.create(
        observed_at=datetime(2026, 7, 8, 12, 0, tzinfo=timezone.utc),
        source_type=SourceType.EXCHANGE_ANNOUNCEMENT,
        source_name="Binance Announcements",
        source_url="https://www.binance.com/en/support/announcement/detail/existing-code",
        raw_text="Binance Futures Will Launch USD-M OLDUSDT Perpetual Contract",
        assets=["OLD"],
        raw_payload={"code": "000000"},
        metadata={"source_id": "binance_announcements", "binance_article_code": "existing-code"},
    )
    append_events_jsonl(output_path, [existing_event])
    exclude_path.write_text(
        "\n".join(
            [
                "file-code-1",
                '{"metadata": {"binance_article_code": "file-code-2"}}',
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    calls = []

    def fake_collect(
        source,
        *,
        observed_at=None,
        limit=None,
        page_size=50,
        max_pages=1,
        timeout_seconds=20.0,
        request_delay_seconds=0.0,
        detail_retries=0,
        max_detail_candidates=None,
        exclude_article_codes=None,
        title_event_types=None,
        skip_list_errors=False,
        list_error_sink=None,
        skip_detail_errors=False,
        detail_error_sink=None,
        detail_candidate_sink=None,
        excluded_candidate_sink=None,
        detail_attempt_sink=None,
    ):
        if list_error_sink is not None:
            list_error_sink.append({"page_no": "2", "error_type": "HTTPError", "error": "429"})
        if detail_error_sink is not None:
            detail_error_sink.append({"article_code": "missing-code", "error_type": "HTTPError", "error": "429"})
        if detail_candidate_sink is not None:
            detail_candidate_sink.extend(["listing-code-1", "missing-code"])
        if excluded_candidate_sink is not None:
            excluded_candidate_sink.extend(["existing-code", "file-code-1"])
        if detail_attempt_sink is not None:
            detail_attempt_sink.append("listing-code-1")
        calls.append(
            {
                "source_id": source.source_id,
                "limit": limit,
                "max_detail_candidates": max_detail_candidates,
                "exclude_article_codes": exclude_article_codes,
                "page_size": page_size,
                "max_pages": max_pages,
                "timeout_seconds": timeout_seconds,
                "request_delay_seconds": request_delay_seconds,
                "detail_retries": detail_retries,
                "title_event_types": title_event_types,
                "skip_list_errors": skip_list_errors,
                "list_error_sink": list_error_sink,
                "skip_detail_errors": skip_detail_errors,
                "detail_error_sink": detail_error_sink,
                "detail_candidate_sink": detail_candidate_sink,
                "excluded_candidate_sink": excluded_candidate_sink,
                "detail_attempt_sink": detail_attempt_sink,
            }
        )
        return [
            NewsEvent.create(
                observed_at=observed_at,
                source_type=SourceType.EXCHANGE_ANNOUNCEMENT,
                source_name=source.source_name,
                source_url="https://www.binance.com/en/support/announcement/detail/listing-code-1",
                raw_text="Binance Will List ABC (ABC)",
                assets=["ABC"],
                raw_payload={"code": "000000"},
                metadata={"source_id": source.source_id, "event_type": "binance_listing"},
            )
        ]

    monkeypatch.setattr("tbot_cripto_news.cli.collect_binance_article_list_source", fake_collect)
    args = Namespace(
        sources=str(sources_path),
        output=str(output_path),
        source_id=None,
        article_code=None,
        article_url=None,
        cms_list=True,
        page_size=25,
        max_pages=2,
        timeout_s=7.5,
        request_delay_s=0.25,
        detail_retries=2,
        max_detail_candidates=4,
        exclude_article_code=["manual-code"],
        exclude_article_code_file=[str(exclude_path)],
        skip_existing_output_codes=True,
        title_event_type=["binance_futures_listing"],
        skip_list_errors=True,
        skip_detail_errors=True,
        include_disabled=False,
        limit_per_source=3,
        dry_run=False,
    )

    result = collect_binance_announcements_command(args)

    assert result["written"] == 1
    assert result["cms_list"] is True
    assert result["page_size"] == 25
    assert result["max_pages"] == 2
    assert result["timeout_s"] == 7.5
    assert result["request_delay_s"] == 0.25
    assert result["detail_retries"] == 2
    assert result["max_detail_candidates"] == 4
    assert result["exclude_article_code_count"] == 4
    assert result["exclude_article_codes"] == ["existing-code", "file-code-1", "file-code-2", "manual-code"]
    assert result["skip_existing_output_codes"] is True
    assert result["title_event_types"] == ["binance_futures_listing"]
    assert result["skip_list_errors"] is True
    assert result["skip_detail_errors"] is True
    assert result["cms_excluded_candidate_count"] == 2
    assert result["cms_excluded_candidate_codes"] == ["existing-code", "file-code-1"]
    assert result["cms_detail_candidate_count"] == 2
    assert result["cms_detail_candidate_codes"] == ["listing-code-1", "missing-code"]
    assert result["cms_detail_attempt_count"] == 1
    assert result["cms_detail_attempt_codes"] == ["listing-code-1"]
    assert result["cms_list_error_count"] == 1
    assert result["cms_list_errors"][0]["page_no"] == "2"
    assert result["cms_detail_error_count"] == 1
    assert result["cms_detail_errors"][0]["article_code"] == "missing-code"
    assert result["research_boundary"]["real_trading"] is False
    assert calls[0]["list_error_sink"] == result["cms_list_errors"]
    assert calls[0]["detail_error_sink"] == result["cms_detail_errors"]
    assert calls[0]["detail_candidate_sink"] == result["cms_detail_candidate_codes"]
    assert calls[0]["detail_attempt_sink"] == result["cms_detail_attempt_codes"]
    calls[0].pop("list_error_sink")
    calls[0].pop("detail_error_sink")
    calls[0].pop("detail_candidate_sink")
    calls[0].pop("excluded_candidate_sink")
    calls[0].pop("detail_attempt_sink")
    assert calls == [
        {
            "source_id": "binance_announcements",
            "limit": 3,
            "max_detail_candidates": 4,
            "exclude_article_codes": {"existing-code", "file-code-1", "file-code-2", "manual-code"},
            "page_size": 25,
            "max_pages": 2,
            "timeout_seconds": 7.5,
            "request_delay_seconds": 0.25,
            "detail_retries": 2,
            "title_event_types": {"binance_futures_listing"},
            "skip_list_errors": True,
            "skip_detail_errors": True,
        }
    ]
    assert output_path.read_text(encoding="utf-8").count("\n") == 2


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
        cms_list=False,
        page_size=50,
        max_pages=1,
        timeout_s=20.0,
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


def test_audit_event_candle_coverage_command_writes_report(tmp_path) -> None:
    events_path = tmp_path / "events.jsonl"
    candles_path = tmp_path / "ABCUSDT_1m.csv"
    output_path = tmp_path / "coverage.csv"
    report_path = tmp_path / "coverage.md"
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
        metadata={"symbol": "ABCUSDT", "event_type": "binance_listing"},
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

    result = audit_event_candle_coverage_command(
        Namespace(
            input=str(events_path),
            output=str(output_path),
            report_output=str(report_path),
            candle=[f"ABCUSDT={candles_path}"],
            candles_dir=None,
            candle_interval="1m",
            horizon_s=[60],
            exchange="binance_spot",
            default_quote_asset="USDT",
            symbol=None,
            include_baselines=False,
            max_events=None,
        )
    )

    assert result["covered_rows"] == 1
    assert result["covered_symbols"] == ["ABCUSDT"]
    assert output_path.exists()
    assert report_path.exists()


def test_build_publication_cohort_sensitivity_command_writes_research_rows(tmp_path) -> None:
    events_path = tmp_path / "events.jsonl"
    candles_path = tmp_path / "ABCUSDT_1m.csv"
    output_path = tmp_path / "cohort.csv"
    published_at = datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc)
    event = NewsEvent.create(
        observed_at=published_at,
        source_type=SourceType.EXCHANGE_ANNOUNCEMENT,
        source_name="Binance Announcements",
        source_url="https://example.test/listing",
        raw_text="Binance Futures will list ABCUSDT.",
        assets=["ABC"],
        raw_payload={"title": "Binance Futures will list ABCUSDT."},
        published_at=published_at,
        event_time=datetime(2026, 6, 24, 14, 0, tzinfo=timezone.utc),
        metadata={"symbols": ["ABCUSDT"], "event_type": "binance_futures_listing"},
    )
    append_events_jsonl(events_path, [event])
    candles_path.write_text(
        "\n".join(
            [
                "open_time,close_time,open,high,low,close,volume",
                "2026-06-24T11:59:00+00:00,2026-06-24T11:59:59+00:00,90,91,89,90,100",
                "2026-06-24T12:00:00+00:00,2026-06-24T12:00:59+00:00,100,102,99,101,150",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    result = build_publication_cohort_sensitivity_command(
        Namespace(
            input=str(events_path),
            output=str(output_path),
            target_market=["ABCUSDT=ABCUSDT"],
            candle=[f"ABCUSDT={candles_path}"],
            candles_dir=None,
            candle_interval="1m",
            horizon_s=[60],
            exchange="binance_spot",
            default_quote_asset="USDT",
            event_symbol=None,
            include_baselines=False,
            benchmark_symbol=None,
            benchmark_candles=None,
            max_events=None,
        )
    )

    assert result["event_rows"] == 1
    assert result["target_markets"] == {"ABCUSDT": "ABCUSDT"}
    assert output_path.exists()
    assert "reaction_anchor" in output_path.read_text(encoding="utf-8").splitlines()[0]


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


def test_filter_events_command_writes_source_subset(tmp_path) -> None:
    input_path = tmp_path / "events.jsonl"
    output_path = tmp_path / "filtered.jsonl"
    agave_event = NewsEvent.create(
        observed_at=datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc),
        source_type=SourceType.GITHUB_COMMIT,
        source_name="Solana Agave GitHub",
        source_url="https://example.test/agave",
        raw_text="runtime commit",
        assets=["SOL"],
        raw_payload={"sha": "abc"},
        metadata={
            "source_id": "solana_agave_github",
            "event_type": "github_commit",
            "symbols": ["SOLUSDT"],
        },
    )
    firedancer_event = NewsEvent.create(
        observed_at=datetime(2026, 6, 24, 13, 0, tzinfo=timezone.utc),
        source_type=SourceType.GITHUB_RELEASE,
        source_name="Firedancer GitHub",
        source_url="https://example.test/firedancer",
        raw_text="mainnet release",
        assets=["SOL"],
        raw_payload={"tag": "v1"},
        metadata={
            "source_id": "firedancer_github",
            "event_type": "github_release",
            "symbols": ["SOLUSDT"],
        },
    )
    append_events_jsonl(input_path, [agave_event, firedancer_event])

    result = filter_events_command(
        Namespace(
            input=str(input_path),
            output=str(output_path),
            source_id=["firedancer_github"],
            asset=["SOL"],
            symbol=["SOLUSDT"],
            event_type=["github_release"],
            limit=None,
        )
    )

    assert result["matched"] == 1
    assert [event.metadata["source_id"] for event in iter_events_jsonl(output_path)] == ["firedancer_github"]
