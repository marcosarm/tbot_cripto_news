"""Core contracts for the crypto news research pipeline."""

from .btengine_adapter import BtengineBacktestPlan
from .cohort_aggregation import PUBLICATION_COHORT_AGGREGATION_COLUMNS
from .datasets import DATASET_COLUMNS, SPLIT_NAMES
from .discovery import (
    DISCOVERY_BASELINE_COMPARISON_COLUMNS,
    DISCOVERY_SCORE_COLUMNS,
    EVENT_CANDLE_COVERAGE_COLUMNS,
)
from .events import DirectionHint, NewsEvent, SourceType
from .github_impact import GITHUB_IMPACT_COLUMNS
from .labels import HorizonLabel, MarketReactionLabel
from .manifest import DatasetManifest
from .market_data import BINANCE_KLINE_CSV_COLUMNS
from .poc import build_xrpusdc_poc_event
from .sources import SourceConfig

__all__ = [
    "BINANCE_KLINE_CSV_COLUMNS",
    "BtengineBacktestPlan",
    "DATASET_COLUMNS",
    "DISCOVERY_BASELINE_COMPARISON_COLUMNS",
    "DISCOVERY_SCORE_COLUMNS",
    "EVENT_CANDLE_COVERAGE_COLUMNS",
    "GITHUB_IMPACT_COLUMNS",
    "DatasetManifest",
    "DirectionHint",
    "HorizonLabel",
    "MarketReactionLabel",
    "NewsEvent",
    "PUBLICATION_COHORT_AGGREGATION_COLUMNS",
    "SourceConfig",
    "SourceType",
    "SPLIT_NAMES",
    "build_xrpusdc_poc_event",
]
