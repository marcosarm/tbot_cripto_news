from argparse import Namespace
from datetime import datetime, timezone
import json
import pytest

from tbot_cripto_news.btengine_adapter import (
    asset_to_binance_symbol,
    asset_to_binance_usdt_symbol,
    build_btengine_runs_summary,
    build_entry_exit_plan,
    build_entry_exit_plans_from_events,
    direction_from_event,
    summarize_fills,
)
from tbot_cripto_news.cli import build_btengine_backtests_command
from tbot_cripto_news.events import DirectionHint, NewsEvent, SourceType
from tbot_cripto_news.storage import append_events_jsonl


def _event(
    *,
    event_time=datetime(2026, 6, 24, 14, 0, tzinfo=timezone.utc),
    assets=("ABC",),
    direction=DirectionHint.VOLATILITY,
) -> NewsEvent:
    return NewsEvent.create(
        observed_at=datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc),
        source_type=SourceType.EXCHANGE_ANNOUNCEMENT,
        source_name="Binance Announcements",
        source_url="https://www.binance.com/en/support/announcement/detail/abc",
        raw_text="Binance Will List ABC (ABC) at 2026-06-24 14:00 (UTC).",
        assets=list(assets),
        raw_payload={"id": "abc"},
        published_at=datetime(2026, 6, 24, 11, 0, tzinfo=timezone.utc),
        event_time=event_time,
        direction_hint=direction,
        metadata={"source_id": "binance_announcements"},
    )


def test_asset_to_binance_usdt_symbol() -> None:
    assert asset_to_binance_usdt_symbol("abc") == "ABCUSDT"
    assert asset_to_binance_usdt_symbol("ETHUSDT") == "ETHUSDT"
    assert asset_to_binance_symbol("xrp", quote_asset="USDC") == "XRPUSDC"


def test_direction_from_event() -> None:
    assert direction_from_event(_event(direction=DirectionHint.BEARISH)) == "short"
    assert direction_from_event(_event(direction=DirectionHint.VOLATILITY)) == "long"


def test_build_entry_exit_plan_uses_event_time_and_btengine_script(tmp_path) -> None:
    event = _event()
    plan = build_entry_exit_plan(
        event,
        btengine_root=r"C:\btengine",
        dotenv=r"C:\btengine\.env",
        output_dir=tmp_path,
        pre_event_s=300,
        hold_s=900,
    )

    assert plan is not None
    assert plan.symbol == "ABCUSDT"
    assert plan.exchange == "binance_futures"
    assert plan.day == "2026-06-24"
    assert plan.hours == "13-14"
    assert plan.enter_offset_s == 3600
    assert plan.hold_s == 900
    assert "run_backtest_entry_exit.py" in plan.command[1]
    assert str(tmp_path.resolve()) in plan.fills_csv
    assert "--strict-book" in plan.command
    assert "--include-taker-flow" in plan.command


def test_build_entry_exit_plan_accepts_spot_exchange(tmp_path) -> None:
    event = _event(assets=("XRP",))
    plan = build_entry_exit_plan(
        event,
        output_dir=tmp_path,
        exchange="binance_spot",
        quote_asset="USDC",
    )

    assert plan is not None
    assert plan.exchange == "binance_spot"
    assert plan.symbol == "XRPUSDC"
    exchange_index = plan.command.index("--exchange") + 1
    assert plan.command[exchange_index] == "binance_spot"


def test_build_entry_exit_plan_allows_direction_override(tmp_path) -> None:
    event = _event(direction=DirectionHint.VOLATILITY)
    plan = build_entry_exit_plan(
        event,
        output_dir=tmp_path,
        direction_override="short",
    )

    assert plan is not None
    assert plan.direction == "short"
    direction_index = plan.command.index("--direction") + 1
    assert plan.command[direction_index] == "short"


def test_build_entry_exit_plan_applies_entry_delay(tmp_path) -> None:
    event = _event(event_time=datetime(2026, 6, 24, 14, 0, tzinfo=timezone.utc))
    plan = build_entry_exit_plan(
        event,
        output_dir=tmp_path,
        pre_event_s=0,
        entry_delay_s=60,
        hold_s=900,
    )

    assert plan is not None
    assert plan.entry_delay_s == 60
    assert plan.enter_offset_s == 60
    assert "delay60s" in plan.manifest_json
    offset_index = plan.command.index("--enter-offset-s") + 1
    assert plan.command[offset_index] == "60"


def test_build_entry_exit_plan_skips_events_without_event_time(tmp_path) -> None:
    assert build_entry_exit_plan(_event(event_time=None), output_dir=tmp_path) is None


def test_build_entry_exit_plans_filters_symbols(tmp_path) -> None:
    plans = build_entry_exit_plans_from_events(
        [_event(assets=("ABC",)), _event(assets=("XYZ",))],
        output_dir=tmp_path,
        symbols={"XYZUSDT"},
    )

    assert len(plans) == 1
    assert plans[0].symbol == "XYZUSDT"


def test_build_entry_exit_plans_filters_symbol_inside_multi_asset_event(tmp_path) -> None:
    plans = build_entry_exit_plans_from_events(
        [_event(assets=("ADA", "BNB", "TRX", "XRP"))],
        output_dir=tmp_path,
        quote_asset="USDC",
        symbols={"XRPUSDC"},
    )

    assert len(plans) == 1
    assert plans[0].asset == "XRP"
    assert plans[0].symbol == "XRPUSDC"


