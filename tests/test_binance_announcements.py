from datetime import datetime, timezone
from urllib.error import HTTPError

from tbot_cripto_news.binance_announcements import (
    article_code_from_url,
    cms_body_to_text,
    collect_binance_article_list_source,
    classify_binance_announcement,
    extract_binance_article_list_candidate_codes,
    extract_binance_article_list_codes,
    extract_binance_article_list_items,
    parse_binance_article_detail_event,
)
from tbot_cripto_news.events import DirectionHint, SourceType
from tbot_cripto_news.sources import SourceConfig


def _source() -> SourceConfig:
    return SourceConfig(
        source_id="binance_announcements",
        source_name="Binance Announcements",
        source_type=SourceType.EXCHANGE_ANNOUNCEMENT,
        collector="binance_announcements",
        enabled=True,
        homepage_url="https://www.binance.com/en/support/announcement",
        author_handle="binance_announcements",
        tags=("binance", "promotion"),
    )


def test_article_code_from_url() -> None:
    assert (
        article_code_from_url(
            "https://www.binance.com/en/support/announcement/detail/62a6eb8ae962461abea07b371ee51b9d?utm_source=Telegram"
        )
        == "62a6eb8ae962461abea07b371ee51b9d"
    )


def test_cms_body_to_text_walks_binance_article_json() -> None:
    body = {
        "node": "root",
        "child": [
            {"node": "element", "tag": "p", "child": [{"node": "text", "text": "Fellow Binancians,"}]},
            {
                "node": "element",
                "tag": "p",
                "child": [
                    {"node": "text", "text": "Promotion Period: 2025-08-12 00:00 (UTC) - 2025-10-11 23:59 (UTC)"}
                ],
            },
        ],
    }

    text = cms_body_to_text(body)

    assert "Fellow Binancians" in text
    assert "2025-08-12 00:00 (UTC)" in text


def test_parse_zero_fee_article_detail_event() -> None:
    article_code = "62a6eb8ae962461abea07b371ee51b9d"
    payload = {
        "code": "000000",
        "data": {
            "id": 243726,
            "code": article_code,
            "title": (
                "Binance Launches Zero Fee Promotion on BNB/USDC, ADA/USDC, "
                "TRX/USDC and XRP/USDC Trading Pairs"
            ),
            "publishDate": 1754380817834,
            "articleType": 1,
            "firstCatalogId": 93,
            "firstCatalogName": "Latest Activities",
            "body": {
                "node": "root",
                "child": [
                    {
                        "node": "element",
                        "tag": "p",
                        "child": [
                            {
                                "node": "text",
                                "text": (
                                    "Binance is pleased to announce a zero-fee trading promotion for "
                                    "BNB/USDC, ADA/USDC, TRX/USDC and XRP/USDC."
                                ),
                            }
                        ],
                    },
                    {
                        "node": "element",
                        "tag": "p",
                        "child": [
                            {
                                "node": "text",
                                "text": "Promotion Period: 2025-08-12 00:00 (UTC) - 2025-10-11 23:59 (UTC)",
                            }
                        ],
                    },
                ],
            },
        },
    }

    event = parse_binance_article_detail_event(
        payload,
        _source(),
        observed_at=datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc),
    )

    assert event.source_url == f"https://www.binance.com/en/support/announcement/detail/{article_code}"
    assert event.published_at == datetime(2025, 8, 5, 8, 0, 17, 834000, tzinfo=timezone.utc)
    assert event.event_time == datetime(2025, 8, 12, 0, 0, tzinfo=timezone.utc)
    assert event.assets == ("ADA", "BNB", "TRX", "XRP")
    assert event.direction_hint == DirectionHint.VOLATILITY
    assert event.metadata["binance_article_code"] == article_code
    assert event.metadata["event_time_precision"] == "minute"
    assert event.metadata["binance_event_kind"] == "zero_fee_promotion"
    assert event.metadata["event_type"] == "binance_zero_fee_promotion"
    assert "binance_zero_fee_promotion" in event.tags


def test_classify_binance_announcement_kind() -> None:
    assert classify_binance_announcement("Binance Will List ABC (ABC) with Seed Tag Applied") == "listing"
    assert (
        classify_binance_announcement("Binance Futures Will Launch USD-M DEFUSDT Perpetual Contract")
        == "futures_listing"
    )
    assert classify_binance_announcement("Binance Will Delist GHI and Remove Trading Pairs") == "delisting"
    assert classify_binance_announcement("Binance Launchpool Introduces JKL") == "launchpool"
    assert classify_binance_announcement("Binance Simple Earn Launches Locked Products for MNO") == "earn_staking"


