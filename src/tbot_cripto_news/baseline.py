from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .events import DirectionHint, NewsEvent, SourceType, stable_json_hash, utc_now
from .storage import append_events_jsonl


def parse_utc_datetime(value: str) -> datetime:
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        raise ValueError(f"datetime must include timezone: {value!r}")
    return parsed.astimezone(timezone.utc)


def build_control_times(
    *,
    start: datetime,
    end: datetime,
    every_s: int,
    exclude_times: list[datetime] | None = None,
    exclude_radius_s: int = 0,
    include_hours: set[int] | None = None,
    limit: int | None = None,
) -> list[datetime]:
    if every_s <= 0:
        raise ValueError("every_s must be positive")
    if include_hours is not None and any(hour < 0 or hour > 23 for hour in include_hours):
        raise ValueError("include_hours must contain UTC hours from 0 to 23")
    start_utc = start.astimezone(timezone.utc)
    end_utc = end.astimezone(timezone.utc)
    if end_utc < start_utc:
        raise ValueError("end must be greater than or equal to start")
    excluded = [value.astimezone(timezone.utc) for value in (exclude_times or [])]

    times: list[datetime] = []
    current = start_utc
    step = timedelta(seconds=every_s)
    while current <= end_utc:
        if (include_hours is None or current.hour in include_hours) and not _is_excluded(
            current,
            excluded=excluded,
            exclude_radius_s=exclude_radius_s,
        ):
            times.append(current)
            if limit is not None and len(times) >= limit:
                break
        current += step
    return times


