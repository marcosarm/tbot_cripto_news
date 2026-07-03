from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from .events import NewsEvent
from .storage import iter_events_jsonl, iter_labels_jsonl


DATASET_COLUMNS = (
    "event_id",
    "symbol",
    "exchange",
    "horizon_seconds",
    "return_bps",
    "max_favorable_bps",
    "max_adverse_bps",
    "volume_ratio",
    "slippage_bps",
    "event_time",
    "published_at",
    "observed_at",
    "observed_lag_s",
    "source_id",
    "source_type",
    "source_name",
    "direction_hint",
    "asset_count",
    "assets",
    "tag_count",
    "tags",
    "text_length",
    "word_count",
    "event_hour_utc",
    "event_weekday_utc",
    "is_baseline",
    "data_manifest_path",
    "btengine_manifest_path",
)

SPLIT_NAMES = ("train", "validation", "test")


def _source_id(event: NewsEvent) -> str:
    return str(event.metadata.get("source_id") or event.source_name)


def _observed_lag_s(event: NewsEvent) -> int | None:
    reference_time = event.published_at or event.event_time
    if reference_time is None:
        return None
    return int((event.observed_at - reference_time).total_seconds())


def _text_word_count(text: str) -> int:
    return len([part for part in text.replace("\n", " ").split(" ") if part])


def build_research_rows(events_path: str | Path, labels_path: str | Path) -> list[dict[str, Any]]:
    events = {event.event_id: event for event in iter_events_jsonl(events_path)}
    rows: list[dict[str, Any]] = []
    for reaction in iter_labels_jsonl(labels_path):
        event = events.get(reaction.event_id)
        if event is None:
            continue

        event_time = event.event_time or reaction.event_time
        base = {
            "event_id": event.event_id,
            "symbol": reaction.symbol,
            "exchange": reaction.exchange,
            "event_time": event_time.isoformat() if event_time else None,
            "published_at": event.published_at.isoformat() if event.published_at else None,
            "observed_at": event.observed_at.isoformat(),
            "observed_lag_s": _observed_lag_s(event),
            "source_id": _source_id(event),
            "source_type": event.source_type.value,
            "source_name": event.source_name,
            "direction_hint": event.direction_hint.value,
            "asset_count": len(event.assets),
            "assets": "|".join(event.assets),
            "tag_count": len(event.tags),
            "tags": "|".join(event.tags),
            "text_length": len(event.raw_text),
            "word_count": _text_word_count(event.raw_text),
            "event_hour_utc": event_time.hour if event_time else None,
            "event_weekday_utc": event_time.weekday() if event_time else None,
            "is_baseline": bool(event.metadata.get("baseline", False)),
            "data_manifest_path": reaction.data_manifest_path,
            "btengine_manifest_path": reaction.btengine_manifest_path,
        }
        for label in reaction.labels:
            rows.append(
                {
                    **base,
                    "horizon_seconds": label.horizon_seconds,
                    "return_bps": label.return_bps,
                    "max_favorable_bps": label.max_favorable_bps,
                    "max_adverse_bps": label.max_adverse_bps,
                    "volume_ratio": label.volume_ratio,
                    "slippage_bps": label.slippage_bps,
                }
            )

    rows.sort(key=lambda row: (str(row["event_time"] or ""), str(row["event_id"]), int(row["horizon_seconds"])))
    return rows


def _normalize_dataset_format(path: str | Path, requested_format: str | None) -> str:
    if requested_format and requested_format != "auto":
        normalized_format = requested_format.lower()
    else:
        suffix = Path(path).suffix.lower()
        normalized_format = "jsonl" if suffix == ".jsonl" else "csv"
    if normalized_format not in {"csv", "jsonl"}:
        raise ValueError("dataset format must be csv, jsonl or auto")
    return normalized_format


def _dataset_columns(rows: list[dict[str, Any]]) -> list[str]:
    columns = list(DATASET_COLUMNS)
    seen = set(columns)
    for row in rows:
        for column in row:
            if column not in seen:
                columns.append(column)
                seen.add(column)
    return columns


def read_research_dataset(path: str | Path, input_format: str | None = None) -> list[dict[str, Any]]:
    normalized_format = _normalize_dataset_format(path, input_format)
    source = Path(path)
    if normalized_format == "csv":
        with source.open("r", encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))
    if normalized_format == "jsonl":
        with source.open("r", encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]
    raise ValueError("input_format must be csv, jsonl or auto")


