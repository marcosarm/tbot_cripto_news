from __future__ import annotations

import csv
from collections import Counter
from dataclasses import replace
from pathlib import Path
from typing import Any

from .events import NewsEvent, SourceType
from .storage import iter_events_jsonl, write_events_jsonl


DEFAULT_SCHEDULE_SOURCE_TYPES = (
    SourceType.PROJECT_CALENDAR.value,
    SourceType.GOVERNANCE.value,
    SourceType.SECURITY_ADVISORY.value,
)
DEFAULT_ALLOWED_TIME_PRECISIONS = ("minute", "hour", "day")
DEFAULT_QUOTE_ASSETS = ("USDT",)

SCHEDULE_EVENT_FILTER_COLUMNS = (
    "event_id",
    "event_time",
    "published_at",
    "source_id",
    "source_type",
    "filter_status",
    "filter_reason",
    "filter_detail",
    "assets",
    "input_symbols",
    "usable_symbols",
    "quote_assets",
    "time_precision",
    "schedule_id",
    "status",
    "source_url",
    "raw_text",
    "research_only",
    "real_trading",
    "promotion_claim",
)

NOISE_BASE_ASSETS = {
    "BUSD",
    "DAI",
    "FDUSD",
    "GUSD",
    "TUSD",
    "USD",
    "USDC",
    "USDP",
    "USDT",
}


def _source_id(event: NewsEvent) -> str:
    return str(event.metadata.get("source_id") or event.source_name)


def _normalize_quote_assets(quote_assets: tuple[str, ...] | list[str] | set[str] | None) -> tuple[str, ...]:
    values = quote_assets or DEFAULT_QUOTE_ASSETS
    normalized = tuple(dict.fromkeys(str(value).strip().upper() for value in values if str(value).strip()))
    if not normalized:
        raise ValueError("at least one quote asset is required")
    return normalized


def _time_precision(event: NewsEvent) -> str:
    return str(event.metadata.get("event_time_precision") or "unknown").strip().lower() or "unknown"


def _schedule_status(event: NewsEvent) -> str:
    return str(event.metadata.get("status") or "").strip().lower()


def _metadata_symbols(event: NewsEvent) -> tuple[str, ...]:
    values: list[str] = []
    symbol = event.metadata.get("symbol")
    if symbol:
        values.append(str(symbol))
    symbols = event.metadata.get("symbols")
    if isinstance(symbols, list | tuple | set):
        values.extend(str(value) for value in symbols)
    return tuple(dict.fromkeys(value.strip().upper() for value in values if value.strip()))


def _split_symbol(symbol: str, quote_assets: tuple[str, ...]) -> tuple[str, str] | None:
    normalized = symbol.strip().upper()
    for quote_asset in sorted(quote_assets, key=len, reverse=True):
        if normalized.endswith(quote_asset) and len(normalized) > len(quote_asset):
            return normalized[: -len(quote_asset)], quote_asset
    return None


def _clean_base_asset(asset: str, quote_assets: tuple[str, ...]) -> str | None:
    normalized = asset.strip().upper()
    if not normalized.isalnum() or not (2 <= len(normalized) <= 20):
        return None
    if normalized in NOISE_BASE_ASSETS or normalized in quote_assets:
        return None
    return normalized


def _symbol_is_usable(symbol: str, quote_assets: tuple[str, ...]) -> bool:
    split = _split_symbol(symbol, quote_assets)
    if split is None:
        return False
    base, _quote = split
    return _clean_base_asset(base, quote_assets) is not None


def extract_schedule_usable_symbols(
    event: NewsEvent,
    *,
    quote_assets: tuple[str, ...] | list[str] | set[str] | None = None,
) -> tuple[str, ...]:
    normalized_quotes = _normalize_quote_assets(quote_assets)
    symbols = [
        symbol for symbol in _metadata_symbols(event) if _symbol_is_usable(symbol, normalized_quotes)
    ]
    for asset in event.assets:
        base = _clean_base_asset(asset, normalized_quotes)
        if not base:
            continue
        symbols.extend(f"{base}{quote_asset}" for quote_asset in normalized_quotes)
    return tuple(dict.fromkeys(symbols))


def _is_roadmap_context(event: NewsEvent) -> bool:
    status = _schedule_status(event)
    if status == "roadmap":
        return True
    tags = {tag.lower() for tag in event.tags}
    return "roadmap" in tags or "roadmap" in event.source_name.lower()


