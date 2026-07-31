from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any

from .events import NewsEvent
from .storage import iter_events_jsonl


GITHUB_IMPACT_COLUMNS = (
    "event_id",
    "event_time",
    "published_at",
    "source_id",
    "source_type",
    "github_event_type",
    "github_owner",
    "github_repo",
    "github_ref",
    "github_sha",
    "assets",
    "symbols",
    "impact_score",
    "impact_tier",
    "keep_for_research",
    "positive_reasons",
    "negative_reasons",
    "raw_text",
    "source_url",
    "research_only",
    "real_trading",
    "promotion_claim",
)

GITHUB_EVENT_BASE_WEIGHTS = {
    "github_release": 4,
    "github_tag": 2,
    "github_commit": 0,
}

HIGH_IMPACT_TERMS = {
    "mainnet": 4,
    "hard fork": 4,
    "fork": 2,
    "upgrade": 3,
    "release": 3,
    "security": 3,
    "critical": 3,
    "consensus": 3,
    "validator": 3,
    "validators": 3,
    "stake": 2,
    "staking": 2,
    "runtime": 2,
    "protocol": 2,
    "network": 2,
    "performance": 2,
    "throughput": 2,
    "latency": 2,
    "quic": 2,
    "turbine": 2,
    "gossip": 2,
    "votor": 2,
    "alpenglow": 2,
    "alpentick": 2,
    "epoch": 2,
    "snapshot": 2,
    "rpc": 1,
    "fee": 1,
    "fees": 1,
    "congestion": 2,
    "block": 1,
    "bank": 1,
}

NOISE_TERMS = {
    "test": -2,
    "testnet": -4,
    "tests": -2,
    "ci": -2,
    "lint": -2,
    "format": -2,
    "docs": -2,
    "readme": -2,
    "typo": -2,
    "refactor": -1,
    "chore": -1,
    "cleanup": -1,
    "comment": -1,
    "benchmark": -1,
    "example": -1,
    "dependency": -1,
    "dependencies": -1,
    "bump": -1,
}

HIGH_IMPACT_PATH_PARTS = {
    "accounts": 2,
    "banking": 2,
    "blockstore": 2,
    "consensus": 3,
    "core": 2,
    "gossip": 2,
    "ledger": 2,
    "program-runtime": 2,
    "quic": 2,
    "replay": 2,
    "rpc": 1,
    "runtime": 2,
    "svm": 2,
    "tpu": 2,
    "validator": 3,
    "votor": 2,
}

NOISE_PATH_PARTS = {
    ".github": -2,
    "benches": -1,
    "ci": -2,
    "client": -1,
    "docs": -2,
    "examples": -1,
    "scripts": -1,
    "sdk": -1,
    "test": -2,
    "tests": -2,
}


def normalize_github_event_type(value: str) -> str:
    normalized = value.strip().lower()
    if normalized in {"release", "tag", "commit"}:
        return f"github_{normalized}"
    return normalized


def _github_event_type(event: NewsEvent) -> str:
    metadata_type = event.metadata.get("event_type") or event.metadata.get("github_event_type")
    if metadata_type:
        return normalize_github_event_type(str(metadata_type))
    return normalize_github_event_type(event.source_type.value)


def _symbols(event: NewsEvent) -> tuple[str, ...]:
    values = event.metadata.get("symbols")
    if isinstance(values, list):
        return tuple(dict.fromkeys(str(value).strip().upper() for value in values if str(value).strip()))
    value = event.metadata.get("symbol")
    if value:
        return (str(value).strip().upper(),)
    return ()


def _source_id(event: NewsEvent) -> str:
    return str(event.metadata.get("source_id") or event.source_name)


def _contains_term(text: str, term: str) -> bool:
    if " " in term or "-" in term:
        return term in text
    return re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", text) is not None


def _path_parts(text: str) -> set[str]:
    parts: set[str] = set()
    for token in re.findall(r"(?<!https:)(?<!http:)\b[a-z0-9_.-]+(?:/[a-z0-9_.-]+)+", text):
        parts.update(part for part in token.split("/") if part)
    for match in re.finditer(r"\b([a-z0-9_.-]+):", text):
        parts.add(match.group(1))
    return parts


def _impact_tier(score: int) -> str:
    if score >= 6:
        return "high"
    if score >= 3:
        return "medium"
    if score >= 1:
        return "low"
    return "noise"


