from __future__ import annotations

import html
import json
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from .events import DirectionHint, NewsEvent, utc_now
from .feeds import strip_html
from .sources import SourceConfig
from .text_signals import extract_asset_symbols, extract_utc_event_time, infer_direction_hint


BINANCE_ARTICLE_DETAIL_URL = "https://www.binance.com/bapi/composite/v1/public/cms/article/detail/query"
BINANCE_SUPPORT_DETAIL_URL = "https://www.binance.com/en/support/announcement/detail"


def article_code_from_url(url: str) -> str:
    path = urlsplit(url).path.rstrip("/")
    code = path.rsplit("/", 1)[-1]
    if not re.fullmatch(r"[A-Za-z0-9]{16,80}", code):
        raise ValueError(f"could not extract Binance article code from URL: {url!r}")
    return code


def support_url_for_article_code(article_code: str) -> str:
    return f"{BINANCE_SUPPORT_DETAIL_URL}/{article_code}"


def fetch_binance_article_detail(article_code: str, *, timeout_seconds: float = 20.0) -> dict[str, Any]:
    url = f"{BINANCE_ARTICLE_DETAIL_URL}?articleCode={article_code}"
    request = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 tbot-cripto-news/0.1",
            "Accept": "application/json",
            "clienttype": "web",
        },
    )
    with urlopen(request, timeout=timeout_seconds) as response:
        payload = response.read()
        charset = response.headers.get_content_charset() or "utf-8"
    data = json.loads(payload.decode(charset, errors="replace"))
    if data.get("code") != "000000" or not data.get("data"):
        raise ValueError(f"Binance article detail request failed for {article_code!r}: {data!r}")
    return data


def _walk_cms_text(node: Any, chunks: list[str]) -> None:
    if isinstance(node, dict):
        text = node.get("text")
        if isinstance(text, str) and text.strip():
            chunks.append(text.strip())
        attr = node.get("attr")
        href = attr.get("href") if isinstance(attr, dict) else None
        if isinstance(href, str) and href.startswith("http"):
            chunks.append(href.strip())
        for child in node.get("child") or []:
            _walk_cms_text(child, chunks)
    elif isinstance(node, list):
        for item in node:
            _walk_cms_text(item, chunks)


def cms_body_to_text(body: str | dict[str, Any] | None) -> str:
    if not body:
        return ""
    if isinstance(body, str):
        try:
            parsed: Any = json.loads(body)
        except json.JSONDecodeError:
            return strip_html(body)
    else:
        parsed = body
    chunks: list[str] = []
    _walk_cms_text(parsed, chunks)
    return re.sub(r"\s+", " ", html.unescape(" ".join(chunks))).strip()


def _ms_to_utc(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    return datetime.fromtimestamp(int(value) / 1000, tz=timezone.utc)


def _promotion_period_event_time(text: str) -> tuple[datetime | None, str | None]:
    pattern = (
        r"Promotion Period:\s*"
        r"(20\d{2}-\d{2}-\d{2})\s+(\d{2}:\d{2})\s*"
        r"\(UTC\)\s*-\s*"
        r"(20\d{2}-\d{2}-\d{2})\s+(\d{2}:\d{2})\s*"
        r"\(UTC\)"
    )
    match = re.search(pattern, text, flags=re.IGNORECASE)
    if not match:
        return None, None
    return datetime.fromisoformat(f"{match.group(1)}T{match.group(2)}:00+00:00").astimezone(timezone.utc), "minute"


def _direction_hint(text: str) -> DirectionHint:
    lower = text.lower()
    if any(term in lower for term in ("zero-fee", "zero fee", "trading promotion", "promotion period")):
        return DirectionHint.VOLATILITY
    return infer_direction_hint(text)


def parse_binance_article_detail_event(
    payload: dict[str, Any],
    source: SourceConfig,
    *,
    observed_at: datetime | None = None,
) -> NewsEvent:
    article = payload.get("data") or {}
    article_code = str(article.get("code") or "")
    if not article_code:
        raise ValueError("Binance article payload does not include data.code")

    title = str(article.get("title") or "").strip()
    body_text = cms_body_to_text(article.get("body"))
    raw_text = re.sub(r"\s+", " ", f"{title} {body_text}".strip()).strip()
    if not raw_text:
        raise ValueError(f"Binance article {article_code!r} has no title/body text")

    published_at = _ms_to_utc(article.get("publishDate"))
    event_time, event_time_precision = _promotion_period_event_time(raw_text)
    if event_time is None:
        event_time, event_time_precision = extract_utc_event_time(raw_text)

    metadata = {
        "collector": source.collector,
        "source_id": source.source_id,
        "binance_article_code": article_code,
        "binance_article_id": article.get("id"),
        "binance_article_type": article.get("articleType"),
        "binance_catalog_id": article.get("firstCatalogId"),
        "binance_catalog_name": article.get("firstCatalogName"),
        "source_endpoint": BINANCE_ARTICLE_DETAIL_URL,
    }
    if event_time_precision:
        metadata["event_time_precision"] = event_time_precision

    return NewsEvent.create(
        observed_at=(observed_at or utc_now()).astimezone(timezone.utc),
        source_type=source.source_type,
        source_name=source.source_name,
        source_url=support_url_for_article_code(article_code),
        author_handle=source.author_handle,
        published_at=published_at,
        event_time=event_time,
        raw_text=raw_text,
        assets=extract_asset_symbols(raw_text, extra_assets=source.assets),
        raw_payload=payload,
        direction_hint=_direction_hint(raw_text),
        tags=source.tags,
        metadata=metadata,
    )


def collect_binance_article_detail_source(
    source: SourceConfig,
    *,
    article_codes: list[str],
    observed_at: datetime | None = None,
    limit: int | None = None,
    fetcher=fetch_binance_article_detail,
) -> list[NewsEvent]:
    selected_codes = article_codes[:limit] if limit is not None else article_codes
    return [
        parse_binance_article_detail_event(fetcher(article_code), source, observed_at=observed_at)
        for article_code in selected_codes
    ]
