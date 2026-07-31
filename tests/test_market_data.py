from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

from tbot_cripto_news.market_data import fetch_binance_klines, write_binance_klines_csv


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
