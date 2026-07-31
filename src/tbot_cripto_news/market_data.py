from __future__ import annotations

import csv
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .market_labels import Candle


BINANCE_SPOT_KLINES_URL = "https://api.binance.com/api/v3/klines"
BINANCE_USDM_FUTURES_KLINES_URL = "https://fapi.binance.com/fapi/v1/klines"
BINANCE_KLINE_ENDPOINTS = {
    "spot": BINANCE_SPOT_KLINES_URL,
    "usdm_futures": BINANCE_USDM_FUTURES_KLINES_URL,
}

INTERVAL_SECONDS = {
    "1s": 1,
    "1m": 60,
    "3m": 180,
    "5m": 300,
    "15m": 900,
    "30m": 1800,
    "1h": 3600,
    "2h": 7200,
    "4h": 14400,
    "6h": 21600,
    "8h": 28800,
    "12h": 43200,
    "1d": 86400,
    "3d": 259200,
    "1w": 604800,
}

BINANCE_KLINE_CSV_COLUMNS = (
    "open_time",
    "close_time",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "quote_volume",
    "trades",
    "taker_buy_base_volume",
    "taker_buy_quote_volume",
    "symbol",
    "market",
    "source_endpoint",
)

KlineFetcher = Callable[[str, float], list[list[Any]]]
SleepFunction = Callable[[float], None]


def parse_utc_datetime(value: str | datetime) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    else:
        text = value.strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        raise ValueError(f"datetime must include timezone: {value!r}")
    return parsed.astimezone(timezone.utc)


def _datetime_to_ms(value: datetime) -> int:
    return int(value.astimezone(timezone.utc).timestamp() * 1000)


def _ms_to_datetime(value: Any) -> datetime:
    return datetime.fromtimestamp(int(value) / 1000, tz=timezone.utc)


def _fetch_json(url: str, timeout_seconds: float) -> list[list[Any]]:
    request = Request(
        url,
        headers={
            "User-Agent": "tbot-cripto-news/0.1",
            "Accept": "application/json",
        },
    )
    with urlopen(request, timeout=timeout_seconds) as response:
        payload = response.read()
        charset = response.headers.get_content_charset() or "utf-8"
    data = json.loads(payload.decode(charset, errors="replace"))
    if not isinstance(data, list):
        raise ValueError(f"Binance klines response is not a list: {data!r}")
    return data


def _endpoint_for_market(market: str) -> str:
    normalized = market.lower()
    if normalized not in BINANCE_KLINE_ENDPOINTS:
        raise ValueError(f"unsupported Binance market: {market!r}")
    return BINANCE_KLINE_ENDPOINTS[normalized]


def _limit_for_market(market: str, requested_limit: int) -> int:
    max_limit = 1500 if market.lower() == "usdm_futures" else 1000
    if requested_limit <= 0:
        raise ValueError("limit must be positive")
    return min(requested_limit, max_limit)


def binance_kline_to_candle(row: list[Any]) -> Candle:
    if len(row) < 7:
        raise ValueError(f"Binance kline row has too few columns: {row!r}")
    return Candle(
        open_time=_ms_to_datetime(row[0]),
        close_time=_ms_to_datetime(row[6]),
        open=float(row[1]),
        high=float(row[2]),
        low=float(row[3]),
        close=float(row[4]),
        volume=float(row[5]),
    )


def binance_kline_to_csv_row(
    row: list[Any],
    *,
    symbol: str,
    market: str,
    source_endpoint: str,
) -> dict[str, Any]:
    candle = binance_kline_to_candle(row)
    return {
        "open_time": candle.open_time.isoformat(),
        "close_time": candle.close_time.isoformat() if candle.close_time else None,
        "open": candle.open,
        "high": candle.high,
        "low": candle.low,
        "close": candle.close,
        "volume": candle.volume,
        "quote_volume": float(row[7]) if len(row) > 7 and str(row[7]).strip() else None,
        "trades": int(row[8]) if len(row) > 8 and str(row[8]).strip() else None,
        "taker_buy_base_volume": float(row[9]) if len(row) > 9 and str(row[9]).strip() else None,
        "taker_buy_quote_volume": float(row[10]) if len(row) > 10 and str(row[10]).strip() else None,
        "symbol": symbol.upper(),
        "market": market.lower(),
        "source_endpoint": source_endpoint,
    }


