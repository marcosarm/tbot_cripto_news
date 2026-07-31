from __future__ import annotations

import csv
import json
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .events import DirectionHint, NewsEvent, stable_json_hash, utc_now
from .storage import iter_events_jsonl


DEFAULT_BTENGINE_ROOT = Path(r"C:\4mti\projetos\btengine")
DEFAULT_BTENGINE_DOTENV = DEFAULT_BTENGINE_ROOT / ".env"


def asset_to_binance_symbol(asset: str, *, quote_asset: str = "USDT") -> str:
    token = asset.strip().upper()
    quote = quote_asset.strip().upper()
    if token.endswith(("USDT", "USDC")):
        return token
    return f"{token}{quote}"


def asset_to_binance_usdt_symbol(asset: str) -> str:
    return asset_to_binance_symbol(asset, quote_asset="USDT")


def _symbol_from_event_metadata(event: NewsEvent, asset: str) -> str | None:
    asset_upper = asset.strip().upper()
    candidates: list[Any] = []
    metadata_symbol = event.metadata.get("symbol")
    if metadata_symbol:
        candidates.append(metadata_symbol)
    metadata_symbols = event.metadata.get("symbols")
    if isinstance(metadata_symbols, list):
        candidates.extend(metadata_symbols)

    for candidate in candidates:
        symbol = str(candidate).strip().upper()
        if symbol.startswith(asset_upper) and symbol.endswith(("USDT", "USDC")):
            return symbol
    return None


def direction_from_event(event: NewsEvent, *, default: str = "long") -> str:
    if event.direction_hint == DirectionHint.BEARISH:
        return "short"
    if event.direction_hint in {DirectionHint.BULLISH, DirectionHint.VOLATILITY}:
        return "long"
    return default


def _utc_ms(value: datetime) -> int:
    return int(value.astimezone(timezone.utc).timestamp() * 1000)


def _safe_slug(value: str) -> str:
    return "".join(ch.lower() if ch.isalnum() else "_" for ch in value).strip("_")[:80] or "event"


@dataclass(frozen=True, slots=True)
class BtengineBacktestPlan:
    event_id: str
    source_id: str
    exchange: str
    symbol: str
    asset: str
    direction: str
    day: str
    hours: str
    event_time: datetime
    backtest_start: datetime
    entry_delay_s: int
    enter_offset_s: int
    hold_s: int
    qty: float
    command: tuple[str, ...]
    fills_csv: str
    equity_csv: str
    manifest_json: str
    raw_text: str
    source_url: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "source_id": self.source_id,
            "exchange": self.exchange,
            "symbol": self.symbol,
            "asset": self.asset,
            "direction": self.direction,
            "day": self.day,
            "hours": self.hours,
            "event_time": self.event_time.isoformat(),
            "backtest_start": self.backtest_start.isoformat(),
            "entry_delay_s": self.entry_delay_s,
            "enter_offset_s": self.enter_offset_s,
            "hold_s": self.hold_s,
            "qty": self.qty,
            "command": list(self.command),
            "fills_csv": self.fills_csv,
            "equity_csv": self.equity_csv,
            "manifest_json": self.manifest_json,
            "raw_text": self.raw_text,
            "source_url": self.source_url,
        }


