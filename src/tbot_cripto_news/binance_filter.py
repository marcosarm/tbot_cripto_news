from __future__ import annotations

import csv
import re
from collections import Counter
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .events import NewsEvent
from .storage import iter_events_jsonl, write_events_jsonl


DEFAULT_BINANCE_EVENT_TYPES = ("binance_listing", "binance_futures_listing")
DEFAULT_QUOTE_ASSETS = ("USDT", "USDC")
RETROSPECTIVE_EVENT_TOLERANCE_S = 300

BINANCE_EVENT_FILTER_COLUMNS = (
    "event_id",
    "event_time",
    "published_at",
    "source_id",
    "event_type",
    "filter_status",
    "filter_reason",
    "filter_detail",
    "assets",
    "input_symbols",
    "usable_symbols",
    "quote_assets",
    "source_url",
    "raw_text",
    "research_only",
    "real_trading",
    "promotion_claim",
)

TRADFI_TITLE_MARKERS = (
    "stock trading",
    "stocks for trading",
    "traditional assets",
    "tradfi",
)

TRADFI_UNDERLYING_MARKERS = (
    "underlying equity/index",
    "underlying equity",
    "underlying index",
    "common stock",
    "ordinary shares",
    "preferred stock",
    "securities",
    "alpaca securities",
    "nasdaq",
    "nyse",
    "etf",
    "fully paid securities lending",
    "fpsl",
)

COMMODITY_OR_MACRO_MARKERS = (
    "crude oil",
    "brent crude oil",
    "natural gas",
    "copper priced in us dollars",
    "representing 1 pound of copper",
    "underlying asset wti",
    "west texas intermediate",
    "mmbtu",
    "underlying asset silver",
    "troy ounce of silver",
)

COMMODITY_OR_MACRO_BASE_ASSETS = {
    "BZ",
    "CL",
    "NATGAS",
    "WTI",
    "XAG",
}

MARGIN_OR_OPERATIONAL_MARKERS = (
    "binance margin will add new pairs",
    "cross margin",
    "isolated margin",
    "marginable assets",
    "new margin pairs",
    "margin trading",
)

PROMOTIONAL_CAMPAIGN_MARKERS = (
    "airdrop campaign",
    "campaign period",
    "limited-time campaign",
    "reward pool",
    "rewards hub",
    "tether gold rewards",
)

NOISE_BASE_ASSETS = {
    "BUSD",
    "DAI",
    "EURS",
    "FDUSD",
    "FPSL",
    "GUSD",
    "KYC",
    "NFT",
    "TRY",
    "TUSD",
    "USD",
    "USD1",
    "USDC",
    "USDN",
    "USDP",
    "USDT",
    "VIP",
    "XAUT",
}


def _source_id(event: NewsEvent) -> str:
    return str(event.metadata.get("source_id") or event.source_name)


def _event_type(event: NewsEvent) -> str:
    metadata_type = event.metadata.get("event_type")
    if metadata_type:
        return str(metadata_type).strip().lower()
    binance_event_kind = event.metadata.get("binance_event_kind")
    if binance_event_kind:
        return f"binance_{binance_event_kind}".lower()
    return event.source_type.value.lower()


def _metadata_symbols(event: NewsEvent) -> tuple[str, ...]:
    values: list[str] = []
    symbol = event.metadata.get("symbol")
    if symbol:
        values.append(str(symbol))
    symbols = event.metadata.get("symbols")
    if isinstance(symbols, list | tuple | set):
        values.extend(str(value) for value in symbols)
    return tuple(dict.fromkeys(value.strip().upper() for value in values if value.strip()))


def _normalize_quote_assets(quote_assets: tuple[str, ...] | list[str] | set[str] | None) -> tuple[str, ...]:
    values = quote_assets or DEFAULT_QUOTE_ASSETS
    normalized = tuple(dict.fromkeys(str(value).strip().upper() for value in values if str(value).strip()))
    if not normalized:
        raise ValueError("at least one quote asset is required")
    return normalized


