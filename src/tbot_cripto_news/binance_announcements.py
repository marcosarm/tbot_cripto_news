from __future__ import annotations

import html
import json
import re
import time
from datetime import datetime, timezone
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from .events import DirectionHint, NewsEvent, utc_now
from .feeds import strip_html
from .sources import SourceConfig
from .text_signals import extract_asset_symbols, extract_utc_event_time, infer_direction_hint


BINANCE_ARTICLE_DETAIL_URL = "https://www.binance.com/bapi/composite/v1/public/cms/article/detail/query"
BINANCE_ARTICLE_LIST_URL = "https://www.binance.com/bapi/composite/v1/public/cms/article/list/query"
BINANCE_SUPPORT_DETAIL_URL = "https://www.binance.com/en/support/announcement/detail"


def classify_binance_announcement(text: str) -> str:
    lower = re.sub(r"\s+", " ", text.lower())
    if any(term in lower for term in ("zero-fee", "zero fee", "trading promotion", "promotion period")):
        return "zero_fee_promotion"
    if any(term in lower for term in ("will delist", "delisting", "remove trading pairs", "trading pairs will be removed")):
        return "delisting"
    if any(term in lower for term in ("usd-m", "usds-m", "coin-m", "perpetual contract", "perpetual contracts", "futures will launch")):
        return "futures_listing"
    if any(term in lower for term in ("will list", "new listing", "list ") if term in lower):
        return "listing"
    if any(term in lower for term in ("launchpool", "launchpad")):
        return "launchpool"
    if any(term in lower for term in ("hoddler airdrops", "airdrop", "megadrop")):
        return "airdrop"
    if any(term in lower for term in ("system upgrade", "wallet maintenance", "network upgrade", "maintenance")):
        return "maintenance"
    if any(term in lower for term in ("simple earn", "staking", "savings")):
        return "earn_staking"
    return "other"


def binance_announcement_metadata(kind: str) -> dict[str, str]:
    return {
        "binance_event_kind": kind,
        "event_type": f"binance_{kind}",
    }


