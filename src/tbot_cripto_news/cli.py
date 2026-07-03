from __future__ import annotations

import argparse
import json
from datetime import timezone
from pathlib import Path
from typing import Any

from .baseline import (
    build_control_times,
    build_cross_pair_comparison,
    build_direction_comparison,
    compare_event_to_baseline,
    parse_utc_datetime,
    write_baseline_events,
)
from .artifact_index import build_research_artifact_index, write_artifact_index_outputs
from .binance_announcements import article_code_from_url, collect_binance_article_detail_source
from .btengine_adapter import (
    build_btengine_runs_summary,
    build_entry_exit_plans_from_events,
    execute_plan,
    load_btengine_candidate_events,
)
from .datasets import split_research_dataset, write_research_dataset
from .events import utc_now
from .feeds import collect_feed_source
from .market_labels import build_labels_from_events
from .manifest import build_dataset_manifest, write_manifest_outputs
from .poc import run_xrpusdc_poc
from .research_audit import build_research_audit, write_research_audit_outputs
from .schedules import collect_schedule_source
from .sources import load_sources, select_sources
from .storage import append_events_jsonl, iter_events_jsonl
from .telegram import collect_telegram_source


def _existing_event_keys(path: Path) -> set[tuple[str, str]]:
    if not path.exists():
        return set()
    return {(event.event_id, event.dedupe_key) for event in iter_events_jsonl(path)}


def _write_deduped_events(
    *,
    output_path: Path,
    source_events: list[tuple[str, list]],
    dry_run: bool,
) -> dict[str, Any]:
    existing_keys = _existing_event_keys(output_path)
    new_events = []
    source_summaries = []
    for source_id, events in source_events:
        source_new = []
        skipped_existing = 0
        for event in events:
            key = (event.event_id, event.dedupe_key)
            if key in existing_keys:
                skipped_existing += 1
                continue
            existing_keys.add(key)
            source_new.append(event)
            new_events.append(event)
        source_summaries.append(
            {
                "source_id": source_id,
                "collected": len(events),
                "new": len(source_new),
                "skipped_existing": skipped_existing,
            }
        )

    written = 0 if dry_run else append_events_jsonl(output_path, new_events)
    return {
        "sources": source_summaries,
        "new_events": len(new_events),
        "written": written,
    }


def collect_rss_command(args: argparse.Namespace) -> dict[str, Any]:
    sources = load_sources(args.sources)
    selected = select_sources(
        sources,
        source_ids=set(args.source_id) if args.source_id else None,
        include_disabled=args.include_disabled,
        feed_only=True,
    )
    observed_at = utc_now().astimezone(timezone.utc)
    output_path = Path(args.output)

    result = _write_deduped_events(
        output_path=output_path,
        source_events=[
            (source.source_id, collect_feed_source(source, observed_at=observed_at, limit=args.limit_per_source))
            for source in selected
        ],
        dry_run=args.dry_run,
    )
    return {
        **result,
        "selected_sources": len(selected),
        "dry_run": bool(args.dry_run),
        "output": str(output_path),
        "observed_at": observed_at.isoformat(),
    }


def collect_schedules_command(args: argparse.Namespace) -> dict[str, Any]:
    sources = load_sources(args.sources)
    selected = select_sources(
        sources,
        source_ids=set(args.source_id) if args.source_id else None,
        collector_types={"icalendar", "static_schedule"},
        include_disabled=args.include_disabled,
    )
    observed_at = utc_now().astimezone(timezone.utc)
    output_path = Path(args.output)
    result = _write_deduped_events(
        output_path=output_path,
        source_events=[
            (source.source_id, collect_schedule_source(source, observed_at=observed_at, limit=args.limit_per_source))
            for source in selected
        ],
        dry_run=args.dry_run,
    )
    return {
        **result,
        "selected_sources": len(selected),
        "dry_run": bool(args.dry_run),
        "output": str(output_path),
        "observed_at": observed_at.isoformat(),
    }