def test_build_entry_exit_plans_uses_event_metadata_symbol_before_quote_default(tmp_path) -> None:
    event = NewsEvent.create(
        observed_at=datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc),
        source_type=SourceType.UNKNOWN,
        source_name="Synthetic Baseline",
        raw_text="Synthetic baseline control time for XRPUSDC.",
        assets=["XRP"],
        raw_payload={"symbol": "XRPUSDC"},
        published_at=datetime(2025, 7, 15, 0, 0, tzinfo=timezone.utc),
        event_time=datetime(2025, 7, 15, 0, 0, tzinfo=timezone.utc),
        direction_hint=DirectionHint.NEUTRAL,
        metadata={"source_id": "baseline_xrpusdc", "symbol": "XRPUSDC"},
    )

    plans = build_entry_exit_plans_from_events(
        [event],
        output_dir=tmp_path,
        symbols={"XRPUSDC"},
    )

    assert len(plans) == 1
    assert plans[0].asset == "XRP"
    assert plans[0].symbol == "XRPUSDC"


def test_build_btengine_backtests_command_plan_only(tmp_path) -> None:
    events_path = tmp_path / "events.jsonl"
    output_dir = tmp_path / "runs"
    append_events_jsonl(events_path, [_event()])

    result = build_btengine_backtests_command(
        Namespace(
            input=str(events_path),
            btengine_root=r"C:\btengine",
            dotenv=r"C:\btengine\.env",
            output_dir=str(output_dir),
            exchange="binance_futures",
            symbol=None,
            source_id=None,
            limit=None,
            default_direction="long",
            direction_override=None,
            qty=0.001,
            quote_asset="USDT",
            pre_event_s=300,
            entry_delay_s=0,
            hold_s=900,
            max_events=0,
            timeout_s=300,
            include_taker_flow=True,
            include_book_depth=True,
            include_ticker=True,
            include_open_interest=False,
            include_liquidations=False,
            strict_book=True,
            execute=False,
        )
    )

    assert result["candidate_events"] == 1
    assert result["plans"] == 1
    assert result["executed"] == 0
    plans = json.loads((output_dir / "btengine_backtest_plans.json").read_text(encoding="utf-8"))
    assert plans[0]["symbol"] == "ABCUSDT"
    assert plans[0]["exchange"] == "binance_futures"


def test_summarize_fills_computes_long_round_trip_after_fees() -> None:
    summary = summarize_fills(
        [
            {
                "event_time_ms": "1754956800034",
                "symbol": "XRPUSDC",
                "order_id": "entry_0_1",
                "side": "buy",
                "qty": "10.0",
                "price": "3.131",
                "fee_usdt": "0.015655",
                "liquidity": "taker",
            },
            {
                "event_time_ms": "1754957700034",
                "symbol": "XRPUSDC",
                "order_id": "exit_0_2",
                "side": "sell",
                "qty": "10.0",
                "price": "3.1416",
                "fee_usdt": "0.015708",
                "liquidity": "taker",
            },
        ]
    )

    assert summary["fills"] == 2
    assert summary["gross_pnl_usdt"] == pytest.approx(0.106)
    assert summary["net_pnl_usdt"] == pytest.approx(0.074637)
    assert round(summary["net_bps"], 4) == 23.8381


def test_build_btengine_runs_summary_reads_manifests_and_writes_outputs(tmp_path) -> None:
    run_dir = tmp_path / "20250812_000000_binance_spot_xrpusdc_900s_event"
    run_dir.mkdir()
    fills_csv = run_dir / "fills.csv"
    equity_csv = run_dir / "equity.csv"
    manifest_json = run_dir / "btengine_backtest_manifest.json"
    fills_csv.write_text(
        "\n".join(
            [
                "event_time_ms,symbol,order_id,side,qty,price,fee_usdt,liquidity",
                "1754956800034,XRPUSDC,entry_0_1,buy,10.0,3.131,0.015655,taker",
                "1754957700034,XRPUSDC,exit_0_2,sell,10.0,3.1416,0.015708,taker",
                "",
            ]
        ),
        encoding="utf-8",
    )
    equity_csv.write_text("", encoding="utf-8")
    manifest_json.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "returncode": 0,
                "manifest_hash": "abc123",
                "fills_count": 2,
                "equity_points": 0,
                "plan": {
                    "event_id": "event-1",
                    "source_id": "binance_announcements",
                    "source_url": "https://www.binance.com/en/support/announcement/detail/abc",
                    "exchange": "binance_spot",
                    "symbol": "XRPUSDC",
                    "asset": "XRP",
                    "direction": "long",
                    "event_time": "2025-08-12T00:00:00+00:00",
                    "day": "2025-08-12",
                    "hours": "0-0",
                    "enter_offset_s": 0,
                    "hold_s": 900,
                    "qty": 10.0,
                    "fills_csv": str(fills_csv),
                    "equity_csv": str(equity_csv),
                },
            }
        )
        + "\n",
        encoding="utf-8",
    )

    summary_path = tmp_path / "summary.json"
    report_path = tmp_path / "report.md"
    summary = build_btengine_runs_summary(tmp_path, summary_path=summary_path, report_path=report_path)

    assert summary["totals"]["executed"] == 1
    assert summary["totals"]["failed"] == 0
    assert summary["runs"][0]["symbol"] == "XRPUSDC"
    assert summary["runs"][0]["fill_summary"]["net_pnl_usdt"] == pytest.approx(0.074637)
    assert summary["formal_research_ready"] is False
    assert summary_path.exists()
    assert "XRPUSDC" in report_path.read_text(encoding="utf-8")