def _first_marker(text: str, markers: tuple[str, ...]) -> str | None:
    lowered = re.sub(r"\s+", " ", text.lower())
    for marker in markers:
        if marker in lowered:
            return marker
    return None


def _is_retrospective_event_time(event: NewsEvent) -> bool:
    if event.event_time is None or event.published_at is None:
        return False
    return (event.published_at - event.event_time).total_seconds() > RETROSPECTIVE_EVENT_TOLERANCE_S


def _commodity_or_macro_detail(event: NewsEvent) -> str | None:
    marker = _first_marker(event.raw_text, COMMODITY_OR_MACRO_MARKERS)
    if marker:
        return marker
    matched_assets = sorted(
        {asset.strip().upper() for asset in event.assets} & COMMODITY_OR_MACRO_BASE_ASSETS
    )
    if matched_assets:
        return f"base_assets={','.join(matched_assets)}"
    return None


def _tradfi_detail(event: NewsEvent) -> str | None:
    title_marker = _first_marker(_extract_title(event.raw_text), TRADFI_TITLE_MARKERS)
    if title_marker:
        return title_marker
    return _first_marker(event.raw_text, TRADFI_UNDERLYING_MARKERS)


def _split_symbol(symbol: str, quote_assets: tuple[str, ...]) -> tuple[str, str] | None:
    normalized = symbol.strip().upper()
    for quote_asset in sorted(quote_assets, key=len, reverse=True):
        if normalized.endswith(quote_asset) and len(normalized) > len(quote_asset):
            return normalized[: -len(quote_asset)], quote_asset
    return None


def _clean_base_asset(value: str, quote_assets: tuple[str, ...]) -> str | None:
    base = value.strip().upper()
    if not re.fullmatch(r"[A-Z0-9]{1,20}", base):
        return None
    if base in NOISE_BASE_ASSETS or base in quote_assets:
        return None
    return base


def _symbol_is_usable(symbol: str, quote_assets: tuple[str, ...]) -> bool:
    split = _split_symbol(symbol, quote_assets)
    if split is None:
        return False
    base, _quote = split
    return _clean_base_asset(base, quote_assets) is not None


def _extract_pair_symbols(text: str, quote_assets: tuple[str, ...]) -> tuple[str, ...]:
    quote_pattern = "|".join(re.escape(quote) for quote in sorted(quote_assets, key=len, reverse=True))
    symbols: list[str] = []
    for match in re.finditer(rf"\b([A-Z0-9]{{1,20}})\s*/\s*({quote_pattern})\b", text.upper()):
        base = _clean_base_asset(match.group(1), quote_assets)
        if base:
            symbols.append(f"{base}{match.group(2).upper()}")
    for match in re.finditer(rf"\b([A-Z0-9]{{1,20}})({quote_pattern})\b", text.upper()):
        base = _clean_base_asset(match.group(1), quote_assets)
        if base:
            symbols.append(f"{base}{match.group(2).upper()}")
    return tuple(dict.fromkeys(symbols))


def _extract_title(text: str) -> str:
    return re.split(r"\s+(?:Disclaimer:|This is a general|Fellow Binancians,)", text.strip(), maxsplit=1)[0].strip()


def _extract_futures_listing_symbols(text: str, quote_assets: tuple[str, ...]) -> tuple[str, ...]:
    title = _extract_title(text)
    title_symbols = _extract_pair_symbols(title, quote_assets)
    if title_symbols:
        return title_symbols

    lowered = title.lower()
    if "multiple perpetual contract" not in lowered:
        return ()

    launch_section = re.split(r"\s+More details\b", text, maxsplit=1, flags=re.IGNORECASE)[0]
    return _extract_pair_symbols(launch_section, quote_assets)


def _has_listing_title_shape(text: str, event_type: str, quote_assets: tuple[str, ...]) -> bool:
    title = _extract_title(text)
    lowered = title.lower()
    if event_type == "binance_futures_listing":
        return bool(
            lowered.startswith("binance futures will launch")
            and "perpetual contract" in lowered
            and _extract_futures_listing_symbols(text, quote_assets)
        )
    if event_type == "binance_listing":
        return lowered.startswith(("binance will list", "binance adds", "binance will add"))
    return True


