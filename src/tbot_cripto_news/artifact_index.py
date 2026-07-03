from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .events import stable_json_hash, utc_now
from .manifest import file_sha256


IGNORED_FILE_NAMES = {".gitkeep"}
RUN_KEY_NAMES = {
    "btengine_backtest_plans.json",
    "report.md",
    "summary.json",
}


def build_research_artifact_index(
    *,
    data_dir: str | Path = "data",
    runs_dir: str | Path = "runs",
    root_dir: str | Path | None = None,
    generated_at: datetime | None = None,
    max_key_files_per_run: int = 12,
) -> dict[str, Any]:
    root = Path(root_dir) if root_dir is not None else Path.cwd()
    data_root = _resolve_under_root(data_dir, root=root)
    runs_root = _resolve_under_root(runs_dir, root=root)
    generated = (generated_at or utc_now()).astimezone(timezone.utc)

    data_files = [_file_record(path, root=root, include_hash=True) for path in _iter_files(data_root)]
    run_directories = [
        _run_directory_record(path, root=root, max_key_files=max_key_files_per_run)
        for path in sorted(runs_root.iterdir(), key=lambda item: item.name)
        if path.is_dir()
    ] if runs_root.exists() else []

    totals = {
        "data_files": len(data_files),
        "data_bytes": sum(int(item["size_bytes"]) for item in data_files),
        "run_directories": len(run_directories),
        "run_files": sum(int(item["file_count"]) for item in run_directories),
        "run_bytes": sum(int(item["total_size_bytes"]) for item in run_directories),
        "run_key_files": sum(len(item["key_files"]) for item in run_directories),
        "btengine_manifests": sum(int(item["btengine_manifest_count"]) for item in run_directories),
        "formal_research_ready_true": sum(
            1 for item in run_directories for summary in item["json_summaries"] if summary.get("formal_research_ready") is True
        ),
        "beats_all_baselines_true": sum(
            1 for item in run_directories for summary in item["json_summaries"] if summary.get("beats_all_baselines") is True
        ),
    }
    index = {
        "schema_version": 1,
        "generated_at": generated.isoformat(),
        "data_dir": _display_path(data_root, root=root),
        "runs_dir": _display_path(runs_root, root=root),
        "totals": totals,
        "data_files": data_files,
        "run_directories": run_directories,
        "research_boundary": {
            "mode": "research_only",
            "real_trading": False,
            "promotion_claim": False,
        },
    }
    index["index_hash"] = stable_json_hash({key: value for key, value in index.items() if key != "index_hash"})
    return index


def write_artifact_index_outputs(
    index: dict[str, Any],
    *,
    report_path: str | Path,
    json_path: str | Path | None = None,
) -> dict[str, str]:
    report_target = Path(report_path)
    report_target.parent.mkdir(parents=True, exist_ok=True)
    report_target.write_text(render_artifact_index_markdown(index), encoding="utf-8")
    outputs = {"report_path": str(report_target)}
    if json_path:
        json_target = Path(json_path)
        json_target.parent.mkdir(parents=True, exist_ok=True)
        json_target.write_text(json.dumps(index, ensure_ascii=True, sort_keys=True, indent=2) + "\n", encoding="utf-8")
        outputs["json_path"] = str(json_target)
    return outputs


