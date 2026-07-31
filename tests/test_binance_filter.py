from datetime import datetime, timezone

from tbot_cripto_news.binance_filter import (
    build_binance_event_filter_report,
    classify_binance_event_quality,
    extract_binance_symbol_event_times,
)
from tbot_cripto_news.events import NewsEvent, SourceType
from tbot_cripto_news.storage import iter_events_jsonl, write_events_jsonl


def _binance_event(
    raw_text: str,
    *,
    assets: list[str] | None = None,
    event_type: str = "binance_listing",
    published_at: datetime | None = None,
    event_time: datetime | None = None,
) -> NewsEvent:
    event_timestamp = datetime(2026, 7, 3, 6, 45, tzinfo=timezone.utc)
    return NewsEvent.create(
        observed_at=datetime(2026, 7, 8, 12, 0, tzinfo=timezone.utc),
        source_type=SourceType.EXCHANGE_ANNOUNCEMENT,
        source_name="Binance Announcements",
        source_url="https://www.binance.com/en/support/announcement/detail/example",
        raw_text=raw_text,
        assets=assets or [],
        raw_payload={"title": raw_text},
        published_at=published_at or event_timestamp,
        event_time=event_time or event_timestamp,
        tags=["binance"],
        metadata={
            "collector": "binance_announcements",
            "source_id": "binance_announcements",
            "event_type": event_type,
        },
    )


def test_classify_keeps_crypto_futures_and_sets_usable_symbols() -> None:
    event = _binance_event(
        (
            "Binance Futures Will Launch USD-Margined DATAIPUSDT and DATAIPUSDC "
            "Perpetual Contracts. Underlying Asset DATAIP (Data Network)."
        ),
        assets=["DATAIP"],
        event_type="binance_futures_listing",
    )

    row, kept_event = classify_binance_event_quality(event, quote_assets=("USDT", "USDC"))

    assert row["filter_status"] == "kept"
    assert row["usable_symbols"] == "DATAIPUSDT|DATAIPUSDC"
    assert kept_event is not None
    assert kept_event.metadata["symbols"] == ["DATAIPUSDT", "DATAIPUSDC"]
    assert kept_event.metadata["binance_filter_status"] == "kept"


def test_classify_keeps_single_character_numeric_base_asset() -> None:
    event = _binance_event(
        (
            "Binance Futures Will Launch USD-Margined 4USDT Perpetual Contract. "
            "Launch Time 2025-10-08 11:30 (UTC). Underlying Asset 4 (4). "
            "4 is a memecoin on BNB Chain."
        ),
        assets=[],
        event_type="binance_futures_listing",
    )

    row, kept_event = classify_binance_event_quality(event, quote_assets=("USDT", "USDC"))

    assert row["filter_status"] == "kept"
    assert row["usable_symbols"] == "4USDT"
    assert kept_event is not None
    assert kept_event.metadata["symbols"] == ["4USDT"]


def test_classify_extracts_symbol_specific_futures_launch_times() -> None:
    event = _binance_event(
        (
            "Binance Futures Will Launch USD-Margined ZESTUSDT and BTWUSDT Perpetual Contracts. "
            "2026-06-04 14:00 (UTC): https://www.binance.com/futures/ZESTUSDT "
            "ZESTUSDT Perpetual Contract with up to 10x leverage "
            "2026-06-04 14:15 (UTC): https://www.binance.com/futures/BTWUSDT "
            "BTWUSDT Perpetual Contract with up to 10x leverage"
        ),
        assets=["BTW", "ZEST"],
        event_type="binance_futures_listing",
        published_at=datetime(2026, 6, 4, 12, 44, tzinfo=timezone.utc),
        event_time=datetime(2026, 6, 4, 14, 0, tzinfo=timezone.utc),
    )

    row, kept_event = classify_binance_event_quality(event, quote_assets=("USDT", "USDC"))

    assert row["filter_status"] == "kept"
    assert kept_event is not None
    assert kept_event.metadata["symbols"] == ["ZESTUSDT", "BTWUSDT"]
    assert kept_event.metadata["symbol_event_times"] == {
        "BTWUSDT": "2026-06-04T14:15:00+00:00",
        "ZESTUSDT": "2026-06-04T14:00:00+00:00",
    }


