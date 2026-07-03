from argparse import Namespace
from datetime import datetime, timezone
import json

from tbot_cripto_news.cli import build_research_audit_command
from tbot_cripto_news.research_audit import build_research_audit, write_research_audit_outputs


def _write_comparison(path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=True, sort_keys=True) + "\n", encoding="utf-8")


def test_build_research_audit_ranks_and_blocks_candidates(tmp_path) -> None:
    runs_dir = tmp_path / "runs"
    _write_comparison(
        runs_dir / "strong_but_not_formal" / "comparison_900s.json",
        {
            "symbol": "ABCUSDT",
            "direction": "long",
            "entry_delay_s": 0,
            "hold_s": 900,
            "formal_research_ready": False,
            "formal_research_blockers": ["replication_missing"],
            "event_run": {"event_time": "2026-06-24T12:00:00+00:00", "net_pnl_usdt": 1.5, "net_bps": 10.0},
            "baseline": {"runs": 40, "net_pnl_usdt_mean": 0.1, "net_pnl_usdt_max": 1.0},
            "event_vs_baseline": {
                "net_pnl_usdt_minus_mean": 1.4,
                "rank_1_is_best": 1,
                "percentile_including_equal": 1.0,
                "beats_all_baselines": True,
            },
        },
    )
    _write_comparison(
        runs_dir / "weak_winner" / "comparison_900s.json",
        {
            "symbol": "XYZUSDT",
            "direction": "short",
            "hold_s": 900,
            "formal_research_ready": False,
            "baseline": {"runs": 7, "net_pnl_usdt_mean": 0.0, "net_pnl_usdt_max": 0.2},
            "event_run": {"net_pnl_usdt": 0.3, "net_bps": 5.0},
            "event_vs_baseline": {
                "net_pnl_usdt_minus_mean": 0.3,
                "rank_1_is_best": 1,
                "percentile_including_equal": 1.0,
                "beats_all_baselines": True,
            },
        },
    )
    _write_comparison(
        runs_dir / "near_miss" / "comparison_900s.json",
        {
            "symbol": "DEFUSDT",
            "direction": "long",
            "hold_s": 900,
            "formal_research_ready": False,
            "baseline": {"runs": 30, "net_pnl_usdt_mean": 0.0, "net_pnl_usdt_max": 1.0},
            "event_run": {"net_pnl_usdt": 0.8, "net_bps": 3.0},
            "event_vs_baseline": {
                "net_pnl_usdt_minus_mean": 0.8,
                "rank_1_is_best": 3,
                "percentile_including_equal": 0.9,
                "beats_all_baselines": False,
            },
        },
    )

    audit = build_research_audit(
        runs_dir="runs",
        root_dir=tmp_path,
        generated_at=datetime(2026, 7, 2, 12, 0, tzinfo=timezone.utc),
        min_baseline_runs=30,
        near_miss_percentile=0.85,
    )

    assert audit["totals"]["comparison_files_scanned"] == 3
    assert audit["totals"]["comparisons"] == 3
    assert audit["totals"]["beats_all_baselines_true"] == 2
    assert audit["totals"]["weak_beats_all_baselines_true"] == 1
    assert audit["totals"]["near_miss_candidates"] == 1
    assert audit["weak_positive_candidates"][0]["symbol"] == "XYZUSDT"
    assert audit["near_miss_candidates"][0]["symbol"] == "DEFUSDT"
    assert audit["comparisons"][0]["symbol"] == "ABCUSDT"
    assert "formal_research_ready=false" in audit["comparisons"][0]["audit_blockers"]
    assert audit["research_boundary"] == {
        "mode": "research_only",
        "real_trading": False,
        "promotion_claim": False,
    }
    assert len(audit["audit_hash"]) == 64


def test_write_research_audit_outputs_writes_json_and_markdown(tmp_path) -> None:
    audit = build_research_audit(
        runs_dir=tmp_path / "missing_runs",
        generated_at=datetime(2026, 7, 2, 12, 0, tzinfo=timezone.utc),
    )
    json_path = tmp_path / "research_audit.json"
    report_path = tmp_path / "research_audit.md"

    outputs = write_research_audit_outputs(audit, json_path=json_path, report_path=report_path)

    assert outputs == {"report_path": str(report_path), "json_path": str(json_path)}
    assert json.loads(json_path.read_text(encoding="utf-8"))["audit_hash"] == audit["audit_hash"]
    assert "# Research Audit" in report_path.read_text(encoding="utf-8")


def test_build_research_audit_command(tmp_path, monkeypatch) -> None:
    runs_dir = tmp_path / "runs"
    output_dir = tmp_path / "out"
    _write_comparison(
        runs_dir / "comparison_set" / "comparison_900s.json",
        {
            "symbol": "ABCUSDT",
            "direction": "long",
            "hold_s": 900,
            "formal_research_ready": False,
            "baseline": {"runs": 2, "net_pnl_usdt_mean": 0.0, "net_pnl_usdt_max": 0.1},
            "event_run": {"net_pnl_usdt": 0.2, "net_bps": 2.0},
            "event_vs_baseline": {
                "net_pnl_usdt_minus_mean": 0.2,
                "rank_1_is_best": 1,
                "percentile_including_equal": 1.0,
                "beats_all_baselines": True,
            },
        },
    )

    monkeypatch.chdir(tmp_path)
    result = build_research_audit_command(
        Namespace(
            runs_dir="runs",
            json_output=str(output_dir / "research_audit.json"),
            report_output=str(output_dir / "research_audit.md"),
            min_baseline_runs=30,
            near_miss_percentile=0.85,
        )
    )

    assert result["comparison_files_scanned"] == 1
    assert result["comparisons"] == 1
    assert result["weak_beats_all_baselines_true"] == 1
    assert result["research_boundary"]["real_trading"] is False
    assert (output_dir / "research_audit.json").exists()
    assert (output_dir / "research_audit.md").exists()