def _extract_parenthesized_assets(text: str, quote_assets: tuple[str, ...]) -> tuple[str, ...]:
    assets: list[str] = []
    for match in re.finditer(r"\(([A-Z0-9]{1,20})\)", text.upper()):
        asset = _clean_base_asset(match.group(1), quote_assets)
        if asset:
            assets.append(asset)
    return tuple(dict.fromkeys(assets))


def _derive_symbols_from_assets(assets: tuple[str, ...], quote_assets: tuple[str, ...]) -> tuple[str, ...]:
    symbols: list[str] = []
    for asset in assets:
        base = _clean_base_asset(asset, quote_assets)
        if not base:
            continue
        symbols.extend(f"{base}{quote_asset}" for quote_asset in quote_assets)
    return tuple(dict.fromkeys(symbols))


def _parse_utc_minute(date_part: str, time_part: str) -> datetime:
    return datetime.fromisoformat(f"{date_part.replace('/', '-')}T{time_part}:00+00:00").astimezone(timezone.utc)


def extract_binance_symbol_event_times(
    text: str,
    *,
    symbols: tuple[str, ...] | list[str] | set[str],
) -> dict[str, datetime]:
    normalized_symbols = tuple(dict.fromkeys(str(symbol).strip().upper() for symbol in symbols if str(symbol).strip()))
    if not normalized_symbols:
        return {}

    symbol_pattern = "|".join(re.escape(symbol) for symbol in sorted(normalized_symbols, key=len, reverse=True))
    pattern = (
        r"\b(20\d{2}[-/]\d{2}[-/]\d{2})\s+(\d{2}:\d{2})(?::\d{2})?\s*"
        r"\(?UTC\)?\s*:?\s*"
        r"(?:https?://\S+\s+)?"
        rf"\b({symbol_pattern})\b"
    )
    matches: dict[str, datetime] = {}
    for match in re.finditer(pattern, text.upper(), flags=re.IGNORECASE):
        symbol = match.group(3).upper()
        matches.setdefault(symbol, _parse_utc_minute(match.group(1), match.group(2)))

    if len(matches) == len(normalized_symbols):
        return matches

    table_pattern = (
        rf"\b({symbol_pattern})\b\s+"
        r"Launch Time\s+"
        r"(20\d{2}[-/]\d{2}[-/]\d{2})\s+(\d{2}:\d{2})(?::\d{2})?\s*\(?UTC\)?"
    )
    for match in re.finditer(table_pattern, text.upper(), flags=re.IGNORECASE):
        symbol = match.group(1).upper()
        matches.setdefault(symbol, _parse_utc_minute(match.group(2), match.group(3)))

    return matches


def extract_binance_usable_symbols(
    event: NewsEvent,
    *,
    event_type: str | None = None,
    quote_assets: tuple[str, ...] | list[str] | set[str] | None = None,
) -> tuple[str, ...]:
    normalized_quotes = _normalize_quote_assets(quote_assets)
    normalized_event_type = (event_type or _event_type(event)).lower()
    title = _extract_title(event.raw_text)

    metadata_symbols = tuple(
        symbol for symbol in _metadata_symbols(event) if _symbol_is_usable(symbol, normalized_quotes)
    )
    title_symbols = _extract_pair_symbols(title, normalized_quotes)
    if normalized_event_type == "binance_futures_listing":
        futures_symbols = _extract_futures_listing_symbols(event.raw_text, normalized_quotes)
        return tuple(dict.fromkeys((*metadata_symbols, *futures_symbols)))

    if title_symbols:
        return tuple(dict.fromkeys((*metadata_symbols, *title_symbols)))

    parenthesized_assets = _extract_parenthesized_assets(title, normalized_quotes)
    if parenthesized_assets:
        return tuple(dict.fromkeys((*metadata_symbols, *_derive_symbols_from_assets(parenthesized_assets, normalized_quotes))))

    return tuple(dict.fromkeys((*metadata_symbols, *_derive_symbols_from_assets(event.assets, normalized_quotes))))


