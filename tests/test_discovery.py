import csv
from datetime import datetime, timezone

from tbot_cripto_news.discovery import (
    build_event_candle_coverage_report,
    build_event_candle_coverage_rows,
    build_news_sensitivity_baseline_comparison,
    build_news_sensitivity_baseline_comparison_report,
    build_news_sensitivity_event_rows,
    build_news_sensitivity_report,
    build_publication_cohort_event_rows,
    build_publication_cohort_sensitivity_report,
    build_news_sensitivity_scores,
    parse_symbol_map,
    parse_symbol_path_map,
    symbols_for_event,
)
from tbot_cripto_news.events import NewsEvent, SourceType
from tbot_cripto_news.storage import append_events_jsonl


def _event(
    asset: str,
    *,
    event_time: datetime,
    symbol: str | None = None,
    published_at: datetime | None = None,
) -> NewsEvent:
    metadata = {"source_id": "binance_announcements"}
    if symbol:
        metadata["symbol"] = symbol
    return NewsEvent.create(
        observed_at=event_time,
        source_type=SourceType.EXCHANGE_ANNOUNCEMENT,
        source_name="Binance Announcements",
        source_url="https://example.test/listing",
        raw_text=f"Binance will list {asset}.",
        assets=[asset],
        raw_payload={"title": f"Binance will list {asset}."},
        published_at=published_at or event_time,
        event_time=event_time,
        tags=["listing", "binance"],
        metadata=metadata,
    )


def _write_candles(path) -> None:
    path.write_text(
        "\n".join(
            [
                "open_time,close_time,open,high,low,close,volume",
                "2026-06-24T11:59:00+00:00,2026-06-24T11:59:59+00:00,90,91,89,90,100",
                "2026-06-24T12:01:00+00:00,2026-06-24T12:01:59+00:00,100,112,98,110,200",
                "2026-06-24T12:02:00+00:00,2026-06-24T12:02:59+00:00,110,115,105,112,250",
                "2026-06-24T12:59:00+00:00,2026-06-24T12:59:59+00:00,200,201,199,200,100",
                "2026-06-24T13:01:00+00:00,2026-06-24T13:01:59+00:00,200,205,180,190,300",
                "2026-06-24T13:02:00+00:00,2026-06-24T13:02:59+00:00,190,195,175,180,250",
            ]
        )
        + "\n",
        encoding="utf-8",
    )


def _write_symbol_time_candles(path) -> None:
    path.write_text(
        "\n".join(
            [
                "open_time,close_time,open,high,low,close,volume",
                "2026-06-04T14:00:00+00:00,2026-06-04T14:00:59+00:00,100,105,99,104,100",
                "2026-06-04T14:15:00+00:00,2026-06-04T14:15:59+00:00,200,202,180,190,250",
                "2026-06-04T14:16:00+00:00,2026-06-04T14:16:59+00:00,190,196,185,195,300",
            ]
        )
        + "\n",
        encoding="utf-8",
    )


def test_symbols_for_event_prefers_metadata_symbol() -> None:
    event = _event(
        "ABC",
        event_time=datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc),
        symbol="ABCUSDC",
    )

    assert symbols_for_event(event, default_quote_asset="USDT") == ("ABCUSDC",)


def test_discovery_uses_symbol_specific_event_time_for_multi_contract_listing(tmp_path) -> None:
    events_path = tmp_path / "events.jsonl"
    candles_path = tmp_path / "BTWUSDT_1m.csv"
    event_time = datetime(2026, 6, 4, 14, 0, tzinfo=timezone.utc)
    event = NewsEvent.create(
        observed_at=event_time,
        source_type=SourceType.EXCHANGE_ANNOUNCEMENT,
        source_name="Binance Announcements",
        source_url="https://example.test/listing",
        raw_text="Binance Futures will launch ZESTUSDT and BTWUSDT perpetual contracts.",
        assets=["BTW", "ZEST"],
        raw_payload={"title": "Binance Futures will launch ZESTUSDT and BTWUSDT perpetual contracts."},
        published_at=datetime(2026, 6, 4, 12, 44, tzinfo=timezone.utc),
        event_time=event_time,
        tags=["listing", "binance", "futures"],
        metadata={
            "source_id": "binance_announcements",
            "event_type": "binance_futures_listing",
            "symbols": ["ZESTUSDT", "BTWUSDT"],
            "symbol_event_times": {
                "ZESTUSDT": "2026-06-04T14:00:00+00:00",
                "BTWUSDT": "2026-06-04T14:15:00+00:00",
            },
        },
    )
    append_events_jsonl(events_path, [event])
    _write_symbol_time_candles(candles_path)

    coverage_rows, summary = build_event_candle_coverage_rows(
        events_path=events_path,
        candle_paths={"BTWUSDT": candles_path},
        horizons_s=(120,),
        symbols={"BTWUSDT"},
    )
    event_rows, skipped = build_news_sensitivity_event_rows(
        events_path=events_path,
        candle_paths={"BTWUSDT": candles_path},
        horizons_s=(120,),
        symbols={"BTWUSDT"},
    )

    assert summary["covered"] == 1
    assert coverage_rows[0]["event_time"] == "2026-06-04T14:15:00+00:00"
    assert coverage_rows[0]["entry_open_time"] == "2026-06-04T14:15:00+00:00"
    assert coverage_rows[0]["entry_lag_s"] == 0.0
    assert skipped["no_label"] == 0
    assert event_rows[0]["event_time"] == "2026-06-04T14:15:00+00:00"
    assert event_rows[0]["return_bps"] == -250.0