def score_github_event_impact(
    event: NewsEvent,
    *,
    min_impact_score: int = 3,
) -> dict[str, Any]:
    event_type = _github_event_type(event)
    score = GITHUB_EVENT_BASE_WEIGHTS.get(event_type, 0)
    positive_reasons: list[str] = []
    negative_reasons: list[str] = []
    if score:
        positive_reasons.append(f"event_type:{event_type}:{score:+d}")

    text = event.raw_text.lower()
    for term, weight in HIGH_IMPACT_TERMS.items():
        if _contains_term(text, term):
            score += weight
            positive_reasons.append(f"term:{term}:{weight:+d}")
    for term, weight in NOISE_TERMS.items():
        if _contains_term(text, term):
            score += weight
            negative_reasons.append(f"term:{term}:{weight:+d}")

    for part in sorted(_path_parts(text)):
        if part in HIGH_IMPACT_PATH_PARTS:
            weight = HIGH_IMPACT_PATH_PARTS[part]
            score += weight
            positive_reasons.append(f"path:{part}:{weight:+d}")
        if part in NOISE_PATH_PARTS:
            weight = NOISE_PATH_PARTS[part]
            score += weight
            negative_reasons.append(f"path:{part}:{weight:+d}")

    if "official" in {tag.lower() for tag in event.tags}:
        score += 1
        positive_reasons.append("tag:official:+1")
    if bool(event.metadata.get("github_prerelease")):
        score -= 1
        negative_reasons.append("metadata:prerelease:-1")
    forced_block = bool(event.metadata.get("github_draft"))
    if forced_block:
        score -= 5
        negative_reasons.append("metadata:draft:-5")

    return {
        "event_id": event.event_id,
        "event_time": event.event_time.isoformat() if event.event_time else None,
        "published_at": event.published_at.isoformat() if event.published_at else None,
        "source_id": _source_id(event),
        "source_type": event.source_type.value,
        "github_event_type": event_type,
        "github_owner": event.metadata.get("github_owner"),
        "github_repo": event.metadata.get("github_repo"),
        "github_ref": event.metadata.get("github_ref"),
        "github_sha": event.metadata.get("github_sha"),
        "assets": "|".join(event.assets),
        "symbols": "|".join(_symbols(event)),
        "impact_score": score,
        "impact_tier": _impact_tier(score),
        "keep_for_research": score >= min_impact_score and not forced_block,
        "positive_reasons": "|".join(positive_reasons),
        "negative_reasons": "|".join(negative_reasons),
        "raw_text": event.raw_text,
        "source_url": event.source_url,
        "research_only": True,
        "real_trading": False,
        "promotion_claim": False,
    }


def _event_matches_filters(
    event: NewsEvent,
    *,
    assets: set[str] | None,
    symbols: set[str] | None,
    event_types: set[str] | None,
) -> bool:
    if event.metadata.get("collector") != "github_api" and "github" not in {tag.lower() for tag in event.tags}:
        return False
    if assets is not None and not ({asset.upper() for asset in event.assets} & assets):
        return False
    if symbols is not None and not (set(_symbols(event)) & symbols):
        return False
    if event_types is not None and _github_event_type(event) not in event_types:
        return False
    return True