def _audit_row(
    event: NewsEvent,
    *,
    event_type: str,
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
        "event_type": event_type,
        "filter_status": status,
        "filter_reason": reason,
        "filter_detail": detail,
        "assets": "|".join(event.assets),
        "input_symbols": "|".join(_metadata_symbols(event)),
        "usable_symbols": "|".join(usable_symbols),
        "quote_assets": "|".join(quote_assets),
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
    symbol_event_times = extract_binance_symbol_event_times(event.raw_text, symbols=usable_symbols)
    metadata["symbols"] = list(usable_symbols)
    metadata["symbol"] = usable_symbols[0] if len(usable_symbols) == 1 else None
    if symbol_event_times:
        metadata["symbol_event_times"] = {
            symbol: event_time.isoformat() for symbol, event_time in sorted(symbol_event_times.items())
        }
    metadata["binance_filter_status"] = "kept"
    metadata["binance_filter_reason"] = "usable_crypto_listing"
    metadata["binance_filter_quote_assets"] = list(quote_assets)
    return replace(event, metadata=metadata)


def classify_binance_event_quality(
    event: NewsEvent,
    *,
    allowed_event_types: set[str] | None = None,
    quote_assets: tuple[str, ...] | list[str] | set[str] | None = None,
    reject_retrospective_event_time: bool = True,
) -> tuple[dict[str, Any], NewsEvent | None]:
    normalized_event_type = _event_type(event)
    selected_event_types = {value.lower() for value in (allowed_event_types or set(DEFAULT_BINANCE_EVENT_TYPES))}
    normalized_quotes = _normalize_quote_assets(quote_assets)

    if normalized_event_type not in selected_event_types:
        return (
            _audit_row(
                event,
                event_type=normalized_event_type,
                status="rejected",
                reason="event_type_not_selected",
                detail="event type is outside the Binance listing/futures research slice",
                usable_symbols=(),
                quote_assets=normalized_quotes,
            ),
            None,
        )

    margin_marker = _first_marker(_extract_title(event.raw_text), MARGIN_OR_OPERATIONAL_MARKERS)
    if margin_marker:
        return (
            _audit_row(
                event,
                event_type=normalized_event_type,
                status="rejected",
                reason="margin_or_operational",
                detail=margin_marker,
                usable_symbols=(),
                quote_assets=normalized_quotes,
            ),
            None,
        )

    commodity_or_macro_detail = _commodity_or_macro_detail(event)
    if commodity_or_macro_detail:
        return (
            _audit_row(
                event,
                event_type=normalized_event_type,
                status="rejected",
                reason="commodity_or_macro_underlying",
                detail=commodity_or_macro_detail,
                usable_symbols=(),
                quote_assets=normalized_quotes,
            ),
            None,
        )

    tradfi_marker = _tradfi_detail(event)
    if tradfi_marker:
        return (
            _audit_row(
                event,
                event_type=normalized_event_type,
                status="rejected",
                reason="tradfi_or_stock_underlying",
                detail=tradfi_marker,
                usable_symbols=(),
                quote_assets=normalized_quotes,
            ),
            None,
        )

    if reject_retrospective_event_time and _is_retrospective_event_time(event):
        return (
            _audit_row(
                event,
                event_type=normalized_event_type,
                status="rejected",
                reason="retrospective_event_time",
                detail="event_time is materially earlier than published_at",
                usable_symbols=(),
                quote_assets=normalized_quotes,
            ),
            None,
        )

    campaign_marker = _first_marker(event.raw_text, PROMOTIONAL_CAMPAIGN_MARKERS)
    if campaign_marker:
        return (
            _audit_row(
                event,
                event_type=normalized_event_type,
                status="rejected",
                reason="promotional_or_airdrop_campaign",
                detail=campaign_marker,
                usable_symbols=(),
                quote_assets=normalized_quotes,
            ),
            None,
        )

    if not _has_listing_title_shape(event.raw_text, normalized_event_type, normalized_quotes):
        return (
            _audit_row(
                event,
                event_type=normalized_event_type,
                status="rejected",
                reason="not_direct_listing_announcement",
                detail="title is not a direct Binance spot/futures listing announcement",
                usable_symbols=(),
                quote_assets=normalized_quotes,
            ),
            None,
        )

    usable_symbols = extract_binance_usable_symbols(
        event,
        event_type=normalized_event_type,
        quote_assets=normalized_quotes,
    )
    if not usable_symbols:
        return (
            _audit_row(
                event,
                event_type=normalized_event_type,
                status="rejected",
                reason="no_usable_symbol",
                detail="no USDT/USDC crypto symbol survived deterministic filters",
                usable_symbols=(),
                quote_assets=normalized_quotes,
            ),
            None,
        )

    kept_event = _with_filter_metadata(event, usable_symbols=usable_symbols, quote_assets=normalized_quotes)
    return (
        _audit_row(
            event,
            event_type=normalized_event_type,
            status="kept",
            reason="usable_crypto_listing",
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
        writer = csv.DictWriter(handle, fieldnames=BINANCE_EVENT_FILTER_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_binance_event_filter_markdown_report(
    *,
    report_output_path: str | Path,
    input_path: str | Path,
    events_output_path: str | Path,
    audit_output_path: str | Path,
    rows: list[dict[str, Any]],
    quote_assets: tuple[str, ...],
    max_top_rows: int = 20,
) -> dict[str, Any]:
    target = Path(report_output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    status_counts = Counter(str(row["filter_status"]) for row in rows)
    reason_counts = Counter(str(row["filter_reason"]) for row in rows)
    kept_rows = [row for row in rows if row["filter_status"] == "kept"][:max_top_rows]
    rejected_reasons = sorted(
        ((reason, count) for reason, count in reason_counts.items() if reason != "usable_crypto_listing"),
        key=lambda item: (-item[1], item[0]),
    )

    lines = [
        "# Binance Announcement Filter",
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
            "| rank | event_time | type | assets | usable_symbols | source_id | text |",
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
                        str(row.get("event_type") or ""),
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
            "- This filter keeps only deterministic Binance listing/futures research candidates with usable USDT/USDC symbols.",
            "- It rejects TradFi/stock and commodity/macro underlyings, margin-pair announcements, retrospective event times and operational symbol noise.",
            "- Kept events must still pass candle coverage, sensitivity and baseline checks before any btengine research run.",
            "",
        ]
    )
    target.write_text("\n".join(lines), encoding="utf-8")
    return {"report_output": str(target), "top_rows": len(kept_rows)}


def build_binance_event_filter_report(
    *,
    input_path: str | Path,
    events_output_path: str | Path,
    audit_output_path: str | Path,
    report_output_path: str | Path | None = None,
    event_types: set[str] | None = None,
    quote_assets: tuple[str, ...] | list[str] | set[str] | None = None,
    reject_retrospective_event_time: bool = True,
) -> dict[str, Any]:
    normalized_event_types = {value.lower() for value in event_types} if event_types else set(DEFAULT_BINANCE_EVENT_TYPES)
    normalized_quotes = _normalize_quote_assets(quote_assets)

    rows: list[dict[str, Any]] = []
    kept_events: list[NewsEvent] = []
    for event in iter_events_jsonl(input_path):
        row, kept_event = classify_binance_event_quality(
            event,
            allowed_event_types=normalized_event_types,
            quote_assets=normalized_quotes,
            reject_retrospective_event_time=reject_retrospective_event_time,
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
            reason: count for reason, count in sorted(reason_counts.items()) if reason != "usable_crypto_listing"
        },
        "event_types": sorted(normalized_event_types),
        "quote_assets": list(normalized_quotes),
        "reject_retrospective_event_time": reject_retrospective_event_time,
        "research_boundary": {
            "mode": "research_only",
            "real_trading": False,
            "promotion_claim": False,
        },
    }
    if report_output_path is not None:
        outputs.update(
            write_binance_event_filter_markdown_report(
                report_output_path=report_output_path,
                input_path=input_path,
                events_output_path=events_output_path,
                audit_output_path=audit_output_path,
                rows=rows,
                quote_assets=normalized_quotes,
            )
        )
    return outputs
