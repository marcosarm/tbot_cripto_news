from datetime import datetime, timezone
import json

import pytest

from tbot_cripto_news.baseline import (
    build_baseline_events,
    build_control_times,
    build_local_control_times,
    build_cross_pair_comparison,
    build_direction_comparison,
    compare_event_to_baseline,
    parse_utc_datetime,
    write_baseline_events,
)
from tbot_cripto_news.storage import iter_events_jsonl


def test_parse_utc_datetime_accepts_z_suffix() -> None:
    assert parse_utc_datetime("2025-08-12T00:00:00Z") == datetime(2025, 8, 12, tzinfo=timezone.utc)


def test_parse_utc_datetime_rejects_naive_values() -> None:
    with pytest.raises(ValueError, match="timezone"):
        parse_utc_datetime("2025-08-12T00:00:00")


def test_build_control_times_excludes_event_radius() -> None:
    times = build_control_times(
        start=datetime(2025, 8, 12, 0, 0, tzinfo=timezone.utc),
        end=datetime(2025, 8, 12, 4, 0, tzinfo=timezone.utc),
        every_s=3600,
        exclude_times=[datetime(2025, 8, 12, 2, 0, tzinfo=timezone.utc)],
        exclude_radius_s=3600,
    )

    assert times == [
        datetime(2025, 8, 12, 0, 0, tzinfo=timezone.utc),
        datetime(2025, 8, 12, 4, 0, tzinfo=timezone.utc),
    ]


def test_build_control_times_filters_utc_hours() -> None:
    times = build_control_times(
        start=datetime(2025, 8, 11, 22, 0, tzinfo=timezone.utc),
        end=datetime(2025, 8, 12, 7, 0, tzinfo=timezone.utc),
        every_s=3600,
        include_hours={0, 1, 7},
    )

    assert times == [
        datetime(2025, 8, 12, 0, 0, tzinfo=timezone.utc),
        datetime(2025, 8, 12, 1, 0, tzinfo=timezone.utc),
        datetime(2025, 8, 12, 7, 0, tzinfo=timezone.utc),
    ]


def test_build_local_control_times_uses_utc_grid_and_union_of_windows() -> None:
    centers = [
        datetime(2025, 8, 12, 1, 0, tzinfo=timezone.utc),
        datetime(2025, 8, 13, 1, 0, tzinfo=timezone.utc),
    ]

    times = build_local_control_times(
        window_times=centers,
        window_radius_s=6 * 3600,
        every_s=6 * 3600,
        exclude_times=centers,
        exclude_radius_s=3600,
    )

    assert times == [
        datetime(2025, 8, 12, 6, 0, tzinfo=timezone.utc),
        datetime(2025, 8, 13, 6, 0, tzinfo=timezone.utc),
    ]


def test_build_control_times_rejects_invalid_hours() -> None:
    with pytest.raises(ValueError, match="include_hours"):
        build_control_times(
            start=datetime(2025, 8, 12, 0, 0, tzinfo=timezone.utc),
            end=datetime(2025, 8, 12, 0, 0, tzinfo=timezone.utc),
            every_s=3600,
            include_hours={24},
        )


def test_build_baseline_events_marks_synthetic_metadata() -> None:
    events = build_baseline_events(
        asset="xrp",
        symbol="xrpusdc",
        baseline_id="same_day",
        event_times=[datetime(2025, 8, 12, 6, 0, tzinfo=timezone.utc)],
        observed_at=datetime(2026, 6, 24, tzinfo=timezone.utc),
    )

    assert len(events) == 1
    assert events[0].assets == ("XRP",)
    assert events[0].metadata["baseline"] is True
    assert events[0].metadata["symbol"] == "XRPUSDC"
    assert events[0].metadata["source_id"] == "baseline_same_day"


def test_write_baseline_events_replaces_output(tmp_path) -> None:
    output = tmp_path / "baseline.jsonl"
    output.write_text("stale\n", encoding="utf-8")
    result = write_baseline_events(
        output,
        asset="XRP",
        symbol="XRPUSDC",
        baseline_id="same_day",
        event_times=[
            datetime(2025, 8, 12, 6, 0, tzinfo=timezone.utc),
            datetime(2025, 8, 12, 12, 0, tzinfo=timezone.utc),
        ],
    )

    assert result["events"] == 2
    assert len(list(iter_events_jsonl(output))) == 2


