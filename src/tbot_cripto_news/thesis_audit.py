from __future__ import annotations

import csv
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from typing import Any

from .events import stable_json_hash, utc_now


DEFAULT_CANDIDATES = [
    {
        "candidate_id": "sol_statuspage_all_1h",
        "source_family": "statuspage",
        "candidate_path": "runs/statuspage_candidate_leaderboard_20260730/statuspage_directional_leaderboard.csv",
        "event_rows_path": "runs/solana_statuspage_incidents_20260730/sensitivity/event_rows.csv",
        "baseline_rows_path": "runs/solana_statuspage_incidents_20260730/baseline/sensitivity_rows.csv",
        "symbol": "SOLUSDT",
        "asset": "SOL",
        "event_type": "all",
        "horizon_s": 3600,
        "source_sample_status": "exhausted_official_history_as_of_2026_07_31",
    },
    {
        "candidate_id": "sol_statuspage_minor_1h",
        "source_family": "statuspage",
        "candidate_path": "runs/statuspage_candidate_leaderboard_20260730/statuspage_directional_leaderboard.csv",
        "event_rows_path": "runs/solana_statuspage_incidents_20260730/sensitivity/event_rows.csv",
        "baseline_rows_path": "runs/solana_statuspage_incidents_20260730/baseline/sensitivity_rows.csv",
        "symbol": "SOLUSDT",
        "asset": "SOL",
        "event_type": "network_incident_minor",
        "horizon_s": 3600,
        "source_sample_status": "exhausted_official_history_as_of_2026_07_31",
    },
    {
        "candidate_id": "sol_github_commit_1h",
        "source_family": "github",
        "candidate_path": "runs/github_sol_agave_jito_history_20260707/news_sensitivity_baseline_comparison.csv",
        "event_rows_path": "runs/github_sol_agave_jito_history_20260707/news_sensitivity_events.csv",
        "baseline_rows_path": "runs/github_sol_agave_jito_history_20260707/baseline_sensitivity_events.csv",
        "raw_events_path": "runs/github_sol_agave_jito_history_20260707/filtered_events.jsonl",
        "symbol": "SOLUSDT",
        "asset": "SOL",
        "event_type": "github_commit",
        "horizon_s": 3600,
    },
    {
        "candidate_id": "eth_upgrade_1h",
        "source_family": "official_schedule",
        "candidate_path": "runs/ethereum_mainnet_upgrades_byzantium_20260731/news_sensitivity_baseline_comparison.csv",
        "event_rows_path": "runs/ethereum_mainnet_upgrades_byzantium_20260731/news_sensitivity_events.csv",
        "baseline_rows_path": "runs/ethereum_mainnet_upgrades_byzantium_20260731/baseline_sensitivity_events.csv",
        "symbol": "ETHUSDT",
        "asset": "ETH",
        "event_type": "upgrade",
        "horizon_s": 3600,
        "source_sample_status": "exhausted_eligible_history_as_of_2026_07_31",
    },
]


def build_thesis_audit(
    *,
    root_dir: str | Path | None = None,
    generated_at: datetime | None = None,
    candidates: list[dict[str, Any]] | None = None,
    train_fraction: float = 0.7,
    min_events: int = 20,
    min_holdout_events: int = 6,
    min_controls: int = 100,
    min_percentile: float = 0.9,
    min_positive_fraction: float = 0.55,
    cost_bps: tuple[float, ...] = (10.0, 20.0),
) -> dict[str, Any]:
    if not 0 < train_fraction < 1:
        raise ValueError("train_fraction must be between 0 and 1")
    root = Path(root_dir) if root_dir is not None else Path.cwd()
    generated = (generated_at or utc_now()).astimezone(timezone.utc)
    thresholds = {
        "train_fraction": train_fraction,
        "min_events": min_events,
        "min_holdout_events": min_holdout_events,
        "min_controls": min_controls,
        "min_percentile": min_percentile,
        "min_positive_fraction": min_positive_fraction,
        "cost_bps": list(cost_bps),
    }
    candidate_specs = DEFAULT_CANDIDATES if candidates is None else candidates
    rows = [
        _audit_candidate(spec, root=root, thresholds=thresholds, cost_bps=cost_bps)
        for spec in candidate_specs
    ]
    rows.sort(key=_ranking_key)
    decision_counts = Counter(row["decision"] for row in rows)
    blocker_counts = Counter(blocker for row in rows for blocker in row["blockers"])
    audit = {
        "schema_version": 1,
        "generated_at": generated.isoformat(),
        "thresholds": thresholds,
        "totals": {
            "candidates": len(rows),
            "tradable_thesis": decision_counts.get("tradable_thesis", 0),
            "continue_research": decision_counts.get("continue_research", 0),
            "blocked_or_pivot": decision_counts.get("blocked_or_pivot", 0),
        },
        "candidate_results": rows,
        "blocker_frequencies": [
            {"blocker": blocker, "count": count}
            for blocker, count in sorted(blocker_counts.items(), key=lambda item: (-item[1], item[0]))
        ],
        "recommendation": _recommendation(rows),
        "research_boundary": {
            "mode": "research_only",
            "real_trading": False,
            "paper_trading": False,
            "promotion_claim": False,
        },
    }
    audit["audit_hash"] = stable_json_hash({key: value for key, value in audit.items() if key != "audit_hash"})
    return audit


