from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .events import stable_json_hash, utc_now


def build_research_audit(
    *,
    runs_dir: str | Path = "runs",
    root_dir: str | Path | None = None,
    generated_at: datetime | None = None,
    min_baseline_runs: int = 30,
    near_miss_percentile: float = 0.85,
) -> dict[str, Any]:
    root = Path(root_dir) if root_dir is not None else Path.cwd()
    runs_root = _resolve_under_root(runs_dir, root=root)
    generated = (generated_at or utc_now()).astimezone(timezone.utc)

    comparison_paths = _comparison_paths(runs_root)
    rows = []
    skipped_files = []
    for path in comparison_paths:
        payload = _load_json(path)
        if not isinstance(payload, dict):
            skipped_files.append({"path": _display_path(path, root=root), "reason": "invalid_json_or_not_object"})
            continue
        rows.append(
            _comparison_row(
                payload,
                path=path,
                root=root,
                min_baseline_runs=min_baseline_runs,
                near_miss_percentile=near_miss_percentile,
            )
        )

    rows.sort(key=_ranking_key)
    weak_positive_candidates = [row for row in rows if row["is_weak_beats_all_baselines"]]
    near_miss_candidates = [row for row in rows if row["is_near_miss_candidate"]]
    blocker_counts = Counter(blocker for row in rows for blocker in row["audit_blockers"])
    totals = {
        "comparison_files_scanned": len(comparison_paths),
        "comparison_files_skipped": len(skipped_files),
        "comparisons": len(rows),
        "formal_research_ready_true": sum(1 for row in rows if row["formal_research_ready"] is True),
        "beats_all_baselines_true": sum(1 for row in rows if row["beats_all_baselines"] is True),
        "weak_beats_all_baselines_true": len(weak_positive_candidates),
        "near_miss_candidates": len(near_miss_candidates),
    }

    audit = {
        "schema_version": 1,
        "generated_at": generated.isoformat(),
        "runs_dir": _display_path(runs_root, root=root),
        "thresholds": {
            "min_baseline_runs": min_baseline_runs,
            "near_miss_percentile": near_miss_percentile,
        },
        "totals": totals,
        "blocker_frequencies": [
            {"blocker": blocker, "count": count}
            for blocker, count in sorted(blocker_counts.items(), key=lambda item: (-item[1], item[0]))
        ],
        "comparisons": rows,
        "weak_positive_candidates": weak_positive_candidates,
        "near_miss_candidates": near_miss_candidates,
        "skipped_files": skipped_files,
        "research_boundary": {
            "mode": "research_only",
            "real_trading": False,
            "promotion_claim": False,
        },
    }
    audit["audit_hash"] = stable_json_hash({key: value for key, value in audit.items() if key != "audit_hash"})
    return audit


def write_research_audit_outputs(
    audit: dict[str, Any],
    *,
    report_path: str | Path,
    json_path: str | Path | None = None,
) -> dict[str, str]:
    report_target = Path(report_path)
    report_target.parent.mkdir(parents=True, exist_ok=True)
    report_target.write_text(render_research_audit_markdown(audit), encoding="utf-8")
    outputs = {"report_path": str(report_target)}
    if json_path:
        json_target = Path(json_path)
        json_target.parent.mkdir(parents=True, exist_ok=True)
        json_target.write_text(json.dumps(audit, ensure_ascii=True, sort_keys=True, indent=2) + "\n", encoding="utf-8")
        outputs["json_path"] = str(json_target)
    return outputs


