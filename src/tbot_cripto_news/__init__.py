"""Core contracts for the crypto news research pipeline."""

from .btengine_adapter import BtengineBacktestPlan
from .datasets import DATASET_COLUMNS, SPLIT_NAMES
from .events import DirectionHint, NewsEvent, SourceType
from .labels import HorizonLabel, MarketReactionLabel
from .manifest import DatasetManifest
from .poc import build_xrpusdc_poc_event
from .sources import SourceConfig

__all__ = [
    "BtengineBacktestPlan",
    "DATASET_COLUMNS",
    "DatasetManifest",
    "DirectionHint",
    "HorizonLabel",
    "MarketReactionLabel",
    "NewsEvent",
    "SourceConfig",
    "SourceType",
    "SPLIT_NAMES",
    "build_xrpusdc_poc_event",
]
