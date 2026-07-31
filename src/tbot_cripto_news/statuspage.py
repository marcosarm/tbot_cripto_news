from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any
from urllib.request import Request, urlopen

from .events import DirectionHint, NewsEvent, utc_now
from .sources import SourceConfig


def parse_statuspage_datetime(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def statuspage_api_url(source: SourceConfig) -> str:
    configured = str(source.metadata.get("statuspage_api_url") or "").strip()
    if configured:
        return configured
    if not source.homepage_url:
        raise ValueError(f"statuspage_api_url or homepage_url is required for source {source.source_id!r}")
    return f"{source.homepage_url.rstrip('/')}/api/v2/incidents.json"


def fetch_statuspage_payload(url: str, *, timeout_seconds: float = 20.0) -> dict[str, Any]:
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "tbot-cripto-news/0.1"})
    with urlopen(request, timeout=timeout_seconds) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Statuspage API response must be a JSON object")
    return payload


def _first_public_update(incident: dict[str, Any]) -> dict[str, Any] | None:
    updates = incident.get("incident_updates")
    if not isinstance(updates, list):
        return None
    parsed_updates = [
        (parse_statuspage_datetime(update.get("created_at")), update)
        for update in updates
        if isinstance(update, dict)
    ]
    dated_updates = [(created_at, update) for created_at, update in parsed_updates if created_at is not None]
    if not dated_updates:
        return None
    return min(dated_updates, key=lambda item: item[0])[1]


def _component_names(incident: dict[str, Any]) -> tuple[str, ...]:
    components = incident.get("components")
    if not isinstance(components, list):
        return ()
    return tuple(
        dict.fromkeys(
            str(component.get("name") or "").strip()
            for component in components
            if isinstance(component, dict) and str(component.get("name") or "").strip()
        )
    )


def _matches_source_filters(incident: dict[str, Any], source: SourceConfig) -> bool:
    configured_impacts = source.metadata.get("statuspage_impacts")
    if configured_impacts:
        allowed_impacts = {str(value).strip().lower() for value in configured_impacts}
        if str(incident.get("impact") or "").strip().lower() not in allowed_impacts:
            return False

    configured_components = source.metadata.get("statuspage_component_names")
    if configured_components:
        allowed_components = {str(value).strip().lower() for value in configured_components}
        if not ({name.lower() for name in _component_names(incident)} & allowed_components):
            return False
    return True


def statuspage_incident_to_event(
    incident: dict[str, Any],
    *,
    source: SourceConfig,
    observed_at: datetime,
) -> NewsEvent | None:
    incident_id = str(incident.get("id") or "").strip()
    name = re.sub(r"\s+", " ", str(incident.get("name") or "")).strip()
    first_update = _first_public_update(incident)
    if not incident_id or not name or first_update is None:
        return None

    published_at = parse_statuspage_datetime(first_update.get("created_at"))
    if published_at is None:
        return None
    body = re.sub(r"\s+", " ", str(first_update.get("body") or "")).strip()
    raw_text = re.sub(r"\s+", " ", f"{name} {body}".strip()).strip()
    impact = str(incident.get("impact") or "unknown").strip().lower()
    components = _component_names(incident)
    symbols = [str(value).strip().upper() for value in source.metadata.get("symbols", []) if str(value).strip()]
    shortlink = str(incident.get("shortlink") or "").strip()
    fallback_url = f"{source.homepage_url.rstrip('/')}/incidents/{incident_id}" if source.homepage_url else None
    source_url = shortlink or fallback_url

    return NewsEvent.create(
        observed_at=observed_at,
        source_type=source.source_type,
        source_name=source.source_name,
        source_url=source_url,
        author_handle=source.author_handle,
        published_at=published_at,
        event_time=published_at,
        raw_text=raw_text,
        assets=source.assets,
        raw_payload=incident,
        direction_hint=DirectionHint.VOLATILITY,
        tags=tuple(source.tags) + ("statuspage", "incident", impact),
        metadata={
            "collector": source.collector,
            "source_id": source.source_id,
            "event_type": f"network_incident_{impact}",
            "event_family": "network_incident",
            "statuspage_incident_id": incident_id,
            "statuspage_impact": impact,
            "statuspage_status": incident.get("status"),
            "statuspage_incident_created_at": incident.get("created_at"),
            "statuspage_first_public_update_at": published_at.isoformat(),
            "statuspage_first_update_status": first_update.get("status"),
            "statuspage_resolved_at": incident.get("resolved_at"),
            "statuspage_component_names": list(components),
            "statuspage_component_ids": [
                str(component.get("id"))
                for component in incident.get("components", [])
                if isinstance(component, dict) and component.get("id")
            ],
            "statuspage_update_count": len(incident.get("incident_updates", [])),
            "symbols": symbols,
            "time_precision": "minute",
            "research_only": True,
            "real_trading": False,
            "promotion_claim": False,
        },
    )


def collect_statuspage_source(
    source: SourceConfig,
    *,
    observed_at: datetime | None = None,
    limit: int | None = None,
    timeout_seconds: float = 20.0,
    fetcher=fetch_statuspage_payload,
) -> list[NewsEvent]:
    if not source.is_statuspage_source:
        raise ValueError(f"source {source.source_id!r} is not a Statuspage source")
    parsed_observed_at = (observed_at or utc_now()).astimezone(timezone.utc)
    payload = fetcher(statuspage_api_url(source), timeout_seconds=timeout_seconds)
    incidents = payload.get("incidents")
    if not isinstance(incidents, list):
        raise ValueError("Statuspage API response must contain an incidents list")

    events = []
    for incident in incidents:
        if not isinstance(incident, dict) or not _matches_source_filters(incident, source):
            continue
        event = statuspage_incident_to_event(incident, source=source, observed_at=parsed_observed_at)
        if event is not None:
            events.append(event)
    events.sort(key=lambda event: event.event_time or event.published_at or event.observed_at, reverse=True)
    return events[:limit] if limit is not None else events
