from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


class SourceType(str, Enum):
    X_POST = "x_post"
    OFFICIAL_BLOG = "official_blog"
    EXCHANGE_ANNOUNCEMENT = "exchange_announcement"
    PROJECT_CALENDAR = "project_calendar"
    GITHUB_RELEASE = "github_release"
    GITHUB_TAG = "github_tag"
    GITHUB_COMMIT = "github_commit"
    GOVERNANCE = "governance"
    SECURITY_ADVISORY = "security_advisory"
    NETWORK_INCIDENT = "network_incident"
    REGULATORY = "regulatory"
    UNKNOWN = "unknown"


class DirectionHint(str, Enum):
    BULLISH = "bullish"
    BEARISH = "bearish"
    VOLATILITY = "volatility"
    NEUTRAL = "neutral"
    MIXED = "mixed"
    UNKNOWN = "unknown"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("datetime values must be timezone-aware")
    return value.astimezone(timezone.utc)


def stable_json_hash(payload: Any) -> str:
    encoded = json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def normalize_asset(asset: str) -> str:
    normalized = asset.strip().upper()
    if not re.fullmatch(r"[A-Z0-9]{1,20}", normalized):
        raise ValueError(f"invalid asset symbol: {asset!r}")
    return normalized


def normalize_text_for_dedupe(text: str) -> str:
    collapsed = re.sub(r"\s+", " ", text.strip().lower())
    return re.sub(r"https?://\S+", "", collapsed).strip()


@dataclass(frozen=True, slots=True)
class NewsEvent:
    event_id: str
    observed_at: datetime
    source_type: SourceType
    source_name: str
    source_url: str | None
    raw_text: str
    assets: tuple[str, ...]
    raw_payload_hash: str
    dedupe_key: str
    author_handle: str | None = None
    published_at: datetime | None = None
    event_time: datetime | None = None
    language: str | None = None
    direction_hint: DirectionHint = DirectionHint.UNKNOWN
    tags: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def create(
        cls,
        *,
        observed_at: datetime,
        source_type: SourceType,
        source_name: str,
        raw_text: str,
        assets: list[str] | tuple[str, ...],
        raw_payload: Any,
        source_url: str | None = None,
        author_handle: str | None = None,
        published_at: datetime | None = None,
        event_time: datetime | None = None,
        language: str | None = None,
        direction_hint: DirectionHint = DirectionHint.UNKNOWN,
        tags: list[str] | tuple[str, ...] = (),
        metadata: dict[str, Any] | None = None,
    ) -> "NewsEvent":
        normalized_assets = tuple(sorted({normalize_asset(asset) for asset in assets}))
        raw_hash = stable_json_hash(raw_payload)
        dedupe_key = cls.build_dedupe_key(
            source_type=source_type,
            source_name=source_name,
            source_url=source_url,
            raw_text=raw_text,
            assets=normalized_assets,
        )
        event_id = stable_json_hash(
            {
                "dedupe_key": dedupe_key,
                "published_at": ensure_utc(published_at).isoformat() if published_at else None,
                "raw_payload_hash": raw_hash,
            }
        )
        return cls(
            event_id=event_id,
            observed_at=ensure_utc(observed_at),
            source_type=source_type,
            source_name=source_name.strip(),
            source_url=source_url,
            raw_text=raw_text,
            assets=normalized_assets,
            raw_payload_hash=raw_hash,
            dedupe_key=dedupe_key,
            author_handle=author_handle,
            published_at=ensure_utc(published_at) if published_at else None,
            event_time=ensure_utc(event_time) if event_time else None,
            language=language,
            direction_hint=direction_hint,
            tags=tuple(sorted({tag.strip().lower() for tag in tags if tag.strip()})),
            metadata=dict(metadata or {}),
        )

    @staticmethod
    def build_dedupe_key(
        *,
        source_type: SourceType,
        source_name: str,
        source_url: str | None,
        raw_text: str,
        assets: tuple[str, ...],
    ) -> str:
        canonical = {
            "source_type": source_type.value,
            "source_name": source_name.strip().lower(),
            "source_url": (source_url or "").strip().lower(),
            "text": normalize_text_for_dedupe(raw_text),
            "assets": list(assets),
        }
        return stable_json_hash(canonical)

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "observed_at": self.observed_at.isoformat(),
            "source_type": self.source_type.value,
            "source_name": self.source_name,
            "source_url": self.source_url,
            "author_handle": self.author_handle,
            "published_at": self.published_at.isoformat() if self.published_at else None,
            "event_time": self.event_time.isoformat() if self.event_time else None,
            "raw_text": self.raw_text,
            "language": self.language,
            "assets": list(self.assets),
            "direction_hint": self.direction_hint.value,
            "tags": list(self.tags),
            "raw_payload_hash": self.raw_payload_hash,
            "dedupe_key": self.dedupe_key,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "NewsEvent":
        return cls(
            event_id=data["event_id"],
            observed_at=datetime.fromisoformat(data["observed_at"]),
            source_type=SourceType(data["source_type"]),
            source_name=data["source_name"],
            source_url=data.get("source_url"),
            author_handle=data.get("author_handle"),
            published_at=datetime.fromisoformat(data["published_at"]) if data.get("published_at") else None,
            event_time=datetime.fromisoformat(data["event_time"]) if data.get("event_time") else None,
            raw_text=data["raw_text"],
            language=data.get("language"),
            assets=tuple(data["assets"]),
            direction_hint=DirectionHint(data.get("direction_hint", DirectionHint.UNKNOWN)),
            tags=tuple(data.get("tags", ())),
            raw_payload_hash=data["raw_payload_hash"],
            dedupe_key=data["dedupe_key"],
            metadata=dict(data.get("metadata", {})),
        )

    def to_json_line(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=True, sort_keys=True) + "\n"

    @classmethod
    def from_json_line(cls, line: str) -> "NewsEvent":
        return cls.from_dict(json.loads(line))