def render_research_audit_markdown(audit: dict[str, Any]) -> str:
    totals = audit["totals"]
    thresholds = audit["thresholds"]
    lines = [
        "# Research Audit",
        "",
        f"- Generated at: `{audit['generated_at']}`",
        f"- Runs directory: `{audit['runs_dir']}`",
        f"- Audit hash: `{audit['audit_hash']}`",
        f"- Research boundary: `research_only`, `real_trading=false`, `promotion_claim=false`",
        f"- Thresholds: `min_baseline_runs={thresholds['min_baseline_runs']}`, "
        f"`near_miss_percentile={thresholds['near_miss_percentile']}`",
        "",
        "## Conclusion",
        "",
        f"- Formal research ready: `{totals['formal_research_ready_true']}`",
        f"- Beats all baselines: `{totals['beats_all_baselines_true']}`",
        f"- Weak beats-all candidates: `{totals['weak_beats_all_baselines_true']}`",
        f"- Near-miss candidates: `{totals['near_miss_candidates']}`",
        "- No candidate is promotable by this audit; it produces research triage only.",
        "",
        "## Totals",
        "",
        "| Metric | Value |",
        "| --- | ---: |",
    ]
    for key in (
        "comparison_files_scanned",
        "comparison_files_skipped",
        "comparisons",
        "formal_research_ready_true",
        "beats_all_baselines_true",
        "weak_beats_all_baselines_true",
        "near_miss_candidates",
    ):
        lines.append(f"| `{key}` | {totals[key]} |")

    lines.extend(
        [
            "",
            "## Candidate Ranking",
            "",
            "| Status | Symbol | Dir | Delay | Hold | Event PnL | Baseline Runs | Baseline Mean | Percentile | Beats All | Formal Ready | Path |",
            "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | --- |",
        ]
    )
    for row in audit["comparisons"]:
        lines.append(_candidate_markdown_row(row))

    lines.extend(["", "## Weak Beats-All Candidates", ""])
    if audit["weak_positive_candidates"]:
        lines.extend(
            [
                "| Symbol | Dir | Hold | Baseline Runs | Percentile | Path |",
                "| --- | --- | ---: | ---: | ---: | --- |",
            ]
        )
        for row in audit["weak_positive_candidates"]:
            lines.append(_compact_candidate_markdown_row(row))
    else:
        lines.append("None.")

    lines.extend(["", "## Near-Miss Candidates", ""])
    if audit["near_miss_candidates"]:
        lines.extend(
            [
                "| Symbol | Dir | Hold | Baseline Runs | Percentile | Path |",
                "| --- | --- | ---: | ---: | ---: | --- |",
            ]
        )
        for row in audit["near_miss_candidates"]:
            lines.append(_compact_candidate_markdown_row(row))
    else:
        lines.append("None.")

    lines.extend(["", "## Blockers", ""])
    if audit["blocker_frequencies"]:
        lines.extend(["| Blocker | Count |", "| --- | ---: |"])
        for row in audit["blocker_frequencies"]:
            lines.append(f"| {_markdown_escape(row['blocker'])} | {row['count']} |")
    else:
        lines.append("None.")

    lines.extend(
        [
            "",
            "## Interpretation",
            "",
            "- Weak beats-all candidates require broader independent baselines before they can be trusted.",
            "- Near-miss candidates are useful for the next research queue, not for promotion.",
            "- This audit intentionally keeps live or paper trading approval out of scope.",
        ]
    )
    return "\n".join(lines).rstrip() + "\n"


def _comparison_row(
    payload: dict[str, Any],
    *,
    path: Path,
    root: Path,
    min_baseline_runs: int,
    near_miss_percentile: float,
) -> dict[str, Any]:
    event_run = payload.get("event_run") if isinstance(payload.get("event_run"), dict) else {}
    baseline = payload.get("baseline") if isinstance(payload.get("baseline"), dict) else {}
    event_vs_baseline = (
        payload.get("event_vs_baseline") if isinstance(payload.get("event_vs_baseline"), dict) else {}
    )
    baseline_runs = _int_or_none(baseline.get("runs"))
    percentile = _float_or_none(event_vs_baseline.get("percentile_including_equal"))
    beats_all = _bool_or_none(event_vs_baseline.get("beats_all_baselines"))
    formal_ready = payload.get("formal_research_ready") is True
    formal_blockers = _string_list(payload.get("formal_research_blockers"))
    row = {
        "symbol": payload.get("symbol"),
        "direction": payload.get("direction"),
        "entry_delay_s": payload.get("entry_delay_s", 0),
        "hold_s": payload.get("hold_s"),
        "event_time": event_run.get("event_time"),
        "event_net_pnl_usdt": _float_or_none(event_run.get("net_pnl_usdt")),
        "event_net_bps": _float_or_none(event_run.get("net_bps")),
        "baseline_runs": baseline_runs,
        "baseline_ignored_runs_without_net_pnl": _int_or_none(baseline.get("ignored_runs_without_net_pnl")),
        "baseline_net_pnl_usdt_mean": _float_or_none(baseline.get("net_pnl_usdt_mean")),
        "baseline_net_pnl_usdt_max": _float_or_none(baseline.get("net_pnl_usdt_max")),
        "net_pnl_usdt_minus_mean": _float_or_none(event_vs_baseline.get("net_pnl_usdt_minus_mean")),
        "rank_1_is_best": _int_or_none(event_vs_baseline.get("rank_1_is_best")),
        "percentile_including_equal": percentile,
        "beats_all_baselines": beats_all,
        "formal_research_ready": formal_ready,
        "formal_research_blockers": formal_blockers,
        "event_summary_path": payload.get("event_summary_path"),
        "baseline_summary_path": payload.get("baseline_summary_path"),
        "comparison_hash": payload.get("comparison_hash"),
        "comparison_path": _display_path(path, root=root),
    }
    row["is_weak_beats_all_baselines"] = beats_all is True and (
        baseline_runs is None or baseline_runs < min_baseline_runs
    )
    row["is_near_miss_candidate"] = (
        beats_all is False and percentile is not None and percentile >= near_miss_percentile
    )
    row["research_status"] = _research_status(row)
    row["audit_blockers"] = _audit_blockers(
        row,
        min_baseline_runs=min_baseline_runs,
        near_miss_percentile=near_miss_percentile,
    )
    return row