def test_classify_keeps_generic_multiple_futures_title_and_extracts_launch_section_symbols() -> None:
    event = _binance_event(
        (
            "Binance Futures Will Launch USD-Margined Multiple Perpetual Contracts With up to 25x Leverage "
            "This is a general announcement. "
            "2025-03-05 10:00 (UTC): https://www.binance.com/futures/KAITOUSDC "
            "KAITOUSDC Perpetual Contract with up to 25x leverage "
            "2025-03-05 10:15 (UTC): https://www.binance.com/futures/IPUSDC "
            "IPUSDC Perpetual Contract with up to 25x leverage "
            "2025-03-06 10:00 (UTC): https://www.binance.com/futures/TRUMPUSDC "
            "TRUMPUSDC Perpetual Contract with up to 25x leverage "
            "2025-03-06 10:15 (UTC): https://www.binance.com/futures/ADAUSDC "
            "ADAUSDC Perpetual Contract with up to 25x leverage "
            "2025-03-07 10:00 (UTC): https://www.binance.com/futures/PNUTUSDC "
            "PNUTUSDC Perpetual Contract with up to 25x leverage "
            "2025-03-07 10:15 (UTC): https://www.binance.com/futures/HBARUSDC "
            "HBARUSDC Perpetual Contract with up to 25x leverage "
            "More details on the aforementioned perpetual contracts. "
            "Users can use BTC as margin when trading the contracts."
        ),
        assets=["ADA", "HBAR", "IP", "KAITO", "PNUT", "TRUMP"],
        event_type="binance_futures_listing",
        published_at=datetime(2025, 2, 28, 8, 0, tzinfo=timezone.utc),
        event_time=datetime(2025, 3, 5, 10, 0, tzinfo=timezone.utc),
    )

    row, kept_event = classify_binance_event_quality(event, quote_assets=("USDT", "USDC"))

    assert row["filter_status"] == "kept"
    assert row["usable_symbols"] == "KAITOUSDC|IPUSDC|TRUMPUSDC|ADAUSDC|PNUTUSDC|HBARUSDC"
    assert kept_event is not None
    assert kept_event.metadata["symbols"] == [
        "KAITOUSDC",
        "IPUSDC",
        "TRUMPUSDC",
        "ADAUSDC",
        "PNUTUSDC",
        "HBARUSDC",
    ]
    assert kept_event.metadata["symbol_event_times"] == {
        "ADAUSDC": "2025-03-06T10:15:00+00:00",
        "HBARUSDC": "2025-03-07T10:15:00+00:00",
        "IPUSDC": "2025-03-05T10:15:00+00:00",
        "KAITOUSDC": "2025-03-05T10:00:00+00:00",
        "PNUTUSDC": "2025-03-07T10:00:00+00:00",
        "TRUMPUSDC": "2025-03-06T10:00:00+00:00",
    }


def test_extract_binance_symbol_event_times_from_launch_lines() -> None:
    times = extract_binance_symbol_event_times(
        (
            "2026-06-04 14:00 (UTC): https://www.binance.com/futures/ZESTUSDT ZESTUSDT Perpetual Contract "
            "2026-06-04 14:15 (UTC): https://www.binance.com/futures/BTWUSDT BTWUSDT Perpetual Contract"
        ),
        symbols=("ZESTUSDT", "BTWUSDT"),
    )

    assert times == {
        "BTWUSDT": datetime(2026, 6, 4, 14, 15, tzinfo=timezone.utc),
        "ZESTUSDT": datetime(2026, 6, 4, 14, 0, tzinfo=timezone.utc),
    }


def test_classify_rejects_tradfi_futures() -> None:
    event = _binance_event(
        (
            "Binance Futures Will Launch Multiple USD-Margined TradFi Perpetual Contracts. "
            "Underlying Equity/Index includes TXNUSDT, NYSE common stock and ETF references."
        ),
        assets=["TXN"],
        event_type="binance_futures_listing",
    )

    row, kept_event = classify_binance_event_quality(event)

    assert kept_event is None
    assert row["filter_status"] == "rejected"
    assert row["filter_reason"] == "tradfi_or_stock_underlying"


