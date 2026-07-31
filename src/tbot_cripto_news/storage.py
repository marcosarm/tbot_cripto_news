from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any
from pathlib import Path

from .events import NewsEvent
from .labels import MarketReactionLabel


def write_events_jsonl(path: str | Path, events: Iterable[NewsEvent]) -> int:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with target.open("w", encoding="utf-8", newline="\n") as handle:
        for event in events:
            handle.write(event.to_json_line())
            count += 1
    return count


def append_events_jsonl(path: str | Path, events: Iterable[NewsEvent]) -> int:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with target.open("a", encoding="utf-8", newline="\n") as handle:
        for event in events:
            handle.write(event.to_json_line())
            count += 1
    return count


def iter_events_jsonl(path: str | Path) -> Iterator[NewsEvent]:
    with Path(path).open("r", encoding="utf-8-sig") as handle:
        for line in handle:
            if line.strip():
                yield NewsEvent.from_json_line(line)


def _event_source_id(event: NewsEvent) -> str:
    return str(event.metadata.get("source_id") or event.source_name)


def _event_type_values(event: NewsEvent) -> set[str]:
    values = {event.source_type.value.lower()}
    metadata_event_type = event.metadata.get("event_type")
    if metadata_event_type:
        values.add(str(metadata_event_type).lower())
    binance_event_kind = event.metadata.get("binance_event_kind")
    if binance_event_kind:
        values.add(str(binance_event_kind).lower())
        values.add(f"binance_{binance_event_kind}".lower())
    github_event_type = event.metadata.get("github_event_type")
    if github_event_type:
        values.add(f"github_{github_event_type}".lower())
    return values


def _metadata_symbols(metadata: dict[str, Any]) -> set[str]:
    symbols: set[str] = set()
    raw_symbols = metadata.get("symbols")
    if isinstance(raw_symbols, list | tuple | set):
        symbols.update(str(symbol).upper() for symbol in raw_symbols)
    elif raw_symbols:
        symbols.add(str(raw_symbols).upper())
    raw_symbol = metadata.get("symbol")
    if raw_symbol:
        symbols.add(str(raw_symbol).upper())
    return symbols


def filter_events_jsonl(
    *,
    input_path: str | Path,
    output_path: str | Path,
    source_ids: set[str] | None = None,
    assets: set[str] | None = None,
    symbols: set[str] | None = None,
    event_types: set[str] | None = None,
    limit: int | None = None,
) -> dict[str, Any]:
    normalized_assets = {asset.upper() for asset in assets} if assets else None
    normalized_symbols = {symbol.upper() for symbol in symbols} if symbols else None
    normalized_event_types = {event_type.lower() for event_type in event_types} if event_types else None

    scanned = 0
    matched: list[NewsEvent] = []
    for event in iter_events_jsonl(input_path):
        scanned += 1
        if source_ids and _event_source_id(event) not in source_ids:
            continue
        if normalized_assets and not (set(event.assets) & normalized_assets):
            continue
        if normalized_symbols and not (_metadata_symbols(event.metadata) & normalized_symbols):
            continue
        if normalized_event_types and not (_event_type_values(event) & normalized_event_types):
            continue
        matched.append(event)
        if limit is not None and len(matched) >= limit:
            break

    written = write_events_jsonl(output_path, matched)
    return {
        "input": str(Path(input_path)),
        "output": str(Path(output_path)),
        "scanned": scanned,
        "matched": len(matched),
        "written": written,
        "source_ids": sorted(source_ids or []),
        "assets": sorted(normalized_assets or []),
        "symbols": sorted(normalized_symbols or []),
        "event_types": sorted(normalized_event_types or []),
        "limit": limit,
    }


def append_labels_jsonl(path: str | Path, labels: Iterable[MarketReactionLabel]) -> int:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with target.open("a", encoding="utf-8", newline="\n") as handle:
        for label in labels:
            handle.write(label.to_json_line())
            count += 1
    return count


def iter_labels_jsonl(path: str | Path) -> Iterator[MarketReactionLabel]:
    with Path(path).open("r", encoding="utf-8-sig") as handle:
        for line in handle:
            if line.strip():
                yield MarketReactionLabel.from_json_line(line)