def fetch_binance_klines(
    *,
    symbol: str,
    interval: str,
    start: datetime,
    end: datetime,
    market: str = "spot",
    limit: int = 1000,
    timeout_seconds: float = 20.0,
    request_retries: int = 3,
    retry_backoff_seconds: float = 1.0,
    fetcher: KlineFetcher | None = None,
    sleep: SleepFunction = time.sleep,
) -> list[list[Any]]:
    start_utc = parse_utc_datetime(start)
    end_utc = parse_utc_datetime(end)
    if end_utc < start_utc:
        raise ValueError("end must be greater than or equal to start")
    if interval not in INTERVAL_SECONDS:
        raise ValueError(f"unsupported kline interval: {interval!r}")
    if request_retries < 0:
        raise ValueError("request_retries must be non-negative")
    if retry_backoff_seconds < 0:
        raise ValueError("retry_backoff_seconds must be non-negative")

    endpoint = _endpoint_for_market(market)
    normalized_limit = _limit_for_market(market, limit)
    fetch = fetcher or _fetch_json
    current_ms = _datetime_to_ms(start_utc)
    end_ms = _datetime_to_ms(end_utc)
    interval_ms = INTERVAL_SECONDS[interval] * 1000
    rows: list[list[Any]] = []
    seen_open_times: set[int] = set()

    while current_ms <= end_ms:
        query = urlencode(
            {
                "symbol": symbol.upper(),
                "interval": interval,
                "startTime": current_ms,
                "endTime": end_ms,
                "limit": normalized_limit,
            }
        )
        url = f"{endpoint}?{query}"
        for attempt in range(request_retries + 1):
            try:
                batch = fetch(url, timeout_seconds)
                break
            except (URLError, TimeoutError, OSError):
                if attempt >= request_retries:
                    raise
                sleep(retry_backoff_seconds * (2**attempt))
        if not batch:
            break

        for item in batch:
            if not isinstance(item, list) or not item:
                raise ValueError(f"invalid Binance kline row: {item!r}")
            open_time_ms = int(item[0])
            if open_time_ms > end_ms:
                continue
            if open_time_ms not in seen_open_times:
                rows.append(item)
                seen_open_times.add(open_time_ms)

        last_open_time_ms = int(batch[-1][0])
        next_ms = last_open_time_ms + interval_ms
        if next_ms <= current_ms:
            next_ms = current_ms + interval_ms
        current_ms = next_ms

        if len(batch) < normalized_limit:
            break

    rows.sort(key=lambda item: int(item[0]))
    return rows


def write_binance_klines_csv(
    rows: list[list[Any]],
    output_path: str | Path,
    *,
    symbol: str,
    market: str,
) -> dict[str, Any]:
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    source_endpoint = _endpoint_for_market(market)
    csv_rows = [
        binance_kline_to_csv_row(
            row,
            symbol=symbol,
            market=market,
            source_endpoint=source_endpoint,
        )
        for row in rows
    ]
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=BINANCE_KLINE_CSV_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(csv_rows)

    return {
        "output": str(target),
        "rows": len(csv_rows),
        "symbol": symbol.upper(),
        "market": market.lower(),
        "source_endpoint": source_endpoint,
        "first_open_time": csv_rows[0]["open_time"] if csv_rows else None,
        "last_open_time": csv_rows[-1]["open_time"] if csv_rows else None,
    }