def build_entry_exit_plan(
    event: NewsEvent,
    *,
    btengine_root: str | Path = DEFAULT_BTENGINE_ROOT,
    dotenv: str | Path = DEFAULT_BTENGINE_DOTENV,
    output_dir: str | Path,
    exchange: str = "binance_futures",
    asset: str | None = None,
    asset_symbol_map: dict[str, str] | None = None,
    quote_asset: str = "USDT",
    default_direction: str = "long",
    direction_override: str | None = None,
    qty: float = 0.001,
    pre_event_s: int = 300,
    entry_delay_s: int = 0,
    hold_s: int = 900,
    include_taker_flow: bool = True,
    include_book_depth: bool = True,
    include_ticker: bool = True,
    include_open_interest: bool = False,
    include_liquidations: bool = False,
    strict_book: bool = True,
    max_events: int = 0,
) -> BtengineBacktestPlan | None:
    if event.event_time is None or not event.assets:
        return None
    if entry_delay_s < 0:
        raise ValueError("entry_delay_s must be non-negative")

    asset = asset or event.assets[0]
    symbol = (
        (asset_symbol_map or {}).get(asset)
        or _symbol_from_event_metadata(event, asset)
        or asset_to_binance_symbol(asset, quote_asset=quote_asset)
    )
    event_time = event.event_time.astimezone(timezone.utc)
    backtest_start = event_time - timedelta(seconds=pre_event_s)
    if backtest_start.date() != event_time.date():
        backtest_start = datetime(event_time.year, event_time.month, event_time.day, tzinfo=timezone.utc)
    end_time = event_time + timedelta(seconds=entry_delay_s + hold_s + 60)
    end_hour = max(backtest_start.hour, min(23, end_time.hour))
    hours = f"{backtest_start.hour}-{end_hour}"
    window_start = datetime(
        event_time.year,
        event_time.month,
        event_time.day,
        backtest_start.hour,
        tzinfo=timezone.utc,
    )
    enter_offset_s = max(0, int((event_time - window_start).total_seconds())) + int(entry_delay_s)
    direction = direction_override or direction_from_event(event, default=default_direction)

    source_id = str(event.metadata.get("source_id") or event.source_name)
    delay_part = f"_delay{entry_delay_s}s" if entry_delay_s else ""
    run_slug = _safe_slug(
        f"{event_time:%Y%m%d_%H%M%S}_{exchange}_{symbol}_{direction}{delay_part}_{hold_s}s_{event.event_id[:10]}"
    )
    run_dir = (Path(output_dir) / run_slug).resolve()
    fills_csv = run_dir / "fills.csv"
    equity_csv = run_dir / "equity.csv"
    manifest_json = run_dir / "btengine_backtest_manifest.json"

    command = [
        sys.executable,
        str(Path(btengine_root) / "scripts" / "run_backtest_entry_exit.py"),
        "--dotenv",
        str(dotenv),
        "--exchange",
        exchange,
        "--day",
        event_time.date().isoformat(),
        "--symbol",
        symbol,
        "--hours",
        hours,
        "--direction",
        direction,
        "--qty",
        str(qty),
        "--entry-order-type",
        "market",
        "--exit-order-type",
        "market",
        "--enter-offset-s",
        str(enter_offset_s),
        "--hold-s",
        str(hold_s),
        "--cycles",
        "1",
        "--skip-missing",
        "--out-fills-csv",
        str(fills_csv),
        "--out-equity-csv",
        str(equity_csv),
    ]
    if include_ticker:
        command.append("--include-ticker")
    if include_taker_flow:
        command.append("--include-taker-flow")
    if include_book_depth:
        command.append("--include-book-depth")
    if include_open_interest:
        command.append("--include-open-interest")
    if include_liquidations:
        command.append("--include-liquidations")
    if strict_book:
        command.append("--strict-book")
    if max_events > 0:
        command.extend(["--max-events", str(max_events)])

    return BtengineBacktestPlan(
        event_id=event.event_id,
        source_id=source_id,
        exchange=exchange,
        symbol=symbol,
        asset=asset,
        direction=direction,
        day=event_time.date().isoformat(),
        hours=hours,
        event_time=event_time,
        backtest_start=backtest_start,
        entry_delay_s=int(entry_delay_s),
        enter_offset_s=enter_offset_s,
        hold_s=hold_s,
        qty=float(qty),
        command=tuple(command),
        fills_csv=str(fills_csv),
        equity_csv=str(equity_csv),
        manifest_json=str(manifest_json),
        raw_text=event.raw_text,
        source_url=event.source_url,
    )


def build_entry_exit_plans_from_events(
    events: list[NewsEvent],
    *,
    symbols: set[str] | None = None,
    source_ids: set[str] | None = None,
    limit: int | None = None,
    **plan_kwargs: Any,
) -> list[BtengineBacktestPlan]:
    plans: list[BtengineBacktestPlan] = []
    for event in events:
        source_id = str(event.metadata.get("source_id") or event.source_name)
        if source_ids and source_id not in source_ids:
            continue
        for asset in event.assets:
            plan = build_entry_exit_plan(event, asset=asset, **plan_kwargs)
            if plan is None:
                continue
            if symbols and plan.symbol not in symbols:
                continue
            plans.append(plan)
            if limit is not None and len(plans) >= limit:
                return plans
    return plans


def load_btengine_candidate_events(path: str | Path) -> list[NewsEvent]:
    return [event for event in iter_events_jsonl(path) if event.event_time is not None and event.assets]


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


def _int_or_none(value: str | None) -> int | None:
    if value in (None, ""):
        return None
    return int(value)


