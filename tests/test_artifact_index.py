from argparse import Namespace
from datetime import datetime, timezone
import json

from tbot_cripto_news.artifact_index import build_research_artifact_index, write_artifact_index_outputs
from tbot_cripto_news.cli import build_artifact_index_command


def _write_json(path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=True, sort_keys=True) + "\n", encoding="utf-8")


def test_build_research_artifact_index_summarizes_data_and_runs(tmp_path) -> None:
    data_dir = tmp_path / "data"
    runs_dir = tmp_path / "runs"
    event_path = data_dir / "raw" / "events.jsonl"
    event_path.parent.mkdir(parents=True)
    event_path.write_text('{"event_id":"abc"}\n{"event_id":"def"}\n', encoding="utf-8")
    (data_dir / ".gitkeep").write_text("\n", encoding="utf-8")

    run_dir = runs_dir / "event_matrix"
    _write_json(
        run_dir / "summary.json",
        {
            "schema_version": 1,
            "formal_research_ready": True,
            "totals": {"executed": 2, "failed": 0},
            "event_vs_baseline": {"beats_all_baselines": False, "rank_1_is_best": False},
            "event_run": {"net_pnl_usdt": 1.23, "net_bps": 4.56},
        },
    )
    _write_json(run_dir / "run_001" / "btengine_backtest_manifest.json", {"schema_version": 1})
    (run_dir / "fills.csv").write_text("id\n1\n", encoding="utf-8")

    index = build_research_artifact_index(
        data_dir="data",
        runs_dir="runs",
        root_dir=tmp_path,
        generated_at=datetime(2026, 7, 2, 12, 0, tzinfo=timezone.utc),
    )

    assert index["data_dir"] == "data"
    assert index["runs_dir"] == "runs"
    assert index["totals"]["data_files"] == 1
    assert index["totals"]["run_directories"] == 1
    assert index["totals"]["run_files"] == 3
    assert index["totals"]["btengine_manifests"] == 1
    assert index["totals"]["formal_research_ready_true"] == 1
    assert index["totals"]["beats_all_baselines_true"] == 0
    assert index["data_files"][0]["summary"] == {"jsonl_records": 2}
    assert index["run_directories"][0]["json_summaries"][0]["formal_research_ready"] is True
    assert index["research_boundary"] == {
        "mode": "research_only",
        "real_trading": False,
        "promotion_claim": False,
    }
    assert len(index["index_hash"]) == 64


def test_write_artifact_index_outputs_writes_json_and_markdown(tmp_path) -> None:
    index = build_research_artifact_index(
        data_dir=tmp_path / "missing_data",
        runs_dir=tmp_path / "missing_runs",
        generated_at=datetime(2026, 7, 2, 12, 0, tzinfo=timezone.utc),
    )
    json_path = tmp_path / "artifact_index.json"
    report_path = tmp_path / "artifact_index.md"

    outputs = write_artifact_index_outputs(index, json_path=json_path, report_path=report_path)

    assert outputs == {"report_path": str(report_path), "json_path": str(json_path)}
    assert json.loads(json_path.read_text(encoding="utf-8"))["index_hash"] == index["index_hash"]
    assert "# Research Artifact Index" in report_path.read_text(encoding="utf-8")


def test_build_artifact_index_command(tmp_path, monkeypatch) -> None:
    data_dir = tmp_path / "data"
    runs_dir = tmp_path / "runs"
    output_dir = tmp_path / "out"
    event_path = data_dir / "raw" / "events.jsonl"
    event_path.parent.mkdir(parents=True)
    event_path.write_text('{"event_id":"abc"}\n', encoding="utf-8")
    _write_json(runs_dir / "event_matrix" / "summary.json", {"formal_research_ready": False})

    monkeypatch.chdir(tmp_path)
    result = build_artifact_index_command(
        Namespace(
            data_dir="data",
            runs_dir="runs",
            json_output=str(output_dir / "artifact_index.json"),
            report_output=str(output_dir / "artifact_index.md"),
            max_key_files_per_run=12,
        )
    )

    assert result["data_files"] == 1
    assert result["run_directories"] == 1
    assert result["research_boundary"]["real_trading"] is False
    assert (output_dir / "artifact_index.json").exists()
    assert (output_dir / "artifact_index.md").exists()