def write_thesis_audit_outputs(
    audit: dict[str, Any],
    *,
    report_path: str | Path,
    json_path: str | Path | None = None,
) -> dict[str, str]:
    report_target = Path(report_path)
    report_target.parent.mkdir(parents=True, exist_ok=True)
    report_target.write_text(render_thesis_audit_markdown(audit), encoding="utf-8")
    outputs = {"report_path": str(report_target)}
    if json_path:
        json_target = Path(json_path)
        json_target.parent.mkdir(parents=True, exist_ok=True)
        json_target.write_text(json.dumps(audit, ensure_ascii=True, sort_keys=True, indent=2) + "\n", encoding="utf-8")
        outputs["json_path"] = str(json_target)
    return outputs


def render_thesis_audit_markdown(audit: dict[str, Any]) -> str:
    totals = audit["totals"]
    thresholds = audit["thresholds"]
    lines = [
        "# Thesis Audit",
        "",
        f"- Generated at: {audit['generated_at']}",
        f"- Audit hash: {audit['audit_hash']}",
        "- Research boundary: research_only, real_trading=false, paper_trading=false, promotion_claim=false",
        f"- Temporal split: first {thresholds['train_fraction']:.0%} train, final {1 - thresholds['train_fraction']:.0%} holdout",
        f"- Costs tested: {', '.join(str(item) for item in thresholds['cost_bps'])} bps roundtrip",
        "",
        "## Recommendation",
        "",
        audit["recommendation"],
        "",
        "## Totals",
        "",
        "| Metric | Value |",
        "| --- | ---: |",
    ]
    for key in ("candidates", "tradable_thesis", "continue_research", "blocked_or_pivot"):
        lines.append(f"| {key} | {totals[key]} |")
    lines.extend(
        [
            "",
            "## Candidate Results",
            "",
            "| Decision | Candidate | Symbol | Events | Controls | Percentile | Direction | Holdout Net 10bps | Holdout Net 20bps | Main blockers |",
            "| --- | --- | --- | ---: | ---: | ---: | --- | ---: | ---: | --- |",
        ]
    )
    for row in audit["candidate_results"]:
        lines.append(
            "| "
            f"{row['decision']} | {row['candidate_id']} | {row['symbol']} | "
            f"{_fmt(row['event_count'], digits=0)} | {_fmt(row['control_count'], digits=0)} | "
            f"{_fmt(row.get('percentile'), digits=4)} | {row.get('selected_direction') or ''} | "
            f"{_fmt(row['holdout_cost_tests'].get('10.0', {}).get('median_net_bps'))} | "
            f"{_fmt(row['holdout_cost_tests'].get('20.0', {}).get('median_net_bps'))} | "
            f"{_markdown_escape('; '.join(row['blockers'][:3]))} |"
        )
    lines.extend(["", "## Candidate Detail", ""])
    for row in audit["candidate_results"]:
        lines.extend(
            [
                f"### {row['candidate_id']}",
                "",
                f"- Source family: {row['source_family']}",
                f"- Input: {row['candidate_path']}",
                f"- Decision: {row['decision']}",
                f"- Candidate status: {row.get('source_status') or ''}",
                f"- Source sample status: {row.get('source_sample_status') or 'open'}",
                f"- Train direction: {row.get('selected_direction') or ''}",
                f"- Train events: {row['train']['events']}, holdout events: {row['holdout']['events']}",
                f"- Train median signed return: {_fmt(row['train'].get('median_signed_return_bps'))} bps",
                f"- Holdout median signed return: {_fmt(row['holdout'].get('median_signed_return_bps'))} bps",
                f"- Holdout positive fraction: {_fmt(row['holdout'].get('positive_fraction'), digits=4)}",
                f"- Blockers: {_markdown_escape('; '.join(row['blockers']) if row['blockers'] else 'none')}",
                "",
            ]
        )
    lines.extend(["## Blocker Frequencies", ""])
    if audit["blocker_frequencies"]:
        lines.extend(["| Blocker | Count |", "| --- | ---: |"])
        for row in audit["blocker_frequencies"]:
            lines.append(f"| {_markdown_escape(row['blocker'])} | {row['count']} |")
    else:
        lines.append("None.")
    return "\n".join(lines).rstrip() + "\n"


