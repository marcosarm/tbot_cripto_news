from __future__ import annotations

import argparse
import json
import os
from datetime import timezone
from pathlib import Path
from typing import Any

from .baseline import (
    build_control_times,
    build_local_control_times,
    build_cross_pair_comparison,
    build_direction_comparison,
    compare_event_to_baseline,
    parse_utc_datetime,
    write_baseline_events,
)
from .artifact_index import build_research_artifact_index, write_artifact_index_outputs
from .binance_announcements import (
    article_code_from_url,
    collect_binance_article_detail_source,
    collect_binance_article_list_source,
)
from .binance_filter import build_binance_event_filter_report
from .cohort_aggregation import build_publication_cohort_aggregation_report
from .btengine_adapter import (
    build_btengine_runs_summary,
    build_entry_exit_plans_from_events,
    execute_plan,
    load_btengine_candidate_events,
)
from .datasets import split_research_dataset, write_research_dataset
from .discovery import (
    build_event_candle_coverage_report,
    build_news_sensitivity_baseline_comparison_report,
    build_news_sensitivity_report,
    build_publication_cohort_sensitivity_report,
    parse_symbol_path_map,
    parse_symbol_map,
)
from .events import utc_now
from .feeds import collect_feed_source
from .github_sources import collect_github_source
from .github_impact import build_github_impact_report
from .market_data import collect_binance_klines_to_csv, merge_binance_klines_csv
from .market_labels import build_labels_from_events
from .manifest import build_dataset_manifest, write_manifest_outputs
from .poc import run_xrpusdc_poc
from .research_audit import build_research_audit, write_research_audit_outputs
from .schedules import collect_schedule_source
from .schedule_filter import build_schedule_event_filter_report
from .sources import load_sources, select_sources
from .statuspage import collect_statuspage_source
from .storage import append_events_jsonl, filter_events_jsonl, iter_events_jsonl
from .telegram import collect_telegram_source
from .thesis_audit import build_thesis_audit, write_thesis_audit_outputs


def _existing_event_keys(path: Path) -> set[tuple[str, str]]:
    if not path.exists():
        return set()
    return {(event.event_id, event.dedupe_key) for event in iter_events_jsonl(path)}


def _existing_binance_article_codes(path: Path) -> set[str]:
    if not path.exists():
        return set()
    codes: set[str] = set()
    for event in iter_events_jsonl(path):
        code = str(event.metadata.get("binance_article_code") or "").strip()
        if code:
            codes.add(code)
    return codes


def _binance_article_code_from_json_row(row: Any) -> str | None:
    if not isinstance(row, dict):
        return None
    for key in ("binance_article_code", "article_code", "articleCode", "code"):
        code = str(row.get(key) or "").strip()
        if code and code != "000000":
            return code
    metadata = row.get("metadata")
    if isinstance(metadata, dict):
        code = str(metadata.get("binance_article_code") or "").strip()
        if code:
            return code
    raw_payload = row.get("raw_payload")
    if isinstance(raw_payload, dict):
        data = raw_payload.get("data")
        if isinstance(data, dict):
            code = str(data.get("code") or "").strip()
            if code:
                return code
        code = str(raw_payload.get("article_code") or raw_payload.get("articleCode") or "").strip()
        if code:
            return code
    return None


def _read_binance_article_code_file(path: Path) -> set[str]:
    codes: set[str] = set()
    if not path.exists():
        raise FileNotFoundError(f"Binance article code file not found: {path}")
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("{"):
            try:
                code = _binance_article_code_from_json_row(json.loads(line))
            except json.JSONDecodeError:
                code = None
            if code:
                codes.add(code)
                continue
        codes.add(line)
    return codes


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


