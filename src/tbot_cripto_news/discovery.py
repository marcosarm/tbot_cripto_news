from __future__ import annotations

import csv
from bisect import bisect_left
from collections import defaultdict
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .events import NewsEvent
from .market_labels import build_market_reaction_label, load_candles
from .storage import iter_events_jsonl


DISCOVERY_EVENT_COLUMNS = (
    "event_id",
    "symbol",
    "asset",
    "event_type",
    "horizon_seconds",
    "return_bps",
    "abs_return_bps",
    "max_favorable_bps",
    "max_adverse_bps",
    "max_abs_excursion_bps",
    "volume_ratio",
    "benchmark_symbol",
    "benchmark_return_bps",
    "excess_return_bps",
    "abs_excess_return_bps",
    "event_time",
    "published_at",
    "observed_at",
    "source_id",
    "source_type",
    "source_name",
    "direction_hint",
    "assets",
    "tags",
    "source_url",
    "candle_path",
    "research_only",
    "real_trading",
)

PUBLICATION_COHORT_EVENT_COLUMNS = (
    "event_id",
    "event_symbol",
    "symbol",
    "target_market",
    "market_availability",
    "reaction_anchor",
    "anchor_time",
    "asset",
    "event_type",
    "horizon_seconds",
    "return_bps",
    "abs_return_bps",
    "max_favorable_bps",
    "max_adverse_bps",
    "max_abs_excursion_bps",
    "volume_ratio",
    "benchmark_symbol",
    "benchmark_return_bps",
    "excess_return_bps",
    "abs_excess_return_bps",
    "event_time",
    "published_at",
    "observed_at",
    "source_id",
    "source_type",
    "source_name",
    "direction_hint",
    "assets",
    "tags",
    "source_url",
    "candle_path",
    "research_only",
    "real_trading",
)

DISCOVERY_SCORE_COLUMNS = (
    "symbol",
    "asset",
    "event_type",
    "horizon_seconds",
    "event_count",
    "news_sensitivity_score",
    "score_basis",
    "sample_weight",
    "sample_status",
    "median_abs_return_bps",
    "p75_abs_return_bps",
    "median_max_abs_excursion_bps",
    "p75_max_abs_excursion_bps",
    "median_volume_ratio",
    "median_abs_excess_return_bps",
    "positive_rate",
    "negative_rate",
    "directional_bias",
    "research_only",
    "real_trading",
)

DISCOVERY_BASELINE_COMPARISON_COLUMNS = (
    "symbol",
    "asset",
    "event_type",
    "horizon_seconds",
    "event_count",
    "baseline_count",
    "sample_status",
    "event_median_max_abs_excursion_bps",
    "baseline_median_max_abs_excursion_bps",
    "baseline_p75_max_abs_excursion_bps",
    "baseline_p90_max_abs_excursion_bps",
    "event_minus_baseline_median_bps",
    "event_percentile_vs_controls",
    "event_median_beats_baseline_median",
    "event_median_beats_baseline_p75",
    "event_median_beats_baseline_p90",
    "event_median_beats_all_controls",
    "median_abs_excess_return_bps",
    "baseline_median_abs_excess_return_bps",
    "positive_rate",
    "negative_rate",
    "directional_bias",
    "baseline_verdict",
    "research_only",
    "real_trading",
    "promotion_claim",
)

EVENT_CANDLE_COVERAGE_COLUMNS = (
    "event_id",
    "symbol",
    "asset",
    "event_type",
    "coverage_status",
    "coverage_reason",
    "event_time",
    "published_at",
    "observed_at",
    "source_id",
    "source_type",
    "source_name",
    "direction_hint",
    "assets",
    "tags",
    "source_url",
    "candle_path",
    "candle_rows",
    "candle_first_open_time",
    "candle_last_open_time",
    "entry_open_time",
    "entry_lag_s",
    "covered_horizons_s",
    "missing_horizons_s",
    "max_horizon_s",
    "research_only",
    "real_trading",
)

EVENT_TYPE_TAGS = (
    "listing",
    "delisting",
    "futures",
    "launchpool",
    "launchpad",
    "upgrade",
    "fork",
    "mainnet",
    "unlock",
    "airdrop",
    "governance",
    "regulatory",
    "security",
    "partnership",
    "promotion",
    "maintenance",
    "release",
    "github",
    "github_release",
    "github_commit",
    "github_tag",
    "roadmap",
)

QUOTE_ASSETS = ("USDT", "USDC", "USD", "BTC", "ETH", "BNB", "FDUSD", "TUSD")
RETROSPECTIVE_EVENT_TOLERANCE_S = 300


def _source_id(event: NewsEvent) -> str:
    return str(event.metadata.get("source_id") or event.source_name)


def _event_type(event: NewsEvent) -> str:
    metadata_type = event.metadata.get("event_type")
    if metadata_type:
        return str(metadata_type).strip().lower()
    binance_event_kind = event.metadata.get("binance_event_kind")
    if binance_event_kind:
        return f"binance_{binance_event_kind}".lower()
    tags = {tag.lower() for tag in event.tags}
    for tag in EVENT_TYPE_TAGS:
        if tag in tags:
            return tag
    return event.source_type.value


def _metadata_symbols(event: NewsEvent) -> list[str]:
    symbols: list[str] = []
    metadata_symbol = event.metadata.get("symbol")
    if metadata_symbol:
        symbols.append(str(metadata_symbol))
    metadata_symbols = event.metadata.get("symbols")
    if isinstance(metadata_symbols, list):
        symbols.extend(str(symbol) for symbol in metadata_symbols if str(symbol).strip())
    return symbols


def symbols_for_event(event: NewsEvent, *, default_quote_asset: str = "USDT") -> tuple[str, ...]:
    symbols = [symbol.strip().upper() for symbol in _metadata_symbols(event) if symbol.strip()]
    if not symbols:
        symbols = [f"{asset.upper()}{default_quote_asset.upper()}" for asset in event.assets]
    return tuple(dict.fromkeys(symbols))


def asset_for_symbol(symbol: str, event: NewsEvent) -> str:
    normalized_symbol = symbol.upper()
    for asset in event.assets:
        asset_upper = asset.upper()
        if normalized_symbol.startswith(asset_upper):
            return asset_upper
    for quote_asset in sorted(QUOTE_ASSETS, key=len, reverse=True):
        if normalized_symbol.endswith(quote_asset):
            return normalized_symbol[: -len(quote_asset)]
    return normalized_symbol


def parse_symbol_path_map(items: list[str] | None) -> dict[str, Path]:
    result: dict[str, Path] = {}
    for item in items or []:
        if "=" not in item:
            raise ValueError(f"expected SYMBOL=path candle mapping, got {item!r}")
        symbol, path = item.split("=", 1)
        normalized_symbol = symbol.strip().upper()
        if not normalized_symbol:
            raise ValueError(f"missing symbol in candle mapping {item!r}")
        result[normalized_symbol] = Path(path.strip())
    return result


def parse_symbol_map(items: list[str] | None) -> dict[str, str]:
    result: dict[str, str] = {}
    for item in items or []:
        if "=" not in item:
            raise ValueError(f"expected EVENT_SYMBOL=TARGET_MARKET mapping, got {item!r}")
        event_symbol, target_market = item.split("=", 1)
        normalized_event_symbol = event_symbol.strip().upper()
        normalized_target_market = target_market.strip().upper()
        if not normalized_event_symbol or not normalized_target_market:
            raise ValueError(f"invalid EVENT_SYMBOL=TARGET_MARKET mapping {item!r}")
        result[normalized_event_symbol] = normalized_target_market
    return result