def build_local_control_times(
    *,
    window_times: list[datetime],
    window_radius_s: int,
    every_s: int,
    exclude_times: list[datetime] | None = None,
    exclude_radius_s: int = 0,
    limit: int | None = None,
) -> list[datetime]:
    if not window_times:
        raise ValueError("at least one window time is required")
    if window_radius_s < 0:
        raise ValueError("window_radius_s must be non-negative")
    if every_s <= 0:
        raise ValueError("every_s must be positive")

    centers = [value.astimezone(timezone.utc) for value in window_times]
    radius = timedelta(seconds=window_radius_s)
    start = min(centers) - radius
    end = max(centers) + radius
    first_epoch_s = int(start.timestamp())
    aligned_epoch_s = ((first_epoch_s + every_s - 1) // every_s) * every_s
    candidates = build_control_times(
        start=datetime.fromtimestamp(aligned_epoch_s, tz=timezone.utc),
        end=end,
        every_s=every_s,
        exclude_times=exclude_times,
        exclude_radius_s=exclude_radius_s,
    )
    local_times = [
        value
        for value in candidates
        if any(abs(value - center) <= radius for center in centers)
    ]
    return local_times[:limit] if limit is not None else local_times


def _is_excluded(value: datetime, *, excluded: list[datetime], exclude_radius_s: int) -> bool:
    if not excluded:
        return False
    radius = timedelta(seconds=max(0, exclude_radius_s))
    return any(abs(value - item) <= radius for item in excluded)


def build_baseline_events(
    *,
    asset: str,
    symbol: str,
    event_times: list[datetime],
    observed_at: datetime | None = None,
    baseline_id: str = "baseline",
    source_name: str = "Synthetic Baseline",
    direction_hint: DirectionHint = DirectionHint.NEUTRAL,
) -> list[NewsEvent]:
    observed = (observed_at or utc_now()).astimezone(timezone.utc)
    events: list[NewsEvent] = []
    for index, event_time in enumerate(event_times, start=1):
        event_time_utc = event_time.astimezone(timezone.utc)
        payload = {
            "baseline_id": baseline_id,
            "index": index,
            "asset": asset.upper(),
            "symbol": symbol.upper(),
            "event_time": event_time_utc.isoformat(),
            "method": "deterministic_control_time",
        }
        events.append(
            NewsEvent.create(
                observed_at=observed,
                source_type=SourceType.UNKNOWN,
                source_name=source_name,
                source_url=None,
                author_handle="synthetic_baseline",
                published_at=event_time_utc,
                event_time=event_time_utc,
                raw_text=f"Synthetic baseline control time for {symbol.upper()} at {event_time_utc.isoformat()}",
                assets=[asset.upper()],
                raw_payload=payload,
                direction_hint=direction_hint,
                tags=["baseline", "control", "synthetic"],
                metadata={
                    "source_id": f"baseline_{baseline_id}",
                    "baseline": True,
                    "baseline_id": baseline_id,
                    "baseline_index": index,
                    "symbol": symbol.upper(),
                    "control_time": event_time_utc.isoformat(),
                },
            )
        )
    return events


def write_baseline_events(
    output_path: str | Path,
    *,
    asset: str,
    symbol: str,
    event_times: list[datetime],
    baseline_id: str = "baseline",
    observed_at: datetime | None = None,
) -> dict[str, Any]:
    events = build_baseline_events(
        asset=asset,
        symbol=symbol,
        event_times=event_times,
        baseline_id=baseline_id,
        observed_at=observed_at,
    )
    target = Path(output_path)
    if target.exists():
        target.unlink()
    written = append_events_jsonl(target, events)
    summary = {
        "schema_version": 1,
        "output_path": str(target),
        "baseline_id": baseline_id,
        "asset": asset.upper(),
        "symbol": symbol.upper(),
        "events": written,
        "event_time_min": min(event_times).astimezone(timezone.utc).isoformat() if event_times else None,
        "event_time_max": max(event_times).astimezone(timezone.utc).isoformat() if event_times else None,
        "event_ids": [event.event_id for event in events],
    }
    summary["summary_hash"] = stable_json_hash({k: v for k, v in summary.items() if k != "summary_hash"})
    return summary


def compare_event_to_baseline(
    *,
    event_summary_path: str | Path,
    baseline_summary_path: str | Path,
    symbol: str,
    hold_s: int,
    direction: str = "long",
    entry_delay_s: int = 0,
    output_path: str | Path | None = None,
) -> dict[str, Any]:
    event_summary = _load_summary(event_summary_path)
    baseline_summary = _load_summary(baseline_summary_path)
    event_runs = _matching_runs(
        event_summary,
        symbol=symbol,
        hold_s=hold_s,
        direction=direction,
        entry_delay_s=entry_delay_s,
    )
    baseline_runs = _matching_runs(
        baseline_summary,
        symbol=symbol,
        hold_s=hold_s,
        direction=direction,
        entry_delay_s=entry_delay_s,
    )
    ignored_baseline_runs = _matching_runs(
        baseline_summary,
        symbol=symbol,
        hold_s=hold_s,
        direction=direction,
        entry_delay_s=entry_delay_s,
        require_net_pnl=False,
    )
    ignored_baseline_runs = [
        row for row in ignored_baseline_runs if row.get("fill_summary", {}).get("net_pnl_usdt") is None
    ]
    if not event_runs:
        raise ValueError(
            f"no event runs found for {symbol} hold_s={hold_s} direction={direction} entry_delay_s={entry_delay_s}"
        )
    if not baseline_runs:
        raise ValueError(
            f"no baseline runs found for {symbol} hold_s={hold_s} direction={direction} entry_delay_s={entry_delay_s}"
        )

    event_run = event_runs[0]
    event_net = float(event_run["fill_summary"]["net_pnl_usdt"])
    baseline_nets = [float(row["fill_summary"]["net_pnl_usdt"]) for row in baseline_runs]
    baseline_bps = [float(row["fill_summary"]["net_bps"]) for row in baseline_runs]
    sorted_nets = sorted(baseline_nets)
    better_or_equal = sum(1 for value in baseline_nets if event_net >= value)
    comparison = {
        "schema_version": 1,
        "event_summary_path": str(event_summary_path),
        "baseline_summary_path": str(baseline_summary_path),
        "symbol": symbol.upper(),
        "direction": direction,
        "entry_delay_s": entry_delay_s,
        "hold_s": hold_s,
        "event_run": {
            "event_time": event_run.get("event_time"),
            "net_pnl_usdt": event_net,
            "net_bps": event_run["fill_summary"].get("net_bps"),
            "manifest_path": event_run.get("manifest_path"),
        },
        "baseline": {
            "runs": len(baseline_runs),
            "ignored_runs_without_net_pnl": len(ignored_baseline_runs),
            "net_pnl_usdt_min": min(baseline_nets),
            "net_pnl_usdt_max": max(baseline_nets),
            "net_pnl_usdt_mean": sum(baseline_nets) / len(baseline_nets),
            "net_pnl_usdt_median": _median(sorted_nets),
            "net_bps_mean": sum(baseline_bps) / len(baseline_bps),
            "profitable_runs": sum(1 for value in baseline_nets if value > 0),
            "loss_runs": sum(1 for value in baseline_nets if value < 0),
        },
        "event_vs_baseline": {
            "net_pnl_usdt_minus_mean": event_net - (sum(baseline_nets) / len(baseline_nets)),
            "rank_1_is_best": 1 + sum(1 for value in baseline_nets if value > event_net),
            "percentile_including_equal": better_or_equal / len(baseline_nets),
            "beats_all_baselines": event_net > max(baseline_nets),
        },
        "formal_research_ready": False,
        "formal_research_blockers": [
            "Baseline sample is deterministic and small; expand before judging edge.",
            "Only one official event has been compared.",
            "Cross-pair and short-side comparisons are still required.",
        ],
    }
    comparison["comparison_hash"] = stable_json_hash({k: v for k, v in comparison.items() if k != "comparison_hash"})
    if output_path:
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(comparison, ensure_ascii=True, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return comparison


def build_cross_pair_comparison(
    *,
    comparison_paths: list[str | Path],
    event_summary_paths: list[str | Path] | None = None,
    output_path: str | Path | None = None,
    report_path: str | Path | None = None,
) -> dict[str, Any]:
    rows = [_row_from_comparison(Path(path)) for path in comparison_paths]
    compared_symbols = {row["symbol"] for row in rows}
    for path in event_summary_paths or []:
        rows.extend(_rows_from_event_summary_without_comparison(Path(path), compared_symbols=compared_symbols))
    rows.sort(key=lambda row: (row["symbol"], row["status"]))
    ready_rows = [row for row in rows if row["status"] == "compared"]
    summary = {
        "schema_version": 1,
        "rows": rows,
        "totals": {
            "symbols": len({row["symbol"] for row in rows}),
            "compared": len(ready_rows),
            "event_no_fills": sum(1 for row in rows if row["status"] == "event_no_fills"),
            "beats_all_baselines": sum(1 for row in ready_rows if row.get("beats_all_baselines") is True),
        },
        "formal_research_ready": False,
        "formal_research_blockers": [
            "Cross-pair sample is still one official event only.",
            "Some affected pairs produced no event fills in the local replay.",
            "Short-side, offset, and larger baseline tests are still required.",
        ],
    }
    summary["summary_hash"] = stable_json_hash({k: v for k, v in summary.items() if k != "summary_hash"})
    if output_path:
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(summary, ensure_ascii=True, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    if report_path:
        target = Path(report_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(render_cross_pair_report(summary), encoding="utf-8")
    return summary


def build_direction_comparison(
    *,
    comparison_paths: list[str | Path],
    output_path: str | Path | None = None,
    report_path: str | Path | None = None,
) -> dict[str, Any]:
    rows = [_direction_row_from_comparison(Path(path)) for path in comparison_paths]
    rows.sort(key=lambda row: (row["symbol"], -float(row["percentile_including_equal"])))
    best_row = max(rows, key=lambda row: float(row["percentile_including_equal"]), default=None)
    summary = {
        "schema_version": 1,
        "rows": rows,
        "best_direction": best_row,
        "totals": {
            "comparisons": len(rows),
            "beats_all_baselines": sum(1 for row in rows if row.get("beats_all_baselines") is True),
        },
        "formal_research_ready": False,
        "formal_research_blockers": [
            "Direction comparison is still based on one official event.",
            "Baseline sample is small and deterministic.",
            "Larger same-week baselines and additional events are required before promotion.",
        ],
    }
    summary["summary_hash"] = stable_json_hash({k: v for k, v in summary.items() if k != "summary_hash"})
    if output_path:
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(summary, ensure_ascii=True, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    if report_path:
        target = Path(report_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(render_direction_report(summary), encoding="utf-8")
    return summary


def _direction_row_from_comparison(path: Path) -> dict[str, Any]:
    comparison = _load_summary(path)
    event_run = comparison["event_run"]
    baseline = comparison["baseline"]
    event_vs_baseline = comparison["event_vs_baseline"]
    return {
        "symbol": comparison["symbol"],
        "direction": comparison["direction"],
        "entry_delay_s": comparison.get("entry_delay_s", 0),
        "hold_s": comparison["hold_s"],
        "event_net_pnl_usdt": event_run["net_pnl_usdt"],
        "event_net_bps": event_run["net_bps"],
        "baseline_runs": baseline["runs"],
        "baseline_net_pnl_usdt_mean": baseline["net_pnl_usdt_mean"],
        "baseline_net_pnl_usdt_max": baseline["net_pnl_usdt_max"],
        "net_pnl_usdt_minus_mean": event_vs_baseline["net_pnl_usdt_minus_mean"],
        "rank_1_is_best": event_vs_baseline["rank_1_is_best"],
        "percentile_including_equal": event_vs_baseline["percentile_including_equal"],
        "beats_all_baselines": event_vs_baseline["beats_all_baselines"],
        "comparison_path": str(path),
    }


def render_direction_report(summary: dict[str, Any]) -> str:
    best = summary.get("best_direction")
    lines = [
        "# Direction Baseline Comparison",
        "",
        f"- Comparisons: `{summary['totals']['comparisons']}`",
        f"- Beat all baselines: `{summary['totals']['beats_all_baselines']}`",
        f"- Best direction: `{best['direction'] if best else None}`",
        f"- Formal research ready: `{summary['formal_research_ready']}`",
        "",
        "## Rows",
        "",
        "| Symbol | Direction | Delay s | Event Net USDT | Event bps | Baseline Runs | Baseline Mean USDT | Delta vs Mean | Rank | Percentile | Beats All |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for row in summary["rows"]:
        lines.append(
            f"| {row['symbol']} | {row['direction']} | {row.get('entry_delay_s') or 0} | "
            f"{_format_optional(row.get('event_net_pnl_usdt'))} | "
            f"{_format_optional(row.get('event_net_bps'), digits=4)} | {row.get('baseline_runs')} | "
            f"{_format_optional(row.get('baseline_net_pnl_usdt_mean'))} | "
            f"{_format_optional(row.get('net_pnl_usdt_minus_mean'))} | "
            f"{row.get('rank_1_is_best') or ''} | "
            f"{_format_optional(row.get('percentile_including_equal'), digits=4)} | "
            f"{row.get('beats_all_baselines')} |"
        )
    lines.extend(["", "## Formal Research Blockers", ""])
    lines.extend(f"- {blocker}" for blocker in summary["formal_research_blockers"])
    return "\n".join(lines) + "\n"


def _row_from_comparison(path: Path) -> dict[str, Any]:
    comparison = _load_summary(path)
    event_run = comparison["event_run"]
    baseline = comparison["baseline"]
    event_vs_baseline = comparison["event_vs_baseline"]
    return {
        "status": "compared",
        "symbol": comparison["symbol"],
        "direction": comparison["direction"],
        "entry_delay_s": comparison.get("entry_delay_s", 0),
        "hold_s": comparison["hold_s"],
        "event_net_pnl_usdt": event_run["net_pnl_usdt"],
        "event_net_bps": event_run["net_bps"],
        "baseline_runs": baseline["runs"],
        "baseline_ignored_runs_without_net_pnl": baseline.get("ignored_runs_without_net_pnl", 0),
        "baseline_net_pnl_usdt_mean": baseline["net_pnl_usdt_mean"],
        "baseline_net_pnl_usdt_max": baseline["net_pnl_usdt_max"],
        "rank_1_is_best": event_vs_baseline["rank_1_is_best"],
        "percentile_including_equal": event_vs_baseline["percentile_including_equal"],
        "beats_all_baselines": event_vs_baseline["beats_all_baselines"],
        "comparison_path": str(path),
        "event_summary_path": comparison["event_summary_path"],
        "baseline_summary_path": comparison["baseline_summary_path"],
    }


def _rows_from_event_summary_without_comparison(
    path: Path,
    *,
    compared_symbols: set[str],
) -> list[dict[str, Any]]:
    summary = _load_summary(path)
    rows = []
    for run in summary.get("runs", []):
        symbol = str(run.get("symbol", "")).upper()
        if not symbol or symbol in compared_symbols:
            continue
        fill_summary = run.get("fill_summary", {})
        rows.append(
            {
                "status": "event_no_fills" if fill_summary.get("net_pnl_usdt") is None else "event_not_compared",
                "symbol": symbol,
                "direction": run.get("direction"),
                "hold_s": run.get("hold_s"),
                "event_net_pnl_usdt": fill_summary.get("net_pnl_usdt"),
                "event_net_bps": fill_summary.get("net_bps"),
                "baseline_runs": 0,
                "baseline_ignored_runs_without_net_pnl": 0,
                "baseline_net_pnl_usdt_mean": None,
                "baseline_net_pnl_usdt_max": None,
                "rank_1_is_best": None,
                "percentile_including_equal": None,
                "beats_all_baselines": None,
                "comparison_path": None,
                "event_summary_path": str(path),
                "baseline_summary_path": None,
            }
        )
    return rows


def render_cross_pair_report(summary: dict[str, Any]) -> str:
    lines = [
        "# Cross-Pair Event Baseline Comparison",
        "",
        f"- Symbols: `{summary['totals']['symbols']}`",
        f"- Compared: `{summary['totals']['compared']}`",
        f"- Event no fills: `{summary['totals']['event_no_fills']}`",
        f"- Beat all baselines: `{summary['totals']['beats_all_baselines']}`",
        f"- Formal research ready: `{summary['formal_research_ready']}`",
        "",
        "## Rows",
        "",
        "| Symbol | Status | Delay s | Event Net USDT | Event bps | Baseline Runs | Baseline Mean USDT | Baseline Max USDT | Rank | Beats All |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for row in summary["rows"]:
        lines.append(
            f"| {row['symbol']} | {row['status']} | {row.get('entry_delay_s') or 0} | "
            f"{_format_optional(row.get('event_net_pnl_usdt'))} | "
            f"{_format_optional(row.get('event_net_bps'), digits=4)} | {row.get('baseline_runs')} | "
            f"{_format_optional(row.get('baseline_net_pnl_usdt_mean'))} | "
            f"{_format_optional(row.get('baseline_net_pnl_usdt_max'))} | "
            f"{row.get('rank_1_is_best') or ''} | {row.get('beats_all_baselines')} |"
        )
    lines.extend(["", "## Formal Research Blockers", ""])
    lines.extend(f"- {blocker}" for blocker in summary["formal_research_blockers"])
    return "\n".join(lines) + "\n"


def _format_optional(value: Any, *, digits: int = 6) -> str:
    if value is None:
        return ""
    return f"{float(value):.{digits}f}"


def _load_summary(path: str | Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _matching_runs(
    summary: dict[str, Any],
    *,
    symbol: str,
    hold_s: int,
    direction: str,
    entry_delay_s: int = 0,
    require_net_pnl: bool = True,
) -> list[dict[str, Any]]:
    target_symbol = symbol.upper()
    return [
        row
        for row in summary.get("runs", [])
        if str(row.get("symbol", "")).upper() == target_symbol
        and int(row.get("hold_s") or 0) == int(hold_s)
        and str(row.get("direction", "")).lower() == direction.lower()
        and int(row.get("entry_delay_s") or 0) == int(entry_delay_s)
        and (not require_net_pnl or row.get("fill_summary", {}).get("net_pnl_usdt") is not None)
    ]


def _median(sorted_values: list[float]) -> float:
    if not sorted_values:
        raise ValueError("cannot compute median of empty list")
    mid = len(sorted_values) // 2
    if len(sorted_values) % 2:
        return sorted_values[mid]
    return (sorted_values[mid - 1] + sorted_values[mid]) / 2.0