def test_classify_keeps_crypto_project_with_tradfi_in_project_description() -> None:
    event = _binance_event(
        (
            "Binance Futures Will Launch USD-Margined CCUSDT Perpetual Contract Pre-Market Trading. "
            "This is a general announcement. "
            "Underlying Asset Canton Network (CC). Canton Network is a layer 1 smart contract "
            "blockchain with configurable privacy for RWA and TradFi institutions."
        ),
        assets=["CC"],
        event_type="binance_futures_listing",
    )

    row, kept_event = classify_binance_event_quality(event)

    assert row["filter_status"] == "kept"
    assert row["usable_symbols"] == "CCUSDT"
    assert kept_event is not None


def test_classify_rejects_commodity_futures() -> None:
    event = _binance_event(
        (
            "Binance Futures Will Launch USD-Margined CLUSDT, BZUSDT and NATGASUSDT "
            "Perpetual Contracts. Underlying Asset WTI crude oil, Brent crude oil and natural gas. "
            "Natural gas is quoted per MMBtu."
        ),
        assets=["BZ", "CL", "NATGAS", "WTI"],
        event_type="binance_futures_listing",
    )

    row, kept_event = classify_binance_event_quality(event)

    assert kept_event is None
    assert row["filter_status"] == "rejected"
    assert row["filter_reason"] == "commodity_or_macro_underlying"


def test_classify_rejects_copper_denomination_contract() -> None:
    event = _binance_event(
        (
            "Binance Futures Will Launch USD-Margined COPPERUSDT Perpetual Contract. "
            "Underlying Asset Copper (COPPER). COPPERUSDT Perpetual Contract is the trading "
            "symbol for copper priced in US dollars, representing 1 pound of copper."
        ),
        assets=["COPPER"],
        event_type="binance_futures_listing",
    )

    row, kept_event = classify_binance_event_quality(event)

    assert kept_event is None
    assert row["filter_status"] == "rejected"
    assert row["filter_reason"] == "commodity_or_macro_underlying"
    assert row["filter_detail"] == "copper priced in us dollars"


def test_classify_rejects_silver_denomination_contract() -> None:
    event = _binance_event(
        (
            "Binance Futures Will Launch USD-Margined XAGUSDT Perpetual Contract. "
            "Underlying Asset Silver (XAG). XAGUSDT Perpetual Contract is the trading "
            "symbol for silver priced in US dollars, representing 1 troy ounce of silver."
        ),
        assets=["XAG"],
        event_type="binance_futures_listing",
    )

    row, kept_event = classify_binance_event_quality(event)

    assert kept_event is None
    assert row["filter_status"] == "rejected"
    assert row["filter_reason"] == "commodity_or_macro_underlying"
    assert row["filter_detail"] == "underlying asset silver"


def test_classify_rejects_stock_trading_article_even_with_crypto_like_assets() -> None:
    event = _binance_event(
        (
            "Binance Adds ANTA, QNT and STRC on Binance Stock Trading. "
            "Services are provided by Alpaca Securities and include Fully Paid Securities Lending."
        ),
        assets=["ANTA", "QNT", "STRC"],
        event_type="binance_listing",
    )

    row, kept_event = classify_binance_event_quality(event)

    assert kept_event is None
    assert row["filter_reason"] == "tradfi_or_stock_underlying"


def test_classify_rejects_retrospective_listing_time() -> None:
    event = _binance_event(
        "Binance HODLer Airdrops Page Is Now Available for OpenLedger (OPG) Listing.",
        assets=["KYC", "OPG"],
        event_type="binance_listing",
        published_at=datetime(2026, 6, 30, 5, 0, tzinfo=timezone.utc),
        event_time=datetime(2026, 6, 22, 0, 0, tzinfo=timezone.utc),
    )

    row, kept_event = classify_binance_event_quality(event)

    assert kept_event is None
    assert row["filter_reason"] == "retrospective_event_time"


