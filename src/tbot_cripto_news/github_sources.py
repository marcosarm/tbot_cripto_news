from __future__ import annotations

import json
import math
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .events import DirectionHint, NewsEvent, SourceType, utc_now
from .feeds import strip_html
from .sources import SourceConfig


GITHUB_API_BASE_URL = "https://api.github.com"
DEFAULT_GITHUB_EVENTS = ("release", "tag", "commit")
MAX_GITHUB_PER_PAGE = 100


def parse_github_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _format_github_datetime(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        raise ValueError("GitHub window datetimes must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def github_repo_parts(source: SourceConfig) -> tuple[str, str]:
    owner = str(source.metadata.get("github_owner") or "").strip()
    repo = str(source.metadata.get("github_repo") or "").strip()
    full_name = str(source.metadata.get("github_repo_full_name") or "").strip()
    if full_name and not (owner and repo):
        if "/" not in full_name:
            raise ValueError(f"invalid github_repo_full_name for source {source.source_id!r}: {full_name!r}")
        owner, repo = full_name.split("/", 1)
    if not owner or not repo:
        raise ValueError(f"github_owner and github_repo are required for source {source.source_id!r}")
    return owner, repo


def github_event_types(source: SourceConfig) -> tuple[str, ...]:
    raw_types = source.metadata.get("github_event_types", DEFAULT_GITHUB_EVENTS)
    if isinstance(raw_types, str):
        values = [raw_types]
    elif isinstance(raw_types, list):
        values = [str(value) for value in raw_types]
    else:
        raise ValueError(f"github_event_types must be a string or list for source {source.source_id!r}")

    normalized = tuple(dict.fromkeys(value.strip().lower() for value in values if value.strip()))
    unsupported = sorted(set(normalized) - set(DEFAULT_GITHUB_EVENTS))
    if unsupported:
        raise ValueError(f"unsupported github_event_types for source {source.source_id!r}: {unsupported}")
    return normalized


def _github_api_get_json(url: str, *, timeout_seconds: float = 20.0, token: str | None = None) -> Any:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "tbot-cripto-news/0.1",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(url, headers=headers)
    with urlopen(request, timeout=timeout_seconds) as response:
        payload = response.read()
        charset = response.headers.get_content_charset() or "utf-8"
    return json.loads(payload.decode(charset, errors="replace"))


def _repo_api_url(owner: str, repo: str, endpoint: str, params: dict[str, Any] | None = None) -> str:
    suffix = endpoint.lstrip("/")
    url = f"{GITHUB_API_BASE_URL}/repos/{owner}/{repo}/{suffix}"
    if params:
        query = urlencode({key: value for key, value in params.items() if value is not None})
        if query:
            return f"{url}?{query}"
    return url


def _repo_html_url(owner: str, repo: str, suffix: str = "") -> str:
    suffix = suffix.strip("/")
    base = f"https://github.com/{owner}/{repo}"
    return f"{base}/{suffix}" if suffix else base


def _raw_text(*parts: str | None) -> str:
    return re.sub(r"\s+", " ", " ".join(part.strip() for part in parts if part and part.strip())).strip()


def _positive_int(value: Any, *, field_name: str) -> int:
    parsed = int(value)
    if parsed <= 0:
        raise ValueError(f"{field_name} must be positive")
    return parsed


def _per_event_limit(source: SourceConfig, *, limit: int | None, override: int | None) -> int:
    if override is not None:
        return _positive_int(override, field_name="per_event_limit")
    if "github_per_event_limit" in source.metadata:
        return _positive_int(source.metadata["github_per_event_limit"], field_name="github_per_event_limit")
    if limit is not None:
        return _positive_int(limit, field_name="limit")
    return 10


def _max_pages(source: SourceConfig, *, per_event_limit: int, override: int | None) -> int:
    default_pages = max(1, math.ceil(per_event_limit / MAX_GITHUB_PER_PAGE))
    if override is not None:
        return min(_positive_int(override, field_name="max_pages"), default_pages)
    if "github_max_pages" in source.metadata:
        return min(_positive_int(source.metadata["github_max_pages"], field_name="github_max_pages"), default_pages)
    return default_pages


def _event_reference_time(event: NewsEvent) -> datetime | None:
    return event.event_time or event.published_at


def _is_event_in_window(
    event: NewsEvent,
    *,
    since: datetime | None,
    until: datetime | None,
) -> bool:
    if since is None and until is None:
        return True
    reference_time = _event_reference_time(event)
    if reference_time is None:
        return False
    reference_time = reference_time.astimezone(timezone.utc)
    if since is not None and reference_time < since.astimezone(timezone.utc):
        return False
    if until is not None and reference_time > until.astimezone(timezone.utc):
        return False
    return True


def _fetch_paged_github_list(
    *,
    owner: str,
    repo: str,
    endpoint: str,
    params: dict[str, Any],
    per_event_limit: int,
    max_pages: int,
    timeout_seconds: float,
    token: str | None,
    fetcher,
) -> tuple[list[dict[str, Any]], str]:
    page_size = min(MAX_GITHUB_PER_PAGE, per_event_limit)
    payloads: list[dict[str, Any]] = []
    first_api_url = ""
    for page in range(1, max_pages + 1):
        api_url = _repo_api_url(owner, repo, endpoint, {**params, "per_page": page_size, "page": page})
        if not first_api_url:
            first_api_url = api_url
        batch = fetcher(api_url, timeout_seconds=timeout_seconds, token=token)
        if not isinstance(batch, list):
            break
        payloads.extend(payload for payload in batch if isinstance(payload, dict))
        if len(batch) < page_size or len(payloads) >= per_event_limit:
            break
    return payloads[:per_event_limit], first_api_url


def _base_metadata(
    source: SourceConfig,
    *,
    owner: str,
    repo: str,
    event_type: str,
    api_url: str,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    metadata = dict(source.metadata)
    metadata.update(
        {
            "collector": source.collector,
            "source_id": source.source_id,
            "event_type": f"github_{event_type}",
            "github_event_type": event_type,
            "github_owner": owner,
            "github_repo": repo,
            "github_repo_full_name": f"{owner}/{repo}",
            "github_api_url": api_url,
            "event_time_precision": "minute",
            "symbols": list(metadata.get("symbols", ())),
        }
    )
    if extra:
        metadata.update(extra)
    return metadata


def github_release_to_event(
    payload: dict[str, Any],
    source: SourceConfig,
    *,
    observed_at: datetime,
    owner: str,
    repo: str,
    api_url: str,
) -> NewsEvent | None:
    tag_name = str(payload.get("tag_name") or "").strip()
    name = str(payload.get("name") or "").strip()
    body = strip_html(str(payload.get("body") or ""))
    source_url = str(payload.get("html_url") or "").strip() or _repo_html_url(owner, repo, f"releases/tag/{tag_name}")
    published_at = (
        parse_github_datetime(str(payload.get("published_at") or ""))
        or parse_github_datetime(str(payload.get("created_at") or ""))
    )
    title = name or tag_name or "GitHub release"
    raw_text = _raw_text(title, body)
    if not raw_text:
        return None
    return NewsEvent.create(
        observed_at=observed_at,
        source_type=SourceType.GITHUB_RELEASE,
        source_name=source.source_name,
        source_url=source_url,
        author_handle=source.author_handle,
        published_at=published_at,
        event_time=published_at,
        raw_text=raw_text,
        assets=source.assets,
        raw_payload=payload,
        direction_hint=DirectionHint.UNKNOWN,
        tags=tuple(source.tags) + ("github", "release"),
        metadata=_base_metadata(
            source,
            owner=owner,
            repo=repo,
            event_type="release",
            api_url=api_url,
            extra={
                "github_release_id": payload.get("id"),
                "github_ref": tag_name,
                "github_prerelease": bool(payload.get("prerelease", False)),
                "github_draft": bool(payload.get("draft", False)),
            },
        ),
    )


def github_tag_to_event(
    payload: dict[str, Any],
    source: SourceConfig,
    *,
    observed_at: datetime,
    owner: str,
    repo: str,
    api_url: str,
) -> NewsEvent | None:
    ref_name = str(payload.get("ref") or "").strip()
    if not ref_name:
        return None
    object_payload = payload.get("object") if isinstance(payload.get("object"), dict) else {}
    sha = str(object_payload.get("sha") or "").strip()
    source_url = _repo_html_url(owner, repo, f"releases/tag/{ref_name}")
    raw_text = _raw_text(f"GitHub tag {ref_name}", f"{owner}/{repo}", sha)
    return NewsEvent.create(
        observed_at=observed_at,
        source_type=SourceType.GITHUB_TAG,
        source_name=source.source_name,
        source_url=source_url,
        author_handle=source.author_handle,
        raw_text=raw_text,
        assets=source.assets,
        raw_payload=payload,
        direction_hint=DirectionHint.UNKNOWN,
        tags=tuple(source.tags) + ("github", "tag"),
        metadata=_base_metadata(
            source,
            owner=owner,
            repo=repo,
            event_type="tag",
            api_url=api_url,
            extra={
                "github_ref": ref_name,
                "github_sha": sha,
                "event_time_precision": "observed_only",
            },
        ),
    )


def _commit_identity(payload: dict[str, Any], key: str) -> dict[str, Any]:
    commit = payload.get("commit") if isinstance(payload.get("commit"), dict) else {}
    identity = commit.get(key) if isinstance(commit.get(key), dict) else {}
    return identity


def github_commit_to_event(
    payload: dict[str, Any],
    source: SourceConfig,
    *,
    observed_at: datetime,
    owner: str,
    repo: str,
    api_url: str,
) -> NewsEvent | None:
    commit = payload.get("commit") if isinstance(payload.get("commit"), dict) else {}
    message = str(commit.get("message") or "").strip()
    sha = str(payload.get("sha") or "").strip()
    if not message or not sha:
        return None
    author = _commit_identity(payload, "author")
    committer = _commit_identity(payload, "committer")
    event_time = parse_github_datetime(str(author.get("date") or "")) or parse_github_datetime(
        str(committer.get("date") or "")
    )
    source_url = str(payload.get("html_url") or "").strip() or _repo_html_url(owner, repo, f"commit/{sha}")
    headline = message.splitlines()[0]
    raw_text = _raw_text(headline, f"{owner}/{repo}", sha[:12])
    return NewsEvent.create(
        observed_at=observed_at,
        source_type=SourceType.GITHUB_COMMIT,
        source_name=source.source_name,
        source_url=source_url,
        author_handle=source.author_handle,
        published_at=event_time,
        event_time=event_time,
        raw_text=raw_text,
        assets=source.assets,
        raw_payload=payload,
        direction_hint=DirectionHint.UNKNOWN,
        tags=tuple(source.tags) + ("github", "commit"),
        metadata=_base_metadata(
            source,
            owner=owner,
            repo=repo,
            event_type="commit",
            api_url=api_url,
            extra={
                "github_sha": sha,
                "github_author_name": author.get("name"),
                "github_committer_name": committer.get("name"),
            },
        ),
    )


def collect_github_source(
    source: SourceConfig,
    *,
    observed_at: datetime | None = None,
    limit: int | None = None,
    timeout_seconds: float = 20.0,
    token: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    per_event_limit: int | None = None,
    max_pages: int | None = None,
    fetcher=_github_api_get_json,
) -> list[NewsEvent]:
    if not source.is_github_source:
        raise ValueError(f"source {source.source_id!r} is not a github source")
    owner, repo = github_repo_parts(source)
    selected_types = github_event_types(source)
    parsed_since = since.astimezone(timezone.utc) if since is not None else None
    parsed_until = until.astimezone(timezone.utc) if until is not None else None
    if parsed_since is not None and parsed_until is not None and parsed_until < parsed_since:
        raise ValueError("until must be greater than or equal to since")
    resolved_per_event_limit = _per_event_limit(source, limit=limit, override=per_event_limit)
    resolved_max_pages = _max_pages(source, per_event_limit=resolved_per_event_limit, override=max_pages)
    parsed_observed_at = (observed_at or utc_now()).astimezone(timezone.utc)

    events: list[NewsEvent] = []
    if "release" in selected_types:
        payloads, api_url = _fetch_paged_github_list(
            owner=owner,
            repo=repo,
            endpoint="releases",
            params={},
            per_event_limit=resolved_per_event_limit,
            max_pages=resolved_max_pages,
            timeout_seconds=timeout_seconds,
            token=token,
            fetcher=fetcher,
        )
        for payload in payloads:
            event = github_release_to_event(
                payload,
                source,
                observed_at=parsed_observed_at,
                owner=owner,
                repo=repo,
                api_url=api_url,
            )
            if event is not None and _is_event_in_window(event, since=parsed_since, until=parsed_until):
                events.append(event)

    if "tag" in selected_types:
        api_url = _repo_api_url(owner, repo, "git/matching-refs/tags", None)
        payloads = fetcher(api_url, timeout_seconds=timeout_seconds, token=token)
        for payload in payloads[:resolved_per_event_limit] if isinstance(payloads, list) else []:
            event = github_tag_to_event(
                payload,
                source,
                observed_at=parsed_observed_at,
                owner=owner,
                repo=repo,
                api_url=api_url,
            )
            if event is not None and _is_event_in_window(event, since=parsed_since, until=parsed_until):
                events.append(event)

    if "commit" in selected_types:
        payloads, api_url = _fetch_paged_github_list(
            owner=owner,
            repo=repo,
            endpoint="commits",
            params={
                "sha": source.metadata.get("github_branch"),
                "since": _format_github_datetime(parsed_since),
                "until": _format_github_datetime(parsed_until),
            },
            per_event_limit=resolved_per_event_limit,
            max_pages=resolved_max_pages,
            timeout_seconds=timeout_seconds,
            token=token,
            fetcher=fetcher,
        )
        for payload in payloads:
            event = github_commit_to_event(
                payload,
                source,
                observed_at=parsed_observed_at,
                owner=owner,
                repo=repo,
                api_url=api_url,
            )
            if event is not None and _is_event_in_window(event, since=parsed_since, until=parsed_until):
                events.append(event)

    events.sort(
        key=lambda event: (
            event.event_time or event.published_at or event.observed_at,
            event.source_type.value,
            event.source_url or "",
        ),
        reverse=True,
    )
    return events[:limit] if limit is not None else events