def render_artifact_index_markdown(index: dict[str, Any]) -> str:
    totals = index["totals"]
    lines = [
        "# Research Artifact Index",
        "",
        f"- Generated at: `{index['generated_at']}`",
        f"- Data directory: `{index['data_dir']}`",
        f"- Runs directory: `{index['runs_dir']}`",
        f"- Index hash: `{index['index_hash']}`",
        f"- Research boundary: `research_only`, `real_trading=false`, `promotion_claim=false`",
        "",
        "## Totals",
        "",
        "| Area | Count | Bytes |",
        "| --- | ---: | ---: |",
        f"| Data files | {totals['data_files']} | {totals['data_bytes']} |",
        f"| Run directories | {totals['run_directories']} | {totals['run_bytes']} |",
        f"| Run files | {totals['run_files']} | {totals['run_bytes']} |",
        f"| Run key files | {totals['run_key_files']} | |",
        f"| btengine manifests | {totals['btengine_manifests']} | |",
        "",
        "## Data Files",
        "",
        "| Path | Bytes | SHA256 | Summary |",
        "| --- | ---: | --- | --- |",
    ]
    for row in index["data_files"]:
        lines.append(
            f"| `{row['path']}` | {row['size_bytes']} | `{row.get('sha256', '')}` | "
            f"{_markdown_escape(_facts_to_text(row.get('summary') or {}))} |"
        )

    lines.extend(
        [
            "",
            "## Run Directories",
            "",
            "| Run | Files | Bytes | btengine Manifests | Formal Ready | Beats All Baselines | Key Facts |",
            "| --- | ---: | ---: | ---: | --- | ---: | --- |",
        ]
    )
    for run in index["run_directories"]:
        formal_values = sorted(
            {
                str(summary.get("formal_research_ready"))
                for summary in run["json_summaries"]
                if summary.get("formal_research_ready") is not None
            }
        )
        beats_true = sum(1 for summary in run["json_summaries"] if summary.get("beats_all_baselines") is True)
        facts = "; ".join(_facts_to_text(summary) for summary in run["json_summaries"] if _facts_to_text(summary))
        lines.append(
            f"| `{run['path']}` | {run['file_count']} | {run['total_size_bytes']} | "
            f"{run['btengine_manifest_count']} | {', '.join(formal_values) or ''} | {beats_true} | "
            f"{_markdown_escape(facts)} |"
        )

    lines.extend(["", "## Key Files", ""])
    for run in index["run_directories"]:
        if not run["key_files"]:
            continue
        lines.extend(
            [
                f"### `{run['path']}`",
                "",
                "| Path | Bytes | SHA256 | Modified UTC |",
                "| --- | ---: | --- | --- |",
            ]
        )
        for file_row in run["key_files"]:
            lines.append(
                f"| `{file_row['path']}` | {file_row['size_bytes']} | `{file_row.get('sha256', '')}` | "
                f"`{file_row['modified_at_utc']}` |"
            )
        lines.append("")

    lines.extend(
        [
            "## Interpretation",
            "",
            "- This index records generated local evidence that is normally ignored by git.",
            "- Hashes are recorded for data files and run-level key files only; nested fill/equity files are counted but not expanded.",
            "- `formal_research_ready=true` and `beats_all_baselines=true` totals are audit fields, not live-trading approval.",
        ]
    )
    return "\n".join(lines).rstrip() + "\n"


def _run_directory_record(path: Path, *, root: Path, max_key_files: int) -> dict[str, Any]:
    all_files = list(_iter_files(path))
    key_files = _select_run_key_files(all_files)[:max_key_files]
    json_summaries = [_json_summary(file_path, root=root) for file_path in key_files if file_path.suffix.lower() == ".json"]
    return {
        "name": path.name,
        "path": _display_path(path, root=root),
        "file_count": len(all_files),
        "total_size_bytes": sum(item.stat().st_size for item in all_files),
        "btengine_manifest_count": sum(1 for item in all_files if item.name == "btengine_backtest_manifest.json"),
        "key_files": [_file_record(file_path, root=root, include_hash=True) for file_path in key_files],
        "json_summaries": [summary for summary in json_summaries if summary],
    }


def _iter_files(root: Path) -> list[Path]:
    if not root.exists():
        return []
    return [
        path
        for path in sorted(root.rglob("*"), key=lambda item: _path_sort_key(item))
        if path.is_file() and path.name not in IGNORED_FILE_NAMES
    ]


def _select_run_key_files(files: list[Path]) -> list[Path]:
    selected = [
        path
        for path in files
        if _is_top_level_run_file(path) and (path.name in RUN_KEY_NAMES or path.name.startswith("comparison_") and path.suffix == ".json")
    ]
    return sorted(selected, key=lambda item: (0 if item.name == "summary.json" else 1, item.name, str(item)))


def _is_top_level_run_file(path: Path) -> bool:
    parts = path.parts
    try:
        runs_index = parts.index("runs")
    except ValueError:
        return len(parts) >= 2 and path.parent.parent == path.parents[1]
    return len(parts) == runs_index + 3


def _file_record(path: Path, *, root: Path, include_hash: bool) -> dict[str, Any]:
    stat = path.stat()
    record: dict[str, Any] = {
        "path": _display_path(path, root=root),
        "size_bytes": stat.st_size,
        "modified_at_utc": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
    }
    if include_hash:
        record["sha256"] = file_sha256(path)
    summary = _file_summary(path)
    if summary:
        record["summary"] = summary
    return record


def _file_summary(path: Path) -> dict[str, Any]:
    suffix = path.suffix.lower()
    if suffix == ".jsonl":
        return {"jsonl_records": _count_non_empty_lines(path)}
    if suffix != ".json":
        return {}
    payload = _load_json(path)
    if not isinstance(payload, dict):
        return {}
    return _extract_json_facts(payload)