def _research_status(row: dict[str, Any]) -> str:
    if row["formal_research_ready"] is True:
        return "formal_research_ready"
    if row["is_weak_beats_all_baselines"]:
        return "weak_beats_all_baselines"
    if row["beats_all_baselines"] is True:
        return "beats_all_not_formal_ready"
    if row["is_near_miss_candidate"]:
        return "near_miss"
    return "blocked"


def _audit_blockers(
    row: dict[str, Any],
    *,
    min_baseline_runs: int,
    near_miss_percentile: float,
) -> list[str]:
    blockers = []
    if row["formal_research_ready"] is not True:
        blockers.append("formal_research_ready=false")
    baseline_runs = row["baseline_runs"]
    if baseline_runs is None:
        blockers.append("baseline_runs missing")
    elif baseline_runs < min_baseline_runs:
        blockers.append(f"baseline_runs below min_baseline_runs={min_baseline_runs}")
    if row["beats_all_baselines"] is not True:
        blockers.append("beats_all_baselines=false")
    if row["is_near_miss_candidate"]:
        blockers.append(f"near_miss_percentile>={near_miss_percentile}")
    blockers.extend(row["formal_research_blockers"])
    return _unique_strings(blockers)


def _comparison_paths(runs_root: Path) -> list[Path]:
    if not runs_root.exists():
        return []
    return sorted(
        (path for path in runs_root.rglob("comparison*.json") if path.is_file()),
        key=lambda item: tuple(part.lower() for part in item.parts),
    )


def _ranking_key(row: dict[str, Any]) -> tuple[Any, ...]:
    return (
        0 if row["formal_research_ready"] is True else 1,
        0 if row["beats_all_baselines"] is True else 1,
        -_sort_number(row["baseline_runs"]),
        -_sort_number(row["percentile_including_equal"]),
        -_sort_number(row["net_pnl_usdt_minus_mean"]),
        row.get("symbol") or "",
        row.get("direction") or "",
        row["comparison_path"],
    )


def _candidate_markdown_row(row: dict[str, Any]) -> str:
    return (
        f"| `{row['research_status']}` | {_cell(row.get('symbol'))} | {_cell(row.get('direction'))} | "
        f"{_fmt(row.get('entry_delay_s'), digits=0)} | {_fmt(row.get('hold_s'), digits=0)} | "
        f"{_fmt(row.get('event_net_pnl_usdt'))} | {_fmt(row.get('baseline_runs'), digits=0)} | "
        f"{_fmt(row.get('baseline_net_pnl_usdt_mean'))} | {_fmt(row.get('percentile_including_equal'), digits=4)} | "
        f"{row.get('beats_all_baselines')} | {row.get('formal_research_ready')} | `{row['comparison_path']}` |"
    )


def _compact_candidate_markdown_row(row: dict[str, Any]) -> str:
    return (
        f"| {_cell(row.get('symbol'))} | {_cell(row.get('direction'))} | {_fmt(row.get('hold_s'), digits=0)} | "
        f"{_fmt(row.get('baseline_runs'), digits=0)} | {_fmt(row.get('percentile_including_equal'), digits=4)} | "
        f"`{row['comparison_path']}` |"
    )


def _fmt(value: Any, *, digits: int = 6) -> str:
    if value is None:
        return ""
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return f"{value:.{digits}f}".rstrip("0").rstrip(".")
    return str(value)


def _cell(value: Any) -> str:
    return _markdown_escape(str(value)) if value is not None else ""


def _markdown_escape(value: str) -> str:
    return value.replace("|", "\\|")


def _sort_number(value: Any) -> float:
    number = _float_or_none(value)
    return number if number is not None else -1e308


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


def _bool_or_none(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str)]


def _unique_strings(values: list[str]) -> list[str]:
    seen = set()
    unique = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        unique.append(value)
    return unique


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def _display_path(path: Path, *, root: Path) -> str:
    try:
        return str(path.resolve().relative_to(root.resolve()))
    except ValueError:
        return str(path)


def _resolve_under_root(path: str | Path, *, root: Path) -> Path:
    candidate = Path(path)
    return candidate if candidate.is_absolute() else root / candidate