def _audit_candidate(
    spec: dict[str, Any],
    *,
    root: Path,
    thresholds: dict[str, Any],
    cost_bps: tuple[float, ...],
) -> dict[str, Any]:
    candidate_path = _resolve_under_root(spec["candidate_path"], root=root)
    event_rows_path = _resolve_under_root(spec["event_rows_path"], root=root)
    baseline_rows_path = _resolve_under_root(spec["baseline_rows_path"], root=root)
    candidate_row = _find_candidate_row(candidate_path, spec)
    event_rows = _matching_event_rows(_read_csv_dicts(event_rows_path), spec, baseline=False)
    baseline_rows = _matching_event_rows(_read_csv_dicts(baseline_rows_path), spec, baseline=True)
    github_duplication = _github_duplication(_resolve_optional(spec.get("raw_events_path"), root=root), spec)
    train_rows, holdout_rows = _split_temporal(event_rows, thresholds["train_fraction"])
    selected_direction = _select_direction(train_rows)
    train_eval = _evaluate_rows(train_rows, selected_direction)
    holdout_eval = _evaluate_rows(holdout_rows, selected_direction)
    cost_tests = {f"{cost:.1f}": _evaluate_cost(holdout_rows, selected_direction, cost) for cost in cost_bps}
    blockers = _blockers(
        candidate_row=candidate_row,
        event_count=len(event_rows),
        control_count=len(baseline_rows),
        train_eval=train_eval,
        holdout_eval=holdout_eval,
        cost_tests=cost_tests,
        github_duplication=github_duplication,
        source_sample_status=spec.get("source_sample_status"),
        thresholds=thresholds,
    )
    decision = _decision(blockers, candidate_row)
    return {
        "candidate_id": spec["candidate_id"],
        "source_family": spec["source_family"],
        "candidate_path": _display_path(candidate_path, root=root),
        "event_rows_path": _display_path(event_rows_path, root=root),
        "baseline_rows_path": _display_path(baseline_rows_path, root=root),
        "symbol": spec["symbol"],
        "asset": spec["asset"],
        "event_type": spec["event_type"],
        "horizon_s": spec["horizon_s"],
        "source_sample_status": spec.get("source_sample_status", "open"),
        "source_status": candidate_row.get("status") or candidate_row.get("baseline_verdict"),
        "event_count": len(event_rows),
        "control_count": len(baseline_rows),
        "percentile": _candidate_percentile(candidate_row),
        "selected_direction": selected_direction,
        "train": train_eval,
        "holdout": holdout_eval,
        "holdout_cost_tests": cost_tests,
        "github_duplication": github_duplication,
        "blockers": blockers,
        "decision": decision,
    }


def _find_candidate_row(path: Path, spec: dict[str, Any]) -> dict[str, str]:
    for row in _read_csv_dicts(path):
        horizon = row.get("horizon_s") or row.get("horizon_seconds")
        if row.get("symbol") != spec["symbol"]:
            continue
        if row.get("event_type") != spec["event_type"]:
            continue
        if _int_or_none(horizon) == spec["horizon_s"]:
            return row
    return {}


def _matching_event_rows(rows: list[dict[str, str]], spec: dict[str, Any], *, baseline: bool) -> list[dict[str, str]]:
    matched = []
    for row in rows:
        if row.get("symbol") != spec["symbol"]:
            continue
        if _int_or_none(row.get("horizon_seconds") or row.get("horizon_s")) != spec["horizon_s"]:
            continue
        if not baseline and spec["event_type"] != "all" and row.get("event_type") != spec["event_type"]:
            continue
        matched.append(row)
    return matched


