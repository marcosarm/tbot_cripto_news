from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .btengine_adapter import build_entry_exit_plan, execute_plan
from .events import DirectionHint, NewsEvent, SourceType, stable_json_hash


POC_EVENT_ID = "poc_binance_xrpusdc_zero_fee_20250812"
POC_SOURCE_URL = "https://www.binance.com/en/support/announcement/detail/62a6eb8ae962461abea07b371ee51b9d"


def build_xrpusdc_poc_event() -> NewsEvent:
    raw_payload = {
        "poc_event_id": POC_EVENT_ID,
        "source": "Binance official announcements",
        "source_url": POC_SOURCE_URL,
        "title": "Binance Futures XRP/USDC zero-fee promotion context",
        "note": (
            "Seeded POC event for validating the news-to-btengine process on a smaller "
            "locally-covered crypto pair. Replace with harvested historical announcement "
            "payload once backfill is implemented."
        ),
        "symbol": "XRPUSDC",
        "event_time": "2025-08-12T00:00:00+00:00",
    }
    return NewsEvent.create(
        observed_at=datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc),
        source_type=SourceType.EXCHANGE_ANNOUNCEMENT,
        source_name="Binance Announcements",
        source_url=POC_SOURCE_URL,
        raw_text=(
            "POC: Binance Futures XRP/USDC zero-fee promotion context. "
            "Use XRPUSDC as a smaller locally-covered crypto pair to validate "
            "news event -> btengine entry/exit backtest plumbing."
        ),
        assets=["XRP"],
        raw_payload=raw_payload,
        published_at=datetime(2025, 8, 5, 0, 0, tzinfo=timezone.utc),
        event_time=datetime(2025, 8, 12, 0, 0, tzinfo=timezone.utc),
        direction_hint=DirectionHint.VOLATILITY,
        tags=["binance", "poc", "zero-fee", "futures", "xrpusdc"],
        metadata={
            "source_id": "poc_binance_xrpusdc_zero_fee",
            "poc": True,
            "poc_event_id": POC_EVENT_ID,
            "symbol": "XRPUSDC",
            "quote_asset": "USDC",
            "source_quality": "manual_seed_official_context",
            "replacement_required": "Use harvested raw Binance announcement payload for formal research dataset.",
        },
    )


def _read_csv_rows(path: str | Path) -> list[dict[str, str]]:
    target = Path(path)
    if not target.exists():
        return []
    with target.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _float_or_none(value: str | None) -> float | None:
    if value in (None, ""):
        return None
    return float(value)


def summarize_fills(fills: list[dict[str, str]]) -> dict[str, Any]:
    fees = sum(float(row.get("fee_usdt") or 0.0) for row in fills)
    if len(fills) < 2:
        return {
            "fills": len(fills),
            "fees_usdt": fees,
            "gross_pnl_usdt": None,
            "net_pnl_usdt": None,
            "entry_price": _float_or_none(fills[0].get("price")) if fills else None,
            "exit_price": None,
        }
    entry = fills[0]
    exit_fill = fills[-1]
    qty = float(entry["qty"])
    entry_price = float(entry["price"])
    exit_price = float(exit_fill["price"])
    if entry["side"] == "buy":
        gross = (exit_price - entry_price) * qty
    else:
        gross = (entry_price - exit_price) * qty
    return {
        "fills": len(fills),
        "fees_usdt": fees,
        "gross_pnl_usdt": gross,
        "net_pnl_usdt": gross - fees,
        "entry_price": entry_price,
        "exit_price": exit_price,
    }


def run_xrpusdc_poc(
    *,
    output_dir: str | Path = "runs/poc_xrpusdc_news_btengine",
    btengine_root: str | Path = r"C:\4mti\projetos\btengine",
    dotenv: str | Path = r"C:\4mti\projetos\btengine\.env",
    execute: bool = True,
    timeout_s: int = 300,
) -> dict[str, Any]:
    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)
    event = build_xrpusdc_poc_event()
    event_path = target / "poc_event.json"
    event_path.write_text(json.dumps(event.to_dict(), ensure_ascii=True, sort_keys=True, indent=2) + "\n", encoding="utf-8")

    plan = build_entry_exit_plan(
        event,
        btengine_root=btengine_root,
        dotenv=dotenv,
        output_dir=target,
        exchange="binance_spot",
        asset_symbol_map={"XRP": "XRPUSDC"},
        quote_asset="USDC",
        qty=10.0,
        pre_event_s=0,
        hold_s=900,
        include_taker_flow=False,
        include_book_depth=False,
        include_ticker=False,
        include_open_interest=False,
        include_liquidations=False,
        strict_book=True,
        max_events=200000,
    )
    if plan is None:
        raise RuntimeError("POC event did not produce a btengine plan")

    plan_path = target / "poc_btengine_plan.json"
    plan_path.write_text(json.dumps(plan.to_dict(), ensure_ascii=True, sort_keys=True, indent=2) + "\n", encoding="utf-8")

    execution_manifest = execute_plan(plan, timeout_s=timeout_s) if execute else None
    fills = _read_csv_rows(plan.fills_csv)
    fill_summary = summarize_fills(fills)
    summary = {
        "schema_version": 1,
        "poc_id": "xrpusdc_news_btengine_entry_exit_v1",
        "status": "executed" if execute else "planned",
        "event_path": str(event_path),
        "plan_path": str(plan_path),
        "btengine_manifest_path": plan.manifest_json if execute else None,
        "symbol": plan.symbol,
        "event_time": plan.event_time.isoformat(),
        "direction": plan.direction,
        "hold_s": plan.hold_s,
        "qty": plan.qty,
        "returncode": execution_manifest.get("returncode") if execution_manifest else None,
        "fills_csv": plan.fills_csv,
        "equity_csv": plan.equity_csv,
        "fill_summary": fill_summary,
        "formal_research_ready": False,
        "formal_research_blockers": [
            "POC uses a manually seeded official-context event; replace with harvested raw announcement payload.",
            "POC tests plumbing and btengine execution only; it is not profitability certification.",
        ],
    }
    summary["summary_hash"] = stable_json_hash({k: v for k, v in summary.items() if k != "summary_hash"})
    summary_path = target / "summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=True, sort_keys=True, indent=2) + "\n", encoding="utf-8")

    report = [
        "# XRPUSDC News-to-btengine POC",
        "",
        f"- Symbol: `{summary['symbol']}`",
        f"- Event time: `{summary['event_time']}`",
        "- Event source mode: `manual_seed_official_context`",
        f"- Direction: `{summary['direction']}`",
        f"- Fills: `{fill_summary['fills']}`",
        f"- Entry price: `{fill_summary['entry_price']}`",
        f"- Exit price: `{fill_summary['exit_price']}`",
        f"- Gross PnL USDT: `{fill_summary['gross_pnl_usdt']}`",
        f"- Fees USDT: `{fill_summary['fees_usdt']}`",
        f"- Net PnL USDT: `{fill_summary['net_pnl_usdt']}`",
        "",
        "## Caveats",
        "",
        "- This validates the process plumbing only.",
        "- The seeded event must be replaced by harvested raw Binance announcement history before formal research use.",
        "- Do not use this POC result as model validation or promotion evidence.",
        "- The run uses local `btengine` historical trades/orderbook for `XRPUSDC`.",
        "",
    ]
    report_path = target / "report.md"
    report_path.write_text("\n".join(report), encoding="utf-8")
    return {**summary, "summary_path": str(summary_path), "report_path": str(report_path)}
