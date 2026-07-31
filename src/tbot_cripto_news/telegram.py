from __future__ import annotations

import html
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, urlopen

from .binance_announcements import (
    binance_announcement_metadata,
    binance_announcement_tags,
    classify_binance_announcement,
)
from .events import NewsEvent, utc_now
from .feeds import strip_html
from .sources import SourceConfig
from .text_signals import extract_asset_symbols, extract_utc_event_time, infer_direction_hint


def _clean_url(url: str | None) -> str | None:
    if not url:
        return None
    unescaped = html.unescape(html.unescape(url))
    parts = urlsplit(unescaped)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def _extract_first(pattern: str, text: str) -> str | None:
    match = re.search(pattern, text, flags=re.IGNORECASE | re.DOTALL)
    return match.group(1) if match else None


def parse_telegram_channel_events(
    html_text: str,
    source: SourceConfig,
    observed_at: datetime | None = None,
) -> list[NewsEvent]:
    parsed_observed_at = (observed_at or utc_now()).astimezone(timezone.utc)
    chunks = re.split(r'<div class="tgme_widget_message_wrap js-widget_message_wrap">', html_text)
    events = []
    for chunk in chunks[1:]:
        post_id = _extract_first(r'data-post="([^"]+)"', chunk)
        message_html = _extract_first(
            r'<div class="tgme_widget_message_text js-message_text"[^>]*>(.*?)</div>',
            chunk,
        )
        if not post_id or not message_html:
            continue
        raw_text = strip_html(message_html)
        if not raw_text:
            continue
        published_at_raw = _extract_first(r'<time datetime="([^"]+)"', chunk)
        published_at = datetime.fromisoformat(published_at_raw).astimezone(timezone.utc) if published_at_raw else None
        permalink = f"https://t.me/{post_id}"
        support_url = _clean_url(_extract_first(r'href="(https://www\.binance\.com/[^"]+?/support/announcement/detail/[^"]+)"', chunk))
        event_time, event_time_precision = extract_utc_event_time(raw_text)
        assets = extract_asset_symbols(raw_text, extra_assets=source.assets)
        raw_payload = {
            "channel_post": post_id,
            "permalink": permalink,
            "message_text": raw_text,
            "published_at": published_at.isoformat() if published_at else None,
            "support_url": support_url,
        }
        metadata = {
            "collector": source.collector,
            "source_id": source.source_id,
            "telegram_post": post_id,
            "telegram_permalink": permalink,
        }
        if support_url:
            metadata["support_url"] = support_url
        if event_time_precision:
            metadata["event_time_precision"] = event_time_precision
        tags = source.tags
        if source.source_id == "binance_announcements":
            event_kind = classify_binance_announcement(raw_text)
            metadata.update(binance_announcement_metadata(event_kind))
            tags = binance_announcement_tags(event_kind, source.tags)
        events.append(
            NewsEvent.create(
                observed_at=parsed_observed_at,
                source_type=source.source_type,
                source_name=source.source_name,
                source_url=support_url or permalink,
                author_handle=source.author_handle,
                published_at=published_at,
                event_time=event_time,
                raw_text=raw_text,
                assets=assets,
                raw_payload=raw_payload,
                direction_hint=infer_direction_hint(raw_text),
                tags=tags,
                metadata=metadata,
            )
        )
    return events


def fetch_telegram_channel_html(url: str, *, timeout_seconds: float = 20.0) -> str:
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 tbot-cripto-news/0.1"})
    with urlopen(request, timeout=timeout_seconds) as response:
        payload = response.read()
        charset = response.headers.get_content_charset() or "utf-8"
    return payload.decode(charset, errors="replace")


def collect_telegram_source(
    source: SourceConfig,
    *,
    observed_at: datetime | None = None,
    limit: int | None = None,
    fetcher=fetch_telegram_channel_html,
) -> list[NewsEvent]:
    if not source.is_telegram_source:
        raise ValueError(f"source {source.source_id!r} is not a Telegram source")
    channel_url = source.metadata.get("channel_url") or source.homepage_url
    if not channel_url:
        raise ValueError(f"source {source.source_id!r} does not define channel_url or homepage_url")
    events = parse_telegram_channel_events(fetcher(channel_url), source, observed_at=observed_at)
    return events[:limit] if limit is not None else events