def _split_temporal(rows: list[dict[str, str]], train_fraction: float) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    ordered = sorted(rows, key=lambda row: row.get("event_time") or row.get("published_at") or "")
    if not ordered:
        return [], []
    split_at = int(len(ordered) * train_fraction)
    split_at = max(1, min(split_at, len(ordered) - 1))
    return ordered[:split_at], ordered[split_at:]


def _select_direction(rows: list[dict[str, str]]) -> str:
    returns = [_float_or_none(row.get("return_bps")) for row in rows]
    cleaned = [value for value in returns if value is not None]
    if not cleaned:
        return "none"
    return "long" if median(cleaned) >= 0 else "short"


def _evaluate_rows(rows: list[dict[str, str]], direction: str) -> dict[str, Any]:
    signed = [_signed_return(row, direction) for row in rows]
    cleaned = [value for value in signed if value is not None]
    if not cleaned:
        return {"events": len(rows), "median_signed_return_bps": None, "positive_fraction": None}
    return {
        "events": len(rows),
        "median_signed_return_bps": median(cleaned),
        "positive_fraction": sum(1 for value in cleaned if value > 0) / len(cleaned),
    }


def _evaluate_cost(rows: list[dict[str, str]], direction: str, cost_bps: float) -> dict[str, Any]:
    signed = [_signed_return(row, direction) for row in rows]
    nets = [value - cost_bps for value in signed if value is not None]
    if not nets:
        return {"events": len(rows), "median_net_bps": None, "positive_net_fraction": None}
    return {
        "events": len(rows),
        "median_net_bps": median(nets),
        "positive_net_fraction": sum(1 for value in nets if value > 0) / len(nets),
    }


def _signed_return(row: dict[str, str], direction: str) -> float | None:
    value = _float_or_none(row.get("return_bps"))
    if value is None:
        return None
    if direction == "short":
        return -value
    if direction == "long":
        return value
    return None


def _github_duplication(path: Path | None, spec: dict[str, Any]) -> dict[str, Any]:
    if path is None or not path.exists():
        return {"raw_events_found": False}
    total = 0
    shas: Counter[str] = Counter()
    times: Counter[str] = Counter()
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        if not raw_line.strip():
            continue
        try:
            event = json.loads(raw_line)
        except json.JSONDecodeError:
            continue
        metadata = event.get("metadata") if isinstance(event.get("metadata"), dict) else {}
        event_type = metadata.get("event_type") or event.get("source_type")
        symbols = metadata.get("symbols") if isinstance(metadata.get("symbols"), list) else []
        if event_type != spec["event_type"] or spec["symbol"] not in symbols:
            continue
        total += 1
        sha = str(metadata.get("github_sha") or "").strip()
        if sha:
            shas[sha] += 1
        event_time = str(event.get("event_time") or event.get("published_at") or "").strip()
        if event_time:
            times[event_time] += 1
    duplicate_sha_rows = sum(count for count in shas.values() if count > 1)
    duplicate_time_rows = sum(count for count in times.values() if count > 1)
    return {
        "raw_events_found": True,
        "rows": total,
        "unique_sha": len(shas),
        "duplicate_sha_rows": duplicate_sha_rows,
        "duplicate_sha_fraction": duplicate_sha_rows / total if total else 0.0,
        "unique_times": len(times),
        "duplicate_time_rows": duplicate_time_rows,
        "duplicate_time_fraction": duplicate_time_rows / total if total else 0.0,
    }