def merge_binance_klines_csv(
    input_paths: list[str | Path],
    output_path: str | Path,
    *,
    manifest_path: str | Path,
    interval: str,
    symbol: str | None = None,
    market: str | None = None,
) -> dict[str, Any]:
    if not input_paths:
        raise ValueError("at least one input candle CSV is required")
    if interval not in INTERVAL_SECONDS:
        raise ValueError(f"unsupported kline interval: {interval!r}")

    expected_symbol = symbol.upper() if symbol else None
    expected_market = market.lower() if market else None
    rows_by_time: dict[datetime, dict[str, str]] = {}
    duplicate_open_times = 0
    input_rows = 0

    for input_path in input_paths:
        source = Path(input_path)
        with source.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            missing_columns = set(BINANCE_KLINE_CSV_COLUMNS) - set(reader.fieldnames or ())
            if missing_columns:
                raise ValueError(f"missing Binance kline columns in {source}: {sorted(missing_columns)}")
            for row in reader:
                input_rows += 1
                row_symbol = str(row["symbol"]).upper()
                row_market = str(row["market"]).lower()
                expected_symbol = expected_symbol or row_symbol
                expected_market = expected_market or row_market
                if row_symbol != expected_symbol:
                    raise ValueError(f"unexpected symbol in {source}: {row_symbol!r}")
                if row_market != expected_market:
                    raise ValueError(f"unexpected market in {source}: {row_market!r}")
                open_time = parse_utc_datetime(row["open_time"])
                existing = rows_by_time.get(open_time)
                if existing is not None:
                    duplicate_open_times += 1
                    if existing != row:
                        raise ValueError(f"conflicting candle for {open_time.isoformat()}")
                    continue
                rows_by_time[open_time] = row

    ordered_times = sorted(rows_by_time)
    interval_seconds = INTERVAL_SECONDS[interval]
    gaps: list[dict[str, Any]] = []
    for previous, current in zip(ordered_times, ordered_times[1:]):
        delta_seconds = int((current - previous).total_seconds())
        if delta_seconds == interval_seconds:
            continue
        if delta_seconds <= 0 or delta_seconds % interval_seconds != 0:
            raise ValueError(
                f"candle timestamps do not align to {interval}: "
                f"{previous.isoformat()} -> {current.isoformat()}"
            )
        gaps.append(
            {
                "after": previous.isoformat(),
                "before": current.isoformat(),
                "missing_intervals": delta_seconds // interval_seconds - 1,
            }
        )

    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=BINANCE_KLINE_CSV_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows_by_time[open_time] for open_time in ordered_times)

    output_sha256 = hashlib.sha256(target.read_bytes()).hexdigest()
    manifest = {
        "schema_version": 1,
        "inputs": [str(Path(path)) for path in input_paths],
        "output": str(target),
        "output_sha256": output_sha256,
        "symbol": expected_symbol,
        "market": expected_market,
        "interval": interval,
        "input_rows": input_rows,
        "rows": len(ordered_times),
        "duplicate_open_times": duplicate_open_times,
        "first_open_time": ordered_times[0].isoformat() if ordered_times else None,
        "last_open_time": ordered_times[-1].isoformat() if ordered_times else None,
        "gap_count": len(gaps),
        "gaps": gaps,
        "research_only": True,
        "real_trading": False,
        "promotion_claim": False,
    }
    manifest_target = Path(manifest_path)
    manifest_target.parent.mkdir(parents=True, exist_ok=True)
    manifest_target.write_text(
        json.dumps(manifest, ensure_ascii=True, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    return {**manifest, "manifest": str(manifest_target)}


def collect_binance_klines_to_csv(
    *,
    output_path: str | Path,
    symbol: str,
    interval: str,
    start: datetime,
    end: datetime,
    market: str = "spot",
    limit: int = 1000,
    timeout_seconds: float = 20.0,
    request_retries: int = 3,
    retry_backoff_seconds: float = 1.0,
) -> dict[str, Any]:
    rows = fetch_binance_klines(
        symbol=symbol,
        interval=interval,
        start=start,
        end=end,
        market=market,
        limit=limit,
        timeout_seconds=timeout_seconds,
        request_retries=request_retries,
        retry_backoff_seconds=retry_backoff_seconds,
    )
    output = write_binance_klines_csv(rows, output_path, symbol=symbol, market=market)
    return {
        **output,
        "interval": interval,
        "start": parse_utc_datetime(start).isoformat(),
        "end": parse_utc_datetime(end).isoformat(),
        "limit": _limit_for_market(market, limit),
        "request_retries": request_retries,
        "retry_backoff_seconds": retry_backoff_seconds,
        "research_only": True,
        "real_trading": False,
    }
