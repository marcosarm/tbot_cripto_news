from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .events import NewsEvent, utc_now
from .storage import iter_events_jsonl


def file_sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _date_key(value: datetime | None) -> str:
    return value.date().isoformat() if value else "unknown"


def _month_key(value: datetime | None) -> str:
    return value.strftime("%Y-%m") if value else "unknown"


def _source_id(event: NewsEvent) -> str:
    return str(event.metadata.get("source_id") or event.source_name)


@dataclass(frozen=True, slots=True)
class DatasetManifest:
    data: dict[str, Any]

    def to_json(self) -> str:
        return json.dumps(self.data, ensure_ascii=True, sort_keys=True, indent=2) + "\n"

    def to_markdown(self) -> str:
        lines = [
            "# News Dataset Coverage",
            "",
            f"- Input: `{self.data['input_path']}`",
            f"- SHA256: `{self.data['input_sha256']}`",
            f"- Generated at: `{self.data['generated_at']}`",
            f"- Events: `{self.data['total_events']}`",
            f"- Duplicate event IDs: `{self.data['duplicate_event_ids']}`",
            f"- Duplicate dedupe keys: `{self.data['duplicate_dedupe_keys']}`",
            f"- Published range: `{self.data['published_at_min']}` to `{self.data['published_at_max']}`",
            f"- Event-time range: `{self.data['event_time_min']}` to `{self.data['event_time_max']}`",
            "",
            "## By Source",
            "",
            "| Source | Events | With Assets | With Published Time | With Event Time |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
        for row in self.data["by_source"]:
            lines.append(
                f"| {row['source_id']} | {row['events']} | {row['with_assets']} | "
                f"{row['with_published_at']} | {row['with_event_time']} |"
            )

        lines.extend(
            [
                "",
                "## By Asset",
                "",
                "| Asset | Events |",
                "| --- | ---: |",
            ]
        )
        for row in self.data["by_asset"]:
            lines.append(f"| {row['asset']} | {row['events']} |")

        lines.extend(
            [
                "",
                "## By Month",
                "",
                "| Month | Events |",
                "| --- | ---: |",
            ]
        )
        for row in self.data["by_month"]:
            lines.append(f"| {row['month']} | {row['events']} |")

        lines.extend(
            [
                "",
                "## Quality Flags",
                "",
                "| Flag | Count |",
                "| --- | ---: |",
            ]
        )
        for key, value in self.data["quality_flags"].items():
            lines.append(f"| {key} | {value} |")
        return "\n".join(lines) + "\n"


def build_dataset_manifest(
    events_path: str | Path,
    *,
    generated_at: datetime | None = None,
) -> DatasetManifest:
    path = Path(events_path)
    events = list(iter_events_jsonl(path))
    generated = (generated_at or utc_now()).astimezone(timezone.utc)

    by_source: dict[str, Counter] = defaultdict(Counter)
    asset_counts: Counter[str] = Counter()
    month_counts: Counter[str] = Counter()
    day_counts: Counter[str] = Counter()
    source_type_counts: Counter[str] = Counter()
    direction_counts: Counter[str] = Counter()
    event_ids: Counter[str] = Counter()
    dedupe_keys: Counter[str] = Counter()
    published_times: list[datetime] = []
    event_times: list[datetime] = []
    quality_flags: Counter[str] = Counter()

    for event in events:
        source_id = _source_id(event)
        by_source[source_id]["events"] += 1
        source_type_counts[event.source_type.value] += 1
        direction_counts[event.direction_hint.value] += 1
        event_ids[event.event_id] += 1
        dedupe_keys[event.dedupe_key] += 1

        if event.assets:
            by_source[source_id]["with_assets"] += 1
            for asset in event.assets:
                asset_counts[asset] += 1
        else:
            quality_flags["missing_assets"] += 1

        if event.published_at:
            by_source[source_id]["with_published_at"] += 1
            published_times.append(event.published_at)
            month_counts[_month_key(event.published_at)] += 1
            day_counts[_date_key(event.published_at)] += 1
        else:
            quality_flags["missing_published_at"] += 1
            month_counts["unknown"] += 1
            day_counts["unknown"] += 1

        if event.event_time:
            by_source[source_id]["with_event_time"] += 1
            event_times.append(event.event_time)
        else:
            quality_flags["missing_event_time"] += 1

        if not event.source_url:
            quality_flags["missing_source_url"] += 1
        if "source_id" not in event.metadata:
            quality_flags["missing_source_id_metadata"] += 1

    duplicate_event_ids = sum(count - 1 for count in event_ids.values() if count > 1)
    duplicate_dedupe_keys = sum(count - 1 for count in dedupe_keys.values() if count > 1)
    if duplicate_event_ids:
        quality_flags["duplicate_event_ids"] = duplicate_event_ids
    if duplicate_dedupe_keys:
        quality_flags["duplicate_dedupe_keys"] = duplicate_dedupe_keys

    data = {
        "schema_version": 1,
        "generated_at": generated.isoformat(),
        "input_path": str(path),
        "input_size_bytes": path.stat().st_size,
        "input_sha256": file_sha256(path),
        "total_events": len(events),
        "unique_event_ids": len(event_ids),
        "unique_dedupe_keys": len(dedupe_keys),
        "duplicate_event_ids": duplicate_event_ids,
        "duplicate_dedupe_keys": duplicate_dedupe_keys,
        "published_at_min": min(published_times).isoformat() if published_times else None,
        "published_at_max": max(published_times).isoformat() if published_times else None,
        "event_time_min": min(event_times).isoformat() if event_times else None,
        "event_time_max": max(event_times).isoformat() if event_times else None,
        "by_source": [
            {
                "source_id": source_id,
                "events": counts["events"],
                "with_assets": counts["with_assets"],
                "with_published_at": counts["with_published_at"],
                "with_event_time": counts["with_event_time"],
            }
            for source_id, counts in sorted(by_source.items())
        ],
        "by_asset": [{"asset": asset, "events": count} for asset, count in sorted(asset_counts.items())],
        "by_month": [{"month": month, "events": count} for month, count in sorted(month_counts.items())],
        "by_day": [{"day": day, "events": count} for day, count in sorted(day_counts.items())],
        "by_source_type": [
            {"source_type": source_type, "events": count} for source_type, count in sorted(source_type_counts.items())
        ],
        "by_direction_hint": [
            {"direction_hint": direction, "events": count} for direction, count in sorted(direction_counts.items())
        ],
        "quality_flags": dict(sorted(quality_flags.items())),
    }
    return DatasetManifest(data=data)


def write_manifest_outputs(
    manifest: DatasetManifest,
    *,
    manifest_path: str | Path,
    report_path: str | Path | None = None,
) -> dict[str, str]:
    manifest_target = Path(manifest_path)
    manifest_target.parent.mkdir(parents=True, exist_ok=True)
    manifest_target.write_text(manifest.to_json(), encoding="utf-8")
    outputs = {"manifest_path": str(manifest_target)}
    if report_path:
        report_target = Path(report_path)
        report_target.parent.mkdir(parents=True, exist_ok=True)
        report_target.write_text(manifest.to_markdown(), encoding="utf-8")
        outputs["report_path"] = str(report_target)
    return outputs