def write_research_rows(
    rows: list[dict[str, Any]],
    output_path: str | Path,
    output_format: str = "csv",
) -> dict[str, Any]:
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    normalized_format = _normalize_dataset_format(target, output_format)
    columns = _dataset_columns(rows)
    if normalized_format == "csv":
        with target.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
    elif normalized_format == "jsonl":
        with target.open("w", encoding="utf-8", newline="\n") as handle:
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=True, sort_keys=True) + "\n")
    else:
        raise ValueError("output_format must be csv or jsonl")

    return {
        "output": str(target),
        "format": normalized_format,
        "rows": len(rows),
        "columns": columns,
    }


def write_research_dataset(
    *,
    events_path: str | Path,
    labels_path: str | Path,
    output_path: str | Path,
    output_format: str = "csv",
) -> dict[str, Any]:
    rows = build_research_rows(events_path, labels_path)
    output = write_research_rows(rows, output_path, output_format=output_format)
    return {
        **output,
        "events_path": str(Path(events_path)),
        "labels_path": str(Path(labels_path)),
    }


def _row_temporal_key(row: dict[str, Any]) -> str:
    for column in ("event_time", "published_at", "observed_at"):
        value = row.get(column)
        if value:
            return str(value)
    return "9999-12-31T23:59:59+00:00"


def _split_counts(total: int, train_ratio: float, validation_ratio: float) -> tuple[int, int, int]:
    if train_ratio < 0 or validation_ratio < 0:
        raise ValueError("split ratios must be non-negative")
    if train_ratio + validation_ratio > 1:
        raise ValueError("train_ratio + validation_ratio must be <= 1")
    train_count = int(total * train_ratio)
    validation_count = int(total * validation_ratio)
    test_count = total - train_count - validation_count
    return train_count, validation_count, test_count


def split_research_rows(
    rows: list[dict[str, Any]],
    *,
    train_ratio: float = 0.70,
    validation_ratio: float = 0.15,
) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for index, row in enumerate(rows):
        event_id = row.get("event_id")
        if not event_id:
            raise ValueError(f"dataset row {index} is missing event_id")
        grouped.setdefault(str(event_id), []).append(row)

    ordered_groups = sorted(
        grouped.items(),
        key=lambda item: (min(_row_temporal_key(row) for row in item[1]), item[0]),
    )
    train_count, validation_count, _ = _split_counts(len(ordered_groups), train_ratio, validation_ratio)
    boundaries = {
        "train": ordered_groups[:train_count],
        "validation": ordered_groups[train_count : train_count + validation_count],
        "test": ordered_groups[train_count + validation_count :],
    }
    return {
        split_name: [row for _, group_rows in groups for row in group_rows]
        for split_name, groups in boundaries.items()
    }


def split_research_dataset(
    *,
    input_path: str | Path,
    output_dir: str | Path,
    input_format: str | None = None,
    output_format: str | None = None,
    train_ratio: float = 0.70,
    validation_ratio: float = 0.15,
) -> dict[str, Any]:
    normalized_input_format = _normalize_dataset_format(input_path, input_format)
    normalized_output_format = (
        normalized_input_format
        if output_format is None or output_format == "auto"
        else _normalize_dataset_format(output_dir, output_format)
    )
    rows = read_research_dataset(input_path, input_format=normalized_input_format)
    split_rows = split_research_rows(rows, train_ratio=train_ratio, validation_ratio=validation_ratio)
    target_dir = Path(output_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    split_outputs: dict[str, dict[str, Any]] = {}
    for split_name in SPLIT_NAMES:
        path = target_dir / f"{split_name}.{normalized_output_format}"
        output = write_research_rows(split_rows[split_name], path, output_format=normalized_output_format)
        event_count = len({str(row["event_id"]) for row in split_rows[split_name]})
        split_outputs[split_name] = {
            "path": output["output"],
            "rows": output["rows"],
            "events": event_count,
        }

    return {
        "input": str(Path(input_path)),
        "input_format": normalized_input_format,
        "output_dir": str(target_dir),
        "format": normalized_output_format,
        "total_rows": len(rows),
        "total_events": len({str(row["event_id"]) for row in rows}),
        "train_ratio": train_ratio,
        "validation_ratio": validation_ratio,
        "test_ratio": 1 - train_ratio - validation_ratio,
        "splits": split_outputs,
    }
