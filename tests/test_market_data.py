import csv
import json
from datetime import datetime, timezone
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit

from tbot_cripto_news.market_data import (
    fetch_binance_klines,
    merge_binance_klines_csv,
    write_binance_klines_csv,
)


def _kline(open_time_ms: int, open_price: str = "100") -> list:
    return [
        open_time_ms,
        open_price,
        "110",
        "95",
        "105",
        "12.5",
        open_time_ms + 59_999,
        "1300",
        42,
        "7.5",
        "800",
        "0",
    ]


def test_fetch_binance_klines_pages_until_short_batch() -> None:
    calls = []

    def fake_fetch(url: str, timeout_seconds: float) -> list[list]:
        calls.append(url)
        query = parse_qs(urlsplit(url).query)
        start_time = int(query["startTime"][0])
        if len(calls) == 1:
            return [_kline(start_time), _kline(start_time + 60_000, "101")]
        return [_kline(start_time, "102")]

    rows = fetch_binance_klines(
        symbol="ABCUSDT",
        interval="1m",
        start=datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc),
        end=datetime(2026, 6, 24, 12, 3, tzinfo=timezone.utc),
        market="spot",
        limit=2,
        fetcher=fake_fetch,
    )

    assert len(calls) == 2
    assert [row[1] for row in rows] == ["100", "101", "102"]
    assert "api/v3/klines" in calls[0]


def test_fetch_binance_klines_retries_transient_page_failure() -> None:
    calls = []
    sleeps = []

    def flaky_fetch(url: str, timeout_seconds: float) -> list[list]:
        calls.append(url)
        if len(calls) < 3:
            raise URLError("temporary timeout")
        query = parse_qs(urlsplit(url).query)
        return [_kline(int(query["startTime"][0]))]

    rows = fetch_binance_klines(
        symbol="SOLUSDT",
        interval="1m",
        start=datetime(2024, 2, 6, 10, 0, tzinfo=timezone.utc),
        end=datetime(2024, 2, 6, 10, 1, tzinfo=timezone.utc),
        limit=2,
        request_retries=2,
        retry_backoff_seconds=0.5,
        fetcher=flaky_fetch,
        sleep=sleeps.append,
    )

    assert len(rows) == 1
    assert len(calls) == 3
    assert sleeps == [0.5, 1.0]


def test_fetch_binance_klines_raises_after_retry_budget() -> None:
    calls = []

    def failing_fetch(url: str, timeout_seconds: float) -> list[list]:
        calls.append(url)
        raise TimeoutError("timed out")

    try:
        fetch_binance_klines(
            symbol="SOLUSDT",
            interval="1m",
            start=datetime(2024, 2, 6, 10, 0, tzinfo=timezone.utc),
            end=datetime(2024, 2, 6, 10, 1, tzinfo=timezone.utc),
            request_retries=1,
            retry_backoff_seconds=0,
            fetcher=failing_fetch,
            sleep=lambda _: None,
        )
    except TimeoutError as exc:
        assert str(exc) == "timed out"
    else:
        raise AssertionError("expected TimeoutError")

    assert len(calls) == 2


def test_write_binance_klines_csv_outputs_label_compatible_columns(tmp_path) -> None:
    output_path = tmp_path / "ABCUSDT_1m.csv"

    result = write_binance_klines_csv(
        [_kline(1_782_302_400_000)],
        output_path,
        symbol="ABCUSDT",
        market="spot",
    )

    text = output_path.read_text(encoding="utf-8")
    assert result["rows"] == 1
    assert result["symbol"] == "ABCUSDT"
    assert "open_time,close_time,open,high,low,close,volume" in text
    assert "2026-06-24T12:00:00+00:00" in text


def test_merge_binance_klines_csv_deduplicates_and_reports_gaps(tmp_path) -> None:
    first = tmp_path / "first.csv"
    second = tmp_path / "second.csv"
    output = tmp_path / "merged.csv"
    manifest_path = tmp_path / "manifest.json"
    shared = _kline(1_782_302_460_000, "101")
    write_binance_klines_csv(
        [_kline(1_782_302_400_000), shared],
        first,
        symbol="SOLUSDT",
        market="spot",
    )
    write_binance_klines_csv(
        [shared, _kline(1_782_302_580_000, "103")],
        second,
        symbol="SOLUSDT",
        market="spot",
    )

    result = merge_binance_klines_csv(
        [first, second],
        output,
        manifest_path=manifest_path,
        interval="1m",
        symbol="SOLUSDT",
        market="spot",
    )

    with output.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert len(rows) == 3
    assert result["input_rows"] == 4
    assert result["duplicate_open_times"] == 1
    assert result["gap_count"] == 1
    assert result["gaps"][0]["missing_intervals"] == 1
    assert manifest["output_sha256"] == result["output_sha256"]