def _audit_row(
    event: NewsEvent,
    *,
    status: str,
    reason: str,
    detail: str,
    usable_symbols: tuple[str, ...],
    quote_assets: tuple[str, ...],
) -> dict[str, Any]:
    return {
        "event_id": event.event_id,
        "event_time": event.event_time.isoformat() if event.event_time else None,
        "published_at": event.published_at.isoformat() if event.published_at else None,
        "source_id": _source_id(event),
        "source_type": event.source_type.value,
        "filter_status": status,
        "filter_reason": reason,
        "filter_detail": detail,
        "assets": "|".join(event.assets),
        "input_symbols": "|".join(_metadata_symbols(event)),
        "usable_symbols": "|".join(usable_symbols),
        "quote_assets": "|".join(quote_assets),
        "time_precision": _time_precision(event),
        "schedule_id": event.metadata.get("schedule_id"),
        "status": event.metadata.get("status"),
        "source_url": event.source_url,
        "raw_text": event.raw_text,
        "research_only": True,
        "real_trading": False,
        "promotion_claim": False,
    }


def _with_filter_metadata(
    event: NewsEvent,
    *,
    usable_symbols: tuple[str, ...],
    quote_assets: tuple[str, ...],
) -> NewsEvent:
    metadata = dict(event.metadata)
    metadata["symbols"] = list(usable_symbols)
    metadata["symbol"] = usable_symbols[0] if len(usable_symbols) == 1 else None
    metadata["schedule_filter_status"] = "kept"
    metadata["schedule_filter_reason"] = "actionable_schedule_event"
    metadata["schedule_filter_quote_assets"] = list(quote_assets)
    metadata["schedule_filter_time_precision"] = _time_precision(event)
    return replace(event, metadata=metadata)


def classify_schedule_event_quality(
    event: NewsEvent,
    *,
    allowed_source_types: set[str] | None = None,
    allowed_time_precisions: set[str] | None = None,
    quote_assets: tuple[str, ...] | list[str] | set[str] | None = None,
) -> tuple[dict[str, Any], NewsEvent | None]:
    selected_source_types = {
        value.lower() for value in (allowed_source_types or set(DEFAULT_SCHEDULE_SOURCE_TYPES))
    }
    selected_time_precisions = {
        value.lower() for value in (allowed_time_precisions or set(DEFAULT_ALLOWED_TIME_PRECISIONS))
    }
    normalized_quotes = _normalize_quote_assets(quote_assets)

    if event.source_type.value.lower() not in selected_source_types:
        return (
            _audit_row(
                event,
                status="rejected",
                reason="source_type_not_selected",
                detail="event source_type is outside the schedule/governance/security research slice",
                usable_symbols=(),
                quote_assets=normalized_quotes,
            ),
            None,
        )

    if event.event_time is None:
        reason = "roadmap_context_only" if _is_roadmap_context(event) else "missing_event_time"
        return (
            _audit_row(
                event,
                status="rejected",
                reason=reason,
                detail="event has no actionable UTC event_time",
                usable_symbols=(),
                quote_assets=normalized_quotes,
            ),
            None,
        )

    precision = _time_precision(event)
    if precision not in selected_time_precisions:
        return (
            _audit_row(
                event,
                status="rejected",
                reason="unknown_time_precision",
                detail=f"event_time_precision={precision!r} is not allowed",
                usable_symbols=(),
                quote_assets=normalized_quotes,
            ),
            None,
        )

    usable_symbols = extract_schedule_usable_symbols(event, quote_assets=normalized_quotes)
    if not usable_symbols:
        return (
            _audit_row(
                event,
                status="rejected",
                reason="missing_asset",
                detail="no Binance quote symbol could be derived from assets or metadata.symbols",
                usable_symbols=(),
                quote_assets=normalized_quotes,
            ),
            None,
        )

    kept_event = _with_filter_metadata(event, usable_symbols=usable_symbols, quote_assets=normalized_quotes)
    return (
        _audit_row(
            event,
            status="kept",
            reason="actionable_schedule_event",
            detail="",
            usable_symbols=usable_symbols,
            quote_assets=normalized_quotes,
        ),
        kept_event,
    )