def test_extract_binance_article_list_items_walks_catalogs_and_deduplicates_codes() -> None:
    payload = {
        "code": "000000",
        "data": {
            "catalogs": [
                {
                    "catalogId": 48,
                    "catalogName": "New Cryptocurrency Listing",
                    "articles": [
                        {
                            "code": "listing-code-1",
                            "title": "Binance Will List ABC (ABC)",
                            "releaseDate": 1783405806598,
                        }
                    ],
                    "catalogs": [
                        {
                            "catalogId": 161,
                            "catalogName": "Futures",
                            "articles": [
                                {
                                    "code": "futures-code-1",
                                    "title": "Binance Futures Will Launch USD-M DEFUSDT Perpetual Contract",
                                },
                                {
                                    "code": "listing-code-1",
                                    "title": "Duplicate code from another catalog",
                                },
                            ],
                        }
                    ],
                }
            ]
        },
    }

    items = extract_binance_article_list_items(payload)

    assert [item["code"] for item in items] == ["listing-code-1", "futures-code-1", "listing-code-1"]
    assert items[0]["catalogId"] == 48
    assert items[1]["catalogName"] == "Futures"
    assert extract_binance_article_list_codes(payload) == ["listing-code-1", "futures-code-1"]
    assert extract_binance_article_list_candidate_codes(
        payload,
        event_types={"binance_futures_listing"},
    ) == ["futures-code-1"]


def test_collect_binance_article_list_source_fetches_unique_detail_events(monkeypatch) -> None:
    observed_at = datetime(2026, 7, 8, 12, 0, tzinfo=timezone.utc)
    list_calls = []
    detail_calls = []
    sleeps = []

    def fake_list_fetcher(*, page_no: int = 1, page_size: int = 50, timeout_seconds: float = 20.0):
        list_calls.append({"page_no": page_no, "page_size": page_size, "timeout_seconds": timeout_seconds})
        return {
            "code": "000000",
            "data": {
                "catalogs": [
                    {
                        "catalogId": 48,
                        "catalogName": "New Cryptocurrency Listing",
                        "articles": [
                            {"code": "listing-code-1", "title": "Binance Will List ABC (ABC)"},
                            {"code": "listing-code-1", "title": "Duplicate"},
                            {
                                "code": "futures-code-1",
                                "title": "Binance Futures Will Launch USD-M DEFUSDT Perpetual Contract",
                            },
                        ],
                    }
                ]
            },
        }

    def fake_detail_fetcher(article_code: str, *, timeout_seconds: float = 20.0):
        detail_calls.append({"article_code": article_code, "timeout_seconds": timeout_seconds})
        title = (
            "Binance Will List ABC (ABC)"
            if article_code == "listing-code-1"
            else "Binance Futures Will Launch USD-M DEFUSDT Perpetual Contract"
        )
        return {
            "code": "000000",
            "data": {
                "code": article_code,
                "title": title,
                "publishDate": 1783405806598,
                "body": {"node": "root", "child": []},
            },
        }

    monkeypatch.setattr("tbot_cripto_news.binance_announcements.time.sleep", lambda seconds: sleeps.append(seconds))

    events = collect_binance_article_list_source(
        _source(),
        observed_at=observed_at,
        limit=4,
        page_size=25,
        max_pages=2,
        timeout_seconds=7.5,
        request_delay_seconds=0.25,
        list_fetcher=fake_list_fetcher,
        detail_fetcher=fake_detail_fetcher,
    )

    assert [event.metadata["binance_article_code"] for event in events] == [
        "listing-code-1",
        "futures-code-1",
    ]
    assert [event.metadata["event_type"] for event in events] == ["binance_listing", "binance_futures_listing"]
    assert list_calls == [
        {"page_no": 1, "page_size": 25, "timeout_seconds": 7.5},
        {"page_no": 2, "page_size": 25, "timeout_seconds": 7.5},
    ]
    assert detail_calls == [
        {"article_code": "listing-code-1", "timeout_seconds": 7.5},
        {"article_code": "futures-code-1", "timeout_seconds": 7.5},
    ]
    assert sleeps == [0.25, 0.25]