def _json_summary(path: Path, *, root: Path) -> dict[str, Any]:
    payload = _load_json(path)
    if not isinstance(payload, dict):
        return {}
    facts = _extract_json_facts(payload)
    if not facts:
        return {}
    return {"path": _display_path(path, root=root), **facts}


def _extract_json_facts(payload: dict[str, Any]) -> dict[str, Any]:
    facts: dict[str, Any] = {}
    for key in (
        "schema_version",
        "generated_at",
        "selected_symbol",
        "selected_asset",
        "selected_exchange",
        "formal_research_ready",
        "summary_hash",
        "comparison_hash",
        "manifest_hash",
        "input_sha256",
        "total_events",
        "duplicate_event_ids",
        "duplicate_dedupe_keys",
        "symbol",
        "direction",
        "entry_delay_s",
        "hold_s",
        "best_direction",
    ):
        if key in payload:
            facts[key] = payload[key]

    if "totals" in payload and isinstance(payload["totals"], dict):
        facts["totals"] = _compact_mapping(payload["totals"])
    if "event_vs_baseline" in payload and isinstance(payload["event_vs_baseline"], dict):
        event_vs_baseline = payload["event_vs_baseline"]
        facts["beats_all_baselines"] = event_vs_baseline.get("beats_all_baselines")
        facts["rank_1_is_best"] = event_vs_baseline.get("rank_1_is_best")
        facts["percentile_including_equal"] = event_vs_baseline.get("percentile_including_equal")
        facts["net_pnl_usdt_minus_mean"] = event_vs_baseline.get("net_pnl_usdt_minus_mean")
    if "event_run" in payload and isinstance(payload["event_run"], dict):
        event_run = payload["event_run"]
        facts["event_net_pnl_usdt"] = event_run.get("net_pnl_usdt")
        facts["event_net_bps"] = event_run.get("net_bps")
    if "baseline" in payload and isinstance(payload["baseline"], dict):
        baseline = payload["baseline"]
        facts["baseline_runs"] = baseline.get("runs")
        facts["baseline_net_pnl_usdt_mean"] = baseline.get("net_pnl_usdt_mean")
        facts["baseline_net_pnl_usdt_max"] = baseline.get("net_pnl_usdt_max")
    if "best_run" in payload:
        facts["best_run"] = _compact_value(payload["best_run"])
    if "formal_research_blockers" in payload:
        facts["formal_research_blockers"] = _compact_value(payload["formal_research_blockers"])
    return {key: value for key, value in facts.items() if value is not None}


def _compact_mapping(payload: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "executed",
        "failed",
        "succeeded",
        "profitable_runs",
        "loss_runs",
        "net_pnl_usdt_sum",
        "symbols",
        "compared",
        "event_no_fills",
        "beats_all_baselines",
        "comparisons",
    )
    return {key: payload[key] for key in keys if key in payload}


def _compact_value(value: Any) -> Any:
    if isinstance(value, list):
        return value[:5]
    if isinstance(value, dict):
        allowed = (
            "symbol",
            "direction",
            "entry_delay_s",
            "hold_s",
            "event_time",
            "net_pnl_usdt",
            "net_bps",
            "run_dir",
            "manifest_path",
        )
        return {key: value[key] for key in allowed if key in value}
    return value


def _count_non_empty_lines(path: Path) -> int:
    with path.open("r", encoding="utf-8") as handle:
        return sum(1 for line in handle if line.strip())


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


def _path_sort_key(path: Path) -> tuple[str, ...]:
    return tuple(part.lower() for part in path.parts)


def _facts_to_text(facts: dict[str, Any]) -> str:
    if not facts:
        return ""
    pieces = []
    for key in (
        "jsonl_records",
        "total_events",
        "duplicate_event_ids",
        "duplicate_dedupe_keys",
        "symbol",
        "direction",
        "entry_delay_s",
        "hold_s",
        "formal_research_ready",
        "beats_all_baselines",
        "rank_1_is_best",
        "percentile_including_equal",
        "event_net_pnl_usdt",
        "event_net_bps",
        "baseline_runs",
        "baseline_net_pnl_usdt_mean",
        "baseline_net_pnl_usdt_max",
        "best_run",
        "totals",
    ):
        if key in facts:
            pieces.append(f"{key}={_short_value(facts[key])}")
    return ", ".join(pieces)


def _short_value(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:.6g}"
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    if isinstance(value, list):
        return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return str(value)


def _markdown_escape(value: str) -> str:
    return value.replace("|", "\\|")
