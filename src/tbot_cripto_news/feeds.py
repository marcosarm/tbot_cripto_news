from __future__ import annotations

import html
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from typing import Any
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from .events import DirectionHint, NewsEvent, utc_now
from .sources import SourceConfig


class _HTMLStripper(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._chunks: list[str] = []

    def handle_data(self, data: str) -> None:
        self._chunks.append(data)

    def text(self) -> str:
        return " ".join(part.strip() for part in self._chunks if part.strip())


def strip_html(value: str | None) -> str:
    if not value:
        return ""
    stripper = _HTMLStripper()
    stripper.feed(html.unescape(value))
    return re.sub(r"\s+", " ", stripper.text()).strip()


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _children(element: ElementTree.Element, name: str) -> list[ElementTree.Element]:
    return [child for child in list(element) if _local_name(child.tag) == name]


def _child(element: ElementTree.Element, name: str) -> ElementTree.Element | None:
    matches = _children(element, name)
    return matches[0] if matches else None


def _text(element: ElementTree.Element, name: str) -> str | None:
    child = _child(element, name)
    if child is None or child.text is None:
        return None
    return child.text.strip()


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    raw = value.strip()
    try:
        parsed = parsedate_to_datetime(raw)
    except (TypeError, ValueError):
        parsed = None
    if parsed is None:
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _atom_link(entry: ElementTree.Element) -> str | None:
    links = _children(entry, "link")
    for link in links:
        if link.attrib.get("rel", "alternate") == "alternate" and link.attrib.get("href"):
            return link.attrib["href"]
    for link in links:
        if link.attrib.get("href"):
            return link.attrib["href"]
    return None


def _rss_events(root: ElementTree.Element, source: SourceConfig, observed_at: datetime) -> list[NewsEvent]:
    channel = _child(root, "channel")
    if channel is None:
        return []

    events = []
    for item in _children(channel, "item"):
        title = _text(item, "title") or ""
        description = strip_html(_text(item, "description") or _text(item, "encoded"))
        link = _text(item, "link") or _text(item, "guid")
        published_at = _parse_datetime(_text(item, "pubDate") or _text(item, "date"))
        raw_text = re.sub(r"\s+", " ", f"{title} {description}".strip()).strip()
        if not raw_text:
            continue
        raw_payload = {
            "feed_type": "rss",
            "guid": _text(item, "guid"),
            "title": title,
            "description": description,
            "link": link,
            "published_at": published_at.isoformat() if published_at else None,
        }
        events.append(
            NewsEvent.create(
                observed_at=observed_at,
                source_type=source.source_type,
                source_name=source.source_name,
                source_url=link or source.homepage_url,
                author_handle=source.author_handle,
                published_at=published_at,
                raw_text=raw_text,
                assets=source.assets,
                raw_payload=raw_payload,
                direction_hint=DirectionHint.UNKNOWN,
                tags=source.tags,
                metadata={
                    "collector": source.collector,
                    "source_id": source.source_id,
                    "feed_entry_id": raw_payload["guid"] or link,
                },
            )
        )
    return events


def _atom_events(root: ElementTree.Element, source: SourceConfig, observed_at: datetime) -> list[NewsEvent]:
    events = []
    for entry in _children(root, "entry"):
        title = _text(entry, "title") or ""
        summary = strip_html(_text(entry, "summary") or _text(entry, "content"))
        link = _atom_link(entry) or _text(entry, "id")
        published_at = _parse_datetime(_text(entry, "published") or _text(entry, "updated"))
        raw_text = re.sub(r"\s+", " ", f"{title} {summary}".strip()).strip()
        if not raw_text:
            continue
        raw_payload: dict[str, Any] = {
            "feed_type": "atom",
            "id": _text(entry, "id"),
            "title": title,
            "summary": summary,
            "link": link,
            "published_at": published_at.isoformat() if published_at else None,
        }
        events.append(
            NewsEvent.create(
                observed_at=observed_at,
                source_type=source.source_type,
                source_name=source.source_name,
                source_url=link or source.homepage_url,
                author_handle=source.author_handle,
                published_at=published_at,
                raw_text=raw_text,
                assets=source.assets,
                raw_payload=raw_payload,
                direction_hint=DirectionHint.UNKNOWN,
                tags=source.tags,
                metadata={
                    "collector": source.collector,
                    "source_id": source.source_id,
                    "feed_entry_id": raw_payload["id"] or link,
                },
            )
        )
    return events


def parse_feed_events(xml_text: str, source: SourceConfig, observed_at: datetime | None = None) -> list[NewsEvent]:
    parsed_observed_at = (observed_at or utc_now()).astimezone(timezone.utc)
    root = ElementTree.fromstring(xml_text)
    root_name = _local_name(root.tag)
    if root_name == "rss":
        return _rss_events(root, source, parsed_observed_at)
    if root_name == "feed":
        return _atom_events(root, source, parsed_observed_at)
    raise ValueError(f"unsupported feed root element: {root_name!r}")


def fetch_feed_text(url: str, *, timeout_seconds: float = 20.0) -> str:
    request = Request(url, headers={"User-Agent": "tbot-cripto-news/0.1"})
    with urlopen(request, timeout=timeout_seconds) as response:
        payload = response.read()
        charset = response.headers.get_content_charset() or "utf-8"
    return payload.decode(charset, errors="replace")


def collect_feed_source(
    source: SourceConfig,
    *,
    observed_at: datetime | None = None,
    limit: int | None = None,
    fetcher=fetch_feed_text,
) -> list[NewsEvent]:
    if not source.is_feed_source:
        raise ValueError(f"source {source.source_id!r} is not a feed source")
    if not source.feed_url:
        raise ValueError(f"source {source.source_id!r} does not define feed_url")
    events = parse_feed_events(fetcher(source.feed_url), source, observed_at=observed_at)
    return events[:limit] if limit is not None else events