def test_collect_binance_article_list_source_retries_transient_detail_errors(monkeypatch) -> None:
    observed_at = datetime(2026, 7, 8, 12, 0, tzinfo=timezone.utc)
    detail_calls = []
    sleeps = []

    def fake_list_fetcher(*, page_no: int = 1, page_size: int = 50, timeout_seconds: float = 20.0):
        return {
            "code": "000000",
            "data": {
                "catalogs": [
                    {
                        "catalogId": 48,
                        "catalogName": "New Cryptocurrency Listing",
                        "articles": [{"code": "futures-code-1", "title": "Futures"}],
                    }
                ]
            },
        }

    def fake_detail_fetcher(article_code: str, *, timeout_seconds: float = 20.0):
        detail_calls.append({"article_code": article_code, "timeout_seconds": timeout_seconds})
        if len(detail_calls) == 1:
            raise HTTPError("https://example.test", 429, "Too Many Requests", hdrs=None, fp=None)
        return {
            "code": "000000",
            "data": {
                "code": article_code,
                "title": "Binance Futures Will Launch USD-M DEFUSDT Perpetual Contract",
                "publishDate": 1783405806598,
                "body": {"node": "root", "child": []},
            },
        }

    monkeypatch.setattr("tbot_cripto_news.binance_announcements.time.sleep", lambda seconds: sleeps.append(seconds))

    events = collect_binance_article_list_source(
        _source(),
        observed_at=observed_at,
        page_size=25,
        max_pages=1,
        timeout_seconds=7.5,
        request_delay_seconds=0.25,
        detail_retries=1,
        list_fetcher=fake_list_fetcher,
        detail_fetcher=fake_detail_fetcher,
    )

    assert [event.metadata["event_type"] for event in events] == ["binance_futures_listing"]
    assert detail_calls == [
        {"article_code": "futures-code-1", "timeout_seconds": 7.5},
        {"article_code": "futures-code-1", "timeout_seconds": 7.5},
    ]
    assert sleeps == [0.25]


def test_collect_binance_article_list_source_retries_transient_list_errors(monkeypatch) -> None:
    observed_at = datetime(2026, 7, 8, 12, 0, tzinfo=timezone.utc)
    list_calls = []
    sleeps = []

    def fake_list_fetcher(*, page_no: int = 1, page_size: int = 50, timeout_seconds: float = 20.0):
        list_calls.append({"page_no": page_no, "page_size": page_size, "timeout_seconds": timeout_seconds})
        if len(list_calls) == 1:
            raise HTTPError("https://example.test", 429, "Too Many Requests", hdrs=None, fp=None)
        return {
            "code": "000000",
            "data": {
                "catalogs": [
                    {
                        "catalogId": 48,
                        "catalogName": "New Cryptocurrency Listing",
                        "articles": [{"code": "futures-code-1", "title": "Futures"}],
                    }
                ]
            },
        }

    def fake_detail_fetcher(article_code: str, *, timeout_seconds: float = 20.0):
        return {
            "code": "000000",
            "data": {
                "code": article_code,
                "title": "Binance Futures Will Launch USD-M DEFUSDT Perpetual Contract",
                "publishDate": 1783405806598,
                "body": {"node": "root", "child": []},
            },
        }

    monkeypatch.setattr("tbot_cripto_news.binance_announcements.time.sleep", lambda seconds: sleeps.append(seconds))

    events = collect_binance_article_list_source(
        _source(),
        observed_at=observed_at,
        page_size=25,
        max_pages=1,
        timeout_seconds=7.5,
        request_delay_seconds=0.25,
        detail_retries=1,
        list_fetcher=fake_list_fetcher,
        detail_fetcher=fake_detail_fetcher,
    )

    assert [event.metadata["event_type"] for event in events] == ["binance_futures_listing"]
    assert list_calls == [
        {"page_no": 1, "page_size": 25, "timeout_seconds": 7.5},
        {"page_no": 1, "page_size": 25, "timeout_seconds": 7.5},
    ]
    assert sleeps == [0.25]


def test_collect_binance_article_list_source_prefilters_titles_before_detail_fetch() -> None:
    observed_at = datetime(2026, 7, 8, 12, 0, tzinfo=timezone.utc)
    detail_calls = []

    def fake_list_fetcher(*, page_no: int = 1, page_size: int = 50, timeout_seconds: float = 20.0):
        return {
            "code": "000000",
            "data": {
                "catalogs": [
                    {
                        "catalogId": 48,
                        "catalogName": "New Cryptocurrency Listing",
                        "articles": [
                            {"code": "earn-code-1", "title": "Binance Simple Earn Launches Locked Products"},
                            {
                                "code": "futures-code-1",
                                "title": "Binance Futures Will Launch USD-M DEFUSDT Perpetual Contract",
                            },
                        ],
                    }
                ]
            },
        }

    def fake_detail_fetcher(article_code: str, *, timeout_seconds: float = 20.0):
        detail_calls.append(article_code)
        return {
            "code": "000000",
            "data": {
                "code": article_code,
                "title": "Binance Futures Will Launch USD-M DEFUSDT Perpetual Contract",
                "publishDate": 1783405806598,
                "body": {"node": "root", "child": []},
            },
        }

    events = collect_binance_article_list_source(
        _source(),
        observed_at=observed_at,
        page_size=25,
        max_pages=1,
        title_event_types={"binance_futures_listing"},
        list_fetcher=fake_list_fetcher,
        detail_fetcher=fake_detail_fetcher,
    )

    assert [event.metadata["binance_article_code"] for event in events] == ["futures-code-1"]
    assert detail_calls == ["futures-code-1"]