def test_parse_symbol_path_map_requires_symbol_path_pairs(tmp_path) -> None:
    path = tmp_path / "ABCUSDT_1m.csv"

    result = parse_symbol_path_map([f"ABCUSDT={path}"])

    assert result["ABCUSDT"] == path


def test_parse_symbol_map_requires_event_and_target_symbols() -> None:
    assert parse_symbol_map(["ABCUSDT=ABCUSDC"]) == {"ABCUSDT": "ABCUSDC"}

    try:
        parse_symbol_map(["ABCUSDT"])
    except ValueError as exc:
        assert "EVENT_SYMBOL=TARGET_MARKET" in str(exc)
    else:
        raise AssertionError("expected an invalid target-market mapping to fail")


def test_publication_cohort_anchors_to_published_at_and_adjusts_benchmark(tmp_path) -> None:
    events_path = tmp_path / "events.jsonl"
    target_path = tmp_path / "ABCUSDT_1m.csv"
    benchmark_path = tmp_path / "BTCUSDT_1m.csv"
    published_at = datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc)
    event_time = datetime(2026, 6, 24, 14, 0, tzinfo=timezone.utc)
    append_events_jsonl(
        events_path,
        [_event("ABC", event_time=event_time, published_at=published_at, symbol="ABCUSDT")],
    )
    target_path.write_text(
        "\n".join(
            [
                "open_time,close_time,open,high,low,close,volume",
                "2026-06-24T11:59:00+00:00,2026-06-24T11:59:59+00:00,90,91,89,90,100",
                "2026-06-24T12:00:00+00:00,2026-06-24T12:00:59+00:00,100,111,99,110,200",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    benchmark_path.write_text(
        "\n".join(
            [
                "open_time,close_time,open,high,low,close,volume",
                "2026-06-24T11:59:00+00:00,2026-06-24T11:59:59+00:00,195,196,194,195,100",
                "2026-06-24T12:00:00+00:00,2026-06-24T12:00:59+00:00,200,203,199,202,200",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    rows, skipped = build_publication_cohort_event_rows(
        events_path=events_path,
        target_markets={"ABCUSDT": "ABCUSDT"},
        candle_paths={"ABCUSDT": target_path},
        horizons_s=(60,),
        benchmark_symbol="BTCUSDT",
        benchmark_candles_path=benchmark_path,
    )

    assert skipped["market_not_available_before_publication"] == 0
    assert len(rows) == 1
    assert rows[0]["reaction_anchor"] == "published_at"
    assert rows[0]["anchor_time"] == "2026-06-24T12:00:00+00:00"
    assert rows[0]["event_time"] == "2026-06-24T14:00:00+00:00"
    assert rows[0]["market_availability"] == "pre_existing_before_publication"
    assert rows[0]["return_bps"] == 1000.0
    assert rows[0]["benchmark_return_bps"] == 100.0
    assert rows[0]["excess_return_bps"] == 900.0


def test_publication_cohort_skips_missing_publication_and_new_market(tmp_path) -> None:
    events_path = tmp_path / "events.jsonl"
    new_market_path = tmp_path / "ABCUSDT_1m.csv"
    observed_at = datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc)
    missing_publication = NewsEvent.create(
        observed_at=observed_at,
        source_type=SourceType.EXCHANGE_ANNOUNCEMENT,
        source_name="Binance Announcements",
        source_url="https://example.test/missing-publication",
        raw_text="Binance will list MISSING.",
        assets=["MISSING"],
        raw_payload={"title": "Binance will list MISSING."},
        event_time=observed_at,
        metadata={"symbol": "MISSINGUSDT"},
    )
    new_market_event = _event(
        "ABC",
        event_time=datetime(2026, 6, 24, 14, 0, tzinfo=timezone.utc),
        published_at=observed_at,
        symbol="ABCUSDT",
    )
    append_events_jsonl(events_path, [missing_publication, new_market_event])
    new_market_path.write_text(
        "\n".join(
            [
                "open_time,close_time,open,high,low,close,volume",
                "2026-06-24T12:00:00+00:00,2026-06-24T12:00:59+00:00,100,101,99,100,100",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    result = build_publication_cohort_sensitivity_report(
        events_path=events_path,
        output_path=tmp_path / "cohort.csv",
        target_markets={"MISSINGUSDT": "MISSINGUSDT", "ABCUSDT": "ABCUSDT"},
        candle_paths={"ABCUSDT": new_market_path},
        horizons_s=(60,),
    )

    assert result["event_rows"] == 0
    assert result["skipped"]["missing_published_at"] == 1
    assert result["skipped"]["market_not_available_before_publication"] == 1
    assert result["research_boundary"]["promotion_claim"] is False


def test_build_news_sensitivity_scores_ranks_symbol_event_type(tmp_path) -> None:
    events_path = tmp_path / "events.jsonl"
    candles_path = tmp_path / "ABCUSDT_1m.csv"
    append_events_jsonl(
        events_path,
        [
            _event(
                "ABC",
                event_time=datetime(2026, 6, 24, 12, 0, 30, tzinfo=timezone.utc),
                symbol="ABCUSDT",
            ),
            _event(
                "ABC",
                event_time=datetime(2026, 6, 24, 13, 0, 30, tzinfo=timezone.utc),
                symbol="ABCUSDT",
            ),
            _event(
                "XYZ",
                event_time=datetime(2026, 6, 24, 12, 0, 30, tzinfo=timezone.utc),
                symbol="XYZUSDT",
            ),
        ],
    )
    _write_candles(candles_path)

    event_rows, skipped = build_news_sensitivity_event_rows(
        events_path=events_path,
        candle_paths={"ABCUSDT": candles_path},
        horizons_s=(180,),
    )
    scores = build_news_sensitivity_scores(event_rows, min_events=2)

    all_score = next(row for row in scores if row["symbol"] == "ABCUSDT" and row["event_type"] == "all")
    listing_score = next(row for row in scores if row["symbol"] == "ABCUSDT" and row["event_type"] == "listing")

    assert skipped["missing_candles"] == 1
    assert len(event_rows) == 2
    assert listing_score["event_count"] == 2
    assert listing_score["sample_status"] == "ok"
    assert listing_score["directional_bias"] == "mixed"
    assert all_score["news_sensitivity_score"] == listing_score["news_sensitivity_score"]
    assert listing_score["median_max_abs_excursion_bps"] == 1375.0


def test_build_news_sensitivity_report_writes_csv_outputs(tmp_path) -> None:
    events_path = tmp_path / "events.jsonl"
    candles_path = tmp_path / "ABCUSDT_1m.csv"
    event_output = tmp_path / "events.csv"
    score_output = tmp_path / "scores.csv"
    report_output = tmp_path / "report.md"
    append_events_jsonl(
        events_path,
        [
            _event(
                "ABC",
                event_time=datetime(2026, 6, 24, 12, 0, 30, tzinfo=timezone.utc),
                symbol="ABCUSDT",
            )
        ],
    )
    _write_candles(candles_path)

    result = build_news_sensitivity_report(
        events_path=events_path,
        event_output_path=event_output,
        score_output_path=score_output,
        report_output_path=report_output,
        candle_paths={"ABCUSDT": candles_path},
        horizons_s=(180,),
        min_events=2,
    )

    with score_output.open("r", encoding="utf-8", newline="") as handle:
        score_rows = list(csv.DictReader(handle))
    assert result["event_rows"] == 1
    assert result["score_rows"] == 2
    assert result["report_output"] == str(report_output)
    assert result["research_boundary"]["mode"] == "research_only"
    assert score_rows[0]["sample_status"] == "thin_sample"
    assert event_output.exists()
    assert "News Sensitivity Report" in report_output.read_text(encoding="utf-8")


def test_build_news_sensitivity_event_rows_skips_empty_candle_file(tmp_path) -> None:
    events_path = tmp_path / "events.jsonl"
    candles_path = tmp_path / "ABCUSDT_1m.csv"
    append_events_jsonl(
        events_path,
        [
            _event(
                "ABC",
                event_time=datetime(2026, 6, 24, 12, 0, 30, tzinfo=timezone.utc),
                symbol="ABCUSDT",
            )
        ],
    )
    candles_path.write_text("open_time,close_time,open,high,low,close,volume\n", encoding="utf-8")

    event_rows, skipped = build_news_sensitivity_event_rows(
        events_path=events_path,
        candle_paths={"ABCUSDT": candles_path},
        horizons_s=(180,),
    )

    assert event_rows == []
    assert skipped["missing_candles"] == 1


def test_build_event_candle_coverage_rows_classifies_local_candle_status(tmp_path) -> None:
    events_path = tmp_path / "events.jsonl"
    candles_path = tmp_path / "ABCUSDT_1m.csv"
    empty_path = tmp_path / "EMPTYUSDT_1m.csv"
    append_events_jsonl(
        events_path,
        [
            _event(
                "ABC",
                event_time=datetime(2026, 6, 24, 12, 0, 30, tzinfo=timezone.utc),
                symbol="ABCUSDT",
            ),
            _event(
                "XYZ",
                event_time=datetime(2026, 6, 24, 12, 0, 30, tzinfo=timezone.utc),
                symbol="XYZUSDT",
            ),
            _event(
                "EMPTY",
                event_time=datetime(2026, 6, 24, 12, 0, 30, tzinfo=timezone.utc),
                symbol="EMPTYUSDT",
            ),
        ],
    )
    _write_candles(candles_path)
    empty_path.write_text("open_time,close_time,open,high,low,close,volume\n", encoding="utf-8")

    rows, summary = build_event_candle_coverage_rows(
        events_path=events_path,
        candle_paths={"ABCUSDT": candles_path, "EMPTYUSDT": empty_path},
        horizons_s=(180,),
    )

    statuses = {row["symbol"]: row["coverage_status"] for row in rows}
    assert statuses["ABCUSDT"] == "covered"
    assert statuses["XYZUSDT"] == "missing_candles"
    assert statuses["EMPTYUSDT"] == "empty_candles"
    assert summary["covered"] == 1
    assert summary["missing_candles"] == 1
    assert summary["empty_candles"] == 1
    assert summary["events_scanned"] == 3


def test_build_event_candle_coverage_report_writes_csv_and_markdown(tmp_path) -> None:
    events_path = tmp_path / "events.jsonl"
    candles_path = tmp_path / "ABCUSDT_1m.csv"
    output_path = tmp_path / "coverage.csv"
    report_path = tmp_path / "coverage.md"
    append_events_jsonl(
        events_path,
        [
            _event(
                "ABC",
                event_time=datetime(2026, 6, 24, 12, 0, 30, tzinfo=timezone.utc),
                symbol="ABCUSDT",
            )
        ],
    )
    _write_candles(candles_path)

    result = build_event_candle_coverage_report(
        events_path=events_path,
        output_path=output_path,
        report_output_path=report_path,
        candle_paths={"ABCUSDT": candles_path},
        horizons_s=(180,),
    )

    with output_path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert result["covered_rows"] == 1
    assert result["covered_symbols"] == ["ABCUSDT"]
    assert rows[0]["coverage_status"] == "covered"
    assert rows[0]["covered_horizons_s"] == "180"
    assert "Event Candle Coverage Audit" in report_path.read_text(encoding="utf-8")


def test_event_candle_coverage_blocks_retrospective_event_time(tmp_path) -> None:
    events_path = tmp_path / "events.jsonl"
    candles_path = tmp_path / "ABCUSDT_1m.csv"
    append_events_jsonl(
        events_path,
        [
            _event(
                "ABC",
                event_time=datetime(2026, 6, 24, 12, 0, 30, tzinfo=timezone.utc),
                published_at=datetime(2026, 6, 25, 12, 0, 30, tzinfo=timezone.utc),
                symbol="ABCUSDT",
            )
        ],
    )
    _write_candles(candles_path)

    rows, summary = build_event_candle_coverage_rows(
        events_path=events_path,
        candle_paths={"ABCUSDT": candles_path},
        horizons_s=(180,),
    )
    event_rows, skipped = build_news_sensitivity_event_rows(
        events_path=events_path,
        candle_paths={"ABCUSDT": candles_path},
        horizons_s=(180,),
    )

    assert rows[0]["coverage_status"] == "retrospective_event_time"
    assert summary["retrospective_event_time"] == 1
    assert event_rows == []
    assert skipped["retrospective_event_time"] == 1


def test_build_news_sensitivity_baseline_comparison_flags_strong_candidate() -> None:
    event_rows = [
        {
            "event_id": f"event-{index}",
            "symbol": "SOLUSDT",
            "asset": "SOL",
            "event_type": "github_commit",
            "horizon_seconds": 3600,
            "return_bps": return_bps,
            "max_abs_excursion_bps": max_abs,
            "abs_excess_return_bps": abs_excess,
            "tags": "github|commit",
            "source_id": "solana_agave_github",
            "source_name": "Solana Agave GitHub",
        }
        for index, (return_bps, max_abs, abs_excess) in enumerate(
            [(30, 220, 20), (40, 240, 25), (50, 260, 30)],
            start=1,
        )
    ]
    baseline_rows = [
        {
            "event_id": f"control-{index}",
            "symbol": "SOLUSDT",
            "asset": "SOL",
            "event_type": "unknown",
            "horizon_seconds": 3600,
            "return_bps": 1,
            "max_abs_excursion_bps": max_abs,
            "abs_excess_return_bps": 5,
            "tags": "baseline|control|synthetic",
            "source_id": "baseline_sol_controls",
            "source_name": "Synthetic Baseline",
        }
        for index, max_abs in enumerate([20, 30, 40, 50, 60], start=1)
    ]

    comparisons = build_news_sensitivity_baseline_comparison(
        event_rows=event_rows,
        baseline_rows=baseline_rows,
        min_events=3,
        min_baselines=5,
    )

    assert len(comparisons) == 1
    row = comparisons[0]
    assert row["sample_status"] == "ok"
    assert row["baseline_verdict"] == "strong_discovery_candidate"
    assert row["event_median_max_abs_excursion_bps"] == 240
    assert row["baseline_p90_max_abs_excursion_bps"] == 60
    assert row["event_percentile_vs_controls"] == 1
    assert row["event_median_beats_all_controls"] is True
    assert row["research_only"] is True
    assert row["real_trading"] is False
    assert row["promotion_claim"] is False

    comparisons_with_all = build_news_sensitivity_baseline_comparison(
        event_rows=event_rows,
        baseline_rows=baseline_rows,
        min_events=3,
        min_baselines=5,
        include_all_event_types=True,
    )
    assert {item["event_type"] for item in comparisons_with_all} == {"all", "github_commit"}


def test_build_news_sensitivity_baseline_comparison_report_writes_outputs(tmp_path) -> None:
    event_rows_path = tmp_path / "events.csv"
    baseline_rows_path = tmp_path / "baselines.csv"
    output_path = tmp_path / "comparison.csv"
    report_path = tmp_path / "comparison.md"
    columns = [
        "event_id",
        "symbol",
        "asset",
        "event_type",
        "horizon_seconds",
        "return_bps",
        "max_abs_excursion_bps",
        "abs_excess_return_bps",
        "tags",
        "source_id",
        "source_name",
    ]
    with event_rows_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(
            [
                {
                    "event_id": "event-1",
                    "symbol": "ETHUSDT",
                    "asset": "ETH",
                    "event_type": "github_commit",
                    "horizon_seconds": 3600,
                    "return_bps": 20,
                    "max_abs_excursion_bps": 100,
                    "abs_excess_return_bps": 15,
                    "tags": "github|commit",
                    "source_id": "go_ethereum_github_commits",
                    "source_name": "go-ethereum GitHub",
                }
            ]
        )
    with baseline_rows_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(
            [
                {
                    "event_id": "control-1",
                    "symbol": "ETHUSDT",
                    "asset": "ETH",
                    "event_type": "unknown",
                    "horizon_seconds": 3600,
                    "return_bps": 5,
                    "max_abs_excursion_bps": 80,
                    "abs_excess_return_bps": 3,
                    "tags": "baseline|control|synthetic",
                    "source_id": "baseline_eth_controls",
                    "source_name": "Synthetic Baseline",
                }
            ]
        )

    result = build_news_sensitivity_baseline_comparison_report(
        event_rows_path=event_rows_path,
        baseline_rows_path=baseline_rows_path,
        comparison_output_path=output_path,
        report_output_path=report_path,
        min_events=2,
        min_baselines=2,
    )

    assert result["comparison_rows"] == 1
    assert result["research_boundary"]["promotion_claim"] is False
    assert output_path.exists()
    assert report_path.exists()
    assert "News Sensitivity Baseline Comparison" in report_path.read_text(encoding="utf-8")
    with output_path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["sample_status"] == "thin_event_and_baseline"
