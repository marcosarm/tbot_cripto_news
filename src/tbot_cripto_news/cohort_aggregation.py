from __future__ import annotations

import csv
import io
import json
from collections import Counter
from pathlib import Path
from statistics import median
from typing import Any

from .manifest import file_sha256


PUBLICATION_COHORT_AGGREGATION_COLUMNS = (
    "contract_id",
    "horizon_seconds",
    "event_count",
    "event_ids",
    "event_percentiles",
    "median_event_percentile",
    "minimum_event_percentile",
    "maximum_event_percentile",
    "count_at_or_above_p90",
    "rate_at_or_above_p90",
    "count_equal_to_1",
    "rate_equal_to_1",
    "long_count",
    "short_count",
    "neutral_count",
    "majority_direction",
    "majority_direction_rate",
    "sample_status",
    "baseline_verdict",
    "research_only",
    "real_trading",
    "paper_trading",
    "promotion_claim",
)

_REQUIRED_MEASUREMENT_COLUMNS = {
    "event_id",
    "event_symbol",
    "symbol",
    "asset",
    "horizon_seconds",
    "max_abs_excursion_bps",
    "excess_return_bps",
    "reaction_anchor",
    "benchmark_symbol",
}


def _is_event_measurements_role(role: str) -> bool:
    return role == "event_measurements" or role.endswith("_event_measurements")
_REQUIRED_COMPARISON_COLUMNS = {
    "symbol",
    "asset",
    "horizon_seconds",
    "event_count",
    "baseline_count",
    "sample_status",
    "event_median_max_abs_excursion_bps",
    "event_percentile_vs_controls",
    "baseline_verdict",
    "research_only",
    "real_trading",
    "promotion_claim",
}


def _round8(value: float) -> float:
    return round(value, 8)


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    normalized = str(value).strip().lower()
    if normalized in {"true", "1", "yes"}:
        return True
    if normalized in {"false", "0", "no"}:
        return False
    raise ValueError(f"invalid boolean value: {value!r}")


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def _load_csv(path: Path, required_columns: set[str]) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = set(reader.fieldnames or ())
        missing = required_columns - columns
        if missing:
            raise ValueError(f"missing columns in {path}: {', '.join(sorted(missing))}")
        return list(reader)