def summarize_fills(fills: list[dict[str, str]]) -> dict[str, Any]:
    fees = sum(float(row.get("fee_usdt") or 0.0) for row in fills)
    if len(fills) < 2:
        return {
            "fills": len(fills),
            "fees_usdt": fees,
            "gross_pnl_usdt": None,
            "net_pnl_usdt": None,
            "net_bps": None,
            "entry_time_ms": _int_or_none(fills[0].get("event_time_ms")) if fills else None,
            "exit_time_ms": None,
            "entry_side": fills[0].get("side") if fills else None,
            "exit_side": None,
            "qty": _float_or_none(fills[0].get("qty")) if fills else None,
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
    notional = abs(entry_price * qty)
    net = gross - fees
    return {
        "fills": len(fills),
        "fees_usdt": fees,
        "gross_pnl_usdt": gross,
        "net_pnl_usdt": net,
        "net_bps": (net / notional * 10000.0) if notional else None,
        "entry_time_ms": _int_or_none(entry.get("event_time_ms")),
        "exit_time_ms": _int_or_none(exit_fill.get("event_time_ms")),
        "entry_side": entry.get("side"),
        "exit_side": exit_fill.get("side"),
        "qty": qty,
        "entry_price": entry_price,
        "exit_price": exit_price,
    }


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def build_btengine_runs_summary(
    runs_dir: str | Path,
    *,
    manifest_glob: str = "*/btengine_backtest_manifest.json",
    summary_path: str | Path | None = None,
    report_path: str | Path | None = None,
    generated_at: datetime | None = None,
) -> dict[str, Any]:
    root = Path(runs_dir)
    generated = (generated_at or utc_now()).astimezone(timezone.utc)
    run_rows: list[dict[str, Any]] = []
    for manifest_path in sorted(root.glob(manifest_glob)):
        manifest = _load_json(manifest_path)
        plan = dict(manifest.get("plan") or {})
        fills_path = Path(plan.get("fills_csv") or manifest_path.parent / "fills.csv")
        fills = _read_csv_rows(fills_path)
        fill_summary = summarize_fills(fills)
        run_rows.append(
            {
                "run_dir": str(manifest_path.parent),
                "manifest_path": str(manifest_path),
                "manifest_hash": manifest.get("manifest_hash"),
                "returncode": manifest.get("returncode"),
                "fills_count": manifest.get("fills_count"),
                "equity_points": manifest.get("equity_points"),
                "event_id": plan.get("event_id"),
                "source_id": plan.get("source_id"),
                "source_url": plan.get("source_url"),
                "exchange": plan.get("exchange"),
                "symbol": plan.get("symbol"),
                "asset": plan.get("asset"),
                "direction": plan.get("direction"),
                "event_time": plan.get("event_time"),
                "day": plan.get("day"),
                "hours": plan.get("hours"),
                "entry_delay_s": plan.get("entry_delay_s", 0),
                "enter_offset_s": plan.get("enter_offset_s"),
                "hold_s": plan.get("hold_s"),
                "qty": plan.get("qty"),
                "fills_csv": str(fills_path),
                "equity_csv": plan.get("equity_csv"),
                "fill_summary": fill_summary,
            }
        )

    run_rows.sort(
        key=lambda row: (
            str(row.get("event_time") or ""),
            str(row.get("exchange") or ""),
            str(row.get("symbol") or ""),
            int(row.get("hold_s") or 0),
            int(row.get("entry_delay_s") or 0),
            str(row.get("run_dir") or ""),
        )
    )
    executed = len(run_rows)
    failed = sum(1 for row in run_rows if int(row.get("returncode") if row.get("returncode") is not None else 1) != 0)
    net_values = [
        float(row["fill_summary"]["net_pnl_usdt"])
        for row in run_rows
        if row["fill_summary"].get("net_pnl_usdt") is not None
    ]
    best_run = max(run_rows, key=lambda row: row["fill_summary"].get("net_pnl_usdt") or float("-inf"), default=None)
    worst_run = min(run_rows, key=lambda row: row["fill_summary"].get("net_pnl_usdt") or float("inf"), default=None)
    summary = {
        "schema_version": 1,
        "generated_at": generated.isoformat(),
        "runs_dir": str(root),
        "manifest_glob": manifest_glob,
        "runs": run_rows,
        "totals": {
            "executed": executed,
            "failed": failed,
            "succeeded": executed - failed,
            "net_pnl_usdt_sum": sum(net_values),
            "profitable_runs": sum(1 for value in net_values if value > 0),
            "loss_runs": sum(1 for value in net_values if value < 0),
        },
        "best_run": _compact_run_for_summary(best_run),
        "worst_run": _compact_run_for_summary(worst_run),
        "formal_research_ready": False,
        "formal_research_blockers": [
            "Single-event POC matrix only; no random-time baseline yet.",
            "No cross-pair replication yet across the other affected pairs.",
            "No short-side or pre-event offset matrix has been consolidated yet.",
        ],
    }
    summary["summary_hash"] = stable_json_hash({k: v for k, v in summary.items() if k != "summary_hash"})

    if summary_path:
        target = Path(summary_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(summary, ensure_ascii=True, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    if report_path:
        target = Path(report_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(render_btengine_runs_report(summary), encoding="utf-8")
    return summary


def _compact_run_for_summary(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    fill_summary = row["fill_summary"]
    return {
        "run_dir": row.get("run_dir"),
        "manifest_path": row.get("manifest_path"),
        "exchange": row.get("exchange"),
        "symbol": row.get("symbol"),
        "direction": row.get("direction"),
        "event_time": row.get("event_time"),
        "entry_delay_s": row.get("entry_delay_s"),
        "hold_s": row.get("hold_s"),
        "entry_price": fill_summary.get("entry_price"),
        "exit_price": fill_summary.get("exit_price"),
        "net_pnl_usdt": fill_summary.get("net_pnl_usdt"),
        "net_bps": fill_summary.get("net_bps"),
    }


def _format_float(value: Any, digits: int = 6) -> str:
    if value is None:
        return ""
    return f"{float(value):.{digits}f}"


def render_btengine_runs_report(summary: dict[str, Any]) -> str:
    lines = [
        "# btengine News Backtest Summary",
        "",
        f"- Runs directory: `{summary['runs_dir']}`",
        f"- Generated at: `{summary['generated_at']}`",
        f"- Executed runs: `{summary['totals']['executed']}`",
        f"- Failed runs: `{summary['totals']['failed']}`",
        f"- Net PnL sum USDT: `{_format_float(summary['totals']['net_pnl_usdt_sum'])}`",
        f"- Formal research ready: `{summary['formal_research_ready']}`",
        "",
        "## Runs",
        "",
        "| Exchange | Symbol | Direction | Event Time | Delay s | Hold s | Entry | Exit | Gross USDT | Fees USDT | Net USDT | Net bps | Manifest |",
        "| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for row in summary["runs"]:
        fill_summary = row["fill_summary"]
        manifest_path = Path(row["manifest_path"])
        lines.append(
            f"| {row.get('exchange')} | {row.get('symbol')} | {row.get('direction')} | {row.get('event_time')} | "
            f"{row.get('entry_delay_s') or 0} | {row.get('hold_s')} | {_format_float(fill_summary.get('entry_price'), 8)} | "
            f"{_format_float(fill_summary.get('exit_price'), 8)} | "
            f"{_format_float(fill_summary.get('gross_pnl_usdt'))} | "
            f"{_format_float(fill_summary.get('fees_usdt'))} | "
            f"{_format_float(fill_summary.get('net_pnl_usdt'))} | "
            f"{_format_float(fill_summary.get('net_bps'), 4)} | `{manifest_path}` |"
        )

    lines.extend(
        [
            "",
            "## Interpretation",
            "",
            "- This report consolidates executed `btengine` entry/exit manifests and their `fills.csv` files.",
            "- The current matrix is diagnostic POC evidence only, not model validation or promotion evidence.",
            "- The zero-fee announcement affects a fee/liquidity regime for eligible VIP and liquidity-provider accounts; directional output must be tested against baselines.",
            "",
            "## Formal Research Blockers",
            "",
        ]
    )
    lines.extend(f"- {blocker}" for blocker in summary["formal_research_blockers"])
    return "\n".join(lines) + "\n"


def execute_plan(plan: BtengineBacktestPlan, *, timeout_s: int = 300) -> dict[str, Any]:
    Path(plan.fills_csv).parent.mkdir(parents=True, exist_ok=True)
    started_at = utc_now().astimezone(timezone.utc)
    completed = subprocess.run(
        list(plan.command),
        cwd=str(Path(plan.command[1]).resolve().parents[1]),
        capture_output=True,
        text=True,
        timeout=timeout_s,
    )
    finished_at = utc_now().astimezone(timezone.utc)
    fills = _read_csv_rows(plan.fills_csv)
    equity = _read_csv_rows(plan.equity_csv)
    manifest = {
        "schema_version": 1,
        "plan": plan.to_dict(),
        "started_at": started_at.isoformat(),
        "finished_at": finished_at.isoformat(),
        "returncode": int(completed.returncode),
        "stdout_tail": completed.stdout[-4000:],
        "stderr_tail": completed.stderr[-4000:],
        "fills_count": len(fills),
        "equity_points": len(equity),
        "fills_csv_exists": Path(plan.fills_csv).exists(),
        "equity_csv_exists": Path(plan.equity_csv).exists(),
    }
    manifest["manifest_hash"] = stable_json_hash({k: v for k, v in manifest.items() if k != "manifest_hash"})
    manifest_path = Path(plan.manifest_json)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=True, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return manifest