def _blockers(
    *,
    candidate_row: dict[str, str],
    event_count: int,
    control_count: int,
    train_eval: dict[str, Any],
    holdout_eval: dict[str, Any],
    cost_tests: dict[str, dict[str, Any]],
    github_duplication: dict[str, Any],
    source_sample_status: str | None,
    thresholds: dict[str, Any],
) -> list[str]:
    blockers = []
    if source_sample_status and source_sample_status.startswith("exhausted_"):
        blockers.append(f"source_sample_status={source_sample_status}")
    if not candidate_row:
        blockers.append("candidate_row_missing")
    percentile = _candidate_percentile(candidate_row)
    if percentile is None or percentile < thresholds["min_percentile"]:
        blockers.append(f"percentile below min_percentile={thresholds['min_percentile']}")
    if event_count < thresholds["min_events"]:
        blockers.append(f"events below min_events={thresholds['min_events']}")
    if control_count < thresholds["min_controls"]:
        blockers.append(f"controls below min_controls={thresholds['min_controls']}")
    if holdout_eval["events"] < thresholds["min_holdout_events"]:
        blockers.append(f"holdout_events below min_holdout_events={thresholds['min_holdout_events']}")
    if (train_eval.get("positive_fraction") or 0) < thresholds["min_positive_fraction"]:
        blockers.append(f"train_positive_fraction below min_positive_fraction={thresholds['min_positive_fraction']}")
    if (holdout_eval.get("positive_fraction") or 0) < thresholds["min_positive_fraction"]:
        blockers.append(f"holdout_positive_fraction below min_positive_fraction={thresholds['min_positive_fraction']}")
    for cost, result in cost_tests.items():
        if result.get("median_net_bps") is None or result["median_net_bps"] <= 0:
            blockers.append(f"holdout_median_net_bps <= 0 after {cost}bps cost")
    if github_duplication.get("duplicate_sha_fraction", 0.0) >= 0.25:
        blockers.append("github_duplicate_sha_fraction too high")
    if github_duplication.get("duplicate_time_fraction", 0.0) >= 0.25:
        blockers.append("github_duplicate_time_fraction too high")
    status = candidate_row.get("status") or candidate_row.get("baseline_verdict")
    if status not in {"strong_discovery_candidate", "continue_research"}:
        blockers.append(f"source_status={status or 'missing'}")
    return _unique_strings(blockers)


def _decision(blockers: list[str], candidate_row: dict[str, str]) -> str:
    if not blockers:
        return "tradable_thesis"
    status = candidate_row.get("status") or candidate_row.get("baseline_verdict")
    maturity_prefixes = (
        "percentile below",
        "events below",
        "holdout_events below",
    )
    if status == "continue_research" and all(blocker.startswith(maturity_prefixes) for blocker in blockers):
        return "continue_research"
    return "blocked_or_pivot"


def _recommendation(rows: list[dict[str, Any]]) -> str:
    if any(row["decision"] == "tradable_thesis" for row in rows):
        return "A research-only thesis survived the audit, but it still must pass separate btengine and promotion gates before any paper/live use."
    if any(row["decision"] == "continue_research" for row in rows):
        return (
            "No profitable thesis is validated. Keep research focused on official timestamped sources, especially Solana Statuspage, "
            "and treat GitHub as provenance/event discovery until duplicate publication timing is resolved."
        )
    return (
        "No current line justifies more btengine work. Close the current short-horizon thesis as unvalidated and pivot only "
        "after defining a materially broader, independently timestamped event family without observing its returns."
    )


def _candidate_percentile(row: dict[str, str]) -> float | None:
    return _float_or_none(row.get("abs_percentile") or row.get("event_percentile_vs_controls"))


def _read_csv_dicts(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _resolve_optional(path: str | None, *, root: Path) -> Path | None:
    if not path:
        return None
    return _resolve_under_root(path, root=root)


def _resolve_under_root(path: str | Path, *, root: Path) -> Path:
    candidate = Path(path)
    return candidate if candidate.is_absolute() else root / candidate


def _display_path(path: Path, *, root: Path) -> str:
    try:
        return str(path.resolve().relative_to(root.resolve()))
    except ValueError:
        return str(path)


def _ranking_key(row: dict[str, Any]) -> tuple[Any, ...]:
    decision_rank = {"tradable_thesis": 0, "continue_research": 1, "blocked_or_pivot": 2}
    return (
        decision_rank.get(row["decision"], 9),
        -_sort_number(row.get("percentile")),
        -_sort_number(row["holdout"].get("median_signed_return_bps")),
        row["candidate_id"],
    )


def _fmt(value: Any, *, digits: int = 4) -> str:
    if value is None:
        return ""
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return f"{value:.{digits}f}".rstrip("0").rstrip(".")
    return str(value)


def _markdown_escape(value: str) -> str:
    return value.replace("|", "\\|")


def _int_or_none(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _float_or_none(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _sort_number(value: Any) -> float:
    number = _float_or_none(value)
    return number if number is not None else -1e308


def _unique_strings(values: list[str]) -> list[str]:
    seen = set()
    unique = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        unique.append(value)
    return unique
