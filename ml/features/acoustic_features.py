"""Contracts for future processing of recorded waveforms."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from numpy.typing import NDArray
import numpy as np


@dataclass(frozen=True)
class AcousticWindow:
    event_id: str
    node_slot: int
    started_at: datetime
    sample_rate_hz: int
    samples: NDArray[np.floating]


FEATURE_FAMILIES = (
    "rms_energy", "zero_crossing_rate", "spectral_centroid", "spectral_bandwidth",
    "spectral_rolloff", "dominant_frequency", "spectral_entropy", "mfcc",
    "acoustic_event_count", "signal_to_noise_ratio",
)


class AcousticFeatureExtractor(Protocol):
    def extract(self, window: AcousticWindow) -> Mapping[str, float]:
        """Extract features from a screened waveform using the configured study settings.

        Implementations must document MFCC encoding, filtering, detection
        thresholds and the noise baseline. Scalar piezo ADC readings do not
        meet the waveform input contract.
        """
        ...
