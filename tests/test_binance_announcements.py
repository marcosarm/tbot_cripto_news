from datetime import datetime, timezone

from tbot_cripto_news.binance_announcements import (
    article_code_from_url,
    cms_body_to_text,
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
