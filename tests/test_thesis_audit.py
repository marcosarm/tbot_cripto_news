from argparse import Namespace
from datetime import datetime, timezone
import csv
import json

from tbot_cripto_news.cli import build_thesis_audit_command
from tbot_cripto_news.thesis_audit import build_thesis_audit, write_thesis_audit_outputs


def _write_csv(path, rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _event_row(index: int, *, return_bps: float, event_type: str = "upgrade") -> dict[str, object]:
    return {
        "event_id": f"event-{index}",
        "symbol": "ABCUSDT",
        "asset": "ABC",
        "event_type": event_type,
        "horizon_seconds": 3600,
        "return_bps": return_bps,
        "event_time": f"2026-01-{index + 1:02d}T00:00:00+00:00",
        "research_only": True,
        "real_trading": False,
    }


def _baseline_row(index: int) -> dict[str, object]:
    return {
        "event_id": f"control-{index}",
        "symbol": "ABCUSDT",
        "asset": "ABC",
        "event_type": "unknown",
        "horizon_seconds": 3600,
        "return_bps": 1.0,
        "event_time": f"2025-12-{index + 1:02d}T00:00:00+00:00",
        "research_only": True,
        "real_trading": False,
    }


def test_build_thesis_audit_promotes_only_research_thesis_after_holdout_and_costs(tmp_path) -> None:
    candidate_path = tmp_path / "candidate.csv"
    event_rows_path = tmp_path / "events.csv"
    baseline_rows_path = tmp_path / "baseline.csv"
    _write_csv(
        candidate_path,
        [
            {
                "symbol": "ABCUSDT",
                "asset": "ABC",
                "event_type": "upgrade",
                "horizon_seconds": 3600,
                "event_count": 10,
                "baseline_count": 20,
                "event_percentile_vs_controls": 0.95,
                "baseline_verdict": "continue_research",
            }
        ],
    )
    _write_csv(event_rows_path, [_event_row(index, return_bps=value) for index, value in enumerate([40, 45, 50, 55, 60, 65, 70, 35, 40, 45])])
    _write_csv(baseline_rows_path, [_baseline_row(index) for index in range(20)])

    audit = build_thesis_audit(
        root_dir=tmp_path,
        generated_at=datetime(2026, 7, 31, 12, 0, tzinfo=timezone.utc),
        candidates=[
            {
                "candidate_id": "abc_upgrade_1h",
                "source_family": "official_schedule",
                "candidate_path": candidate_path,
                "event_rows_path": event_rows_path,
                "baseline_rows_path": baseline_rows_path,
                "symbol": "ABCUSDT",
                "asset": "ABC",
                "event_type": "upgrade",
                "horizon_s": 3600,
            }
        ],
        min_events=8,
        min_holdout_events=3,
        min_controls=10,
        min_percentile=0.9,
        min_positive_fraction=0.55,
        cost_bps=(10.0, 20.0),
    )

    result = audit["candidate_results"][0]
    assert result["decision"] == "tradable_thesis"
    assert result["selected_direction"] == "long"
    assert result["holdout_cost_tests"]["20.0"]["median_net_bps"] == 20.0
    assert audit["research_boundary"] == {
        "mode": "research_only",
        "real_trading": False,
        "paper_trading": False,
        "promotion_claim": False,
    }
    assert len(audit["audit_hash"]) == 64


def test_build_thesis_audit_blocks_github_duplicates_and_weak_percentile(tmp_path) -> None:
    candidate_path = tmp_path / "candidate.csv"
    event_rows_path = tmp_path / "events.csv"
    baseline_rows_path = tmp_path / "baseline.csv"
    raw_events_path = tmp_path / "events.jsonl"
    _write_csv(
        candidate_path,
        [
            {
                "symbol": "ABCUSDT",
                "asset": "ABC",
                "event_type": "github_commit",
                "horizon_seconds": 3600,
                "event_count": 10,
                "baseline_count": 20,
                "event_percentile_vs_controls": 0.8,
                "baseline_verdict": "continue_research",
            }
        ],
    )
    _write_csv(
        event_rows_path,
        [_event_row(index, return_bps=value, event_type="github_commit") for index, value in enumerate([40, 45, 50, 55, 60, 65, 70, 35, 40, 45])],
    )
    _write_csv(baseline_rows_path, [_baseline_row(index) for index in range(20)])
    raw_events_path.write_text(
        "\n".join(
            json.dumps(
                {
                    "event_time": "2026-01-01T00:00:00+00:00",
                    "source_type": "github_commit",
                    "metadata": {
                        "event_type": "github_commit",
                        "github_sha": "same-sha" if index < 4 else f"sha-{index}",
                        "symbols": ["ABCUSDT"],
                    },
                },
                sort_keys=True,
            )
            for index in range(10)
        )
        + "\n",
        encoding="utf-8",
    )

    audit = build_thesis_audit(
        root_dir=tmp_path,
        candidates=[
            {
                "candidate_id": "abc_github_1h",
                "source_family": "github",
                "candidate_path": candidate_path,
                "event_rows_path": event_rows_path,
                "baseline_rows_path": baseline_rows_path,
                "raw_events_path": raw_events_path,
                "symbol": "ABCUSDT",
                "asset": "ABC",
                "event_type": "github_commit",
                "horizon_s": 3600,
            }
        ],
        min_events=8,
        min_holdout_events=3,
        min_controls=10,
        min_percentile=0.9,
        min_positive_fraction=0.55,
    )

    result = audit["candidate_results"][0]
    assert result["decision"] == "blocked_or_pivot"
    assert "percentile below min_percentile=0.9" in result["blockers"]
    assert "github_duplicate_sha_fraction too high" in result["blockers"]
    assert result["github_duplication"]["duplicate_sha_rows"] == 4


def test_build_thesis_audit_blocks_exhausted_source_sample(tmp_path) -> None:
    candidate_path = tmp_path / "candidate.csv"
    event_rows_path = tmp_path / "events.csv"
    baseline_rows_path = tmp_path / "baseline.csv"
    _write_csv(
        candidate_path,
        [
            {
                "symbol": "ABCUSDT",
                "asset": "ABC",
                "event_type": "upgrade",
                "horizon_seconds": 3600,
                "event_count": 10,
                "baseline_count": 20,
                "event_percentile_vs_controls": 0.95,
                "baseline_verdict": "continue_research",
            }
        ],
    )
    _write_csv(event_rows_path, [_event_row(index, return_bps=50.0) for index in range(10)])
    _write_csv(baseline_rows_path, [_baseline_row(index) for index in range(20)])

    audit = build_thesis_audit(
        root_dir=tmp_path,
        candidates=[
            {
                "candidate_id": "abc_upgrade_1h",
                "source_family": "official_schedule",
                "candidate_path": candidate_path,
                "event_rows_path": event_rows_path,
                "baseline_rows_path": baseline_rows_path,
                "symbol": "ABCUSDT",
                "asset": "ABC",
                "event_type": "upgrade",
                "horizon_s": 3600,
                "source_sample_status": "exhausted_eligible_history_as_of_2026_07_31",
            }
        ],
        min_events=8,
        min_holdout_events=3,
        min_controls=10,
        min_percentile=0.9,
        min_positive_fraction=0.55,
    )

    result = audit["candidate_results"][0]
    assert result["decision"] == "blocked_or_pivot"
    assert result["source_sample_status"] == "exhausted_eligible_history_as_of_2026_07_31"
    assert "source_sample_status=exhausted_eligible_history_as_of_2026_07_31" in result["blockers"]


def test_write_thesis_audit_outputs_and_command(tmp_path, monkeypatch) -> None:
    audit = build_thesis_audit(root_dir=tmp_path, candidates=[])
    json_path = tmp_path / "thesis_audit.json"
    report_path = tmp_path / "thesis_audit.md"

    outputs = write_thesis_audit_outputs(audit, json_path=json_path, report_path=report_path)

    assert outputs == {"report_path": str(report_path), "json_path": str(json_path)}
    assert json.loads(json_path.read_text(encoding="utf-8"))["audit_hash"] == audit["audit_hash"]
    assert "# Thesis Audit" in report_path.read_text(encoding="utf-8")

    monkeypatch.chdir(tmp_path)
    output_dir = tmp_path / "out"
    result = build_thesis_audit_command(
        Namespace(
            json_output=str(output_dir / "thesis_audit.json"),
            report_output=str(output_dir / "thesis_audit.md"),
            train_fraction=0.7,
            min_events=20,
            min_holdout_events=6,
            min_controls=100,
            min_percentile=0.9,
            min_positive_fraction=0.55,
            cost_bps=[10.0, 20.0],
        )
    )

    assert result["candidates"] == 4
    assert result["research_boundary"]["real_trading"] is False
    assert (output_dir / "thesis_audit.json").exists()
    assert (output_dir / "thesis_audit.md").exists()
