from __future__ import annotations

from collections.abc import Iterable, Iterator
from pathlib import Path

from .events import NewsEvent
from .labels import MarketReactionLabel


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
    with Path(path).open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield NewsEvent.from_json_line(line)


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
    with Path(path).open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield MarketReactionLabel.from_json_line(line)