def collect_binance_announcements_command(args: argparse.Namespace) -> dict[str, Any]:
    sources = load_sources(args.sources)
    article_codes = list(getattr(args, "article_code", None) or [])
    article_codes.extend(article_code_from_url(url) for url in (getattr(args, "article_url", None) or []))
    selected = select_sources(
        sources,
        source_ids=set(args.source_id) if args.source_id else {"binance_announcements"},
        collector_types={"binance_announcements", "telegram_public_channel"},
        include_disabled=args.include_disabled,
    )
    observed_at = utc_now().astimezone(timezone.utc)
    output_path = Path(args.output)
    result = _write_deduped_events(
        output_path=output_path,
        source_events=[
            (
                source.source_id,
                collect_binance_article_detail_source(
                    source,
                    article_codes=article_codes,
                    observed_at=observed_at,
                    limit=args.limit_per_source,
                )
                if article_codes
                else collect_telegram_source(source, observed_at=observed_at, limit=args.limit_per_source),
            )
            for source in selected
        ],
        dry_run=args.dry_run,
    )
    return {
        **result,
        "selected_sources": len(selected),
        "dry_run": bool(args.dry_run),
        "output": str(output_path),
        "observed_at": observed_at.isoformat(),
        "article_codes": article_codes,
    }


def build_manifest_command(args: argparse.Namespace) -> dict[str, Any]:
    manifest = build_dataset_manifest(args.input)
    outputs = write_manifest_outputs(
        manifest,
        manifest_path=args.manifest_output,
        report_path=args.report_output,
    )
    return {
        **outputs,
        "input": str(Path(args.input)),
        "total_events": manifest.data["total_events"],
        "input_sha256": manifest.data["input_sha256"],
        "duplicate_event_ids": manifest.data["duplicate_event_ids"],
        "duplicate_dedupe_keys": manifest.data["duplicate_dedupe_keys"],
    }


def build_labels_command(args: argparse.Namespace) -> dict[str, Any]:
    horizons_s = tuple(args.horizon_s or [300, 900, 3600])
    return build_labels_from_events(
        events_path=args.input,
        candles_path=args.candles,
        output_path=args.output,
        horizons_s=horizons_s,
        exchange=args.exchange,
        symbol=args.symbol,
        default_quote_asset=args.default_quote_asset,
        data_manifest_path=args.data_manifest_path,
        append=args.append,
    )


def build_dataset_command(args: argparse.Namespace) -> dict[str, Any]:
    return write_research_dataset(
        events_path=args.input,
        labels_path=args.labels,
        output_path=args.output,
        output_format=args.format,
    )


def split_dataset_command(args: argparse.Namespace) -> dict[str, Any]:
    return split_research_dataset(
        input_path=args.input,
        output_dir=args.output_dir,
        input_format=args.input_format,
        output_format=args.output_format,
        train_ratio=args.train_ratio,
        validation_ratio=args.validation_ratio,
    )