def test_classify_rejects_margin_new_pairs() -> None:
    event = _binance_event(
        "Binance Margin Will Add New Pairs - 2026-06-30. New Cross Margin pairs include RE/USD1 and XPL/USD1.",
        event_type="binance_listing",
    )

    row, kept_event = classify_binance_event_quality(event)

    assert kept_event is None
    assert row["filter_reason"] == "margin_or_operational"


def test_classify_keeps_futures_pre_market_when_margin_trading_only_appears_in_body() -> None:
    event = _binance_event(
        (
            "Binance Futures Will Launch USD-Margined EDGEUSDT Perpetual Contract Pre-Market Trading (2026-03-19) "
            "This is a general Binance Exchange Notice. EDGEUSDT Launch Time 2026-03-19 14:00 (UTC). "
            "Underlying Asset EDGE. Margin trading parameters may be adjusted based on market conditions."
        ),
        assets=["EDGE"],
        event_type="binance_futures_listing",
        published_at=datetime(2026, 3, 19, 13, 29, tzinfo=timezone.utc),
        event_time=datetime(2026, 3, 19, 14, 0, tzinfo=timezone.utc),
    )

    row, kept_event = classify_binance_event_quality(event)

    assert row["filter_status"] == "kept"
    assert row["usable_symbols"] == "EDGEUSDT"
    assert kept_event is not None
    assert kept_event.metadata["symbols"] == ["EDGEUSDT"]


def test_classify_rejects_airdrop_campaign_with_incidental_symbols() -> None:
    event = _binance_event(
        (
            "Update to the USD1 Airdrop Campaign (2026-07-03). Campaign Period: "
            "2026-07-03 00:00 (UTC). Eligible users share WLFI rewards. "
            "Example links mention BTCUSDT and countries such as Finland."
        ),
        assets=["KYC", "USD1", "WLFI"],
        event_type="binance_listing",
    )

    row, kept_event = classify_binance_event_quality(event)

    assert kept_event is None
    assert row["filter_reason"] == "promotional_or_airdrop_campaign"


def test_classify_rejects_promotion_with_futures_links_but_not_listing_title() -> None:
    event = _binance_event(
        (
            "India Exclusive: Celebrate 9 Years of Binance, with $1M in Tether Gold Rewards. "
            "Task 3 asks users to trade BTCUSDT on Binance Futures."
        ),
        assets=["XAUT"],
        event_type="binance_futures_listing",
    )

    row, kept_event = classify_binance_event_quality(event)

    assert kept_event is None
    assert row["filter_reason"] == "promotional_or_airdrop_campaign"


def test_build_binance_event_filter_report_writes_outputs(tmp_path) -> None:
    input_path = tmp_path / "binance.jsonl"
    events_output = tmp_path / "filtered.jsonl"
    audit_output = tmp_path / "audit.csv"
    report_output = tmp_path / "report.md"
    kept = _binance_event("Binance Will List ABC (ABC). Trading will open for ABC/USDT and ABC/USDC.", assets=["ABC"])
    rejected = _binance_event(
        "Binance Futures Will Launch TradFi Perpetual Contracts for Nasdaq common stock TXNUSDT.",
        assets=["TXN"],
        event_type="binance_futures_listing",
    )
    write_events_jsonl(input_path, [kept, rejected])

    result = build_binance_event_filter_report(
        input_path=input_path,
        events_output_path=events_output,
        audit_output_path=audit_output,
        report_output_path=report_output,
        event_types={"binance_listing", "binance_futures_listing"},
        quote_assets=("USDT", "USDC"),
    )

    filtered_events = list(iter_events_jsonl(events_output))
    assert result["scanned_events"] == 2
    assert result["kept_events"] == 1
    assert result["rejection_reasons"] == {"tradfi_or_stock_underlying": 1}
    assert filtered_events[0].metadata["symbols"] == ["ABCUSDT", "ABCUSDC"]
    assert "tradfi_or_stock_underlying" in audit_output.read_text(encoding="utf-8")
    assert "Binance Announcement Filter" in report_output.read_text(encoding="utf-8")