def test_collect_binance_article_list_source_can_skip_detail_errors() -> None:
    observed_at = datetime(2026, 7, 8, 12, 0, tzinfo=timezone.utc)
    detail_errors = []

    def fake_list_fetcher(*, page_no: int = 1, page_size: int = 50, timeout_seconds: float = 20.0):
        return {
            "code": "000000",
            "data": {
                "catalogs": [
                    {
                        "catalogId": 48,
                        "catalogName": "New Cryptocurrency Listing",
                        "articles": [
                            {
                                "code": "futures-code-1",
                                "title": "Binance Futures Will Launch USD-M ABCUSDT Perpetual Contract",
                            },
                            {
                                "code": "futures-code-2",
                                "title": "Binance Futures Will Launch USD-M DEFUSDT Perpetual Contract",
                            },
                        ],
                    }
                ]
            },
        }

    def fake_detail_fetcher(article_code: str, *, timeout_seconds: float = 20.0):
        if article_code == "futures-code-1":
            raise HTTPError("https://example.test", 429, "Too Many Requests", hdrs=None, fp=None)
        return {
            "code": "000000",
            "data": {
                "code": article_code,
                "title": "Binance Futures Will Launch USD-M DEFUSDT Perpetual Contract",
                "publishDate": 1783405806598,
                "body": {"node": "root", "child": []},
            },
        }

    events = collect_binance_article_list_source(
        _source(),
        observed_at=observed_at,
        page_size=25,
        max_pages=1,
        title_event_types={"binance_futures_listing"},
        skip_detail_errors=True,
        detail_error_sink=detail_errors,
        list_fetcher=fake_list_fetcher,
        detail_fetcher=fake_detail_fetcher,
    )

    assert [event.metadata["binance_article_code"] for event in events] == ["futures-code-2"]
    assert detail_errors == [
        {
            "article_code": "futures-code-1",
            "error_type": "HTTPError",
            "error": "HTTP Error 429: Too Many Requests",
        }
    ]


def test_collect_binance_article_list_source_limits_detail_candidates_separately_from_events() -> None:
    observed_at = datetime(2026, 7, 8, 12, 0, tzinfo=timezone.utc)
    detail_errors = []
    detail_candidates = []
    detail_attempts = []

    def fake_list_fetcher(*, page_no: int = 1, page_size: int = 50, timeout_seconds: float = 20.0):
        return {
            "code": "000000",
            "data": {
                "catalogs": [
                    {
                        "catalogId": 161,
                        "catalogName": "Futures",
                        "articles": [
                            {
                                "code": "futures-code-1",
                                "title": "Binance Futures Will Launch USD-M ABCUSDT Perpetual Contract",
                            },
                            {
                                "code": "futures-code-2",
                                "title": "Binance Futures Will Launch USD-M DEFUSDT Perpetual Contract",
                            },
                            {
                                "code": "futures-code-3",
                                "title": "Binance Futures Will Launch USD-M GHIUSDT Perpetual Contract",
                            },
                        ],
                    }
                ]
            },
        }

    def fake_detail_fetcher(article_code: str, *, timeout_seconds: float = 20.0):
        if article_code == "futures-code-1":
            raise HTTPError("https://example.test", 429, "Too Many Requests", hdrs=None, fp=None)
        return {
            "code": "000000",
            "data": {
                "code": article_code,
                "title": "Binance Futures Will Launch USD-M DEFUSDT Perpetual Contract",
                "publishDate": 1783405806598,
                "body": {"node": "root", "child": []},
            },
        }

    events = collect_binance_article_list_source(
        _source(),
        observed_at=observed_at,
        limit=1,
        max_detail_candidates=3,
        page_size=25,
        max_pages=1,
        title_event_types={"binance_futures_listing"},
        skip_detail_errors=True,
        detail_error_sink=detail_errors,
        detail_candidate_sink=detail_candidates,
        detail_attempt_sink=detail_attempts,
        list_fetcher=fake_list_fetcher,
        detail_fetcher=fake_detail_fetcher,
    )

    assert [event.metadata["binance_article_code"] for event in events] == ["futures-code-2"]
    assert detail_candidates == ["futures-code-1", "futures-code-2", "futures-code-3"]
    assert detail_attempts == ["futures-code-1", "futures-code-2"]
    assert detail_errors == [
        {
            "article_code": "futures-code-1",
            "error_type": "HTTPError",
            "error": "HTTP Error 429: Too Many Requests",
        }
    ]


