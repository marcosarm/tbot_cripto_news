import csv
import json
from pathlib import Path

import pytest

from tbot_cripto_news.cohort_aggregation import build_publication_cohort_aggregation_report
from tbot_cripto_news.manifest import file_sha256


EVENTS = (
    ("BIO", "bio-event", "BIOUSDC", "BIOUSDT"),
    ("WLFI", "wlfi-event", "WLFIUSDC", "WLFIUSDT"),
    ("ZEC", "zec-event", "ZECUSDC", "ZECUSDT"),
)
HORIZONS = (300, 900)


def _write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _build_contract_fixture(tmp_path: Path) -> Path:
    measurements_path = tmp_path / "measurements.csv"
    measurement_rows = []
    percentiles = {
        ("BIO", 300): 0.9,
        ("WLFI", 300): 0.8,
        ("ZEC", 300): 1.0,
        ("BIO", 900): 0.7,
        ("WLFI", 900): 0.9,
        ("ZEC", 900): 0.95,
    }
    excess_returns = {
        ("BIO", 300): -2.0,
        ("WLFI", 300): 1.0,
        ("ZEC", 300): 3.0,
        ("BIO", 900): -2.0,
        ("WLFI", 900): 0.0,
        ("ZEC", 900): 3.0,
    }
    for asset, event_id, event_symbol, target_market in EVENTS:
        for horizon in HORIZONS:
            measurement_rows.append(
                {
                    "event_id": event_id,
                    "event_symbol": event_symbol,
                    "symbol": target_market,
                    "asset": asset,
                    "horizon_seconds": horizon,
                    "max_abs_excursion_bps": horizon / 10,
                    "excess_return_bps": excess_returns[(asset, horizon)],
                    "reaction_anchor": "published_at",
                    "benchmark_symbol": "BTCUSDT",
                }
            )
    _write_csv(measurements_path, measurement_rows)

    comparison_paths = {}
    for asset, _event_id, _event_symbol, target_market in EVENTS:
        path = tmp_path / f"{asset.lower()}_comparison.csv"
        _write_csv(
            path,
            [
                {
                    "symbol": target_market,
                    "asset": asset,
                    "horizon_seconds": horizon,
                    "event_count": 1,
                    "baseline_count": 30,
                    "sample_status": "thin_event_sample",
                    "event_median_max_abs_excursion_bps": horizon / 10,
                    "event_percentile_vs_controls": percentiles[(asset, horizon)],
                    "baseline_verdict": "needs_more_data",
                    "research_only": True,
                    "real_trading": False,
                    "promotion_claim": False,
                }
                for horizon in HORIZONS
            ],
        )
        comparison_paths[asset] = path

    wlfi_audit_path = tmp_path / "wlfi_audit.json"
    wlfi_audit_path.write_text(
        json.dumps(
            {
                "coverage_audit": {
                    "issues": 0,
                    "complete_24h_horizons": 60,
                    "symbol_and_market_metadata_valid": True,
                },
                "cohort": {"announcement_event_id": "wlfi-event"},
            },
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    bio_zec_audit_path = tmp_path / "bio_zec_audit.json"
    bio_zec_audit_path.write_text(
        json.dumps(
            {
                "coverage_audit": {
                    "issues": 0,
                    "complete_24h_horizons": 120,
                    "symbol_and_market_metadata_valid": True,
                },
                "assets": [
                    {"real_event_id": "bio-event"},
                    {"real_event_id": "zec-event"},
                ],
            },
            sort_keys=True,
        ),
        encoding="utf-8",
    )

    def input_row(role: str, path: Path, rows: int | None = None) -> dict[str, object]:
        row: dict[str, object] = {
            "role": role,
            "path": path.name,
            "sha256": file_sha256(path).upper(),
        }
        if rows is not None:
            row["rows"] = rows
        return row

    contract = {
        "schema_version": 1,
        "contract_id": "test_cohort_v1",
        "defined_at": "2026-07-15",
        "analysis_class": "exploratory_predefined_after_individual_results_seen",
        "confirmatory_preregistration": False,
        "research_boundary": {
            "mode": "research_only",
            "research_only": True,
            "real_trading": False,
            "paper_trading": False,
            "promotion_claim": False,
            "btengine_allowed": False,
        },
        "cohort": {
            "frozen": True,
            "event_count": 3,
            "reaction_anchor": "published_at",
            "benchmark_symbol": "BTCUSDT",
            "exchange": "binance_usdm_futures",
            "events": [
                {
                    "asset": asset,
                    "event_id": event_id,
                    "event_symbol": event_symbol,
                    "target_market": target_market,
                    "control_count": 30,
                }
                for asset, event_id, event_symbol, target_market in EVENTS
            ],
        },
        "analysis": {
            "unit_of_vote": "unique_event_id",
            "votes_per_event_per_horizon": 1,
            "event_weighting": "equal",
            "horizons_seconds": list(HORIZONS),
            "pool_horizons": False,
            "primary_motion_metric": "event_percentile_vs_controls",
            "primary_motion_source": "max_abs_excursion_bps",
            "control_reference": "same_asset_same_horizon",
            "direction_metric": "excess_return_bps",
            "direction_weighted_by_magnitude": False,
            "minimum_events_for_formal_reassessment": 10,
            "minimum_controls_per_event_horizon": 30,
        },
        "forced_output_status": {
            "sample_status": "thin_event_sample",
            "baseline_verdict": "needs_more_data",
            "research_only": True,
            "real_trading": False,
            "paper_trading": False,
            "promotion_claim": False,
        },
        "inputs": [
            input_row("event_measurements", measurements_path, 6),
            input_row("bio_comparison", comparison_paths["BIO"], 2),
            input_row("wlfi_comparison", comparison_paths["WLFI"], 2),
            input_row("zec_comparison", comparison_paths["ZEC"], 2),
            input_row("wlfi_control_audit", wlfi_audit_path),
            input_row("bio_zec_control_audit", bio_zec_audit_path),
        ],
        "required_outputs": ["csv", "json", "markdown", "audit_json"],
        "reproduction_requirement": "byte_identical",
        "limitations": ["Synthetic test cohort."],
    }
    contract_path = tmp_path / "contract.json"
    contract_path.write_text(
        json.dumps(contract, ensure_ascii=True, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    return contract_path


def test_publication_cohort_aggregation_writes_contract_outputs(tmp_path) -> None:
    contract_path = _build_contract_fixture(tmp_path)
    output_dir = tmp_path / "output"

    result = build_publication_cohort_aggregation_report(
        contract_path=contract_path,
        output_dir=output_dir,
        base_dir=tmp_path,
    )

    assert result["validation_status"] == "pass"
    assert result["aggregate_rows"] == 2
    assert result["event_detail_rows"] == 6
    assert result["sample_status"] == "thin_event_sample"
    with (output_dir / "aggregation.csv").open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["horizon_seconds"] == "300"
    assert rows[0]["median_event_percentile"] == "0.9"
    assert rows[0]["count_at_or_above_p90"] == "2"
    assert rows[0]["majority_direction"] == "long"
    assert rows[1]["majority_direction"] == "mixed"
    assert rows[1]["neutral_count"] == "1"
    payload = json.loads((output_dir / "aggregation.json").read_text(encoding="utf-8"))
    assert len(payload["event_details"]) == 6
    assert payload["confirmatory_preregistration"] is False
    audit = json.loads((output_dir / "audit.json").read_text(encoding="utf-8"))
    assert audit["cohort"]["complete"] is True
    assert audit["research_boundary"]["btengine_executed"] is False
    assert "3 events cannot establish" in (output_dir / "aggregation.md").read_text(
        encoding="utf-8"
    )


def test_publication_cohort_aggregation_is_byte_identical(tmp_path) -> None:
    contract_path = _build_contract_fixture(tmp_path)
    first_dir = tmp_path / "first"
    second_dir = tmp_path / "second"

    build_publication_cohort_aggregation_report(
        contract_path=contract_path,
        output_dir=first_dir,
        base_dir=tmp_path,
    )
    build_publication_cohort_aggregation_report(
        contract_path=contract_path,
        output_dir=second_dir,
        base_dir=tmp_path,
    )

    for name in ("aggregation.csv", "aggregation.json", "aggregation.md", "audit.json"):
        assert (first_dir / name).read_bytes() == (second_dir / name).read_bytes()


def test_publication_cohort_aggregation_accepts_multiple_measurement_inputs(tmp_path) -> None:
    contract_path = _build_contract_fixture(tmp_path)
    measurement_path = tmp_path / "measurements.csv"
    with measurement_path.open("r", encoding="utf-8", newline="") as handle:
        measurement_rows = list(csv.DictReader(handle))
    first_measurements = tmp_path / "bio_wlfi_measurements.csv"
    second_measurements = tmp_path / "zec_measurements.csv"
    _write_csv(first_measurements, measurement_rows[:4])
    _write_csv(second_measurements, measurement_rows[4:])

    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    measurement_input = next(
        item for item in contract["inputs"] if item["role"] == "event_measurements"
    )
    measurement_input.update(
        {
            "role": "bio_wlfi_event_measurements",
            "path": first_measurements.name,
            "sha256": file_sha256(first_measurements).upper(),
            "rows": 4,
        }
    )
    contract["inputs"].append(
        {
            "role": "zec_event_measurements",
            "path": second_measurements.name,
            "sha256": file_sha256(second_measurements).upper(),
            "rows": 2,
        }
    )
    contract_path.write_text(
        json.dumps(contract, ensure_ascii=True, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )

    result = build_publication_cohort_aggregation_report(
        contract_path=contract_path,
        output_dir=tmp_path / "output",
        base_dir=tmp_path,
    )

    assert result["validation_status"] == "pass"
    assert result["event_detail_rows"] == 6


def test_publication_cohort_aggregation_rejects_hash_mismatch_without_outputs(tmp_path) -> None:
    contract_path = _build_contract_fixture(tmp_path)
    (tmp_path / "bio_comparison.csv").write_text("tampered\n", encoding="utf-8")
    output_dir = tmp_path / "output"

    with pytest.raises(ValueError, match="SHA-256 mismatch for bio_comparison"):
        build_publication_cohort_aggregation_report(
            contract_path=contract_path,
            output_dir=output_dir,
            base_dir=tmp_path,
        )

    assert not output_dir.exists()


def test_publication_cohort_aggregation_requires_exact_control_count(tmp_path) -> None:
    contract_path = _build_contract_fixture(tmp_path)
    comparison_path = tmp_path / "bio_comparison.csv"
    with comparison_path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        row["baseline_count"] = 31
    _write_csv(comparison_path, rows)
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    bio_input = next(item for item in contract["inputs"] if item["role"] == "bio_comparison")
    bio_input["sha256"] = file_sha256(comparison_path).upper()
    contract_path.write_text(
        json.dumps(contract, ensure_ascii=True, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    output_dir = tmp_path / "output"

    with pytest.raises(ValueError, match="control count mismatch for BIO horizon 300"):
        build_publication_cohort_aggregation_report(
            contract_path=contract_path,
            output_dir=output_dir,
            base_dir=tmp_path,
        )

    assert not output_dir.exists()