def resolve_candle_path(
    symbol: str,
    *,
    explicit_paths: dict[str, Path] | None = None,
    candles_dir: str | Path | None = None,
    candle_interval: str = "1m",
) -> Path | None:
    normalized_symbol = symbol.upper()
    if explicit_paths and normalized_symbol in explicit_paths:
        return explicit_paths[normalized_symbol]
    if candles_dir is None:
        return None

    base = Path(candles_dir)
    candidates = (
        base / f"{normalized_symbol}_{candle_interval}.csv",
        base / f"{normalized_symbol.lower()}_{candle_interval}.csv",
        base / f"{normalized_symbol}.csv",
        base / f"{normalized_symbol.lower()}.csv",
        base / normalized_symbol / f"{candle_interval}.csv",
        base / normalized_symbol.lower() / f"{candle_interval}.csv",
    )
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def _as_float(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    return float(text)


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    midpoint = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[midpoint]
    return (ordered[midpoint - 1] + ordered[midpoint]) / 2


def _percentile(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    if percentile < 0 or percentile > 1:
        raise ValueError("percentile must be between 0 and 1")
    ordered = sorted(values)
    index = round((len(ordered) - 1) * percentile)
    return ordered[index]


def _round_optional(value: float | None) -> float | None:
    return round(value, 8) if value is not None else None


def _display_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        return f"{value:.4f}".rstrip("0").rstrip(".")
    return str(value)


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def _is_baseline_row(row: dict[str, Any]) -> bool:
    tags = {tag.strip().lower() for tag in str(row.get("tags") or "").split("|") if tag.strip()}
    source_id = str(row.get("source_id") or "").lower()
    source_name = str(row.get("source_name") or "").lower()
    return (
        _as_bool(row.get("baseline"))
        or "baseline" in tags
        or source_id.startswith("baseline_")
        or source_name == "synthetic baseline"
    )


def _directional_bias(returns: list[float]) -> tuple[float, float, str]:
    if not returns:
        return 0.0, 0.0, "mixed"
    positive_rate = sum(1 for value in returns if value > 0) / len(returns)
    negative_rate = sum(1 for value in returns if value < 0) / len(returns)
    if positive_rate >= 0.60:
        return positive_rate, negative_rate, "long"
    if negative_rate >= 0.60:
        return positive_rate, negative_rate, "short"
    return positive_rate, negative_rate, "mixed"


def _sample_status(*, event_count: int, baseline_count: int, min_events: int, min_baselines: int) -> str:
    event_ok = event_count >= min_events
    baseline_ok = baseline_count >= min_baselines
    if event_ok and baseline_ok:
        return "ok"
    if not event_ok and not baseline_ok:
        return "thin_event_and_baseline"
    if not event_ok:
        return "thin_event_sample"
    return "thin_baseline_sample"


def _baseline_verdict(
    *,
    sample_status: str,
    event_percentile: float | None,
    beats_p75: bool,
    beats_p90: bool,
) -> str:
    if sample_status != "ok":
        return "needs_more_data"
    if event_percentile is not None and event_percentile >= 0.90 and beats_p90:
        return "strong_discovery_candidate"
    if event_percentile is not None and event_percentile >= 0.75 and beats_p75:
        return "continue_research"
    return "deprioritize"


def _load_csv_rows(path: str | Path) -> list[dict[str, Any]]:
    with Path(path).open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _is_retrospective_event_time(event: NewsEvent) -> bool:
    if event.event_time is None or event.published_at is None:
        return False
    return (event.published_at - event.event_time).total_seconds() > RETROSPECTIVE_EVENT_TOLERANCE_S


def _parse_optional_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc)
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(timezone.utc)


def event_for_symbol_time(event: NewsEvent, symbol: str) -> NewsEvent:
    symbol_times = event.metadata.get("symbol_event_times")
    if not isinstance(symbol_times, dict):
        return event
    symbol_event_time = _parse_optional_datetime(symbol_times.get(symbol.upper()))
    if symbol_event_time is None or symbol_event_time == event.event_time:
        return event
    return replace(event, event_time=symbol_event_time)


def _event_row_base(event: NewsEvent) -> dict[str, Any]:
    return {
        "event_id": event.event_id,
        "event_type": _event_type(event),
        "event_time": event.event_time.isoformat() if event.event_time else None,
        "published_at": event.published_at.isoformat() if event.published_at else None,
        "observed_at": event.observed_at.isoformat(),
        "source_id": _source_id(event),
        "source_type": event.source_type.value,
        "source_name": event.source_name,
        "direction_hint": event.direction_hint.value,
        "assets": "|".join(event.assets),
        "tags": "|".join(event.tags),
        "source_url": event.source_url,
        "research_only": True,
        "real_trading": False,
    }


def _coverage_row(
    event: NewsEvent,
    *,
    symbol: str | None,
    status: str,
    reason: str,
    horizons_s: tuple[int, ...],
    candle_path: Path | None = None,
    candle_rows: int | None = None,
    candle_first_open_time: Any | None = None,
    candle_last_open_time: Any | None = None,
    entry_open_time: Any | None = None,
    entry_lag_s: float | None = None,
    covered_horizons_s: tuple[int, ...] = (),
) -> dict[str, Any]:
    normalized_symbol = symbol.upper() if symbol else ""
    covered = tuple(sorted(set(int(value) for value in covered_horizons_s)))
    requested = tuple(sorted(set(int(value) for value in horizons_s)))
    missing = tuple(value for value in requested if value not in covered)
    return {
        **_event_row_base(event),
        "symbol": normalized_symbol,
        "asset": asset_for_symbol(normalized_symbol, event) if normalized_symbol else "",
        "coverage_status": status,
        "coverage_reason": reason,
        "candle_path": str(candle_path) if candle_path else None,
        "candle_rows": candle_rows,
        "candle_first_open_time": candle_first_open_time.isoformat() if candle_first_open_time else None,
        "candle_last_open_time": candle_last_open_time.isoformat() if candle_last_open_time else None,
        "entry_open_time": entry_open_time.isoformat() if entry_open_time else None,
        "entry_lag_s": round(entry_lag_s, 8) if entry_lag_s is not None else None,
        "covered_horizons_s": "|".join(str(value) for value in covered),
        "missing_horizons_s": "|".join(str(value) for value in missing),
        "max_horizon_s": max(requested) if requested else None,
    }


def _first_entry_candle(candles: tuple[Any, ...], event: NewsEvent) -> Any | None:
    if event.event_time is None:
        return None
    index = bisect_left(candles, event.event_time, key=lambda candle: candle.open_time)
    return candles[index] if index < len(candles) else None


def build_event_candle_coverage_rows(
    *,
    events_path: str | Path,
    candle_paths: dict[str, Path] | None = None,
    candles_dir: str | Path | None = None,
    candle_interval: str = "1m",
    horizons_s: tuple[int, ...] = (3600, 14400, 86400),
    exchange: str = "binance_spot",
    default_quote_asset: str = "USDT",
    symbols: set[str] | None = None,
    include_baselines: bool = False,
    max_events: int | None = None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    requested_horizons = tuple(sorted(set(horizons_s)))
    selected_symbols = {symbol.upper() for symbol in symbols} if symbols else None
    explicit_paths = {symbol.upper(): Path(path) for symbol, path in (candle_paths or {}).items()}
    candle_cache: dict[Path, tuple[Any, ...] | None] = {}
    rows: list[dict[str, Any]] = []
    status_counts: dict[str, int] = defaultdict(int)

    event_count = 0
    for event in iter_events_jsonl(events_path):
        if max_events is not None and event_count >= max_events:
            break
        event_count += 1

        if not include_baselines and bool(event.metadata.get("baseline", False)):
            status_counts["baseline_skipped"] += 1
            continue

        event_symbols = symbols_for_event(event, default_quote_asset=default_quote_asset)
        if selected_symbols is not None:
            event_symbols = tuple(symbol for symbol in event_symbols if symbol.upper() in selected_symbols)
        if selected_symbols is not None and not event_symbols:
            status_counts["symbol_filtered"] += 1
            continue

        if not event_symbols:
            rows.append(
                _coverage_row(
                    event,
                    symbol=None,
                    status="missing_symbol",
                    reason="event has no metadata symbol and no extracted asset",
                    horizons_s=requested_horizons,
                )
            )
            status_counts["missing_symbol"] += 1
            continue

        for symbol in event_symbols:
            normalized_symbol = symbol.upper()
            symbol_event = event_for_symbol_time(event, normalized_symbol)
            candle_path = resolve_candle_path(
                normalized_symbol,
                explicit_paths=explicit_paths,
                candles_dir=candles_dir,
                candle_interval=candle_interval,
            )
            if candle_path is None:
                rows.append(
                    _coverage_row(
                        symbol_event,
                        symbol=normalized_symbol,
                        status="missing_candles",
                        reason="no local candle file resolved for symbol",
                        horizons_s=requested_horizons,
                    )
                )
                status_counts["missing_candles"] += 1
                continue

            if candle_path not in candle_cache:
                try:
                    candle_cache[candle_path] = load_candles(candle_path)
                except ValueError as exc:
                    if str(exc) != "candles input is empty":
                        raise
                    candle_cache[candle_path] = None

            candles = candle_cache[candle_path]
            if candles is None:
                rows.append(
                    _coverage_row(
                        symbol_event,
                        symbol=normalized_symbol,
                        status="empty_candles",
                        reason="local candle file exists but has no rows",
                        horizons_s=requested_horizons,
                        candle_path=candle_path,
                        candle_rows=0,
                    )
                )
                status_counts["empty_candles"] += 1
                continue

            if symbol_event.event_time is None:
                rows.append(
                    _coverage_row(
                        symbol_event,
                        symbol=normalized_symbol,
                        status="missing_event_time",
                        reason="event has no operational event_time",
                        horizons_s=requested_horizons,
                        candle_path=candle_path,
                        candle_rows=len(candles),
                        candle_first_open_time=candles[0].open_time,
                        candle_last_open_time=candles[-1].open_time,
                    )
                )
                status_counts["missing_event_time"] += 1
                continue

            if _is_retrospective_event_time(symbol_event):
                rows.append(
                    _coverage_row(
                        symbol_event,
                        symbol=normalized_symbol,
                        status="retrospective_event_time",
                        reason="event_time is materially earlier than published_at",
                        horizons_s=requested_horizons,
                    )
                )
                status_counts["retrospective_event_time"] += 1
                continue

            entry = _first_entry_candle(candles, symbol_event)
            first_open = candles[0].open_time
            last_open = candles[-1].open_time
            if entry is None:
                rows.append(
                    _coverage_row(
                        symbol_event,
                        symbol=normalized_symbol,
                        status="no_entry_candle",
                        reason="candles end before the event time",
                        horizons_s=requested_horizons,
                        candle_path=candle_path,
                        candle_rows=len(candles),
                        candle_first_open_time=first_open,
                        candle_last_open_time=last_open,
                    )
                )
                status_counts["no_entry_candle"] += 1
                continue

            label = build_market_reaction_label(
                symbol_event,
                candles=candles,
                horizons_s=requested_horizons,
                symbol=normalized_symbol,
                exchange=exchange,
            )
            covered_horizons = tuple(label.horizon_seconds for label in label.labels) if label else ()
            if not covered_horizons:
                status = "no_horizon_window"
                reason = "entry candle exists but no requested horizon has enough candle coverage"
            elif len(set(covered_horizons)) < len(set(requested_horizons)):
                status = "partial_window"
                reason = "only some requested horizons have enough candle coverage"
            else:
                status = "covered"
                reason = "all requested horizons have candle coverage"

            rows.append(
                _coverage_row(
                    symbol_event,
                    symbol=normalized_symbol,
                    status=status,
                    reason=reason,
                    horizons_s=requested_horizons,
                    candle_path=candle_path,
                    candle_rows=len(candles),
                    candle_first_open_time=first_open,
                    candle_last_open_time=last_open,
                    entry_open_time=entry.open_time,
                    entry_lag_s=(entry.open_time - symbol_event.event_time).total_seconds(),
                    covered_horizons_s=covered_horizons,
                )
            )
            status_counts[status] += 1

    rows.sort(
        key=lambda row: (
            str(row.get("event_time") or ""),
            str(row.get("symbol") or ""),
            str(row.get("coverage_status") or ""),
            str(row.get("event_id") or ""),
        )
    )
    status_counts["events_scanned"] = event_count
    status_counts["rows"] = len(rows)
    return rows, dict(status_counts)


def write_event_candle_coverage_markdown_report(
    *,
    report_output_path: str | Path,
    events_path: str | Path,
    coverage_output_path: str | Path,
    rows: list[dict[str, Any]],
    summary: dict[str, int],
    horizons_s: tuple[int, ...],
    candle_interval: str,
    max_top_rows: int = 30,
) -> dict[str, Any]:
    target = Path(report_output_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    status_counts: dict[str, int] = defaultdict(int)
    symbol_counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for row in rows:
        status = str(row.get("coverage_status") or "")
        symbol = str(row.get("symbol") or "")
        status_counts[status] += 1
        if symbol:
            symbol_counts[symbol][status] += 1

    lines = [
        "# Event Candle Coverage Audit",
        "",
        "## Scope",
        "",
        f"- input: `{Path(events_path)}`",
        f"- coverage_output: `{Path(coverage_output_path)}`",
        f"- rows: {len(rows)}",
        f"- events_scanned: {summary.get('events_scanned', 0)}",
        f"- horizons_s: {', '.join(str(value) for value in sorted(set(horizons_s)))}",
        f"- candle_interval: `{candle_interval}`",
        "",
        "## Boundary",
        "",
        "- mode: research_only",
        "- real_trading: false",
        "- promotion_claim: false",
        "",
        "## Status Counts",
        "",
    ]
    for status, count in sorted(status_counts.items()):
        lines.append(f"- {status}: {count}")
    if not status_counts:
        lines.append("- none")

    lines.extend(
        [
            "",
            "## Symbol Coverage",
            "",
            "| symbol | covered | partial_window | missing_candles | empty_candles | no_entry_candle | no_horizon_window | retrospective_event_time | other |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    if symbol_counts:
        for symbol, counts in sorted(symbol_counts.items()):
            known = {
                "covered",
                "partial_window",
                "missing_candles",
                "empty_candles",
                "no_entry_candle",
                "no_horizon_window",
                "retrospective_event_time",
            }
            other = sum(count for status, count in counts.items() if status not in known)
            lines.append(
                "| "
                + " | ".join(
                    [
                        symbol,
                        str(counts.get("covered", 0)),
                        str(counts.get("partial_window", 0)),
                        str(counts.get("missing_candles", 0)),
                        str(counts.get("empty_candles", 0)),
                        str(counts.get("no_entry_candle", 0)),
                        str(counts.get("no_horizon_window", 0)),
                        str(counts.get("retrospective_event_time", 0)),
                        str(other),
                    ]
                )
                + " |"
            )
    else:
        lines.append("|  |  |  |  |  |  |  |  |  |")

    lines.extend(
        [
            "",
            "## Review Rows",
            "",
            "| status | symbol | event_type | event_time | covered_horizons_s | missing_horizons_s | title/source |",
            "| --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    review_rows = [row for row in rows if row.get("coverage_status") != "covered"][:max_top_rows]
    if review_rows:
        for row in review_rows:
            lines.append(
                "| "
                + " | ".join(
                    [
                        _display_value(row.get("coverage_status")),
                        _display_value(row.get("symbol")),
                        _display_value(row.get("event_type")),
                        _display_value(row.get("event_time")),
                        _display_value(row.get("covered_horizons_s")),
                        _display_value(row.get("missing_horizons_s")),
                        _display_value(row.get("source_url")),
                    ]
                )
                + " |"
            )
    else:
        lines.append("|  |  |  |  |  |  |  |")

    lines.extend(
        [
            "",
            "## Interpretation",
            "",
            "- Only `covered` rows should enter the first sensitivity ranking for the requested horizons.",
            "- `partial_window` rows can be used only after reducing horizons to the covered window.",
            "- `retrospective_event_time` rows are blocked because the timestamp predates publication and would create lookahead.",
            "- `missing_candles`, `empty_candles` and non-crypto symbols are data-preparation blockers, not negative market evidence.",
            "- This audit checks candle availability only; it does not approve paper/live trading.",
            "",
        ]
    )
    target.write_text("\n".join(lines), encoding="utf-8")
    return {"report_output": str(target), "review_rows": len(review_rows)}


def build_event_candle_coverage_report(
    *,
    events_path: str | Path,
    output_path: str | Path,
    report_output_path: str | Path | None = None,
    candle_paths: dict[str, Path] | None = None,
    candles_dir: str | Path | None = None,
    candle_interval: str = "1m",
    horizons_s: tuple[int, ...] = (3600, 14400, 86400),
    exchange: str = "binance_spot",
    default_quote_asset: str = "USDT",
    symbols: set[str] | None = None,
    include_baselines: bool = False,
    max_events: int | None = None,
) -> dict[str, Any]:
    rows, summary = build_event_candle_coverage_rows(
        events_path=events_path,
        candle_paths=candle_paths,
        candles_dir=candles_dir,
        candle_interval=candle_interval,
        horizons_s=horizons_s,
        exchange=exchange,
        default_quote_asset=default_quote_asset,
        symbols=symbols,
        include_baselines=include_baselines,
        max_events=max_events,
    )
    _write_csv(output_path, rows, EVENT_CANDLE_COVERAGE_COLUMNS)
    outputs: dict[str, Any] = {
        "input": str(Path(events_path)),
        "output": str(Path(output_path)),
        "rows": len(rows),
        "horizons_s": list(sorted(set(horizons_s))),
        "candle_interval": candle_interval,
        "status_counts": summary,
        "covered_rows": sum(1 for row in rows if row.get("coverage_status") == "covered"),
        "covered_symbols": sorted({str(row["symbol"]) for row in rows if row.get("coverage_status") == "covered"}),
        "research_boundary": {
            "mode": "research_only",
            "real_trading": False,
            "promotion_claim": False,
        },
    }
    if report_output_path is not None:
        outputs.update(
            write_event_candle_coverage_markdown_report(
                report_output_path=report_output_path,
                events_path=events_path,
                coverage_output_path=output_path,
                rows=rows,
                summary=summary,
                horizons_s=horizons_s,
                candle_interval=candle_interval,
            )
        )
    return outputs


def build_news_sensitivity_event_rows(
    *,
    events_path: str | Path,
    candle_paths: dict[str, Path] | None = None,
    candles_dir: str | Path | None = None,
    candle_interval: str = "1m",
    horizons_s: tuple[int, ...] = (3600, 14400, 86400),
    exchange: str = "binance_spot",
    default_quote_asset: str = "USDT",
    symbols: set[str] | None = None,
    include_baselines: bool = False,
    benchmark_symbol: str | None = None,
    benchmark_candles_path: str | Path | None = None,
    max_events: int | None = None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    selected_symbols = {symbol.upper() for symbol in symbols} if symbols else None
    explicit_paths = {symbol.upper(): Path(path) for symbol, path in (candle_paths or {}).items()}
    candle_cache: dict[Path, Any] = {}
    rows: list[dict[str, Any]] = []
    skipped = {
        "missing_event_time": 0,
        "baseline": 0,
        "missing_symbol": 0,
        "retrospective_event_time": 0,
        "symbol_filtered": 0,
        "missing_candles": 0,
        "no_label": 0,
    }

    benchmark_candles = None
    normalized_benchmark_symbol = benchmark_symbol.upper() if benchmark_symbol else None
    if benchmark_candles_path:
        benchmark_candles = load_candles(benchmark_candles_path)

    event_count = 0
    for event in iter_events_jsonl(events_path):
        if max_events is not None and event_count >= max_events:
            break
        event_count += 1

        if not include_baselines and bool(event.metadata.get("baseline", False)):
            skipped["baseline"] += 1
            continue

        event_symbols = symbols_for_event(event, default_quote_asset=default_quote_asset)
        if not event_symbols:
            skipped["missing_symbol"] += 1
            continue

        for symbol in event_symbols:
            normalized_symbol = symbol.upper()
            symbol_event = event_for_symbol_time(event, normalized_symbol)
            if symbol_event.event_time is None:
                skipped["missing_event_time"] += 1
                continue
            if _is_retrospective_event_time(symbol_event):
                skipped["retrospective_event_time"] += 1
                continue
            if selected_symbols is not None and normalized_symbol not in selected_symbols:
                skipped["symbol_filtered"] += 1
                continue
            benchmark_by_horizon: dict[int, float] = {}
            if benchmark_candles is not None and normalized_benchmark_symbol is not None:
                benchmark_label = build_market_reaction_label(
                    symbol_event,
                    candles=benchmark_candles,
                    horizons_s=tuple(sorted(set(horizons_s))),
                    symbol=normalized_benchmark_symbol,
                    exchange=exchange,
                )
                if benchmark_label is not None:
                    benchmark_by_horizon = {
                        label.horizon_seconds: label.return_bps for label in benchmark_label.labels
                    }
            candle_path = resolve_candle_path(
                normalized_symbol,
                explicit_paths=explicit_paths,
                candles_dir=candles_dir,
                candle_interval=candle_interval,
            )
            if candle_path is None:
                skipped["missing_candles"] += 1
                continue
            if candle_path not in candle_cache:
                try:
                    candle_cache[candle_path] = load_candles(candle_path)
                except ValueError as exc:
                    if str(exc) != "candles input is empty":
                        raise
                    skipped["missing_candles"] += 1
                    continue
            label = build_market_reaction_label(
                symbol_event,
                candles=candle_cache[candle_path],
                horizons_s=tuple(sorted(set(horizons_s))),
                symbol=normalized_symbol,
                exchange=exchange,
            )
            if label is None:
                skipped["no_label"] += 1
                continue

            asset = asset_for_symbol(normalized_symbol, event)
            for horizon_label in label.labels:
                max_abs_excursion_bps = max(
                    abs(horizon_label.max_favorable_bps),
                    abs(horizon_label.max_adverse_bps),
                )
                benchmark_return_bps = benchmark_by_horizon.get(horizon_label.horizon_seconds)
                excess_return_bps = (
                    horizon_label.return_bps - benchmark_return_bps
                    if benchmark_return_bps is not None
                    else None
                )
                rows.append(
                    {
                        "event_id": symbol_event.event_id,
                        "symbol": normalized_symbol,
                        "asset": asset,
                        "event_type": _event_type(symbol_event),
                        "horizon_seconds": horizon_label.horizon_seconds,
                        "return_bps": horizon_label.return_bps,
                        "abs_return_bps": abs(horizon_label.return_bps),
                        "max_favorable_bps": horizon_label.max_favorable_bps,
                        "max_adverse_bps": horizon_label.max_adverse_bps,
                        "max_abs_excursion_bps": max_abs_excursion_bps,
                        "volume_ratio": horizon_label.volume_ratio,
                        "benchmark_symbol": normalized_benchmark_symbol,
                        "benchmark_return_bps": benchmark_return_bps,
                        "excess_return_bps": excess_return_bps,
                        "abs_excess_return_bps": abs(excess_return_bps)
                        if excess_return_bps is not None
                        else None,
                        "event_time": symbol_event.event_time.isoformat(),
                        "published_at": symbol_event.published_at.isoformat() if symbol_event.published_at else None,
                        "observed_at": symbol_event.observed_at.isoformat(),
                        "source_id": _source_id(symbol_event),
                        "source_type": symbol_event.source_type.value,
                        "source_name": symbol_event.source_name,
                        "direction_hint": symbol_event.direction_hint.value,
                        "assets": "|".join(symbol_event.assets),
                        "tags": "|".join(symbol_event.tags),
                        "source_url": symbol_event.source_url,
                        "candle_path": str(candle_path),
                        "research_only": True,
                        "real_trading": False,
                    }
                )

    rows.sort(
        key=lambda row: (
            str(row["event_time"]),
            str(row["symbol"]),
            int(row["horizon_seconds"]),
            str(row["event_id"]),
        )
    )
    return rows, skipped


def _publication_anchor_event(event: NewsEvent) -> NewsEvent | None:
    if event.published_at is None:
        return None
    return replace(event, event_time=event.published_at)


def _has_market_before_publication(candles: tuple[Any, ...], published_at: datetime) -> bool:
    return any(candle.open_time < published_at for candle in candles)


def build_publication_cohort_event_rows(
    *,
    events_path: str | Path,
    target_markets: dict[str, str],
    candle_paths: dict[str, Path] | None = None,
    candles_dir: str | Path | None = None,
    candle_interval: str = "1m",
    horizons_s: tuple[int, ...] = (300, 900, 3600, 14400, 86400),
    exchange: str = "binance_spot",
    default_quote_asset: str = "USDT",
    event_symbols: set[str] | None = None,
    include_baselines: bool = False,
    benchmark_symbol: str | None = None,
    benchmark_candles_path: str | Path | None = None,
    max_events: int | None = None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Measure reactions from publication against explicitly pre-existing markets.

    The caller supplies the event-symbol to target-market mapping so a newly listed
    contract is never assumed to have been tradable before its announcement.
    """
    selected_event_symbols = {symbol.upper() for symbol in event_symbols} if event_symbols else None
    normalized_target_markets = {key.upper(): value.upper() for key, value in target_markets.items()}
    explicit_paths = {symbol.upper(): Path(path) for symbol, path in (candle_paths or {}).items()}
    candle_cache: dict[Path, tuple[Any, ...]] = {}
    rows: list[dict[str, Any]] = []
    skipped = {
        "missing_published_at": 0,
        "baseline": 0,
        "missing_event_symbol": 0,
        "event_symbol_filtered": 0,
        "unmapped_event_symbol": 0,
        "missing_candles": 0,
        "market_not_available_before_publication": 0,
        "no_label": 0,
    }

    benchmark_candles = None
    normalized_benchmark_symbol = benchmark_symbol.upper() if benchmark_symbol else None
    if benchmark_candles_path:
        benchmark_candles = load_candles(benchmark_candles_path)

    def cached_candles(candle_path: Path) -> tuple[Any, ...] | None:
        if candle_path not in candle_cache:
            try:
                candle_cache[candle_path] = load_candles(candle_path)
            except ValueError as exc:
                if str(exc) != "candles input is empty":
                    raise
                return None
        return candle_cache[candle_path]

    event_count = 0
    for event in iter_events_jsonl(events_path):
        if max_events is not None and event_count >= max_events:
            break
        event_count += 1

        if not include_baselines and bool(event.metadata.get("baseline", False)):
            skipped["baseline"] += 1
            continue
        publication_event = _publication_anchor_event(event)
        if publication_event is None:
            skipped["missing_published_at"] += 1
            continue

        event_symbols_for_row = symbols_for_event(event, default_quote_asset=default_quote_asset)
        if not event_symbols_for_row:
            skipped["missing_event_symbol"] += 1
            continue

        benchmark_by_horizon: dict[int, float] = {}
        if benchmark_candles is not None and normalized_benchmark_symbol is not None:
            benchmark_label = build_market_reaction_label(
                publication_event,
                candles=benchmark_candles,
                horizons_s=tuple(sorted(set(horizons_s))),
                symbol=normalized_benchmark_symbol,
                exchange=exchange,
            )
            if benchmark_label is not None:
                benchmark_by_horizon = {
                    label.horizon_seconds: label.return_bps for label in benchmark_label.labels
                }

        for event_symbol in event_symbols_for_row:
            normalized_event_symbol = event_symbol.upper()
            if selected_event_symbols is not None and normalized_event_symbol not in selected_event_symbols:
                skipped["event_symbol_filtered"] += 1
                continue
            target_market = normalized_target_markets.get(normalized_event_symbol)
            if target_market is None:
                skipped["unmapped_event_symbol"] += 1
                continue
            candle_path = resolve_candle_path(
                target_market,
                explicit_paths=explicit_paths,
                candles_dir=candles_dir,
                candle_interval=candle_interval,
            )
            if candle_path is None:
                skipped["missing_candles"] += 1
                continue
            candles = cached_candles(candle_path)
            if candles is None:
                skipped["missing_candles"] += 1
                continue
            if not _has_market_before_publication(candles, publication_event.published_at):
                skipped["market_not_available_before_publication"] += 1
                continue
            label = build_market_reaction_label(
                publication_event,
                candles=candles,
                horizons_s=tuple(sorted(set(horizons_s))),
                symbol=target_market,
                exchange=exchange,
            )
            if label is None:
                skipped["no_label"] += 1
                continue
            asset = asset_for_symbol(target_market, event)
            for horizon_label in label.labels:
                benchmark_return_bps = benchmark_by_horizon.get(horizon_label.horizon_seconds)
                excess_return_bps = (
                    horizon_label.return_bps - benchmark_return_bps
                    if benchmark_return_bps is not None
                    else None
                )
                rows.append(
                    {
                        "event_id": event.event_id,
                        "event_symbol": normalized_event_symbol,
                        "symbol": target_market,
                        "target_market": target_market,
                        "market_availability": "pre_existing_before_publication",
                        "reaction_anchor": "published_at",
                        "anchor_time": publication_event.published_at.isoformat(),
                        "asset": asset,
                        "event_type": _event_type(event),
                        "horizon_seconds": horizon_label.horizon_seconds,
                        "return_bps": horizon_label.return_bps,
                        "abs_return_bps": abs(horizon_label.return_bps),
                        "max_favorable_bps": horizon_label.max_favorable_bps,
                        "max_adverse_bps": horizon_label.max_adverse_bps,
                        "max_abs_excursion_bps": max(
                            abs(horizon_label.max_favorable_bps),
                            abs(horizon_label.max_adverse_bps),
                        ),
                        "volume_ratio": horizon_label.volume_ratio,
                        "benchmark_symbol": normalized_benchmark_symbol,
                        "benchmark_return_bps": benchmark_return_bps,
                        "excess_return_bps": excess_return_bps,
                        "abs_excess_return_bps": abs(excess_return_bps)
                        if excess_return_bps is not None
                        else None,
                        "event_time": event.event_time.isoformat() if event.event_time else None,
                        "published_at": publication_event.published_at.isoformat(),
                        "observed_at": event.observed_at.isoformat(),
                        "source_id": _source_id(event),
                        "source_type": event.source_type.value,
                        "source_name": event.source_name,
                        "direction_hint": event.direction_hint.value,
                        "assets": "|".join(event.assets),
                        "tags": "|".join(event.tags),
                        "source_url": event.source_url,
                        "candle_path": str(candle_path),
                        "research_only": True,
                        "real_trading": False,
                    }
                )

    rows.sort(
        key=lambda row: (
            str(row["anchor_time"]),
            str(row["event_symbol"]),
            str(row["symbol"]),
            int(row["horizon_seconds"]),
            str(row["event_id"]),
        )
    )
    return rows, skipped


def build_publication_cohort_sensitivity_report(
    *,
    events_path: str | Path,
    output_path: str | Path,
    target_markets: dict[str, str],
    candle_paths: dict[str, Path] | None = None,
    candles_dir: str | Path | None = None,
    candle_interval: str = "1m",
    horizons_s: tuple[int, ...] = (300, 900, 3600, 14400, 86400),
    exchange: str = "binance_spot",
    default_quote_asset: str = "USDT",
    event_symbols: set[str] | None = None,
    include_baselines: bool = False,
    benchmark_symbol: str | None = None,
    benchmark_candles_path: str | Path | None = None,
    max_events: int | None = None,
) -> dict[str, Any]:
    event_rows, skipped = build_publication_cohort_event_rows(
        events_path=events_path,
        target_markets=target_markets,
        candle_paths=candle_paths,
        candles_dir=candles_dir,
        candle_interval=candle_interval,
        horizons_s=horizons_s,
        exchange=exchange,
        default_quote_asset=default_quote_asset,
        event_symbols=event_symbols,
        include_baselines=include_baselines,
        benchmark_symbol=benchmark_symbol,
        benchmark_candles_path=benchmark_candles_path,
        max_events=max_events,
    )
    _write_csv(output_path, event_rows, PUBLICATION_COHORT_EVENT_COLUMNS)
    return {
        "input": str(Path(events_path)),
        "output": str(Path(output_path)),
        "event_rows": len(event_rows),
        "target_markets": normalized_target_markets(target_markets),
        "horizons_s": list(sorted(set(horizons_s))),
        "exchange": exchange,
        "candle_interval": candle_interval,
        "benchmark_symbol": benchmark_symbol.upper() if benchmark_symbol else None,
        "skipped": skipped,
        "research_boundary": {
            "mode": "research_only",
            "real_trading": False,
            "promotion_claim": False,
        },
    }


def normalized_target_markets(target_markets: dict[str, str]) -> dict[str, str]:
    return {key.upper(): value.upper() for key, value in sorted(target_markets.items())}


def build_news_sensitivity_scores(
    event_rows: list[dict[str, Any]],
    *,
    min_events: int = 3,
) -> list[dict[str, Any]]:
    if min_events <= 0:
        raise ValueError("min_events must be positive")

    grouped: dict[tuple[str, str, str, int], list[dict[str, Any]]] = defaultdict(list)
    for row in event_rows:
        key = (
            str(row["symbol"]),
            str(row["asset"]),
            str(row["event_type"]),
            int(row["horizon_seconds"]),
        )
        grouped[key].append(row)
        grouped[(key[0], key[1], "all", key[3])].append(row)

    scores: list[dict[str, Any]] = []
    for (symbol, asset, event_type, horizon_s), rows in grouped.items():
        event_count = len({str(row["event_id"]) for row in rows})
        returns = [float(row["return_bps"]) for row in rows]
        abs_returns = [abs(value) for value in returns]
        max_abs_excursions = [float(row["max_abs_excursion_bps"]) for row in rows]
        volume_ratios = [
            value for value in (_as_float(row.get("volume_ratio")) for row in rows) if value is not None
        ]
        abs_excess_returns = [
            value
            for value in (_as_float(row.get("abs_excess_return_bps")) for row in rows)
            if value is not None
        ]
        median_max_abs_excursion = _median(max_abs_excursions) or 0.0
        sample_weight = min(1.0, (event_count / min_events) ** 0.5)
        positive_rate = sum(1 for value in returns if value > 0) / len(returns)
        negative_rate = sum(1 for value in returns if value < 0) / len(returns)
        if positive_rate >= 0.60:
            directional_bias = "long"
        elif negative_rate >= 0.60:
            directional_bias = "short"
        else:
            directional_bias = "mixed"

        scores.append(
            {
                "symbol": symbol,
                "asset": asset,
                "event_type": event_type,
                "horizon_seconds": horizon_s,
                "event_count": event_count,
                "news_sensitivity_score": round(median_max_abs_excursion * sample_weight, 8),
                "score_basis": "median_max_abs_excursion_bps_sample_weighted",
                "sample_weight": round(sample_weight, 8),
                "sample_status": "ok" if event_count >= min_events else "thin_sample",
                "median_abs_return_bps": _round_optional(_median(abs_returns)),
                "p75_abs_return_bps": _round_optional(_percentile(abs_returns, 0.75)),
                "median_max_abs_excursion_bps": _round_optional(median_max_abs_excursion),
                "p75_max_abs_excursion_bps": _round_optional(_percentile(max_abs_excursions, 0.75)),
                "median_volume_ratio": _round_optional(_median(volume_ratios)),
                "median_abs_excess_return_bps": _round_optional(_median(abs_excess_returns)),
                "positive_rate": round(positive_rate, 8),
                "negative_rate": round(negative_rate, 8),
                "directional_bias": directional_bias,
                "research_only": True,
                "real_trading": False,
            }
        )

    scores.sort(
        key=lambda row: (
            -float(row["news_sensitivity_score"]),
            -int(row["event_count"]),
            str(row["symbol"]),
            int(row["horizon_seconds"]),
            str(row["event_type"]),
        )
    )
    return scores


def _write_csv(path: str | Path, rows: list[dict[str, Any]], columns: tuple[str, ...]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_news_sensitivity_outputs(
    *,
    event_rows: list[dict[str, Any]],
    score_rows: list[dict[str, Any]],
    event_output_path: str | Path,
    score_output_path: str | Path,
) -> dict[str, Any]:
    _write_csv(event_output_path, event_rows, DISCOVERY_EVENT_COLUMNS)
    _write_csv(score_output_path, score_rows, DISCOVERY_SCORE_COLUMNS)
    return {
        "event_output": str(Path(event_output_path)),
        "score_output": str(Path(score_output_path)),
        "event_rows": len(event_rows),
        "score_rows": len(score_rows),
    }


def write_news_sensitivity_markdown_report(
    *,
    report_output_path: str | Path,
    events_path: str | Path,
    event_output_path: str | Path,
    score_output_path: str | Path,
    event_rows: list[dict[str, Any]],
    score_rows: list[dict[str, Any]],
    skipped: dict[str, int],
    horizons_s: tuple[int, ...],
    exchange: str,
    candle_interval: str,
    min_events: int,
    benchmark_symbol: str | None,
    max_top_rows: int = 15,
) -> dict[str, Any]:
    target = Path(report_output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    top_rows = score_rows[:max_top_rows]
    lines = [
        "# News Sensitivity Report",
        "",
        "## Scope",
        "",
        f"- input: `{Path(events_path)}`",
        f"- event_output: `{Path(event_output_path)}`",
        f"- score_output: `{Path(score_output_path)}`",
        f"- event_rows: {len(event_rows)}",
        f"- score_rows: {len(score_rows)}",
        f"- horizons_s: {', '.join(str(value) for value in sorted(set(horizons_s)))}",
        f"- exchange: `{exchange}`",
        f"- candle_interval: `{candle_interval}`",
        f"- min_events: {min_events}",
        f"- benchmark_symbol: `{benchmark_symbol}`" if benchmark_symbol else "- benchmark_symbol: none",
        "",
        "## Boundary",
        "",
        "- mode: research_only",
        "- real_trading: false",
        "- promotion_claim: false",
        "",
        "## Skipped",
        "",
    ]
    if skipped:
        lines.extend(f"- {key}: {value}" for key, value in sorted(skipped.items()))
    else:
        lines.append("- none")
    lines.extend(
        [
            "",
            "## Top Scores",
            "",
            "| rank | symbol | event_type | horizon_s | events | status | score | median_max_abs_excursion_bps | median_abs_excess_return_bps | bias |",
            "| ---: | --- | --- | ---: | ---: | --- | ---: | ---: | ---: | --- |",
        ]
    )
    if top_rows:
        for index, row in enumerate(top_rows, start=1):
            lines.append(
                "| "
                + " | ".join(
                    [
                        str(index),
                        _display_value(row.get("symbol")),
                        _display_value(row.get("event_type")),
                        _display_value(row.get("horizon_seconds")),
                        _display_value(row.get("event_count")),
                        _display_value(row.get("sample_status")),
                        _display_value(row.get("news_sensitivity_score")),
                        _display_value(row.get("median_max_abs_excursion_bps")),
                        _display_value(row.get("median_abs_excess_return_bps")),
                        _display_value(row.get("directional_bias")),
                    ]
                )
                + " |"
            )
    else:
        lines.append("|  |  |  |  |  |  |  |  |  |  |")
    lines.extend(
        [
            "",
            "## Interpretation",
            "",
            "- `thin_sample` is only a research clue; it is not enough for btengine promotion.",
            "- GitHub commits are noisy and must be separated from releases/tags before any trading hypothesis is promoted.",
            "- This report ranks movement after events; it does not approve paper/live trading.",
            "",
        ]
    )
    target.write_text("\n".join(lines), encoding="utf-8")
    return {
        "report_output": str(target),
        "top_score_rows": len(top_rows),
    }


def build_news_sensitivity_baseline_comparison(
    *,
    event_rows: list[dict[str, Any]],
    baseline_rows: list[dict[str, Any]],
    min_events: int = 10,
    min_baselines: int = 30,
    symbols: set[str] | None = None,
    event_types: set[str] | None = None,
    horizons_s: set[int] | None = None,
    include_all_event_types: bool = False,
) -> list[dict[str, Any]]:
    if min_events <= 0:
        raise ValueError("min_events must be positive")
    if min_baselines <= 0:
        raise ValueError("min_baselines must be positive")

    selected_symbols = {symbol.upper() for symbol in symbols} if symbols else None
    selected_event_types = {event_type.lower() for event_type in event_types} if event_types else None
    selected_horizons = {int(horizon) for horizon in horizons_s} if horizons_s else None

    grouped_events: dict[tuple[str, str, str, int], list[dict[str, Any]]] = defaultdict(list)
    grouped_baselines: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)

    for row in event_rows:
        if _is_baseline_row(row):
            continue
        symbol = str(row.get("symbol") or "").upper()
        event_type = str(row.get("event_type") or "").lower()
        if not symbol or not event_type:
            continue
        horizon_s = int(row["horizon_seconds"])
        if selected_symbols is not None and symbol not in selected_symbols:
            continue
        if selected_event_types is not None and event_type not in selected_event_types:
            continue
        if selected_horizons is not None and horizon_s not in selected_horizons:
            continue
        asset = str(row.get("asset") or "")
        grouped_events[(symbol, asset, event_type, horizon_s)].append(row)
        if include_all_event_types and event_type != "all":
            grouped_events[(symbol, asset, "all", horizon_s)].append(row)

    baseline_candidates = [row for row in baseline_rows if _is_baseline_row(row)]
    if not baseline_candidates:
        baseline_candidates = baseline_rows
    for row in baseline_candidates:
        symbol = str(row.get("symbol") or "").upper()
        if not symbol:
            continue
        horizon_s = int(row["horizon_seconds"])
        if selected_symbols is not None and symbol not in selected_symbols:
            continue
        if selected_horizons is not None and horizon_s not in selected_horizons:
            continue
        grouped_baselines[(symbol, horizon_s)].append(row)

    comparisons: list[dict[str, Any]] = []
    for (symbol, asset, event_type, horizon_s), rows in grouped_events.items():
        baseline_group = grouped_baselines.get((symbol, horizon_s), [])
        if not baseline_group:
            continue

        event_count = len({str(row["event_id"]) for row in rows})
        baseline_count = len({str(row["event_id"]) for row in baseline_group})
        event_returns = [float(row["return_bps"]) for row in rows]
        event_values = [float(row["max_abs_excursion_bps"]) for row in rows]
        baseline_values = [float(row["max_abs_excursion_bps"]) for row in baseline_group]
        event_abs_excess = [
            value
            for value in (_as_float(row.get("abs_excess_return_bps")) for row in rows)
            if value is not None
        ]
        baseline_abs_excess = [
            value
            for value in (_as_float(row.get("abs_excess_return_bps")) for row in baseline_group)
            if value is not None
        ]

        event_median = _median(event_values) or 0.0
        baseline_median = _median(baseline_values) or 0.0
        baseline_p75 = _percentile(baseline_values, 0.75) or 0.0
        baseline_p90 = _percentile(baseline_values, 0.90) or 0.0
        baseline_max = max(baseline_values)
        event_percentile = sum(1 for value in baseline_values if event_median >= value) / len(baseline_values)
        positive_rate, negative_rate, directional_bias = _directional_bias(event_returns)
        sample_status = _sample_status(
            event_count=event_count,
            baseline_count=baseline_count,
            min_events=min_events,
            min_baselines=min_baselines,
        )
        beats_p75 = event_median > baseline_p75
        beats_p90 = event_median > baseline_p90

        comparisons.append(
            {
                "symbol": symbol,
                "asset": asset,
                "event_type": event_type,
                "horizon_seconds": horizon_s,
                "event_count": event_count,
                "baseline_count": baseline_count,
                "sample_status": sample_status,
                "event_median_max_abs_excursion_bps": _round_optional(event_median),
                "baseline_median_max_abs_excursion_bps": _round_optional(baseline_median),
                "baseline_p75_max_abs_excursion_bps": _round_optional(baseline_p75),
                "baseline_p90_max_abs_excursion_bps": _round_optional(baseline_p90),
                "event_minus_baseline_median_bps": _round_optional(event_median - baseline_median),
                "event_percentile_vs_controls": _round_optional(event_percentile),
                "event_median_beats_baseline_median": event_median > baseline_median,
                "event_median_beats_baseline_p75": beats_p75,
                "event_median_beats_baseline_p90": beats_p90,
                "event_median_beats_all_controls": event_median > baseline_max,
                "median_abs_excess_return_bps": _round_optional(_median(event_abs_excess)),
                "baseline_median_abs_excess_return_bps": _round_optional(_median(baseline_abs_excess)),
                "positive_rate": round(positive_rate, 8),
                "negative_rate": round(negative_rate, 8),
                "directional_bias": directional_bias,
                "baseline_verdict": _baseline_verdict(
                    sample_status=sample_status,
                    event_percentile=event_percentile,
                    beats_p75=beats_p75,
                    beats_p90=beats_p90,
                ),
                "research_only": True,
                "real_trading": False,
                "promotion_claim": False,
            }
        )

    comparisons.sort(
        key=lambda row: (
            str(row["sample_status"]) != "ok",
            -float(row["event_percentile_vs_controls"]),
            -float(row["event_minus_baseline_median_bps"]),
            -int(row["event_count"]),
            str(row["symbol"]),
            int(row["horizon_seconds"]),
            str(row["event_type"]),
        )
    )
    return comparisons


def write_news_sensitivity_baseline_markdown_report(
    *,
    report_output_path: str | Path,
    event_rows_path: str | Path,
    baseline_rows_path: str | Path,
    comparison_output_path: str | Path,
    comparison_rows: list[dict[str, Any]],
    min_events: int,
    min_baselines: int,
    max_top_rows: int = 20,
) -> dict[str, Any]:
    target = Path(report_output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    top_rows = comparison_rows[:max_top_rows]
    lines = [
        "# News Sensitivity Baseline Comparison",
        "",
        "## Scope",
        "",
        f"- event_rows: `{Path(event_rows_path)}`",
        f"- baseline_rows: `{Path(baseline_rows_path)}`",
        f"- comparison_output: `{Path(comparison_output_path)}`",
        f"- comparison_rows: {len(comparison_rows)}",
        f"- min_events: {min_events}",
        f"- min_baselines: {min_baselines}",
        "",
        "## Boundary",
        "",
        "- mode: research_only",
        "- real_trading: false",
        "- promotion_claim: false",
        "",
        "## Top Comparisons",
        "",
        "| rank | symbol | event_type | horizon_s | events | controls | status | event median max bps | control median max bps | control p90 max bps | percentile | verdict | bias |",
        "| ---: | --- | --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: | --- | --- |",
    ]
    if top_rows:
        for index, row in enumerate(top_rows, start=1):
            lines.append(
                "| "
                + " | ".join(
                    [
                        str(index),
                        _display_value(row.get("symbol")),
                        _display_value(row.get("event_type")),
                        _display_value(row.get("horizon_seconds")),
                        _display_value(row.get("event_count")),
                        _display_value(row.get("baseline_count")),
                        _display_value(row.get("sample_status")),
                        _display_value(row.get("event_median_max_abs_excursion_bps")),
                        _display_value(row.get("baseline_median_max_abs_excursion_bps")),
                        _display_value(row.get("baseline_p90_max_abs_excursion_bps")),
                        _display_value(row.get("event_percentile_vs_controls")),
                        _display_value(row.get("baseline_verdict")),
                        _display_value(row.get("directional_bias")),
                    ]
                )
                + " |"
            )
    else:
        lines.append("|  |  |  |  |  |  |  |  |  |  |  |  |  |")
    lines.extend(
        [
            "",
            "## Interpretation",
            "",
            "- `strong_discovery_candidate` means the event median beat the 90th percentile of controls with enough event and control samples.",
            "- `continue_research` means the event median beat the 75th percentile of controls, but still needs btengine validation before any operational claim.",
            "- `deprioritize` means the candidate did not stand out against non-event control times.",
            "- This report compares movement distributions only; it does not approve paper/live trading.",
            "",
        ]
    )
    target.write_text("\n".join(lines), encoding="utf-8")
    return {
        "report_output": str(target),
        "top_comparison_rows": len(top_rows),
    }


def build_news_sensitivity_baseline_comparison_report(
    *,
    event_rows_path: str | Path,
    baseline_rows_path: str | Path,
    comparison_output_path: str | Path,
    report_output_path: str | Path | None = None,
    min_events: int = 10,
    min_baselines: int = 30,
    symbols: set[str] | None = None,
    event_types: set[str] | None = None,
    horizons_s: set[int] | None = None,
    include_all_event_types: bool = False,
) -> dict[str, Any]:
    event_rows = _load_csv_rows(event_rows_path)
    baseline_rows = _load_csv_rows(baseline_rows_path)
    comparison_rows = build_news_sensitivity_baseline_comparison(
        event_rows=event_rows,
        baseline_rows=baseline_rows,
        min_events=min_events,
        min_baselines=min_baselines,
        symbols=symbols,
        event_types=event_types,
        horizons_s=horizons_s,
        include_all_event_types=include_all_event_types,
    )
    _write_csv(comparison_output_path, comparison_rows, DISCOVERY_BASELINE_COMPARISON_COLUMNS)
    outputs: dict[str, Any] = {
        "event_rows": len(event_rows),
        "baseline_rows": len(baseline_rows),
        "comparison_rows": len(comparison_rows),
        "comparison_output": str(Path(comparison_output_path)),
    }
    if report_output_path is not None:
        outputs.update(
            write_news_sensitivity_baseline_markdown_report(
                report_output_path=report_output_path,
                event_rows_path=event_rows_path,
                baseline_rows_path=baseline_rows_path,
                comparison_output_path=comparison_output_path,
                comparison_rows=comparison_rows,
                min_events=min_events,
                min_baselines=min_baselines,
            )
        )
    return {
        **outputs,
        "min_events": min_events,
        "min_baselines": min_baselines,
        "include_all_event_types": include_all_event_types,
        "strong_discovery_candidates": sum(
            1 for row in comparison_rows if row["baseline_verdict"] == "strong_discovery_candidate"
        ),
        "continue_research_candidates": sum(
            1 for row in comparison_rows if row["baseline_verdict"] == "continue_research"
        ),
        "deprioritized_candidates": sum(1 for row in comparison_rows if row["baseline_verdict"] == "deprioritize"),
        "research_boundary": {
            "mode": "research_only",
            "real_trading": False,
            "promotion_claim": False,
        },
    }


def build_news_sensitivity_report(
    *,
    events_path: str | Path,
    event_output_path: str | Path,
    score_output_path: str | Path,
    report_output_path: str | Path | None = None,
    candle_paths: dict[str, Path] | None = None,
    candles_dir: str | Path | None = None,
    candle_interval: str = "1m",
    horizons_s: tuple[int, ...] = (3600, 14400, 86400),
    exchange: str = "binance_spot",
    default_quote_asset: str = "USDT",
    symbols: set[str] | None = None,
    include_baselines: bool = False,
    benchmark_symbol: str | None = None,
    benchmark_candles_path: str | Path | None = None,
    min_events: int = 3,
    max_events: int | None = None,
) -> dict[str, Any]:
    event_rows, skipped = build_news_sensitivity_event_rows(
        events_path=events_path,
        candle_paths=candle_paths,
        candles_dir=candles_dir,
        candle_interval=candle_interval,
        horizons_s=horizons_s,
        exchange=exchange,
        default_quote_asset=default_quote_asset,
        symbols=symbols,
        include_baselines=include_baselines,
        benchmark_symbol=benchmark_symbol,
        benchmark_candles_path=benchmark_candles_path,
        max_events=max_events,
    )
    score_rows = build_news_sensitivity_scores(event_rows, min_events=min_events)
    outputs = write_news_sensitivity_outputs(
        event_rows=event_rows,
        score_rows=score_rows,
        event_output_path=event_output_path,
        score_output_path=score_output_path,
    )
    if report_output_path is not None:
        outputs.update(
            write_news_sensitivity_markdown_report(
                report_output_path=report_output_path,
                events_path=events_path,
                event_output_path=event_output_path,
                score_output_path=score_output_path,
                event_rows=event_rows,
                score_rows=score_rows,
                skipped=skipped,
                horizons_s=horizons_s,
                exchange=exchange,
                candle_interval=candle_interval,
                min_events=min_events,
                benchmark_symbol=benchmark_symbol,
            )
        )
    return {
        **outputs,
        "input": str(Path(events_path)),
        "horizons_s": list(sorted(set(horizons_s))),
        "exchange": exchange,
        "default_quote_asset": default_quote_asset.upper(),
        "candle_interval": candle_interval,
        "min_events": min_events,
        "skipped": skipped,
        "research_boundary": {
            "mode": "research_only",
            "real_trading": False,
            "promotion_claim": False,
        },
    }