def test_collect_binance_article_list_source_excludes_codes_before_candidate_limit() -> None:
    observed_at = datetime(2026, 7, 8, 12, 0, tzinfo=timezone.utc)
    detail_candidates = []
    excluded_candidates = []
    detail_attempts = []

    def fake_list_fetcher(*, page_no: int = 1, page_size: int = 50, timeout_seconds: float = 20.0):
        return {
            "code": "000000",
            "data": {
                "catalogs": [
                    {
                        "catalogId": 161,
                        "catalogName": "Futures",
                        "articles": [
                            {
                                "code": "old-code-1",
                                "title": "Binance Futures Will Launch USD-M OLDUSDT Perpetual Contract",
                            },
                            {
                                "code": "old-code-2",
                                "title": "Binance Futures Will Launch USD-M PASTUSDT Perpetual Contract",
                            },
                            {
                                "code": "new-code-1",
                                "title": "Binance Futures Will Launch USD-M ABCUSDT Perpetual Contract",
                            },
                            {
                                "code": "new-code-2",
                                "title": "Binance Futures Will Launch USD-M DEFUSDT Perpetual Contract",
                            },
                        ],
                    }
                ]
            },
        }

    def fake_detail_fetcher(article_code: str, *, timeout_seconds: float = 20.0):
        return {
            "code": "000000",
            "data": {
                "code": article_code,
                "title": "Binance Futures Will Launch USD-M DEFUSDT Perpetual Contract",
                "publishDate": 1783405806598,
                "body": {"node": "root", "child": []},
            },
        }

    events = collect_binance_article_list_source(
        _source(),
        observed_at=observed_at,
        max_detail_candidates=2,
        exclude_article_codes={"old-code-1", "old-code-2"},
        page_size=25,
        max_pages=1,
        title_event_types={"binance_futures_listing"},
        detail_candidate_sink=detail_candidates,
        excluded_candidate_sink=excluded_candidates,
        detail_attempt_sink=detail_attempts,
        list_fetcher=fake_list_fetcher,
        detail_fetcher=fake_detail_fetcher,
    )

    assert [event.metadata["binance_article_code"] for event in events] == ["new-code-1", "new-code-2"]
    assert excluded_candidates == ["old-code-1", "old-code-2"]
    assert detail_candidates == ["new-code-1", "new-code-2"]
    assert detail_attempts == ["new-code-1", "new-code-2"]


def test_collect_binance_article_list_source_can_skip_list_errors() -> None:
    observed_at = datetime(2026, 7, 8, 12, 0, tzinfo=timezone.utc)
    list_errors = []
    list_calls = []

    def fake_list_fetcher(*, page_no: int = 1, page_size: int = 50, timeout_seconds: float = 20.0):
        list_calls.append(page_no)
        if page_no == 1:
            raise HTTPError("https://example.test", 429, "Too Many Requests", hdrs=None, fp=None)
        return {
            "code": "000000",
            "data": {
                "catalogs": [
                    {
                        "catalogId": 48,
                        "catalogName": "New Cryptocurrency Listing",
                        "articles": [
                            {
                                "code": "futures-code-2",
                                "title": "Binance Futures Will Launch USD-M DEFUSDT Perpetual Contract",
                            },
                        ],
                    }
                ]
            },
        }

    def fake_detail_fetcher(article_code: str, *, timeout_seconds: float = 20.0):
        return {
            "code": "000000",
            "data": {
                "code": article_code,
                "title": "Binance Futures Will Launch USD-M DEFUSDT Perpetual Contract",
                "publishDate": 1783405806598,
                "body": {"node": "root", "child": []},
            },
        }

    events = collect_binance_article_list_source(
        _source(),
        observed_at=observed_at,
        page_size=25,
        max_pages=2,
        title_event_types={"binance_futures_listing"},
        skip_list_errors=True,
        list_error_sink=list_errors,
        list_fetcher=fake_list_fetcher,
        detail_fetcher=fake_detail_fetcher,
    )

    assert list_calls == [1, 2]
    assert [event.metadata["binance_article_code"] for event in events] == ["futures-code-2"]
    assert list_errors == [
        {
            "page_no": "1",
            "error_type": "HTTPError",
            "error": "HTTP Error 429: Too Many Requests",
        }
    ]