def test_compare_event_to_baseline_writes_ranked_result(tmp_path) -> None:
    event_summary = {
        "runs": [
            {
                "symbol": "XRPUSDC",
                "direction": "long",
                "entry_delay_s": 0,
                "hold_s": 900,
                "event_time": "2025-08-12T00:00:00+00:00",
                "manifest_path": "event/manifest.json",
                "fill_summary": {"net_pnl_usdt": 0.074637, "net_bps": 23.8381},
            }
        ]
    }
    baseline_summary = {
        "runs": [
            {
                "symbol": "XRPUSDC",
                "direction": "long",
                "entry_delay_s": 0,
                "hold_s": 900,
                "event_time": "2025-08-12T06:00:00+00:00",
                "fill_summary": {"net_pnl_usdt": 0.01, "net_bps": 3.0},
            },
            {
                "symbol": "XRPUSDC",
                "direction": "long",
                "entry_delay_s": 0,
                "hold_s": 900,
                "event_time": "2025-08-12T12:00:00+00:00",
                "fill_summary": {"net_pnl_usdt": -0.02, "net_bps": -6.0},
            },
            {
                "symbol": "XRPUSDC",
                "direction": "long",
                "entry_delay_s": 0,
                "hold_s": 900,
                "event_time": "2025-08-12T18:00:00+00:00",
                "fill_summary": {"net_pnl_usdt": None, "net_bps": None},
            },
            {
                "symbol": "XRPUSDC",
                "direction": "long",
                "entry_delay_s": 60,
                "hold_s": 900,
                "event_time": "2025-08-12T19:00:00+00:00",
                "fill_summary": {"net_pnl_usdt": 9.0, "net_bps": 900.0},
            },
        ]
    }
    event_path = tmp_path / "event_summary.json"
    baseline_path = tmp_path / "baseline_summary.json"
    output_path = tmp_path / "comparison.json"
    event_path.write_text(json.dumps(event_summary), encoding="utf-8")
    baseline_path.write_text(json.dumps(baseline_summary), encoding="utf-8")

    result = compare_event_to_baseline(
        event_summary_path=event_path,
        baseline_summary_path=baseline_path,
        symbol="XRPUSDC",
        hold_s=900,
        output_path=output_path,
    )

    assert result["baseline"]["runs"] == 2
    assert result["baseline"]["ignored_runs_without_net_pnl"] == 1
    assert result["entry_delay_s"] == 0
    assert result["event_vs_baseline"]["beats_all_baselines"] is True
    assert result["event_vs_baseline"]["rank_1_is_best"] == 1
    assert output_path.exists()


def test_build_cross_pair_comparison_includes_event_no_fills(tmp_path) -> None:
    comparison_path = tmp_path / "xrp_comparison.json"
    ada_summary_path = tmp_path / "ada_summary.json"
    output_path = tmp_path / "cross_pair.json"
    report_path = tmp_path / "cross_pair.md"
    comparison_path.write_text(
        json.dumps(
            {
                "symbol": "XRPUSDC",
                "direction": "long",
                "hold_s": 900,
                "event_summary_path": "xrp_event_summary.json",
                "baseline_summary_path": "xrp_baseline_summary.json",
                "event_run": {"net_pnl_usdt": 0.074637, "net_bps": 23.8381},
                "baseline": {
                    "runs": 7,
                    "ignored_runs_without_net_pnl": 0,
                    "net_pnl_usdt_mean": -0.047522,
                    "net_pnl_usdt_max": 0.095495,
                },
                "event_vs_baseline": {
                    "rank_1_is_best": 2,
                    "percentile_including_equal": 0.8571428571,
                    "beats_all_baselines": False,
                },
            }
        ),
        encoding="utf-8",
    )
    ada_summary_path.write_text(
        json.dumps(
            {
                "runs": [
                    {
                        "symbol": "ADAUSDC",
                        "direction": "long",
                        "hold_s": 900,
                        "fill_summary": {"net_pnl_usdt": None, "net_bps": None},
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    result = build_cross_pair_comparison(
        comparison_paths=[comparison_path],
        event_summary_paths=[ada_summary_path],
        output_path=output_path,
        report_path=report_path,
    )

    assert result["totals"]["symbols"] == 2
    assert result["totals"]["compared"] == 1
    assert result["totals"]["event_no_fills"] == 1
    assert {row["status"] for row in result["rows"]} == {"compared", "event_no_fills"}
    assert output_path.exists()
    assert "ADAUSDC" in report_path.read_text(encoding="utf-8")


def test_build_direction_comparison_selects_best_percentile(tmp_path) -> None:
    long_path = tmp_path / "long.json"
    short_path = tmp_path / "short.json"
    output_path = tmp_path / "directions.json"
    report_path = tmp_path / "directions.md"
    long_path.write_text(
        json.dumps(
            {
                "symbol": "XRPUSDC",
                "direction": "long",
                "hold_s": 900,
                "event_run": {"net_pnl_usdt": 0.074637, "net_bps": 23.8381},
                "baseline": {
                    "runs": 7,
                    "net_pnl_usdt_mean": -0.047522,
                    "net_pnl_usdt_max": 0.095495,
                },
                "event_vs_baseline": {
                    "net_pnl_usdt_minus_mean": 0.122159,
                    "rank_1_is_best": 2,
                    "percentile_including_equal": 0.8571428571,
                    "beats_all_baselines": False,
                },
            }
        ),
        encoding="utf-8",
    )
    short_path.write_text(
        json.dumps(
            {
                "symbol": "XRPUSDC",
                "direction": "short",
                "hold_s": 900,
                "event_run": {"net_pnl_usdt": -0.1543555, "net_bps": -49.3243},
                "baseline": {
                    "runs": 7,
                    "net_pnl_usdt_mean": -0.017522,
                    "net_pnl_usdt_max": 0.145669,
                },
                "event_vs_baseline": {
                    "net_pnl_usdt_minus_mean": -0.136833,
                    "rank_1_is_best": 7,
                    "percentile_including_equal": 0.1428571429,
                    "beats_all_baselines": False,
                },
            }
        ),
        encoding="utf-8",
    )

    result = build_direction_comparison(
        comparison_paths=[short_path, long_path],
        output_path=output_path,
        report_path=report_path,
    )

    assert result["best_direction"]["direction"] == "long"
    assert result["totals"]["comparisons"] == 2
    assert output_path.exists()
    assert "short" in report_path.read_text(encoding="utf-8")