def _resolve_input(base_dir: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else base_dir / path


def _validate_contract_shape(contract: dict[str, Any]) -> None:
    if contract.get("schema_version") != 1:
        raise ValueError("unsupported aggregation contract schema_version")
    if not str(contract.get("contract_id") or "").strip():
        raise ValueError("aggregation contract requires contract_id")
    cohort = contract.get("cohort")
    analysis = contract.get("analysis")
    forced_status = contract.get("forced_output_status")
    if not isinstance(cohort, dict) or cohort.get("frozen") is not True:
        raise ValueError("aggregation cohort must be frozen")
    if not isinstance(cohort.get("events"), list) or not cohort["events"]:
        raise ValueError("aggregation cohort requires events")
    if int(cohort.get("event_count", 0)) != len(cohort["events"]):
        raise ValueError("cohort event_count does not match events")
    if not isinstance(analysis, dict) or analysis.get("unit_of_vote") != "unique_event_id":
        raise ValueError("aggregation unit_of_vote must be unique_event_id")
    if analysis.get("event_weighting") != "equal" or analysis.get("pool_horizons") is not False:
        raise ValueError("aggregation requires equal weights and separate horizons")
    horizons = analysis.get("horizons_seconds")
    if not isinstance(horizons, list) or not horizons or len(horizons) != len(set(horizons)):
        raise ValueError("aggregation contract requires unique horizons_seconds")
    if analysis.get("primary_motion_metric") != "event_percentile_vs_controls":
        raise ValueError("unsupported primary motion metric")
    if analysis.get("direction_metric") != "excess_return_bps":
        raise ValueError("unsupported direction metric")
    if not isinstance(forced_status, dict):
        raise ValueError("aggregation contract requires forced_output_status")
    expected_status = {
        "sample_status": "thin_event_sample",
        "baseline_verdict": "needs_more_data",
        "research_only": True,
        "real_trading": False,
        "paper_trading": False,
        "promotion_claim": False,
    }
    if any(forced_status.get(key) != value for key, value in expected_status.items()):
        raise ValueError("forced_output_status violates the research-only contract")


def _validate_inputs(
    contract: dict[str, Any],
    *,
    base_dir: Path,
) -> tuple[dict[str, Path], list[dict[str, Any]]]:
    inputs = contract.get("inputs")
    if not isinstance(inputs, list) or not inputs:
        raise ValueError("aggregation contract requires inputs")
    paths: dict[str, Path] = {}
    validation: list[dict[str, Any]] = []
    for item in inputs:
        if not isinstance(item, dict):
            raise ValueError("aggregation input must be an object")
        role = str(item.get("role") or "").strip()
        relative_path = str(item.get("path") or "").strip()
        expected_hash = str(item.get("sha256") or "").upper()
        if not role or role in paths:
            raise ValueError(f"invalid or duplicate aggregation input role: {role!r}")
        path = _resolve_input(base_dir, relative_path)
        if not path.is_file():
            raise ValueError(f"missing aggregation input for {role}: {path}")
        actual_hash = file_sha256(path).upper()
        if actual_hash != expected_hash:
            raise ValueError(
                f"SHA-256 mismatch for {role}: expected {expected_hash}, got {actual_hash}"
            )
        expected_rows = item.get("rows")
        if expected_rows is not None:
            rows = _load_csv(path, set())
            if len(rows) != int(expected_rows):
                raise ValueError(
                    f"row count mismatch for {role}: expected {expected_rows}, got {len(rows)}"
                )
        paths[role] = path
        validation.append(
            {
                "role": role,
                "path": relative_path.replace("\\", "/"),
                "sha256": actual_hash,
                "rows": int(expected_rows) if expected_rows is not None else None,
                "status": "valid",
            }
        )
    if not any(_is_event_measurements_role(role) for role in paths):
        raise ValueError("aggregation contract requires at least one event measurements input")
    return paths, validation


def _validate_control_audits(
    *,
    contract_events: list[dict[str, Any]],
    input_paths: dict[str, Path],
) -> list[str]:
    audited_event_ids: set[str] = set()
    audit_roles: list[str] = []
    for role, path in input_paths.items():
        if not role.endswith("control_audit"):
            continue
        audit_roles.append(role)
        audit = _load_json(path)
        coverage = audit.get("coverage_audit")
        if not isinstance(coverage, dict):
            raise ValueError(f"missing coverage_audit in {role}")
        if int(coverage.get("issues", -1)) != 0:
            raise ValueError(f"control coverage issues present in {role}")
        if coverage.get("symbol_and_market_metadata_valid") is not True:
            raise ValueError(f"invalid symbol or market metadata in {role}")
        if int(coverage.get("complete_24h_horizons", 0)) <= 0:
            raise ValueError(f"incomplete 24h controls in {role}")
        cohort = audit.get("cohort")
        if isinstance(cohort, dict) and cohort.get("announcement_event_id"):
            audited_event_ids.add(str(cohort["announcement_event_id"]))
        assets = audit.get("assets")
        if isinstance(assets, list):
            audited_event_ids.update(
                str(asset["real_event_id"])
                for asset in assets
                if isinstance(asset, dict) and asset.get("real_event_id")
            )
    if not audit_roles:
        raise ValueError("aggregation contract requires at least one control audit")
    expected_event_ids = {str(event["event_id"]) for event in contract_events}
    missing = expected_event_ids - audited_event_ids
    if missing:
        raise ValueError(f"events missing from control audits: {', '.join(sorted(missing))}")
    return sorted(audit_roles)


def _direction(excess_return_bps: float) -> str:
    if excess_return_bps > 0:
        return "long"
    if excess_return_bps < 0:
        return "short"
    return "neutral"


def _majority_direction(counts: Counter[str], event_count: int) -> tuple[str, float]:
    highest = max(counts.values(), default=0)
    rate = highest / event_count if event_count else 0.0
    winners = [direction for direction, count in counts.items() if count == highest]
    if len(winners) != 1 or highest <= event_count / 2:
        return "mixed", _round8(rate)
    return winners[0], _round8(rate)


def build_publication_cohort_aggregation(
    *,
    contract: dict[str, Any],
    input_paths: dict[str, Path],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    events = list(contract["cohort"]["events"])
    horizons = sorted(int(value) for value in contract["analysis"]["horizons_seconds"])
    benchmark_symbol = str(contract["cohort"]["benchmark_symbol"])
    reaction_anchor = str(contract["cohort"]["reaction_anchor"])
    min_controls = int(contract["analysis"]["minimum_controls_per_event_horizon"])
    forced = contract["forced_output_status"]

    measurements: dict[tuple[str, int], dict[str, str]] = {}
    measurement_roles = sorted(
        role for role in input_paths if _is_event_measurements_role(role)
    )
    for role in measurement_roles:
        measurement_rows = _load_csv(
            input_paths[role], _REQUIRED_MEASUREMENT_COLUMNS
        )
        for row in measurement_rows:
            key = (str(row["event_id"]), int(row["horizon_seconds"]))
            if key in measurements:
                raise ValueError(
                    f"duplicate event measurement: {key[0]} horizon {key[1]}"
                )
            measurements[key] = row

    expected_keys = {
        (str(event["event_id"]), horizon)
        for event in events
        for horizon in horizons
    }
    if set(measurements) != expected_keys:
        missing = expected_keys - set(measurements)
        extra = set(measurements) - expected_keys
        raise ValueError(f"event measurement key mismatch: missing={len(missing)} extra={len(extra)}")

    comparisons: dict[tuple[str, int], dict[str, str]] = {}
    for event in events:
        asset = str(event["asset"])
        role = f"{asset.lower()}_comparison"
        if role not in input_paths:
            raise ValueError(f"missing comparison input role: {role}")
        rows = _load_csv(input_paths[role], _REQUIRED_COMPARISON_COLUMNS)
        for row in rows:
            key = (str(row["asset"]), int(row["horizon_seconds"]))
            if key in comparisons:
                raise ValueError(f"duplicate comparison: {key[0]} horizon {key[1]}")
            comparisons[key] = row

    expected_comparison_keys = {
        (str(event["asset"]), horizon)
        for event in events
        for horizon in horizons
    }
    if set(comparisons) != expected_comparison_keys:
        missing = expected_comparison_keys - set(comparisons)
        extra = set(comparisons) - expected_comparison_keys
        raise ValueError(f"comparison key mismatch: missing={len(missing)} extra={len(extra)}")

    details: list[dict[str, Any]] = []
    rows_by_horizon: dict[int, list[dict[str, Any]]] = {horizon: [] for horizon in horizons}
    for event in events:
        event_id = str(event["event_id"])
        asset = str(event["asset"])
        for horizon in horizons:
            measurement = measurements[(event_id, horizon)]
            comparison = comparisons[(asset, horizon)]
            mapping_valid = (
                measurement["asset"] == asset
                and measurement["event_symbol"] == str(event["event_symbol"])
                and measurement["symbol"] == str(event["target_market"])
                and measurement["reaction_anchor"] == reaction_anchor
                and measurement["benchmark_symbol"] == benchmark_symbol
                and comparison["asset"] == asset
                and comparison["symbol"] == str(event["target_market"])
            )
            if not mapping_valid:
                raise ValueError(f"event mapping mismatch for {asset} horizon {horizon}")
            if int(comparison["event_count"]) != 1:
                raise ValueError(f"event_count must be 1 for {asset} horizon {horizon}")
            expected_controls = int(event["control_count"])
            if expected_controls < min_controls:
                raise ValueError(f"contract control count below minimum for {asset}")
            if int(comparison["baseline_count"]) != expected_controls:
                raise ValueError(
                    f"control count mismatch for {asset} horizon {horizon}: "
                    f"expected {expected_controls}, got {comparison['baseline_count']}"
                )
            if comparison["sample_status"] != forced["sample_status"]:
                raise ValueError(f"sample status mismatch for {asset} horizon {horizon}")
            if comparison["baseline_verdict"] != forced["baseline_verdict"]:
                raise ValueError(f"baseline verdict mismatch for {asset} horizon {horizon}")
            if not _as_bool(comparison["research_only"]):
                raise ValueError(f"research_only must be true for {asset} horizon {horizon}")
            if _as_bool(comparison["real_trading"]) or _as_bool(comparison["promotion_claim"]):
                raise ValueError(f"operational boundary violated for {asset} horizon {horizon}")
            measurement_excursion = float(measurement["max_abs_excursion_bps"])
            comparison_excursion = float(comparison["event_median_max_abs_excursion_bps"])
            if abs(measurement_excursion - comparison_excursion) > 1e-8:
                raise ValueError(f"excursion mismatch for {asset} horizon {horizon}")

            excess_return = float(measurement["excess_return_bps"])
            detail = {
                "asset": asset,
                "event_id": event_id,
                "event_symbol": str(event["event_symbol"]),
                "target_market": str(event["target_market"]),
                "horizon_seconds": horizon,
                "event_percentile_vs_controls": _round8(
                    float(comparison["event_percentile_vs_controls"])
                ),
                "max_abs_excursion_bps": _round8(measurement_excursion),
                "excess_return_bps": _round8(excess_return),
                "direction": _direction(excess_return),
                "control_count": int(comparison["baseline_count"]),
            }
            details.append(detail)
            rows_by_horizon[horizon].append(detail)

    aggregate_rows: list[dict[str, Any]] = []
    expected_event_count = int(contract["cohort"]["event_count"])
    for horizon in horizons:
        horizon_details = sorted(rows_by_horizon[horizon], key=lambda item: item["asset"])
        if len(horizon_details) != expected_event_count:
            raise ValueError(f"incomplete cohort for horizon {horizon}")
        percentiles = [float(item["event_percentile_vs_controls"]) for item in horizon_details]
        direction_counts = Counter(str(item["direction"]) for item in horizon_details)
        majority, majority_rate = _majority_direction(direction_counts, expected_event_count)
        count_p90 = sum(value >= 0.90 for value in percentiles)
        count_one = sum(value == 1.0 for value in percentiles)
        aggregate_rows.append(
            {
                "contract_id": str(contract["contract_id"]),
                "horizon_seconds": horizon,
                "event_count": expected_event_count,
                "event_ids": "|".join(item["event_id"] for item in horizon_details),
                "event_percentiles": "|".join(
                    f"{item['asset']}={item['event_percentile_vs_controls']:.8f}"
                    for item in horizon_details
                ),
                "median_event_percentile": _round8(float(median(percentiles))),
                "minimum_event_percentile": _round8(min(percentiles)),
                "maximum_event_percentile": _round8(max(percentiles)),
                "count_at_or_above_p90": count_p90,
                "rate_at_or_above_p90": _round8(count_p90 / expected_event_count),
                "count_equal_to_1": count_one,
                "rate_equal_to_1": _round8(count_one / expected_event_count),
                "long_count": direction_counts["long"],
                "short_count": direction_counts["short"],
                "neutral_count": direction_counts["neutral"],
                "majority_direction": majority,
                "majority_direction_rate": majority_rate,
                **forced,
            }
        )
    return aggregate_rows, sorted(details, key=lambda item: (item["horizon_seconds"], item["asset"]))


def _render_csv(rows: list[dict[str, Any]]) -> str:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(
        output,
        fieldnames=PUBLICATION_COHORT_AGGREGATION_COLUMNS,
        extrasaction="ignore",
        lineterminator="\n",
    )
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def _render_markdown(contract: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    event_count = int(contract["cohort"]["event_count"])
    lines = [
        "# Publication Cohort Aggregation",
        "",
        "## Contract",
        "",
        f"- contract_id: `{contract['contract_id']}`",
        f"- defined_at: `{contract['defined_at']}`",
        f"- analysis_class: `{contract['analysis_class']}`",
        f"- events: {contract['cohort']['event_count']}",
        "- unit_of_vote: `unique_event_id`",
        "- event_weighting: `equal`",
        "- benchmark_symbol: `BTCUSDT`",
        "",
        "## Boundary",
        "",
        "- mode: research_only",
        "- sample_status: thin_event_sample",
        "- baseline_verdict: needs_more_data",
        "- real_trading: false",
        "- paper_trading: false",
        "- promotion_claim: false",
        "- btengine_executed: false",
        "",
        "## Horizon Results",
        "",
        "| horizon_s | events | median percentile | min | max | >= p90 | = 1 | long | short | neutral | majority | rate |",
        "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: |",
    ]
    for row in rows:
        lines.append(
            "| "
            + " | ".join(
                str(row[key])
                for key in (
                    "horizon_seconds",
                    "event_count",
                    "median_event_percentile",
                    "minimum_event_percentile",
                    "maximum_event_percentile",
                    "count_at_or_above_p90",
                    "count_equal_to_1",
                    "long_count",
                    "short_count",
                    "neutral_count",
                    "majority_direction",
                    "majority_direction_rate",
                )
            )
            + " |"
        )
    lines.extend(
        [
            "",
            "## Interpretation",
            "",
            "- Percentiles compare maximum absolute excursion with 30 controls from the same asset and horizon.",
            "- Direction is the sign of excess return versus BTCUSDT and is not weighted by magnitude.",
            "- Horizons are separate and were not pooled or selected after observing this aggregation.",
            "- Individual results were known before the contract; this is exploratory, not confirmatory.",
            f"- {event_count} events cannot establish an executable long/short signal or authorize btengine.",
            "",
        ]
    )
    return "\n".join(lines)


def _write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(content)


def build_publication_cohort_aggregation_report(
    *,
    contract_path: str | Path,
    output_dir: str | Path,
    base_dir: str | Path = ".",
) -> dict[str, Any]:
    contract_target = Path(contract_path)
    contract = _load_json(contract_target)
    _validate_contract_shape(contract)
    input_paths, input_validation = _validate_inputs(contract, base_dir=Path(base_dir))
    audit_roles = _validate_control_audits(
        contract_events=list(contract["cohort"]["events"]),
        input_paths=input_paths,
    )
    rows, details = build_publication_cohort_aggregation(
        contract=contract,
        input_paths=input_paths,
    )

    output_root = Path(output_dir)
    csv_path = output_root / "aggregation.csv"
    json_path = output_root / "aggregation.json"
    markdown_path = output_root / "aggregation.md"
    audit_path = output_root / "audit.json"
    contract_hash = file_sha256(contract_target).upper()
    payload = {
        "schema_version": 1,
        "contract_id": contract["contract_id"],
        "contract_defined_at": contract["defined_at"],
        "contract_sha256": contract_hash,
        "analysis_class": contract["analysis_class"],
        "confirmatory_preregistration": False,
        "research_boundary": contract["research_boundary"],
        "input_validation": input_validation,
        "rows": rows,
        "event_details": details,
        "limitations": contract["limitations"],
    }
    _write_text(csv_path, _render_csv(rows))
    _write_text(
        json_path,
        json.dumps(payload, ensure_ascii=True, sort_keys=True, indent=2) + "\n",
    )
    _write_text(markdown_path, _render_markdown(contract, rows))

    output_validation = [
        {
            "role": role,
            "file": path.name,
            "sha256": file_sha256(path).upper(),
        }
        for role, path in (
            ("aggregation_csv", csv_path),
            ("aggregation_json", json_path),
            ("aggregation_markdown", markdown_path),
        )
    ]
    audit = {
        "schema_version": 1,
        "contract_id": contract["contract_id"],
        "contract_defined_at": contract["defined_at"],
        "contract_sha256": contract_hash,
        "validation_status": "pass",
        "validated_control_audit_roles": audit_roles,
        "input_validation": input_validation,
        "output_validation": output_validation,
        "cohort": {
            "event_count": contract["cohort"]["event_count"],
            "horizon_count": len(contract["analysis"]["horizons_seconds"]),
            "aggregate_rows": len(rows),
            "event_detail_rows": len(details),
            "complete": True,
        },
        "research_boundary": {
            **contract["research_boundary"],
            "btengine_executed": False,
        },
        "reproduction_requirement": contract["reproduction_requirement"],
    }
    _write_text(
        audit_path,
        json.dumps(audit, ensure_ascii=True, sort_keys=True, indent=2) + "\n",
    )
    return {
        "contract_id": contract["contract_id"],
        "output_dir": str(output_root),
        "csv_output": str(csv_path),
        "json_output": str(json_path),
        "markdown_output": str(markdown_path),
        "audit_output": str(audit_path),
        "aggregate_rows": len(rows),
        "event_detail_rows": len(details),
        "validation_status": "pass",
        "sample_status": contract["forced_output_status"]["sample_status"],
        "baseline_verdict": contract["forced_output_status"]["baseline_verdict"],
        "research_boundary": audit["research_boundary"],
    }
