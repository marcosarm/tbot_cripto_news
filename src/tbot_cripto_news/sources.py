from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

from .events import SourceType, normalize_asset


class CollectorType(str, Enum):
    RSS = "rss"
    ATOM = "atom"
    RSS_ATOM = "rss_atom"
    BINANCE_ANNOUNCEMENTS = "binance_announcements"
    HTML_CHANGELOG = "html_changelog"
    ICALENDAR = "icalendar"
    STATIC_SCHEDULE = "static_schedule"
    TELEGRAM_PUBLIC_CHANNEL = "telegram_public_channel"
    GITHUB_API = "github_api"
    STATUSPAGE_API = "statuspage_api"


FEED_COLLECTORS = {CollectorType.RSS.value, CollectorType.ATOM.value, CollectorType.RSS_ATOM.value}
ICALENDAR_COLLECTORS = {CollectorType.ICALENDAR.value}
STATIC_SCHEDULE_COLLECTORS = {CollectorType.STATIC_SCHEDULE.value}
TELEGRAM_COLLECTORS = {CollectorType.TELEGRAM_PUBLIC_CHANNEL.value, CollectorType.BINANCE_ANNOUNCEMENTS.value}
GITHUB_COLLECTORS = {CollectorType.GITHUB_API.value}
STATUSPAGE_COLLECTORS = {CollectorType.STATUSPAGE_API.value}


@dataclass(frozen=True, slots=True)
class SourceConfig:
    source_id: str
    source_name: str
    source_type: SourceType
    collector: str
    enabled: bool
    assets: tuple[str, ...] = ()
    homepage_url: str | None = None
    feed_url: str | None = None
    author_handle: str | None = None
    tags: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[a-z0-9][a-z0-9_]{1,80}", self.source_id):
            raise ValueError(f"invalid source_id: {self.source_id!r}")
        if not self.source_name.strip():
            raise ValueError("source_name must not be empty")
        if self.collector in FEED_COLLECTORS | ICALENDAR_COLLECTORS and not self.feed_url:
            raise ValueError(f"feed_url is required for feed source {self.source_id!r}")
        object.__setattr__(self, "source_name", self.source_name.strip())
        object.__setattr__(self, "assets", tuple(sorted({normalize_asset(asset) for asset in self.assets})))
        object.__setattr__(self, "tags", tuple(sorted({tag.strip().lower() for tag in self.tags if tag.strip()})))
        object.__setattr__(self, "metadata", dict(self.metadata))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SourceConfig":
        return cls(
            source_id=data["source_id"],
            source_name=data["source_name"],
            source_type=SourceType(data["source_type"]),
            collector=str(data["collector"]),
            enabled=bool(data.get("enabled", True)),
            assets=tuple(data.get("assets", ())),
            homepage_url=data.get("homepage_url"),
            feed_url=data.get("feed_url"),
            author_handle=data.get("author_handle"),
            tags=tuple(data.get("tags", ())),
            metadata=dict(data.get("metadata", {})),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "source_name": self.source_name,
            "source_type": self.source_type.value,
            "collector": self.collector,
            "enabled": self.enabled,
            "assets": list(self.assets),
            "homepage_url": self.homepage_url,
            "feed_url": self.feed_url,
            "author_handle": self.author_handle,
            "tags": list(self.tags),
            "metadata": self.metadata,
        }

    @property
    def is_feed_source(self) -> bool:
        return self.collector in FEED_COLLECTORS

    @property
    def is_icalendar_source(self) -> bool:
        return self.collector in ICALENDAR_COLLECTORS

    @property
    def is_static_schedule_source(self) -> bool:
        return self.collector in STATIC_SCHEDULE_COLLECTORS

    @property
    def is_telegram_source(self) -> bool:
        return self.collector in TELEGRAM_COLLECTORS

    @property
    def is_github_source(self) -> bool:
        return self.collector in GITHUB_COLLECTORS

    @property
    def is_statuspage_source(self) -> bool:
        return self.collector in STATUSPAGE_COLLECTORS


def load_sources(path: str | Path) -> list[SourceConfig]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("source registry must be a JSON list")
    sources = [SourceConfig.from_dict(item) for item in data]
    source_ids = [source.source_id for source in sources]
    duplicates = sorted({source_id for source_id in source_ids if source_ids.count(source_id) > 1})
    if duplicates:
        raise ValueError(f"duplicate source_id values: {duplicates}")
    return sources


def select_sources(
    sources: list[SourceConfig],
    *,
    source_ids: set[str] | None = None,
    collector_types: set[str] | None = None,
    include_disabled: bool = False,
    feed_only: bool = False,
) -> list[SourceConfig]:
    known_ids = {source.source_id for source in sources}
    if source_ids:
        missing = sorted(source_ids - known_ids)
        if missing:
            raise ValueError(f"unknown source_id values: {missing}")

    selected = []
    for source in sources:
        if source_ids and source.source_id not in source_ids:
            continue
        if not include_disabled and not source.enabled:
            continue
        if collector_types and source.collector not in collector_types:
            continue
        if feed_only and not source.is_feed_source:
            continue
        selected.append(source)
    return selected