def build_btengine_backtests_command(args: argparse.Namespace) -> dict[str, Any]:
    events = load_btengine_candidate_events(args.input)
    plans = build_entry_exit_plans_from_events(
        events,
        symbols={symbol.upper() for symbol in args.symbol} if args.symbol else None,
        source_ids=set(args.source_id) if args.source_id else None,
        limit=args.limit,
        btengine_root=args.btengine_root,
        dotenv=args.dotenv,
        output_dir=args.output_dir,
        exchange=args.exchange,
        default_direction=args.default_direction,
        direction_override=args.direction_override,
        qty=args.qty,
        pre_event_s=args.pre_event_s,
        entry_delay_s=args.entry_delay_s,
        hold_s=args.hold_s,
        quote_asset=args.quote_asset,
        include_taker_flow=args.include_taker_flow,
        include_book_depth=args.include_book_depth,
        include_ticker=args.include_ticker,
        include_open_interest=args.include_open_interest,
        include_liquidations=args.include_liquidations,
        strict_book=args.strict_book,
        max_events=args.max_events,
    )
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    plans_path = output_dir / "btengine_backtest_plans.json"
    plans_path.write_text(
        json.dumps([plan.to_dict() for plan in plans], ensure_ascii=True, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    executed = []
    if args.execute:
        for plan in plans:
            executed.append(execute_plan(plan, timeout_s=args.timeout_s))
    return {
        "input": str(Path(args.input)),
        "candidate_events": len(events),
        "plans": len(plans),
        "plans_path": str(plans_path),
        "execute": bool(args.execute),
        "executed": len(executed),
        "failed": sum(1 for item in executed if int(item.get("returncode", 1)) != 0),
        "manifests": [item["plan"]["manifest_json"] for item in executed],
    }


def summarize_btengine_runs_command(args: argparse.Namespace) -> dict[str, Any]:
    summary = build_btengine_runs_summary(
        args.runs_dir,
        manifest_glob=args.manifest_glob,
        summary_path=args.summary_output,
        report_path=args.report_output,
    )
    return {
        "runs_dir": str(Path(args.runs_dir)),
        "summary_path": str(Path(args.summary_output)),
        "report_path": str(Path(args.report_output)),
        "executed": summary["totals"]["executed"],
        "failed": summary["totals"]["failed"],
        "summary_hash": summary["summary_hash"],
    }


def build_baseline_events_command(args: argparse.Namespace) -> dict[str, Any]:
    explicit_times = [parse_utc_datetime(value) for value in (args.event_time or [])]
    grid_times = []
    if args.start and args.end:
        grid_times = build_control_times(
            start=parse_utc_datetime(args.start),
            end=parse_utc_datetime(args.end),
            every_s=args.every_s,
            exclude_times=[parse_utc_datetime(value) for value in (args.exclude_time or [])],
            exclude_radius_s=args.exclude_radius_s,
            include_hours=set(args.hour) if args.hour else None,
            limit=args.limit,
        )
    event_times = explicit_times + grid_times
    if not event_times:
        raise ValueError("provide --event-time or --start/--end")
    return write_baseline_events(
        args.output,
        asset=args.asset,
        symbol=args.symbol,
        event_times=event_times,
        baseline_id=args.baseline_id,
    )


def compare_btengine_baseline_command(args: argparse.Namespace) -> dict[str, Any]:
    return compare_event_to_baseline(
        event_summary_path=args.event_summary,
        baseline_summary_path=args.baseline_summary,
        symbol=args.symbol,
        hold_s=args.hold_s,
        direction=args.direction,
        entry_delay_s=args.entry_delay_s,
        output_path=args.output,
    )


def compare_cross_pair_baseline_command(args: argparse.Namespace) -> dict[str, Any]:
    return build_cross_pair_comparison(
        comparison_paths=args.comparison,
        event_summary_paths=args.event_summary,
        output_path=args.output,
        report_path=args.report_output,
    )


def compare_directions_baseline_command(args: argparse.Namespace) -> dict[str, Any]:
    return build_direction_comparison(
        comparison_paths=args.comparison,
        output_path=args.output,
        report_path=args.report_output,
    )


def run_poc_command(args: argparse.Namespace) -> dict[str, Any]:
    return run_xrpusdc_poc(
        output_dir=args.output_dir,
        btengine_root=args.btengine_root,
        dotenv=args.dotenv,
        execute=not args.plan_only,
        timeout_s=args.timeout_s,
    )


def build_artifact_index_command(args: argparse.Namespace) -> dict[str, Any]:
    index = build_research_artifact_index(
        data_dir=args.data_dir,
        runs_dir=args.runs_dir,
        max_key_files_per_run=args.max_key_files_per_run,
    )
    outputs = write_artifact_index_outputs(
        index,
        report_path=args.report_output,
        json_path=args.json_output,
    )
    return {
        **outputs,
        "data_files": index["totals"]["data_files"],
        "run_directories": index["totals"]["run_directories"],
        "run_files": index["totals"]["run_files"],
        "btengine_manifests": index["totals"]["btengine_manifests"],
        "formal_research_ready_true": index["totals"]["formal_research_ready_true"],
        "beats_all_baselines_true": index["totals"]["beats_all_baselines_true"],
        "index_hash": index["index_hash"],
        "research_boundary": index["research_boundary"],
    }


def build_research_audit_command(args: argparse.Namespace) -> dict[str, Any]:
    audit = build_research_audit(
        runs_dir=args.runs_dir,
        min_baseline_runs=args.min_baseline_runs,
        near_miss_percentile=args.near_miss_percentile,
    )
    outputs = write_research_audit_outputs(
        audit,
        report_path=args.report_output,
        json_path=args.json_output,
    )
    return {
        **outputs,
        "comparison_files_scanned": audit["totals"]["comparison_files_scanned"],
        "comparisons": audit["totals"]["comparisons"],
        "formal_research_ready_true": audit["totals"]["formal_research_ready_true"],
        "beats_all_baselines_true": audit["totals"]["beats_all_baselines_true"],
        "weak_beats_all_baselines_true": audit["totals"]["weak_beats_all_baselines_true"],
        "near_miss_candidates": audit["totals"]["near_miss_candidates"],
        "audit_hash": audit["audit_hash"],
        "research_boundary": audit["research_boundary"],
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tbot-cripto-news")
    subparsers = parser.add_subparsers(dest="command", required=True)

    collect_rss = subparsers.add_parser("collect-rss", help="Collect enabled RSS/Atom sources into a JSONL file.")
    collect_rss.add_argument("--sources", default="config/sources.json", help="Path to source registry JSON.")
    collect_rss.add_argument("--output", default="data/raw/news_events.jsonl", help="Output events JSONL path.")
    collect_rss.add_argument("--source-id", action="append", help="Collect only this source_id. Can be repeated.")
    collect_rss.add_argument("--include-disabled", action="store_true", help="Allow disabled sources when explicitly selected.")
    collect_rss.add_argument("--limit-per-source", type=int, default=None, help="Maximum events to keep per source.")
    collect_rss.add_argument("--dry-run", action="store_true", help="Collect and deduplicate without writing output.")
    collect_rss.set_defaults(func=collect_rss_command)

    collect_schedules = subparsers.add_parser(
        "collect-schedules",
        help="Collect official schedule sources into a JSONL file.",
    )
    collect_schedules.add_argument("--sources", default="config/sources.json", help="Path to source registry JSON.")
    collect_schedules.add_argument("--output", default="data/raw/news_events.jsonl", help="Output events JSONL path.")
    collect_schedules.add_argument("--source-id", action="append", help="Collect only this source_id. Can be repeated.")
    collect_schedules.add_argument("--include-disabled", action="store_true", help="Allow disabled sources when explicitly selected.")
    collect_schedules.add_argument("--limit-per-source", type=int, default=None, help="Maximum events to keep per source.")
    collect_schedules.add_argument("--dry-run", action="store_true", help="Collect and deduplicate without writing output.")
    collect_schedules.set_defaults(func=collect_schedules_command)

    collect_binance = subparsers.add_parser(
        "collect-binance-announcements",
        help="Collect recent Binance announcement posts from the official public Telegram channel view.",
    )
    collect_binance.add_argument("--sources", default="config/sources.json", help="Path to source registry JSON.")
    collect_binance.add_argument("--output", default="data/raw/news_events.jsonl", help="Output events JSONL path.")
    collect_binance.add_argument("--source-id", action="append", help="Collect only this source_id. Can be repeated.")
    collect_binance.add_argument("--article-code", action="append", help="Collect this historical Binance article code through the public CMS API. Can be repeated.")
    collect_binance.add_argument("--article-url", action="append", help="Collect this historical Binance support announcement URL. Can be repeated.")
    collect_binance.add_argument("--include-disabled", action="store_true", help="Allow disabled sources when explicitly selected.")
    collect_binance.add_argument("--limit-per-source", type=int, default=None, help="Maximum events to keep per source.")
    collect_binance.add_argument("--dry-run", action="store_true", help="Collect and deduplicate without writing output.")
    collect_binance.set_defaults(func=collect_binance_announcements_command)

    manifest = subparsers.add_parser(
        "build-manifest",
        help="Build a JSON manifest and Markdown coverage report for an events JSONL dataset.",
    )
    manifest.add_argument("--input", default="data/raw/news_events.jsonl", help="Input events JSONL path.")
    manifest.add_argument(
        "--manifest-output",
        default="data/processed/manifests/news_events_manifest.json",
        help="Output manifest JSON path.",
    )
    manifest.add_argument(
        "--report-output",
        default="data/processed/manifests/news_events_coverage.md",
        help="Output Markdown coverage report path.",
    )
    manifest.set_defaults(func=build_manifest_command)

    labels = subparsers.add_parser(
        "build-labels",
        help="Build market reaction labels from event JSONL and OHLCV candle data.",
    )
    labels.add_argument("--input", default="data/raw/news_events.jsonl", help="Input events JSONL path.")
    labels.add_argument("--candles", required=True, help="Input OHLCV candles CSV or JSONL path.")
    labels.add_argument("--output", default="data/processed/labels/market_reactions.jsonl", help="Output labels JSONL path.")
    labels.add_argument("--horizon-s", action="append", type=int, help="Label horizon in seconds. Can be repeated. Defaults to 300, 900 and 3600.")
    labels.add_argument("--exchange", default="binance", help="Exchange identifier stored in the label.")
    labels.add_argument("--symbol", help="Force this trading symbol for all events, for example XRPUSDC.")
    labels.add_argument("--default-quote-asset", default="USDT", help="Quote asset used when deriving symbols from single-asset events.")
    labels.add_argument("--data-manifest-path", help="Optional market-data manifest path stored in each label.")
    labels.add_argument("--append", action="store_true", help="Append to the output instead of replacing it.")
    labels.set_defaults(func=build_labels_command)

    dataset = subparsers.add_parser(
        "build-dataset",
        help="Join canonical events and market labels into a tabular research dataset.",
    )
    dataset.add_argument("--input", default="data/raw/news_events.jsonl", help="Input events JSONL path.")
    dataset.add_argument("--labels", default="data/processed/labels/market_reactions.jsonl", help="Input labels JSONL path.")
    dataset.add_argument("--output", default="data/processed/datasets/research_dataset.csv", help="Output dataset path.")
    dataset.add_argument("--format", choices=["csv", "jsonl"], default="csv", help="Output format.")
    dataset.set_defaults(func=build_dataset_command)

    split_dataset = subparsers.add_parser(
        "split-dataset",
        help="Split a research dataset into time-ordered train, validation and test files.",
    )
    split_dataset.add_argument("--input", default="data/processed/datasets/research_dataset.csv", help="Input dataset CSV or JSONL path.")
    split_dataset.add_argument("--output-dir", default="data/processed/datasets/splits", help="Output directory for split files.")
    split_dataset.add_argument("--input-format", choices=["auto", "csv", "jsonl"], default="auto", help="Input format. Auto uses the file suffix.")
    split_dataset.add_argument("--output-format", choices=["auto", "csv", "jsonl"], default="auto", help="Output format. Auto matches the input format.")
    split_dataset.add_argument("--train-ratio", type=float, default=0.70, help="Fraction of unique events assigned to train.")
    split_dataset.add_argument("--validation-ratio", type=float, default=0.15, help="Fraction of unique events assigned to validation.")
    split_dataset.set_defaults(func=split_dataset_command)

    btengine = subparsers.add_parser(
        "build-btengine-backtests",
        help="Build and optionally execute btengine entry/exit backtests around news events with event_time.",
    )
    btengine.add_argument("--input", default="data/raw/news_events.jsonl", help="Input events JSONL path.")
    btengine.add_argument("--btengine-root", default=r"C:\4mti\projetos\btengine", help="Local btengine checkout path.")
    btengine.add_argument("--dotenv", default=r"C:\4mti\projetos\btengine\.env", help="btengine .env path.")
    btengine.add_argument("--output-dir", default="runs/btengine_news_entry_exit", help="Output directory for plans and run artifacts.")
    btengine.add_argument("--exchange", choices=["binance_futures", "binance_spot"], default="binance_futures")
    btengine.add_argument("--symbol", action="append", help="Only build plans for this Binance symbol. Can be repeated.")
    btengine.add_argument("--source-id", action="append", help="Only build plans for this event source_id. Can be repeated.")
    btengine.add_argument("--limit", type=int, default=None, help="Maximum plans to build.")
    btengine.add_argument("--default-direction", choices=["long", "short"], default="long")
    btengine.add_argument("--direction-override", choices=["long", "short"], default=None, help="Force every generated plan to this direction.")
    btengine.add_argument("--qty", type=float, default=0.001)
    btengine.add_argument("--quote-asset", choices=["USDT", "USDC"], default="USDT")
    btengine.add_argument("--pre-event-s", type=int, default=300)
    btengine.add_argument("--entry-delay-s", type=int, default=0, help="Delay entry this many seconds after event_time.")
    btengine.add_argument("--hold-s", type=int, default=900)
    btengine.add_argument("--max-events", type=int, default=0, help="Forwarded to btengine. 0 means no event cap.")
    btengine.add_argument("--timeout-s", type=int, default=300, help="Per-backtest subprocess timeout.")
    btengine.add_argument("--include-taker-flow", action=argparse.BooleanOptionalAction, default=True)
    btengine.add_argument("--include-book-depth", action=argparse.BooleanOptionalAction, default=True)
    btengine.add_argument("--include-ticker", action=argparse.BooleanOptionalAction, default=True)
    btengine.add_argument("--include-open-interest", action=argparse.BooleanOptionalAction, default=False)
    btengine.add_argument("--include-liquidations", action=argparse.BooleanOptionalAction, default=False)
    btengine.add_argument("--strict-book", action=argparse.BooleanOptionalAction, default=True)
    btengine.add_argument("--execute", action="store_true", help="Actually run btengine. Omitted = plan only.")
    btengine.set_defaults(func=build_btengine_backtests_command)

    btengine_summary = subparsers.add_parser(
        "summarize-btengine-runs",
        help="Summarize executed btengine manifests and fills into JSON and Markdown reports.",
    )
    btengine_summary.add_argument("--runs-dir", default="runs/btengine_news_entry_exit", help="Directory containing btengine run subdirectories.")
    btengine_summary.add_argument("--manifest-glob", default="*/btengine_backtest_manifest.json", help="Glob, relative to runs-dir, selecting btengine manifests.")
    btengine_summary.add_argument("--summary-output", default="runs/btengine_news_entry_exit/summary.json", help="Output summary JSON path.")
    btengine_summary.add_argument("--report-output", default="runs/btengine_news_entry_exit/report.md", help="Output Markdown report path.")
    btengine_summary.set_defaults(func=summarize_btengine_runs_command)

    baseline_events = subparsers.add_parser(
        "build-baseline-events",
        help="Build deterministic synthetic control-time NewsEvent rows for random-time baseline tests.",
    )
    baseline_events.add_argument("--output", required=True, help="Output events JSONL path.")
    baseline_events.add_argument("--baseline-id", default="control", help="Stable baseline identifier.")
    baseline_events.add_argument("--asset", required=True, help="Base asset, for example XRP.")
    baseline_events.add_argument("--symbol", required=True, help="Trading symbol, for example XRPUSDC.")
    baseline_events.add_argument("--event-time", action="append", help="Explicit UTC control timestamp. Can be repeated.")
    baseline_events.add_argument("--start", help="Grid start timestamp.")
    baseline_events.add_argument("--end", help="Grid end timestamp.")
    baseline_events.add_argument("--every-s", type=int, default=3600, help="Grid step in seconds.")
    baseline_events.add_argument("--exclude-time", action="append", help="Timestamp to exclude from the grid. Can be repeated.")
    baseline_events.add_argument("--exclude-radius-s", type=int, default=0, help="Exclude grid controls within this radius around excluded timestamps.")
    baseline_events.add_argument("--hour", action="append", type=int, choices=range(24), metavar="0-23", help="Keep only this UTC hour from the grid. Can be repeated.")
    baseline_events.add_argument("--limit", type=int, default=None, help="Maximum grid controls to emit.")
    baseline_events.set_defaults(func=build_baseline_events_command)

    baseline_compare = subparsers.add_parser(
        "compare-btengine-baseline",
        help="Compare one event btengine run against baseline btengine runs for the same symbol/hold/direction.",
    )
    baseline_compare.add_argument("--event-summary", required=True, help="Summary JSON for the event matrix.")
    baseline_compare.add_argument("--baseline-summary", required=True, help="Summary JSON for baseline matrix.")
    baseline_compare.add_argument("--symbol", required=True)
    baseline_compare.add_argument("--hold-s", type=int, required=True)
    baseline_compare.add_argument("--direction", choices=["long", "short"], default="long")
    baseline_compare.add_argument("--entry-delay-s", type=int, default=0, help="Compare only runs with this entry delay.")
    baseline_compare.add_argument("--output", required=True, help="Output comparison JSON path.")
    baseline_compare.set_defaults(func=compare_btengine_baseline_command)

    cross_pair_compare = subparsers.add_parser(
        "compare-cross-pair-baseline",
        help="Aggregate multiple event-vs-baseline comparisons and event-only summaries into one cross-pair report.",
    )
    cross_pair_compare.add_argument("--comparison", action="append", required=True, help="Comparison JSON path. Can be repeated.")
    cross_pair_compare.add_argument("--event-summary", action="append", default=[], help="Event summary JSON without comparison. Can be repeated.")
    cross_pair_compare.add_argument("--output", required=True, help="Output cross-pair JSON path.")
    cross_pair_compare.add_argument("--report-output", required=True, help="Output cross-pair Markdown report path.")
    cross_pair_compare.set_defaults(func=compare_cross_pair_baseline_command)

    direction_compare = subparsers.add_parser(
        "compare-directions-baseline",
        help="Aggregate event-vs-baseline comparisons for multiple directions of the same symbol.",
    )
    direction_compare.add_argument("--comparison", action="append", required=True, help="Comparison JSON path. Can be repeated.")
    direction_compare.add_argument("--output", required=True, help="Output direction comparison JSON path.")
    direction_compare.add_argument("--report-output", required=True, help="Output direction comparison Markdown report path.")
    direction_compare.set_defaults(func=compare_directions_baseline_command)

    poc = subparsers.add_parser(
        "run-poc",
        help="Run the XRPUSDC news-to-btengine POC using local historical data.",
    )
    poc.add_argument("--output-dir", default="runs/poc_xrpusdc_news_btengine")
    poc.add_argument("--btengine-root", default=r"C:\4mti\projetos\btengine")
    poc.add_argument("--dotenv", default=r"C:\4mti\projetos\btengine\.env")
    poc.add_argument("--timeout-s", type=int, default=300)
    poc.add_argument("--plan-only", action="store_true", help="Create event/plan without executing btengine.")
    poc.set_defaults(func=run_poc_command)

    artifact_index = subparsers.add_parser(
        "build-artifact-index",
        help="Index ignored local data/runs evidence into reproducible JSON and Markdown reports.",
    )
    artifact_index.add_argument("--data-dir", default="data", help="Data directory to index.")
    artifact_index.add_argument("--runs-dir", default="runs", help="Runs directory to summarize.")
    artifact_index.add_argument(
        "--json-output",
        default="runs/research_artifact_index/artifact_index.json",
        help="Output artifact index JSON path.",
    )
    artifact_index.add_argument(
        "--report-output",
        default="runs/research_artifact_index/artifact_index.md",
        help="Output artifact index Markdown report path.",
    )
    artifact_index.add_argument(
        "--max-key-files-per-run",
        type=int,
        default=12,
        help="Maximum run-level key files to hash and expand per run directory.",
    )
    artifact_index.set_defaults(func=build_artifact_index_command)

    research_audit = subparsers.add_parser(
        "build-research-audit",
        help="Rank local btengine baseline comparisons for research triage without promoting signals.",
    )
    research_audit.add_argument("--runs-dir", default="runs", help="Runs directory containing comparison JSON files.")
    research_audit.add_argument(
        "--json-output",
        default="runs/research_audit/research_audit.json",
        help="Output research audit JSON path.",
    )
    research_audit.add_argument(
        "--report-output",
        default="runs/research_audit/research_audit.md",
        help="Output research audit Markdown report path.",
    )
    research_audit.add_argument(
        "--min-baseline-runs",
        type=int,
        default=30,
        help="Minimum baseline runs required before a beats-all candidate is treated as strong evidence.",
    )
    research_audit.add_argument(
        "--near-miss-percentile",
        type=float,
        default=0.85,
        help="Percentile threshold used to queue non-winning candidates for more research.",
    )
    research_audit.set_defaults(func=build_research_audit_command)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    result = args.func(args)
    print(json.dumps(result, ensure_ascii=True, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
