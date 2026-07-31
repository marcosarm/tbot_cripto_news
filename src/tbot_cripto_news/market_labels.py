from __future__ import annotations

import csv
import json
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .events import NewsEvent
from .labels import HorizonLabel, MarketReactionLabel, ensure_utc
from .storage import append_labels_jsonl, iter_events_jsonl


@dataclass(frozen=True, slots=True)
class Candle:
    open_time: datetime
    close_time: datetime | None
    open: float
    high: float
    low: float
    close: float
    volume: float | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "open_time", ensure_utc(self.open_time))
        if self.close_time is not None:
            object.__setattr__(self, "close_time", ensure_utc(self.close_time))
        if self.open <= 0 or self.high <= 0 or self.low <= 0 or self.close <= 0:
            raise ValueError("candle prices must be positive")
        if self.high < self.low:
            raise ValueError("candle high must be greater than or equal to low")


def _parse_datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        return ensure_utc(value)
    if value is None:
        raise ValueError("datetime value is required")

    text = str(value).strip()
    if not text:
        raise ValueError("datetime value is required")

    if text.isdigit():
        number = int(text)
        if number > 10_000_000_000_000:
            return datetime.fromtimestamp(number / 1_000_000, tz=timezone.utc)
        if number > 10_000_000_000:
            return datetime.fromtimestamp(number / 1_000, tz=timezone.utc)
        return datetime.fromtimestamp(number, tz=timezone.utc)

    return ensure_utc(datetime.fromisoformat(text.replace("Z", "+00:00")))


def _optional_float(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    return float(text)


def _required_float(row: dict[str, Any], names: tuple[str, ...]) -> float:
    for name in names:
        if name in row and str(row[name]).strip():
            return float(row[name])
    raise ValueError(f"missing required candle column; expected one of {names}")


def _first_value(row: dict[str, Any], names: tuple[str, ...]) -> Any:
    for name in names:
        if name in row and str(row[name]).strip():
            return row[name]
    raise ValueError(f"missing required candle column; expected one of {names}")


def _candle_from_mapping(row: dict[str, Any]) -> Candle:
    normalized = {str(key).strip(): value for key, value in row.items()}
    return Candle(
        open_time=_parse_datetime(
            _first_value(normalized, ("open_time", "timestamp", "time", "datetime", "date"))
        ),
        close_time=(
            _parse_datetime(normalized["close_time"])
            if "close_time" in normalized and str(normalized["close_time"]).strip()
            else None
        ),
        open=_required_float(normalized, ("open", "o")),
        high=_required_float(normalized, ("high", "h")),
        low=_required_float(normalized, ("low", "l")),
        close=_required_float(normalized, ("close", "c")),
        volume=_optional_float(normalized.get("volume", normalized.get("v"))),
    )


def load_candles(path: str | Path) -> tuple[Candle, ...]:
    source = Path(path)
    if source.suffix.lower() == ".jsonl":
        rows = [json.loads(line) for line in source.read_text(encoding="utf-8").splitlines() if line.strip()]
    else:
        with source.open("r", encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))

    candles = tuple(sorted((_candle_from_mapping(row) for row in rows), key=lambda candle: candle.open_time))
    if not candles:
        raise ValueError("candles input is empty")
    return candles


def _event_symbol(event: NewsEvent, default_quote_asset: str) -> str | None:
    symbol = event.metadata.get("symbol")
    if symbol:
        return str(symbol).upper()
    symbols = event.metadata.get("symbols")
    if isinstance(symbols, list) and symbols:
        return str(symbols[0]).upper()
    if len(event.assets) == 1:
        return f"{event.assets[0].upper()}{default_quote_asset.upper()}"
    return None


def _entry_candle(candles: tuple[Candle, ...], event_time: datetime) -> Candle | None:
    index = bisect_left(candles, event_time, key=lambda candle: candle.open_time)
    return candles[index] if index < len(candles) else None


def _window_candles(candles: tuple[Candle, ...], start: datetime, end: datetime) -> tuple[Candle, ...]:
    def label_time(candle: Candle) -> datetime:
        return candle.close_time or candle.open_time

    start_index = bisect_left(candles, start, key=lambda candle: candle.open_time)
    end_index = bisect_right(candles, end, key=lambda candle: candle.open_time)
    return tuple(candle for candle in candles[start_index:end_index] if label_time(candle) <= end)


