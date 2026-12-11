"""Interfaces for aligning two zones and forming one feature vector per event."""

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Protocol, TypedDict

from .acoustic_features import AcousticWindow


class WaterQuality(TypedDict):
    temperature_c: float
    ph: float
    tds_ppm: float
    turbidity_ntu: float


class FeedingContext(TypedDict):
    feeding_time: datetime
    estimated_feed_g: float
    days_after_stocking: int


class EventFeatureBuilder(Protocol):
    def build(
        self,
        feeding_windows: Sequence[AcousticWindow],
        reference_windows: Sequence[AcousticWindow],
        feeding_water: WaterQuality,
        reference_water: WaterQuality,
        context: FeedingContext,
    ) -> Mapping[str, float]:
        """Match windows within the configured tolerance and summarize both zones.

        Use one event ID across both nodes. Compute documented feeding-minus-
        reference differences, encode context using the agreed schema, and
        reject insufficient or invalid coverage without zero filling.
        """
        ...
