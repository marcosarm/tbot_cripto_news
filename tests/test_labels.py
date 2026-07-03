from datetime import datetime, timezone

import pytest

from tbot_cripto_news.labels import HorizonLabel, MarketReactionLabel


def test_market_reaction_label_round_trip() -> None:
    label = MarketReactionLabel(
        event_id="event-1",
        symbol="btcusdt",
        exchange="BINANCE",
        event_time=datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc),
        labels=(
            HorizonLabel(
                horizon_seconds=300,
                return_bps=12.5,
                max_favorable_bps=18.0,
                max_adverse_bps=-4.0,
                volume_ratio=2.3,
                slippage_bps=1.1,
            ),
        ),
        data_manifest_path="data/manifests/candles.json",
        btengine_manifest_path="runs/backtest/manifest.json",
    )

    restored = MarketReactionLabel.from_dict(label.to_dict())

    assert restored == label
    assert restored.symbol == "BTCUSDT"
    assert restored.exchange == "binance"


def test_market_reaction_label_jsonl_round_trip() -> None:
    label = MarketReactionLabel(
        event_id="event-1",
        symbol="ETHUSDT",
        exchange="binance",
        event_time=datetime(2026, 6, 24, 12, 0, tzinfo=timezone.utc),
        labels=(
            HorizonLabel(
                horizon_seconds=60,
                return_bps=-3.2,
                max_favorable_bps=1.0,
                max_adverse_bps=-7.4,
            ),
        ),
    )

    assert MarketReactionLabel.from_json_line(label.to_json_line()) == label


def test_horizon_label_requires_positive_horizon() -> None:
    with pytest.raises(ValueError, match="positive"):
        HorizonLabel(
            horizon_seconds=0,
            return_bps=0.0,
            max_favorable_bps=0.0,
            max_adverse_bps=0.0,
        )
