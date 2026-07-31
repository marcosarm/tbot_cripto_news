from __future__ import annotations

import re
from datetime import datetime, timezone
from urllib.request import Request, urlopen

from .events import NewsEvent, SourceType, utc_now
from .sources import SourceConfig
from .text_signals import extract_asset_symbols, infer_direction_hint


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    raw = value.strip()
    if len(raw) == 8 and raw.isdigit():
        return datetime.strptime(raw, "%Y%m%d").replace(tzinfo=timezone.utc)
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    compact_match = re.fullmatch(r"(\d{8})T(\d{6})([+-]\d{2}:\d{2})?", raw)
    if compact_match:
        offset = compact_match.group(3) or "+00:00"
        return datetime.strptime(
            f"{compact_match.group(1)}T{compact_match.group(2)}{offset}",
            "%Y%m%dT%H%M%S%z",
        ).astimezone(timezone.utc)
    return datetime.fromisoformat(raw).astimezone(timezone.utc)


def _unfold_ics_lines(text: str) -> list[str]:
    lines: list[str] = []
    for raw_line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw_line.startswith((" ", "\t")) and lines:
            lines[-1] += raw_line[1:]
        elif raw_line:
            lines.append(raw_line)
    return lines


def _parse_ics_properties(block: list[str]) -> dict[str, str]:
    props: dict[str, str] = {}
    for line in block:
        if ":" not in line:
            continue
        key_part, value = line.split(":", 1)
        key = key_part.split(";", 1)[0].upper()
        props[key] = value.replace("\\n", " ").replace("\\,", ",").replace("\\;", ";").strip()
    return props


def parse_icalendar_events(
    ics_text: str,
    source: SourceConfig,
    observed_at: datetime | None = None,
) -> list[NewsEvent]:
    parsed_observed_at = (observed_at or utc_now()).astimezone(timezone.utc)
    events = []
    inside = False
    block: list[str] = []
    for line in _unfold_ics_lines(ics_text):
        upper = line.upper()
        if upper == "BEGIN:VEVENT":
            inside = True
            block = []
            continue
        if upper == "END:VEVENT" and inside:
            props = _parse_ics_properties(block)
            title = props.get("SUMMARY", "")
            description = props.get("DESCRIPTION", "")
            raw_text = " ".join(part for part in (title, description) if part).strip()
            if raw_text:
                event_time = _parse_datetime(props.get("DTSTART"))
                source_url = props.get("URL") or source.homepage_url
                raw_payload = {
                    "uid": props.get("UID"),
                    "summary": title,
                    "description": description,
                    "dtstart": props.get("DTSTART"),
                    "dtend": props.get("DTEND"),
                    "url": source_url,
                }
                metadata = {
                    "collector": source.collector,
                    "source_id": source.source_id,
                    "calendar_uid": props.get("UID"),
                    "event_time_precision": "day" if props.get("DTSTART", "").isdigit() else "minute",
                }
                events.append(
                    NewsEvent.create(
                        observed_at=parsed_observed_at,
                        source_type=source.source_type,
                        source_name=source.source_name,
                        source_url=source_url,
                        author_handle=source.author_handle,
                        published_at=None,
                        event_time=event_time,
                        raw_text=raw_text,
                        assets=extract_asset_symbols(raw_text, extra_assets=source.assets),
                        raw_payload=raw_payload,
                        direction_hint=infer_direction_hint(raw_text),
                        tags=source.tags,
                        metadata=metadata,
                    )
                )
            inside = False
            block = []
            continue
        if inside:
            block.append(line)
    return events


def parse_static_schedule_events(
    source: SourceConfig,
    observed_at: datetime | None = None,
) -> list[NewsEvent]:
    parsed_observed_at = (observed_at or utc_now()).astimezone(timezone.utc)
    items = source.metadata.get("schedule_items", [])
    if not isinstance(items, list):
        raise ValueError(f"source {source.source_id!r} metadata.schedule_items must be a list")

    events = []
    for item in items:
        title = str(item.get("title", "")).strip()
        description = str(item.get("description", "")).strip()
        if not title:
            raise ValueError(f"static schedule item in {source.source_id!r} is missing title")
        raw_text = " ".join(part for part in (title, description) if part).strip()
        event_time = _parse_datetime(item.get("event_time"))
        published_at = _parse_datetime(item.get("published_at"))
        source_url = item.get("source_url") or source.homepage_url
        assets = tuple(item.get("assets") or source.assets)
        raw_payload = dict(item)
        raw_payload["source_id"] = source.source_id
        metadata = {
            "collector": source.collector,
            "source_id": source.source_id,
            "schedule_id": item.get("schedule_id"),
            "event_type": item.get("event_type"),
            "status": item.get("status", "planned"),
            "event_time_precision": item.get("time_precision", "unknown"),
            "window_start": item.get("window_start"),
            "window_end": item.get("window_end"),
        }
        for metadata_key in (
            "activation_time_basis",
            "activation_block",
            "activation_epoch",
            "published_at_precision",
            "github_provenance_url",
            "github_provenance_status",
        ):
            if item.get(metadata_key) is not None:
                metadata[metadata_key] = item.get(metadata_key)
        events.append(
            NewsEvent.create(
                observed_at=parsed_observed_at,
                source_type=source.source_type,
                source_name=source.source_name,
                source_url=source_url,
                author_handle=source.author_handle,
                published_at=published_at,
                event_time=event_time,
                raw_text=raw_text,
                assets=assets,
                raw_payload=raw_payload,
                direction_hint=infer_direction_hint(raw_text),
                tags=source.tags,
                metadata=metadata,
            )
        )
    return events


def fetch_icalendar_text(url: str, *, timeout_seconds: float = 20.0) -> str:
    request = Request(url, headers={"User-Agent": "tbot-cripto-news/0.1"})
    with urlopen(request, timeout=timeout_seconds) as response:
        payload = response.read()
        charset = response.headers.get_content_charset() or "utf-8"
    return payload.decode(charset, errors="replace")


def collect_schedule_source(
    source: SourceConfig,
    *,
    observed_at: datetime | None = None,
    limit: int | None = None,
    fetcher=fetch_icalendar_text,
) -> list[NewsEvent]:
    if source.is_static_schedule_source:
        events = parse_static_schedule_events(source, observed_at=observed_at)
    elif source.is_icalendar_source:
        if not source.feed_url:
            raise ValueError(f"source {source.source_id!r} does not define feed_url")
        events = parse_icalendar_events(fetcher(source.feed_url), source, observed_at=observed_at)
    else:
        raise ValueError(f"source {source.source_id!r} is not a schedule source")
    return events[:limit] if limit is not None else events