def _write_csv(path: str | Path, rows: list[dict[str, Any]]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=GITHUB_IMPACT_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _write_events_jsonl(path: str | Path, events: list[NewsEvent]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="\n") as handle:
        for event in events:
            handle.write(event.to_json_line())


def write_github_impact_markdown_report(
    *,
    report_output_path: str | Path,
    input_path: str | Path,
    score_output_path: str | Path,
    events_output_path: str | Path,
    rows: list[dict[str, Any]],
    kept_rows: list[dict[str, Any]],
    min_impact_score: int,
    max_top_rows: int = 20,
) -> dict[str, Any]:
    target = Path(report_output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tier_counts = {tier: sum(1 for row in rows if row["impact_tier"] == tier) for tier in ("high", "medium", "low", "noise")}
    top_rows = kept_rows[:max_top_rows]
    lines = [
        "# GitHub Impact Filter",
        "",
        "## Scope",
        "",
        f"- input: `{Path(input_path)}`",
        f"- score_output: `{Path(score_output_path)}`",
        f"- events_output: `{Path(events_output_path)}`",
        f"- scored_events: {len(rows)}",
        f"- kept_events: {len(kept_rows)}",
        f"- min_impact_score: {min_impact_score}",
        f"- high: {tier_counts['high']}",
        f"- medium: {tier_counts['medium']}",
        f"- low: {tier_counts['low']}",
        f"- noise: {tier_counts['noise']}",
        "",
        "## Boundary",
        "",
        "- mode: research_only",
        "- real_trading: false",
        "- promotion_claim: false",
        "",
        "## Kept Events",
        "",
        "| rank | event_time | source_id | type | assets | symbols | score | tier | positive reasons | negative reasons | text |",
        "| ---: | --- | --- | --- | --- | --- | ---: | --- | --- | --- | --- |",
    ]
    if top_rows:
        for index, row in enumerate(top_rows, start=1):
            lines.append(
                "| "
                + " | ".join(
                    [
                        str(index),
                        str(row.get("event_time") or ""),
                        str(row.get("source_id") or ""),
                        str(row.get("github_event_type") or ""),
                        str(row.get("assets") or ""),
                        str(row.get("symbols") or ""),
                        str(row.get("impact_score") or ""),
                        str(row.get("impact_tier") or ""),
                        str(row.get("positive_reasons") or "").replace("|", ", "),
                        str(row.get("negative_reasons") or "").replace("|", ", "),
                        str(row.get("raw_text") or "").replace("|", "/")[:140],
                    ]
                )
                + " |"
            )
    else:
        lines.append("|  |  |  |  |  |  |  |  |  |  |  |")
    lines.extend(
        [
            "",
            "## Interpretation",
            "",
            "- This filter is a deterministic research triage for GitHub events.",
            "- Positive terms prioritize releases, protocol/runtime/consensus/network/security changes and official sources.",
            "- Negative terms penalize tests, docs, CI, formatting, dependency bumps and other low-impact maintenance.",
            "- Kept events are candidates for another sensitivity-vs-control pass; they are not trading signals.",
            "",
        ]
    )
    target.write_text("\n".join(lines), encoding="utf-8")
    return {"report_output": str(target), "top_rows": len(top_rows)}


def build_github_impact_report(
    *,
    input_path: str | Path,
    score_output_path: str | Path,
    events_output_path: str | Path,
    report_output_path: str | Path | None = None,
    min_impact_score: int = 3,
    assets: set[str] | None = None,
    symbols: set[str] | None = None,
    event_types: set[str] | None = None,
) -> dict[str, Any]:
    if min_impact_score < 0:
        raise ValueError("min_impact_score must be non-negative")
    normalized_assets = {asset.upper() for asset in assets} if assets else None
    normalized_symbols = {symbol.upper() for symbol in symbols} if symbols else None
    normalized_event_types = {normalize_github_event_type(value) for value in event_types} if event_types else None

    rows: list[dict[str, Any]] = []
    kept_events: list[NewsEvent] = []
    for event in iter_events_jsonl(input_path):
        if not _event_matches_filters(
            event,
            assets=normalized_assets,
            symbols=normalized_symbols,
            event_types=normalized_event_types,
        ):
            continue
        row = score_github_event_impact(event, min_impact_score=min_impact_score)
        rows.append(row)
        if row["keep_for_research"]:
            kept_events.append(event)

    rows.sort(
        key=lambda row: (
            not bool(row["keep_for_research"]),
            -int(row["impact_score"]),
            str(row["event_time"] or ""),
            str(row["event_id"]),
        )
    )
    kept_ids = {str(row["event_id"]) for row in rows if row["keep_for_research"]}
    kept_events = [event for event in kept_events if event.event_id in kept_ids]
    kept_events.sort(key=lambda event: (event.event_time or event.published_at or event.observed_at), reverse=True)
    kept_rows = [row for row in rows if row["keep_for_research"]]

    _write_csv(score_output_path, rows)
    _write_events_jsonl(events_output_path, kept_events)
    outputs: dict[str, Any] = {
        "input": str(Path(input_path)),
        "score_output": str(Path(score_output_path)),
        "events_output": str(Path(events_output_path)),
        "scored_events": len(rows),
        "kept_events": len(kept_events),
        "min_impact_score": min_impact_score,
        "tiers": {
            tier: sum(1 for row in rows if row["impact_tier"] == tier)
            for tier in ("high", "medium", "low", "noise")
        },
        "research_boundary": {
            "mode": "research_only",
            "real_trading": False,
            "promotion_claim": False,
        },
    }
    if report_output_path is not None:
        outputs.update(
            write_github_impact_markdown_report(
                report_output_path=report_output_path,
                input_path=input_path,
                score_output_path=score_output_path,
                events_output_path=events_output_path,
                rows=rows,
                kept_rows=kept_rows,
                min_impact_score=min_impact_score,
            )
        )
    return outputs