def binance_announcement_tags(kind: str, source_tags: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(sorted({*source_tags, "binance", kind, f"binance_{kind}"}))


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


def fetch_binance_article_list(
    *,
    page_no: int = 1,
    page_size: int = 50,
    timeout_seconds: float = 20.0,
) -> dict[str, Any]:
    if page_no < 1:
        raise ValueError("page_no must be >= 1")
    if page_size < 1:
        raise ValueError("page_size must be >= 1")
    query = urlencode({"type": 1, "pageNo": page_no, "pageSize": page_size})
    request = Request(
        f"{BINANCE_ARTICLE_LIST_URL}?{query}",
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
    if data.get("code") != "000000" or not isinstance(data.get("data"), dict):
        raise ValueError(f"Binance article list request failed for page {page_no}: {data!r}")
    return data


def _walk_article_list_catalogs(catalogs: Any, rows: list[dict[str, Any]]) -> None:
    if not isinstance(catalogs, list):
        return
    for catalog in catalogs:
        if not isinstance(catalog, dict):
            continue
        catalog_id = catalog.get("catalogId")
        catalog_name = catalog.get("catalogName")
        articles = catalog.get("articles")
        if isinstance(articles, list):
            for article in articles:
                if not isinstance(article, dict):
                    continue
                code = str(article.get("code") or "").strip()
                if not code:
                    continue
                rows.append(
                    {
                        "code": code,
                        "title": str(article.get("title") or "").strip(),
                        "releaseDate": article.get("releaseDate"),
                        "catalogId": catalog_id,
                        "catalogName": catalog_name,
                    }
                )
        _walk_article_list_catalogs(catalog.get("catalogs"), rows)


def extract_binance_article_list_items(payload: dict[str, Any]) -> list[dict[str, Any]]:
    data = payload.get("data") or {}
    rows: list[dict[str, Any]] = []
    _walk_article_list_catalogs(data.get("catalogs"), rows)
    return rows


def extract_binance_article_list_codes(payload: dict[str, Any]) -> list[str]:
    seen: set[str] = set()
    codes: list[str] = []
    for item in extract_binance_article_list_items(payload):
        code = str(item["code"])
        if code in seen:
            continue
        seen.add(code)
        codes.append(code)
    return codes


def extract_binance_article_list_candidate_codes(
    payload: dict[str, Any],
    *,
    event_types: set[str] | None = None,
) -> list[str]:
    allowed = event_types or set()
    seen: set[str] = set()
    codes: list[str] = []
    for item in extract_binance_article_list_items(payload):
        code = str(item["code"])
        if code in seen:
            continue
        if allowed:
            title_kind = classify_binance_announcement(str(item.get("title") or ""))
            if f"binance_{title_kind}" not in allowed and title_kind not in allowed:
                continue
        seen.add(code)
        codes.append(code)
    return codes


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
    event_kind = classify_binance_announcement(raw_text)
    metadata.update(binance_announcement_metadata(event_kind))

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
        tags=binance_announcement_tags(event_kind, source.tags),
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


def _is_retryable_http_error(exc: HTTPError) -> bool:
    return exc.code in {429, 500, 502, 503, 504}


def _call_with_http_retries(func, *, retries: int, retry_delay_seconds: float, **kwargs):
    attempts = retries + 1
    for attempt in range(attempts):
        try:
            return func(**kwargs)
        except HTTPError as exc:
            if not _is_retryable_http_error(exc) or attempt >= retries:
                raise
            if retry_delay_seconds > 0:
                time.sleep(retry_delay_seconds * (attempt + 1))
    raise RuntimeError("retry loop exited without returning or raising")


def collect_binance_article_list_source(
    source: SourceConfig,
    *,
    observed_at: datetime | None = None,
    limit: int | None = None,
    max_detail_candidates: int | None = None,
    exclude_article_codes: set[str] | None = None,
    page_size: int = 50,
    max_pages: int = 1,
    timeout_seconds: float = 20.0,
    request_delay_seconds: float = 0.0,
    detail_retries: int = 0,
    title_event_types: set[str] | None = None,
    skip_list_errors: bool = False,
    list_error_sink: list[dict[str, str]] | None = None,
    skip_detail_errors: bool = False,
    detail_error_sink: list[dict[str, str]] | None = None,
    detail_candidate_sink: list[str] | None = None,
    excluded_candidate_sink: list[str] | None = None,
    detail_attempt_sink: list[str] | None = None,
    list_fetcher=fetch_binance_article_list,
    detail_fetcher=fetch_binance_article_detail,
) -> list[NewsEvent]:
    if limit is not None and limit <= 0:
        return []
    if max_detail_candidates is not None and max_detail_candidates <= 0:
        return []
    if max_pages < 1:
        return []
    if request_delay_seconds < 0:
        raise ValueError("request_delay_seconds must be >= 0")
    if detail_retries < 0:
        raise ValueError("detail_retries must be >= 0")

    candidate_limit = max_detail_candidates if max_detail_candidates is not None else limit
    excluded_codes = exclude_article_codes or set()
    seen: set[str] = set()
    article_codes: list[str] = []
    for page_no in range(1, max_pages + 1):
        if page_no > 1 and request_delay_seconds > 0:
            time.sleep(request_delay_seconds)
        try:
            payload = _call_with_http_retries(
                list_fetcher,
                retries=detail_retries,
                retry_delay_seconds=request_delay_seconds,
                page_no=page_no,
                page_size=page_size,
                timeout_seconds=timeout_seconds,
            )
        except Exception as exc:
            if not skip_list_errors:
                raise
            if list_error_sink is not None:
                list_error_sink.append(
                    {
                        "page_no": str(page_no),
                        "error_type": type(exc).__name__,
                        "error": str(exc),
                    }
                )
            continue
        for article_code in extract_binance_article_list_candidate_codes(payload, event_types=title_event_types):
            if article_code in seen:
                continue
            seen.add(article_code)
            if article_code in excluded_codes:
                if excluded_candidate_sink is not None:
                    excluded_candidate_sink.append(article_code)
                continue
            article_codes.append(article_code)
            if candidate_limit is not None and len(article_codes) >= candidate_limit:
                break
        if candidate_limit is not None and len(article_codes) >= candidate_limit:
            break

    if detail_candidate_sink is not None:
        detail_candidate_sink.extend(article_codes)

    events: list[NewsEvent] = []
    for index, article_code in enumerate(article_codes):
        if limit is not None and len(events) >= limit:
            break
        if index > 0 and request_delay_seconds > 0:
            time.sleep(request_delay_seconds)
        if detail_attempt_sink is not None:
            detail_attempt_sink.append(article_code)
        try:
            events.append(
                parse_binance_article_detail_event(
                    _call_with_http_retries(
                        detail_fetcher,
                        retries=detail_retries,
                        retry_delay_seconds=request_delay_seconds,
                        article_code=article_code,
                        timeout_seconds=timeout_seconds,
                    ),
                    source,
                    observed_at=observed_at,
                )
            )
        except Exception as exc:
            if not skip_detail_errors:
                raise
            if detail_error_sink is not None:
                detail_error_sink.append(
                    {
                        "article_code": article_code,
                        "error_type": type(exc).__name__,
                        "error": str(exc),
                    }
                )
    return events