def collect_statuspage_command(args: argparse.Namespace) -> dict[str, Any]:
    sources = load_sources(args.sources)
    selected = select_sources(
        sources,
        source_ids=set(args.source_id) if args.source_id else None,
        collector_types={"statuspage_api"},
        include_disabled=args.include_disabled,
    )
    observed_at = utc_now().astimezone(timezone.utc)
    output_path = Path(args.output)
    result = _write_deduped_events(
        output_path=output_path,
        source_events=[
            (
                source.source_id,
                collect_statuspage_source(
                    source,
                    observed_at=observed_at,
                    limit=args.limit_per_source,
                    timeout_seconds=args.timeout_s,
                ),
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
        "research_boundary": {
            "mode": "research_only",
            "real_trading": False,
            "promotion_claim": False,
        },
    }


def collect_github_command(args: argparse.Namespace) -> dict[str, Any]:
    sources = load_sources(args.sources)
    selected = select_sources(
        sources,
        source_ids=set(args.source_id) if args.source_id else None,
        collector_types={"github_api"},
        include_disabled=args.include_disabled,
    )
    observed_at = utc_now().astimezone(timezone.utc)
    output_path = Path(args.output)
    token = args.github_token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    github_since = parse_utc_datetime(args.github_since) if args.github_since else None
    github_until = parse_utc_datetime(args.github_until) if args.github_until else None
    source_events = []
    source_errors = []
    for source in selected:
        try:
            events = collect_github_source(
                source,
                observed_at=observed_at,
                limit=args.limit_per_source,
                timeout_seconds=args.timeout_s,
                token=token,
                since=github_since,
                until=github_until,
                per_event_limit=args.per_event_limit,
                max_pages=args.max_pages,
            )
        except Exception as exc:  # pragma: no cover - exact network failures vary by API edge.
            source_errors.append(
                {
                    "source_id": source.source_id,
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                }
            )
            if args.fail_fast:
                raise
            continue
        source_events.append((source.source_id, events))

    result = _write_deduped_events(
        output_path=output_path,
        source_events=source_events,
        dry_run=args.dry_run,
    )
    return {
        **result,
        "selected_sources": len(selected),
        "failed_sources": len(source_errors),
        "source_errors": source_errors,
        "dry_run": bool(args.dry_run),
        "output": str(output_path),
        "observed_at": observed_at.isoformat(),
        "github_since": github_since.isoformat() if github_since else None,
        "github_until": github_until.isoformat() if github_until else None,
        "per_event_limit": args.per_event_limit,
        "max_pages": args.max_pages,
        "research_boundary": {
            "mode": "research_only",
            "real_trading": False,
            "promotion_claim": False,
        },
    }


def collect_binance_announcements_command(args: argparse.Namespace) -> dict[str, Any]:
    sources = load_sources(args.sources)
    article_codes = list(getattr(args, "article_code", None) or [])
    article_codes.extend(article_code_from_url(url) for url in (getattr(args, "article_url", None) or []))
    cms_list = bool(getattr(args, "cms_list", False))
    page_size = int(getattr(args, "page_size", 50))
    max_pages = int(getattr(args, "max_pages", 1))
    timeout_s = float(getattr(args, "timeout_s", 20.0))
    request_delay_s = float(getattr(args, "request_delay_s", 0.0))
    detail_retries = int(getattr(args, "detail_retries", 0))
    max_detail_candidates = getattr(args, "max_detail_candidates", None)
    max_detail_candidates = int(max_detail_candidates) if max_detail_candidates is not None else None
    title_event_types = set(getattr(args, "title_event_type", None) or [])
    skip_list_errors = bool(getattr(args, "skip_list_errors", False))
    skip_detail_errors = bool(getattr(args, "skip_detail_errors", False))
    output_path = Path(args.output)
    exclude_article_codes = {str(code).strip() for code in (getattr(args, "exclude_article_code", None) or []) if str(code).strip()}
    for exclude_path in getattr(args, "exclude_article_code_file", None) or []:
        exclude_article_codes.update(_read_binance_article_code_file(Path(exclude_path)))
    skip_existing_output_codes = bool(getattr(args, "skip_existing_output_codes", False))
    if skip_existing_output_codes:
        exclude_article_codes.update(_existing_binance_article_codes(output_path))
    selected = select_sources(
        sources,
        source_ids=set(args.source_id) if args.source_id else {"binance_announcements"},
        collector_types={"binance_announcements", "telegram_public_channel"},
        include_disabled=args.include_disabled,
    )
    observed_at = utc_now().astimezone(timezone.utc)
    source_events = []
    cms_list_errors: list[dict[str, str]] = []
    cms_detail_errors: list[dict[str, str]] = []
    cms_detail_candidates: list[str] = []
    cms_excluded_candidates: list[str] = []
    cms_detail_attempts: list[str] = []
    for source in selected:
        if article_codes:
            events = collect_binance_article_detail_source(
                source,
                article_codes=article_codes,
                observed_at=observed_at,
                limit=args.limit_per_source,
            )
        elif cms_list:
            events = collect_binance_article_list_source(
                source,
                observed_at=observed_at,
                limit=args.limit_per_source,
                max_detail_candidates=max_detail_candidates,
                exclude_article_codes=exclude_article_codes or None,
                page_size=page_size,
                max_pages=max_pages,
                timeout_seconds=timeout_s,
                request_delay_seconds=request_delay_s,
                detail_retries=detail_retries,
                title_event_types=title_event_types or None,
                skip_list_errors=skip_list_errors,
                list_error_sink=cms_list_errors,
                skip_detail_errors=skip_detail_errors,
                detail_error_sink=cms_detail_errors,
                detail_candidate_sink=cms_detail_candidates,
                excluded_candidate_sink=cms_excluded_candidates,
                detail_attempt_sink=cms_detail_attempts,
            )
        else:
            events = collect_telegram_source(source, observed_at=observed_at, limit=args.limit_per_source)
        source_events.append((source.source_id, events))
    result = _write_deduped_events(
        output_path=output_path,
        source_events=source_events,
        dry_run=args.dry_run,
    )
    return {
        **result,
        "selected_sources": len(selected),
        "dry_run": bool(args.dry_run),
        "output": str(output_path),
        "observed_at": observed_at.isoformat(),
        "article_codes": article_codes,
        "cms_list": cms_list,
        "page_size": page_size,
        "max_pages": max_pages,
        "timeout_s": timeout_s,
        "request_delay_s": request_delay_s,
        "detail_retries": detail_retries,
        "max_detail_candidates": max_detail_candidates,
        "exclude_article_code_count": len(exclude_article_codes),
        "exclude_article_codes": sorted(exclude_article_codes),
        "skip_existing_output_codes": skip_existing_output_codes,
        "title_event_types": sorted(title_event_types),
        "skip_list_errors": skip_list_errors,
        "skip_detail_errors": skip_detail_errors,
        "cms_excluded_candidate_codes": cms_excluded_candidates,
        "cms_excluded_candidate_count": len(cms_excluded_candidates),
        "cms_detail_candidate_codes": cms_detail_candidates,
        "cms_detail_candidate_count": len(cms_detail_candidates),
        "cms_detail_attempt_codes": cms_detail_attempts,
        "cms_detail_attempt_count": len(cms_detail_attempts),
        "cms_list_errors": cms_list_errors,
        "cms_list_error_count": len(cms_list_errors),
        "cms_detail_errors": cms_detail_errors,
        "cms_detail_error_count": len(cms_detail_errors),
        "research_boundary": {
            "mode": "research_only",
            "real_trading": False,
            "promotion_claim": False,
        },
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


def collect_binance_klines_command(args: argparse.Namespace) -> dict[str, Any]:
    return collect_binance_klines_to_csv(
        output_path=args.output,
        symbol=args.symbol,
        interval=args.interval,
        start=parse_utc_datetime(args.start),
        end=parse_utc_datetime(args.end),
        market=args.market,
        limit=args.limit,
        timeout_seconds=args.timeout_s,
        request_retries=args.request_retries,
        retry_backoff_seconds=args.retry_backoff_s,
    )


def merge_binance_klines_command(args: argparse.Namespace) -> dict[str, Any]:
    return merge_binance_klines_csv(
        args.input,
        args.output,
        manifest_path=args.manifest,
        interval=args.interval,
        symbol=args.symbol,
        market=args.market,
    )


def build_news_sensitivity_command(args: argparse.Namespace) -> dict[str, Any]:
    horizons_s = tuple(args.horizon_s or [3600, 14400, 86400])
    return build_news_sensitivity_report(
        events_path=args.input,
        event_output_path=args.event_output,
        score_output_path=args.score_output,
        report_output_path=args.report_output,
        candle_paths=parse_symbol_path_map(args.candle),
        candles_dir=args.candles_dir,
        candle_interval=args.candle_interval,
        horizons_s=horizons_s,
        exchange=args.exchange,
        default_quote_asset=args.default_quote_asset,
        symbols={symbol.upper() for symbol in args.symbol} if args.symbol else None,
        include_baselines=args.include_baselines,
        benchmark_symbol=args.benchmark_symbol,
        benchmark_candles_path=args.benchmark_candles,
        min_events=args.min_events,
        max_events=args.max_events,
    )


def build_publication_cohort_sensitivity_command(args: argparse.Namespace) -> dict[str, Any]:
    horizons_s = tuple(args.horizon_s or [300, 900, 3600, 14400, 86400])
    return build_publication_cohort_sensitivity_report(
        events_path=args.input,
        output_path=args.output,
        target_markets=parse_symbol_map(args.target_market),
        candle_paths=parse_symbol_path_map(args.candle),
        candles_dir=args.candles_dir,
        candle_interval=args.candle_interval,
        horizons_s=horizons_s,
        exchange=args.exchange,
        default_quote_asset=args.default_quote_asset,
        event_symbols={symbol.upper() for symbol in args.event_symbol} if args.event_symbol else None,
        include_baselines=args.include_baselines,
        benchmark_symbol=args.benchmark_symbol,
        benchmark_candles_path=args.benchmark_candles,
        max_events=args.max_events,
    )


def build_publication_cohort_aggregation_command(args: argparse.Namespace) -> dict[str, Any]:
    return build_publication_cohort_aggregation_report(
        contract_path=args.contract,
        output_dir=args.output_dir,
        base_dir=args.base_dir,
    )


def audit_event_candle_coverage_command(args: argparse.Namespace) -> dict[str, Any]:
    horizons_s = tuple(args.horizon_s or [3600, 14400, 86400])
    return build_event_candle_coverage_report(
        events_path=args.input,
        output_path=args.output,
        report_output_path=args.report_output,
        candle_paths=parse_symbol_path_map(args.candle),
        candles_dir=args.candles_dir,
        candle_interval=args.candle_interval,
        horizons_s=horizons_s,
        exchange=args.exchange,
        default_quote_asset=args.default_quote_asset,
        symbols={symbol.upper() for symbol in args.symbol} if args.symbol else None,
        include_baselines=args.include_baselines,
        max_events=args.max_events,
    )


def compare_news_sensitivity_baseline_command(args: argparse.Namespace) -> dict[str, Any]:
    return build_news_sensitivity_baseline_comparison_report(
        event_rows_path=args.event_rows,
        baseline_rows_path=args.baseline_rows,
        comparison_output_path=args.output,
        report_output_path=args.report_output,
        min_events=args.min_events,
        min_baselines=args.min_baselines,
        symbols={symbol.upper() for symbol in args.symbol} if args.symbol else None,
        event_types={event_type.lower() for event_type in args.event_type} if args.event_type else None,
        horizons_s={int(horizon_s) for horizon_s in args.horizon_s} if args.horizon_s else None,
        include_all_event_types=args.include_all_event_types,
    )


def filter_github_impact_command(args: argparse.Namespace) -> dict[str, Any]:
    return build_github_impact_report(
        input_path=args.input,
        score_output_path=args.score_output,
        events_output_path=args.events_output,
        report_output_path=args.report_output,
        min_impact_score=args.min_impact_score,
        assets={asset.upper() for asset in args.asset} if args.asset else None,
        symbols={symbol.upper() for symbol in args.symbol} if args.symbol else None,
        event_types={event_type.lower() for event_type in args.event_type} if args.event_type else None,
    )


def filter_binance_announcements_command(args: argparse.Namespace) -> dict[str, Any]:
    return build_binance_event_filter_report(
        input_path=args.input,
        events_output_path=args.events_output,
        audit_output_path=args.audit_output,
        report_output_path=args.report_output,
        event_types={event_type.lower() for event_type in args.event_type} if args.event_type else None,
        quote_assets=args.quote_asset,
        reject_retrospective_event_time=args.reject_retrospective_event_time,
    )


def filter_schedule_events_command(args: argparse.Namespace) -> dict[str, Any]:
    return build_schedule_event_filter_report(
        input_path=args.input,
        events_output_path=args.events_output,
        audit_output_path=args.audit_output,
        report_output_path=args.report_output,
        source_types={source_type.lower() for source_type in args.source_type} if args.source_type else None,
        allowed_time_precisions={precision.lower() for precision in args.allowed_time_precision}
        if args.allowed_time_precision
        else None,
        quote_assets=args.quote_asset,
    )


def filter_events_command(args: argparse.Namespace) -> dict[str, Any]:
    return filter_events_jsonl(
        input_path=args.input,
        output_path=args.output,
        source_ids=set(args.source_id) if args.source_id else None,
        assets={asset.upper() for asset in args.asset} if args.asset else None,
        symbols={symbol.upper() for symbol in args.symbol} if args.symbol else None,
        event_types={event_type.lower() for event_type in args.event_type} if args.event_type else None,
        limit=args.limit,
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
    exclusion_times = [parse_utc_datetime(value) for value in (args.exclude_time or [])]
    if args.start and args.end:
        grid_times = build_control_times(
            start=parse_utc_datetime(args.start),
            end=parse_utc_datetime(args.end),
            every_s=args.every_s,
            exclude_times=exclusion_times,
            exclude_radius_s=args.exclude_radius_s,
            include_hours=set(args.hour) if args.hour else None,
            limit=args.limit,
        )
    local_times = []
    if args.window_around_time:
        local_times = build_local_control_times(
            window_times=[parse_utc_datetime(value) for value in args.window_around_time],
            window_radius_s=args.window_radius_s,
            every_s=args.every_s,
            exclude_times=exclusion_times,
            exclude_radius_s=args.exclude_radius_s,
            limit=args.limit,
        )
    event_times = sorted(set(explicit_times + grid_times + local_times))
    if not event_times:
        raise ValueError("provide --event-time, --start/--end or --window-around-time")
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


def build_thesis_audit_command(args: argparse.Namespace) -> dict[str, Any]:
    cost_bps = tuple(args.cost_bps or [10.0, 20.0])
    audit = build_thesis_audit(
        train_fraction=args.train_fraction,
        min_events=args.min_events,
        min_holdout_events=args.min_holdout_events,
        min_controls=args.min_controls,
        min_percentile=args.min_percentile,
        min_positive_fraction=args.min_positive_fraction,
        cost_bps=cost_bps,
    )
    outputs = write_thesis_audit_outputs(
        audit,
        report_path=args.report_output,
        json_path=args.json_output,
    )
    return {
        **outputs,
        "candidates": audit["totals"]["candidates"],
        "tradable_thesis": audit["totals"]["tradable_thesis"],
        "continue_research": audit["totals"]["continue_research"],
        "blocked_or_pivot": audit["totals"]["blocked_or_pivot"],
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

    collect_statuspage = subparsers.add_parser(
        "collect-statuspage",
        help="Collect timestamped incidents from official Statuspage APIs.",
    )
    collect_statuspage.add_argument("--sources", default="config/sources.json", help="Path to source registry JSON.")
    collect_statuspage.add_argument("--output", default="data/raw/news_events.jsonl", help="Output events JSONL path.")
    collect_statuspage.add_argument("--source-id", action="append", help="Collect only this source_id. Can be repeated.")
    collect_statuspage.add_argument("--include-disabled", action="store_true", help="Allow disabled sources when explicitly selected.")
    collect_statuspage.add_argument("--limit-per-source", type=int, default=None, help="Maximum incidents to keep per source.")
    collect_statuspage.add_argument("--timeout-s", type=float, default=20.0, help="HTTP timeout in seconds.")
    collect_statuspage.add_argument("--dry-run", action="store_true", help="Collect and deduplicate without writing output.")
    collect_statuspage.set_defaults(func=collect_statuspage_command)

    collect_github = subparsers.add_parser(
        "collect-github",
        help="Collect GitHub API releases, tags and commits from official project repositories.",
    )
    collect_github.add_argument("--sources", default="config/sources.json", help="Path to source registry JSON.")
    collect_github.add_argument("--output", default="data/raw/news_events.jsonl", help="Output events JSONL path.")
    collect_github.add_argument("--source-id", action="append", help="Collect only this source_id. Can be repeated.")
    collect_github.add_argument("--include-disabled", action="store_true", help="Allow disabled sources when explicitly selected.")
    collect_github.add_argument("--limit-per-source", type=int, default=None, help="Maximum events to keep per source.")
    collect_github.add_argument("--per-event-limit", type=int, default=None, help="Override each source github_per_event_limit for every selected GitHub event type.")
    collect_github.add_argument("--max-pages", type=int, default=None, help="Maximum GitHub API pages per selected event type.")
    collect_github.add_argument("--github-since", help="Collect GitHub events at or after this UTC timestamp, for example 2026-01-01T00:00:00Z.")
    collect_github.add_argument("--github-until", help="Collect GitHub events at or before this UTC timestamp, for example 2026-07-01T00:00:00Z.")
    collect_github.add_argument("--timeout-s", type=float, default=20.0, help="HTTP timeout in seconds.")
    collect_github.add_argument("--github-token", help="Optional GitHub API token for higher rate limits. Defaults to GITHUB_TOKEN or GH_TOKEN when set.")
    collect_github.add_argument("--fail-fast", action="store_true", help="Abort on the first GitHub source error instead of reporting partial failures.")
    collect_github.add_argument("--dry-run", action="store_true", help="Collect and deduplicate without writing output.")
    collect_github.set_defaults(func=collect_github_command)

    collect_binance = subparsers.add_parser(
        "collect-binance-announcements",
        help="Collect Binance announcements from Telegram, manual CMS article codes, or the public CMS list.",
    )
    collect_binance.add_argument("--sources", default="config/sources.json", help="Path to source registry JSON.")
    collect_binance.add_argument("--output", default="data/raw/news_events.jsonl", help="Output events JSONL path.")
    collect_binance.add_argument("--source-id", action="append", help="Collect only this source_id. Can be repeated.")
    collect_binance.add_argument("--article-code", action="append", help="Collect this historical Binance article code through the public CMS API. Can be repeated.")
    collect_binance.add_argument("--article-url", action="append", help="Collect this historical Binance support announcement URL. Can be repeated.")
    collect_binance.add_argument("--cms-list", action="store_true", help="Collect historical Binance announcements by paging the public CMS article list.")
    collect_binance.add_argument("--page-size", type=int, default=50, help="CMS article-list page size when --cms-list is set.")
    collect_binance.add_argument("--max-pages", type=int, default=1, help="Maximum CMS article-list pages to scan when --cms-list is set.")
    collect_binance.add_argument("--timeout-s", type=float, default=20.0, help="HTTP timeout in seconds for Binance CMS requests.")
    collect_binance.add_argument("--request-delay-s", type=float, default=0.0, help="Delay between CMS article detail requests and retry attempts.")
    collect_binance.add_argument("--detail-retries", type=int, default=0, help="Retry count for transient CMS article detail errors such as HTTP 429.")
    collect_binance.add_argument(
        "--max-detail-candidates",
        type=int,
        default=None,
        help="Maximum CMS article codes to attempt detail fetches for after list/title filtering.",
    )
    collect_binance.add_argument(
        "--exclude-article-code",
        action="append",
        help="With --cms-list, skip this CMS article code before applying --max-detail-candidates. Can be repeated.",
    )
    collect_binance.add_argument(
        "--exclude-article-code-file",
        action="append",
        help="With --cms-list, skip article codes listed in this text/JSONL file. Can be repeated.",
    )
    collect_binance.add_argument(
        "--skip-existing-output-codes",
        action="store_true",
        help="With --cms-list, skip Binance article codes already present in the output JSONL before collecting the next lot.",
    )
    collect_binance.add_argument("--title-event-type", action="append", help="With --cms-list, fetch article details only when the CMS list title matches this event type.")
    collect_binance.add_argument("--skip-list-errors", action="store_true", help="With --cms-list, report failed list pages instead of aborting the whole collection.")
    collect_binance.add_argument("--skip-detail-errors", action="store_true", help="With --cms-list, keep successfully fetched details and report failed article details instead of aborting.")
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

    klines = subparsers.add_parser(
        "collect-binance-klines",
        help="Download public Binance OHLCV klines into the CSV format used by research labels.",
    )
    klines.add_argument("--symbol", required=True, help="Binance trading symbol, for example SOLUSDT.")
    klines.add_argument("--start", required=True, help="UTC start timestamp, for example 2026-01-01T00:00:00Z.")
    klines.add_argument("--end", required=True, help="UTC end timestamp, for example 2026-01-02T00:00:00Z.")
    klines.add_argument("--output", required=True, help="Output candles CSV path.")
    klines.add_argument("--interval", default="1m", help="Binance kline interval. Defaults to 1m.")
    klines.add_argument("--market", choices=["spot", "usdm_futures"], default="spot")
    klines.add_argument("--limit", type=int, default=1000, help="Per-request kline limit.")
    klines.add_argument("--timeout-s", type=float, default=20.0, help="HTTP timeout in seconds.")
    klines.add_argument("--request-retries", type=int, default=3, help="Retries per failed HTTP page.")
    klines.add_argument(
        "--retry-backoff-s",
        type=float,
        default=1.0,
        help="Initial retry backoff in seconds; subsequent retries use exponential backoff.",
    )
    klines.set_defaults(func=collect_binance_klines_command)

    merge_klines = subparsers.add_parser(
        "merge-binance-klines",
        help="Merge validated Binance candle CSV blocks and write a gap manifest.",
    )
    merge_klines.add_argument("--input", action="append", required=True, help="Input candle CSV. Can be repeated.")
    merge_klines.add_argument("--output", required=True, help="Merged candle CSV path.")
    merge_klines.add_argument("--manifest", required=True, help="Output validation manifest JSON path.")
    merge_klines.add_argument("--interval", default="1m", help="Expected Binance candle interval.")
    merge_klines.add_argument("--symbol", help="Expected symbol across all input rows.")
    merge_klines.add_argument("--market", choices=["spot", "usdm_futures"], help="Expected market across all rows.")
    merge_klines.set_defaults(func=merge_binance_klines_command)

    discovery = subparsers.add_parser(
        "build-news-sensitivity",
        help="Rank assets by measured post-event price/volume reaction before selecting btengine candidates.",
    )
    discovery.add_argument("--input", default="data/raw/news_events.jsonl", help="Input events JSONL path.")
    discovery.add_argument(
        "--event-output",
        default="data/processed/discovery/news_sensitivity_events.csv",
        help="Output event-level discovery rows CSV path.",
    )
    discovery.add_argument(
        "--score-output",
        default="data/processed/discovery/news_sensitivity_scores.csv",
        help="Output ranked discovery score CSV path.",
    )
    discovery.add_argument(
        "--report-output",
        default="data/processed/discovery/news_sensitivity_report.md",
        help="Output Markdown discovery report path.",
    )
    discovery.add_argument(
        "--candle",
        action="append",
        help="Explicit candle mapping in SYMBOL=path form. Can be repeated.",
    )
    discovery.add_argument(
        "--candles-dir",
        default="data/market/binance",
        help="Directory searched for SYMBOL_INTERVAL.csv candle files.",
    )
    discovery.add_argument("--candle-interval", default="1m", help="Interval suffix used for candle file lookup.")
    discovery.add_argument("--horizon-s", action="append", type=int, help="Reaction horizon in seconds. Can be repeated.")
    discovery.add_argument("--exchange", default="binance_spot", help="Exchange identifier stored in output rows.")
    discovery.add_argument("--default-quote-asset", default="USDT", help="Quote asset used when deriving symbols.")
    discovery.add_argument("--symbol", action="append", help="Only score this Binance symbol. Can be repeated.")
    discovery.add_argument("--include-baselines", action="store_true", help="Include synthetic baseline events.")
    discovery.add_argument("--benchmark-symbol", help="Optional benchmark symbol, for example BTCUSDT.")
    discovery.add_argument("--benchmark-candles", help="Optional benchmark candles CSV/JSONL path.")
    discovery.add_argument("--min-events", type=int, default=3, help="Minimum events before a score is marked sample-ok.")
    discovery.add_argument("--max-events", type=int, default=None, help="Maximum input events to scan.")
    discovery.set_defaults(func=build_news_sensitivity_command)

    publication_cohort = subparsers.add_parser(
        "build-publication-cohort-sensitivity",
        help="Measure reactions from published_at using explicitly mapped, pre-existing markets only.",
    )
    publication_cohort.add_argument("--input", default="data/raw/news_events.jsonl", help="Input events JSONL path.")
    publication_cohort.add_argument(
        "--output",
        default="data/processed/discovery/publication_cohort_sensitivity_events.csv",
        help="Output publication-anchored cohort rows CSV path.",
    )
    publication_cohort.add_argument(
        "--target-market",
        action="append",
        required=True,
        help="Explicit EVENT_SYMBOL=TARGET_MARKET mapping. Can be repeated.",
    )
    publication_cohort.add_argument(
        "--candle",
        action="append",
        help="Explicit TARGET_MARKET=path candle mapping. Can be repeated.",
    )
    publication_cohort.add_argument(
        "--candles-dir",
        default="data/market/binance",
        help="Directory searched for TARGET_MARKET_INTERVAL.csv candle files.",
    )
    publication_cohort.add_argument("--candle-interval", default="1m", help="Interval suffix used for candle file lookup.")
    publication_cohort.add_argument("--horizon-s", action="append", type=int, help="Reaction horizon in seconds. Can be repeated.")
    publication_cohort.add_argument("--exchange", default="binance_spot", help="Exchange identifier stored in output rows.")
    publication_cohort.add_argument("--default-quote-asset", default="USDT", help="Quote asset used when deriving event symbols.")
    publication_cohort.add_argument("--event-symbol", action="append", help="Only process this announced event symbol. Can be repeated.")
    publication_cohort.add_argument("--include-baselines", action="store_true", help="Include synthetic baseline events.")
    publication_cohort.add_argument("--benchmark-symbol", help="Optional benchmark symbol, for example BTCUSDT.")
    publication_cohort.add_argument("--benchmark-candles", help="Optional benchmark candles CSV/JSONL path.")
    publication_cohort.add_argument("--max-events", type=int, default=None, help="Maximum input events to scan.")
    publication_cohort.set_defaults(func=build_publication_cohort_sensitivity_command)

    publication_aggregation = subparsers.add_parser(
        "build-publication-cohort-aggregation",
        help="Validate a frozen cohort contract and aggregate matched-control percentiles by horizon.",
    )
    publication_aggregation.add_argument(
        "--contract",
        default="config/publication_cohort_aggregation_contract.json",
        help="Frozen aggregation contract JSON path.",
    )
    publication_aggregation.add_argument(
        "--base-dir",
        default=".",
        help="Base directory used to resolve relative input paths from the contract.",
    )
    publication_aggregation.add_argument(
        "--output-dir",
        required=True,
        help="Directory for aggregation.csv, aggregation.json, aggregation.md, and audit.json.",
    )
    publication_aggregation.set_defaults(func=build_publication_cohort_aggregation_command)

    coverage = subparsers.add_parser(
        "audit-event-candle-coverage",
        help="Audit which event symbols have local candle coverage before sensitivity ranking.",
    )
    coverage.add_argument("--input", default="data/raw/news_events.jsonl", help="Input events JSONL path.")
    coverage.add_argument(
        "--output",
        default="data/processed/discovery/event_candle_coverage.csv",
        help="Output event-symbol candle coverage CSV path.",
    )
    coverage.add_argument(
        "--report-output",
        default="data/processed/discovery/event_candle_coverage.md",
        help="Output Markdown coverage report path.",
    )
    coverage.add_argument(
        "--candle",
        action="append",
        help="Explicit candle mapping in SYMBOL=path form. Can be repeated.",
    )
    coverage.add_argument(
        "--candles-dir",
        default="data/market/binance",
        help="Directory searched for SYMBOL_INTERVAL.csv candle files.",
    )
    coverage.add_argument("--candle-interval", default="1m", help="Interval suffix used for candle file lookup.")
    coverage.add_argument("--horizon-s", action="append", type=int, help="Required reaction horizon in seconds. Can be repeated.")
    coverage.add_argument("--exchange", default="binance_spot", help="Exchange identifier used for coverage labels.")
    coverage.add_argument("--default-quote-asset", default="USDT", help="Quote asset used when deriving symbols.")
    coverage.add_argument("--symbol", action="append", help="Only audit this Binance symbol. Can be repeated.")
    coverage.add_argument("--include-baselines", action="store_true", help="Include synthetic baseline events.")
    coverage.add_argument("--max-events", type=int, default=None, help="Maximum input events to scan.")
    coverage.set_defaults(func=audit_event_candle_coverage_command)

    discovery_baseline = subparsers.add_parser(
        "compare-news-sensitivity-baseline",
        help="Compare news-sensitivity event rows against synthetic non-event control rows.",
    )
    discovery_baseline.add_argument("--event-rows", required=True, help="Event-level news sensitivity CSV path.")
    discovery_baseline.add_argument("--baseline-rows", required=True, help="Baseline/control news sensitivity CSV path.")
    discovery_baseline.add_argument("--output", required=True, help="Output comparison CSV path.")
    discovery_baseline.add_argument("--report-output", required=True, help="Output Markdown comparison report path.")
    discovery_baseline.add_argument("--symbol", action="append", help="Only compare this Binance symbol. Can be repeated.")
    discovery_baseline.add_argument(
        "--event-type",
        action="append",
        help="Only compare this event type, for example github_commit. Can be repeated.",
    )
    discovery_baseline.add_argument(
        "--horizon-s",
        action="append",
        type=int,
        help="Only compare this reaction horizon in seconds. Can be repeated.",
    )
    discovery_baseline.add_argument("--min-events", type=int, default=10, help="Minimum event sample for ok status.")
    discovery_baseline.add_argument(
        "--min-baselines",
        type=int,
        default=30,
        help="Minimum control sample for ok status.",
    )
    discovery_baseline.add_argument(
        "--include-all-event-types",
        action="store_true",
        help="Also compare all selected event types as one aggregate group.",
    )
    discovery_baseline.set_defaults(func=compare_news_sensitivity_baseline_command)

    github_impact = subparsers.add_parser(
        "filter-github-impact",
        help="Score GitHub events by deterministic text/technical-impact rules for discovery triage.",
    )
    github_impact.add_argument("--input", required=True, help="Input canonical GitHub events JSONL path.")
    github_impact.add_argument("--score-output", required=True, help="Output impact-score CSV path.")
    github_impact.add_argument("--events-output", required=True, help="Output filtered events JSONL path.")
    github_impact.add_argument("--report-output", required=True, help="Output Markdown impact report path.")
    github_impact.add_argument(
        "--min-impact-score",
        type=int,
        default=3,
        help="Minimum deterministic impact score required to keep an event for research.",
    )
    github_impact.add_argument("--asset", action="append", help="Only score this asset, for example SOL.")
    github_impact.add_argument("--symbol", action="append", help="Only score this symbol, for example SOLUSDT.")
    github_impact.add_argument(
        "--event-type",
        action="append",
        help="Only score this GitHub event type, for example github_commit or github_release.",
    )
    github_impact.set_defaults(func=filter_github_impact_command)

    binance_filter = subparsers.add_parser(
        "filter-binance-announcements",
        help="Filter Binance CMS announcements to crypto listing/futures candidates with usable symbols.",
    )
    binance_filter.add_argument("--input", required=True, help="Input canonical Binance events JSONL path.")
    binance_filter.add_argument("--events-output", required=True, help="Output filtered Binance events JSONL path.")
    binance_filter.add_argument("--audit-output", required=True, help="Output deterministic filter audit CSV path.")
    binance_filter.add_argument("--report-output", required=True, help="Output Markdown filter report path.")
    binance_filter.add_argument(
        "--event-type",
        action="append",
        help="Only score this Binance event type, for example binance_listing or binance_futures_listing.",
    )
    binance_filter.add_argument(
        "--quote-asset",
        action="append",
        help="Quote asset allowed for derived symbols. Defaults to USDT and USDC. Can be repeated.",
    )
    binance_filter.add_argument(
        "--reject-retrospective-event-time",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Reject events whose operational event_time is materially earlier than published_at.",
    )
    binance_filter.set_defaults(func=filter_binance_announcements_command)

    schedule_filter = subparsers.add_parser(
        "filter-schedule-events",
        help="Filter schedule/governance/security events to actionable timestamps with usable symbols.",
    )
    schedule_filter.add_argument("--input", required=True, help="Input canonical schedule events JSONL path.")
    schedule_filter.add_argument("--events-output", required=True, help="Output filtered schedule events JSONL path.")
    schedule_filter.add_argument("--audit-output", required=True, help="Output deterministic filter audit CSV path.")
    schedule_filter.add_argument("--report-output", required=True, help="Output Markdown filter report path.")
    schedule_filter.add_argument(
        "--source-type",
        action="append",
        help="Only include this source_type. Defaults to project_calendar, governance and security_advisory.",
    )
    schedule_filter.add_argument(
        "--allowed-time-precision",
        action="append",
        help="Allowed event_time_precision. Defaults to minute, hour and day. Can be repeated.",
    )
    schedule_filter.add_argument(
        "--quote-asset",
        action="append",
        help="Quote asset allowed for derived symbols. Defaults to USDT. Can be repeated.",
    )
    schedule_filter.set_defaults(func=filter_schedule_events_command)

    filter_events = subparsers.add_parser(
        "filter-events",
        help="Write a filtered canonical event JSONL subset for repeatable research slices.",
    )
    filter_events.add_argument("--input", default="data/raw/news_events.jsonl", help="Input canonical events JSONL path.")
    filter_events.add_argument("--output", required=True, help="Output filtered events JSONL path.")
    filter_events.add_argument("--source-id", action="append", help="Keep only this source_id. Can be repeated.")
    filter_events.add_argument("--asset", action="append", help="Keep only events containing this asset. Can be repeated.")
    filter_events.add_argument("--symbol", action="append", help="Keep only events with this metadata symbol. Can be repeated.")
    filter_events.add_argument("--event-type", action="append", help="Keep only this source or metadata event type. Can be repeated.")
    filter_events.add_argument("--limit", type=int, default=None, help="Maximum matching events to write.")
    filter_events.set_defaults(func=filter_events_command)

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
    baseline_events.add_argument(
        "--window-around-time",
        action="append",
        help="Center timestamp for a local control window. Can be repeated.",
    )
    baseline_events.add_argument(
        "--window-radius-s",
        type=int,
        default=1_296_000,
        help="Radius around each local window center. Defaults to 15 days.",
    )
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

    thesis_audit = subparsers.add_parser(
        "build-thesis-audit",
        help="Validate candidate news theses with temporal holdout, costs, and research-only blockers.",
    )
    thesis_audit.add_argument(
        "--json-output",
        default="runs/thesis_audit_20260731/thesis_audit.json",
        help="Output thesis audit JSON path.",
    )
    thesis_audit.add_argument(
        "--report-output",
        default="runs/thesis_audit_20260731/thesis_audit.md",
        help="Output thesis audit Markdown report path.",
    )
    thesis_audit.add_argument("--train-fraction", type=float, default=0.7, help="Chronological train split fraction.")
    thesis_audit.add_argument("--min-events", type=int, default=20, help="Minimum total events required.")
    thesis_audit.add_argument("--min-holdout-events", type=int, default=6, help="Minimum holdout events required.")
    thesis_audit.add_argument("--min-controls", type=int, default=100, help="Minimum control rows required.")
    thesis_audit.add_argument("--min-percentile", type=float, default=0.9, help="Minimum event-vs-control percentile.")
    thesis_audit.add_argument(
        "--min-positive-fraction",
        type=float,
        default=0.55,
        help="Minimum positive fraction in train and holdout after train-selected direction.",
    )
    thesis_audit.add_argument(
        "--cost-bps",
        action="append",
        type=float,
        default=None,
        help="Roundtrip cost in bps to deduct from holdout returns. Can be repeated.",
    )
    thesis_audit.set_defaults(func=build_thesis_audit_command)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    result = args.func(args)
    print(json.dumps(result, ensure_ascii=True, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
