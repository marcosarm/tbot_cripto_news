from datetime import datetime, timezone

from tbot_cripto_news.poc import build_xrpusdc_poc_event, summarize_fills


def test_build_xrpusdc_poc_event() -> None:
    event = build_xrpusdc_poc_event()

    assert event.assets == ("XRP",)
    assert event.event_time == datetime(2025, 8, 12, tzinfo=timezone.utc)
    assert event.metadata["symbol"] == "XRPUSDC"
    assert event.metadata["poc"] is True


def test_summarize_fills() -> None:
    summary = summarize_fills(
        [
            {"side": "buy", "qty": "10", "price": "3.1298", "fee_usdt": "0.015649"},
            {"side": "sell", "qty": "10", "price": "3.1416", "fee_usdt": "0.015708"},
        ]
    )

    assert summary["fills"] == 2
    assert round(summary["gross_pnl_usdt"], 6) == 0.118
    assert round(summary["net_pnl_usdt"], 6) == 0.086643