def _basis_points(value: float) -> float:
    return round(value * 10_000, 8)


def build_market_reaction_label(
    event: NewsEvent,
    *,
    candles: tuple[Candle, ...],
    horizons_s: tuple[int, ...],
    symbol: str,
    exchange: str,
    data_manifest_path: str | None = None,
    baseline_volume_window: int = 20,
) -> MarketReactionLabel | None:
    if event.event_time is None:
        return None

    event_time = ensure_utc(event.event_time)
    entry = _entry_candle(candles, event_time)
    if entry is None:
        return None

    labels: list[HorizonLabel] = []
    for horizon_s in horizons_s:
        end = event_time + timedelta(seconds=horizon_s)
        window = _window_candles(candles, entry.open_time, end)
        if not window:
            continue

        price = entry.open
        final_close = window[-1].close
        highs = [candle.high for candle in window]
        lows = [candle.low for candle in window]
        volume = sum(candle.volume for candle in window if candle.volume is not None)

        volume_ratio = None
        prior_end = bisect_left(candles, event_time, key=lambda candle: candle.open_time)
        prior_start = max(0, prior_end - baseline_volume_window)
        prior = candles[prior_start:prior_end]
        prior_volumes = [candle.volume for candle in prior if candle.volume is not None]
        if prior_volumes and any(volume for volume in prior_volumes):
            baseline = sum(prior_volumes) / len(prior_volumes)
            volume_ratio = round(volume / baseline, 8) if baseline > 0 else None

        labels.append(
            HorizonLabel(
                horizon_seconds=horizon_s,
                return_bps=_basis_points(final_close / price - 1),
                max_favorable_bps=_basis_points(max(highs) / price - 1),
                max_adverse_bps=_basis_points(min(lows) / price - 1),
                volume_ratio=volume_ratio,
            )
        )

    if not labels:
        return None

    return MarketReactionLabel(
        event_id=event.event_id,
        symbol=symbol,
        exchange=exchange,
        event_time=event_time,
        labels=tuple(labels),
        data_manifest_path=data_manifest_path,
        metadata={
            "entry_price": entry.open,
            "entry_price_source": "next_candle_open",
            "entry_candle_open_time": entry.open_time.isoformat(),
        },
    )


def build_labels_from_events(
    *,
    events_path: str | Path,
    candles_path: str | Path,
    output_path: str | Path,
    horizons_s: tuple[int, ...],
    exchange: str = "binance",
    symbol: str | None = None,
    default_quote_asset: str = "USDT",
    data_manifest_path: str | None = None,
    append: bool = False,
) -> dict[str, Any]:
    if not horizons_s:
        raise ValueError("at least one horizon is required")
    if any(horizon <= 0 for horizon in horizons_s):
        raise ValueError("horizons must be positive")

    candles = load_candles(candles_path)
    events = list(iter_events_jsonl(events_path))
    labels: list[MarketReactionLabel] = []
    skipped = {
        "missing_event_time": 0,
        "missing_symbol": 0,
        "no_candles": 0,
    }

    for event in events:
        if event.event_time is None:
            skipped["missing_event_time"] += 1
            continue

        event_symbol = symbol.upper() if symbol else _event_symbol(event, default_quote_asset)
        if not event_symbol:
            skipped["missing_symbol"] += 1
            continue

        label = build_market_reaction_label(
            event,
            candles=candles,
            horizons_s=tuple(sorted(set(horizons_s))),
            symbol=event_symbol,
            exchange=exchange,
            data_manifest_path=data_manifest_path,
        )
        if label is None:
            skipped["no_candles"] += 1
            continue
        labels.append(label)

    target = Path(output_path)
    if not append and target.exists():
        target.unlink()
    written = append_labels_jsonl(target, labels)
    return {
        "events": len(events),
        "candles": len(candles),
        "labels": len(labels),
        "written": written,
        "output": str(target),
        "horizons_s": list(sorted(set(horizons_s))),
        "skipped": skipped,
    }