def _write_csv(path: str | Path, rows: list[dict[str, Any]]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=SCHEDULE_EVENT_FILTER_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_schedule_event_filter_markdown_report(
    *,
    report_output_path: str | Path,
    input_path: str | Path,
    events_output_path: str | Path,
    audit_output_path: str | Path,
    rows: list[dict[str, Any]],
    quote_assets: tuple[str, ...],
    allowed_time_precisions: set[str],
    max_top_rows: int = 20,
) -> dict[str, Any]:
    target = Path(report_output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    status_counts = Counter(str(row["filter_status"]) for row in rows)
    reason_counts = Counter(str(row["filter_reason"]) for row in rows)
    kept_rows = [row for row in rows if row["filter_status"] == "kept"][:max_top_rows]
    rejected_reasons = sorted(
        ((reason, count) for reason, count in reason_counts.items() if reason != "actionable_schedule_event"),
        key=lambda item: (-item[1], item[0]),
    )

    lines = [
        "# Schedule Event Filter",
        "",
        "## Scope",
        "",
        f"- input: `{Path(input_path)}`",
        f"- events_output: `{Path(events_output_path)}`",
        f"- audit_output: `{Path(audit_output_path)}`",
        f"- scanned_events: {len(rows)}",
        f"- kept_events: {status_counts.get('kept', 0)}",
        f"- rejected_events: {status_counts.get('rejected', 0)}",
        f"- quote_assets: {'|'.join(quote_assets)}",
        f"- allowed_time_precisions: {'|'.join(sorted(allowed_time_precisions))}",
        "",
        "## Boundary",
        "",
        "- mode: research_only",
        "- real_trading: false",
        "- promotion_claim: false",
        "",
        "## Rejection Reasons",
        "",
        "| reason | events |",
        "| --- | ---: |",
    ]
    if rejected_reasons:
        for reason, count in rejected_reasons:
            lines.append(f"| {reason} | {count} |")
    else:
        lines.append("|  |  |")

    lines.extend(
        [
            "",
            "## Kept Events",
            "",
            "| rank | event_time | precision | assets | usable_symbols | source_id | text |",
            "| ---: | --- | --- | --- | --- | --- | --- |",
        ]
    )
    if kept_rows:
        for index, row in enumerate(kept_rows, start=1):
            lines.append(
                "| "
                + " | ".join(
                    [
                        str(index),
                        str(row.get("event_time") or ""),
                        str(row.get("time_precision") or ""),
                        str(row.get("assets") or ""),
                        str(row.get("usable_symbols") or ""),
                        str(row.get("source_id") or ""),
                        str(row.get("raw_text") or "").replace("|", "/")[:140],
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
            "- This filter keeps official schedule, governance and security events only when they have an actionable UTC timestamp and usable Binance quote symbols.",
            "- Roadmap-only context and unknown time precision are blocked before candle downloads, sensitivity checks or btengine research runs.",
            "- Kept events are a research queue, not trading signals.",
            "",
        ]
    )
    target.write_text("\n".join(lines), encoding="utf-8")
    return {"report_output": str(target), "top_rows": len(kept_rows)}


def build_schedule_event_filter_report(
    *,
    input_path: str | Path,
    events_output_path: str | Path,
    audit_output_path: str | Path,
    report_output_path: str | Path | None = None,
    source_types: set[str] | None = None,
    allowed_time_precisions: set[str] | None = None,
    quote_assets: tuple[str, ...] | list[str] | set[str] | None = None,
) -> dict[str, Any]:
    normalized_source_types = {
        value.lower() for value in (source_types or set(DEFAULT_SCHEDULE_SOURCE_TYPES))
    }
    normalized_time_precisions = {
        value.lower() for value in (allowed_time_precisions or set(DEFAULT_ALLOWED_TIME_PRECISIONS))
    }
    normalized_quotes = _normalize_quote_assets(quote_assets)

    rows: list[dict[str, Any]] = []
    kept_events: list[NewsEvent] = []
    for event in iter_events_jsonl(input_path):
        row, kept_event = classify_schedule_event_quality(
            event,
            allowed_source_types=normalized_source_types,
            allowed_time_precisions=normalized_time_precisions,
            quote_assets=normalized_quotes,
        )
        rows.append(row)
        if kept_event is not None:
            kept_events.append(kept_event)

    _write_csv(audit_output_path, rows)
    written = write_events_jsonl(events_output_path, kept_events)
    reason_counts = Counter(str(row["filter_reason"]) for row in rows)
    outputs: dict[str, Any] = {
        "input": str(Path(input_path)),
        "events_output": str(Path(events_output_path)),
        "audit_output": str(Path(audit_output_path)),
        "scanned_events": len(rows),
        "kept_events": len(kept_events),
        "written": written,
        "rejected_events": len(rows) - len(kept_events),
        "rejection_reasons": {
            reason: count for reason, count in sorted(reason_counts.items()) if reason != "actionable_schedule_event"
        },
        "source_types": sorted(normalized_source_types),
        "allowed_time_precisions": sorted(normalized_time_precisions),
        "quote_assets": list(normalized_quotes),
        "research_boundary": {
            "mode": "research_only",
            "real_trading": False,
            "promotion_claim": False,
        },
    }
    if report_output_path is not None:
        outputs.update(
            write_schedule_event_filter_markdown_report(
                report_output_path=report_output_path,
                input_path=input_path,
                events_output_path=events_output_path,
                audit_output_path=audit_output_path,
                rows=rows,
                quote_assets=normalized_quotes,
                allowed_time_precisions=normalized_time_precisions,
            )
        )
    return outputs
