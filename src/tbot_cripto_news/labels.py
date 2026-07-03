from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


def ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("datetime values must be timezone-aware")
    return value.astimezone(timezone.utc)


@dataclass(frozen=True, slots=True)
class HorizonLabel:
    horizon_seconds: int
    return_bps: float
    max_favorable_bps: float
    max_adverse_bps: float
    volume_ratio: float | None = None
    slippage_bps: float | None = None

    def __post_init__(self) -> None:
        if self.horizon_seconds <= 0:
            raise ValueError("horizon_seconds must be positive")

    def to_dict(self) -> dict[str, Any]:
        return {
            "horizon_seconds": self.horizon_seconds,
            "return_bps": self.return_bps,
            "max_favorable_bps": self.max_favorable_bps,
            "max_adverse_bps": self.max_adverse_bps,
            "volume_ratio": self.volume_ratio,
            "slippage_bps": self.slippage_bps,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "HorizonLabel":
        return cls(
            horizon_seconds=int(data["horizon_seconds"]),
            return_bps=float(data["return_bps"]),
            max_favorable_bps=float(data["max_favorable_bps"]),
            max_adverse_bps=float(data["max_adverse_bps"]),
            volume_ratio=float(data["volume_ratio"]) if data.get("volume_ratio") is not None else None,
            slippage_bps=float(data["slippage_bps"]) if data.get("slippage_bps") is not None else None,
        )


@dataclass(frozen=True, slots=True)
class MarketReactionLabel:
    event_id: str
    symbol: str
    exchange: str
    event_time: datetime
    labels: tuple[HorizonLabel, ...]
    data_manifest_path: str | None = None
    btengine_manifest_path: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.labels:
            raise ValueError("labels must not be empty")
        object.__setattr__(self, "event_time", ensure_utc(self.event_time))
        object.__setattr__(self, "symbol", self.symbol.upper())
        object.__setattr__(self, "exchange", self.exchange.lower())

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "symbol": self.symbol,
            "exchange": self.exchange,
            "event_time": self.event_time.isoformat(),
            "labels": [label.to_dict() for label in self.labels],
            "data_manifest_path": self.data_manifest_path,
            "btengine_manifest_path": self.btengine_manifest_path,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MarketReactionLabel":
        return cls(
            event_id=data["event_id"],
            symbol=data["symbol"],
            exchange=data["exchange"],
            event_time=datetime.fromisoformat(data["event_time"]),
            labels=tuple(HorizonLabel.from_dict(item) for item in data["labels"]),
            data_manifest_path=data.get("data_manifest_path"),
            btengine_manifest_path=data.get("btengine_manifest_path"),
            metadata=dict(data.get("metadata", {})),
        )

    def to_json_line(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=True, sort_keys=True) + "\n"

    @classmethod
    def from_json_line(cls, line: str) -> "MarketReactionLabel":
        return cls.from_dict(json.loads(line))
