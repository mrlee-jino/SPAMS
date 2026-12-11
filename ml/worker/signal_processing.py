"""ADC normalization and the configured fourth-order acoustic bandpass."""

import numpy as np
from scipy.signal import butter, sosfiltfilt

from .config import ADC_MIDPOINT, SAMPLE_RATE_HZ

BANDPASS_HZ = (200, 6000)


def normalize_adc(samples: np.ndarray) -> np.ndarray:
    values = np.asarray(samples, dtype=np.float64)
    if values.ndim != 1 or not np.isfinite(values).all() or np.any((values < 0) | (values > 4095)):
        raise ValueError("ADC samples must be a finite one-dimensional vector of 12-bit codes.")
    return (values - ADC_MIDPOINT) / ADC_MIDPOINT


def filter_acoustic_signal(normalized: np.ndarray, sample_rate_hz: int = SAMPLE_RATE_HZ) -> np.ndarray:
    if sample_rate_hz <= 2 * BANDPASS_HZ[1]:
        raise ValueError("Sample rate must exceed the 6 kHz Nyquist requirement.")
    values = np.asarray(normalized, dtype=np.float64)
    if values.ndim != 1 or len(values) < sample_rate_hz // 2 or not np.isfinite(values).all():
        raise ValueError("Filtering requires at least 0.5 s of finite waveform samples.")
    sos = butter(4, BANDPASS_HZ, btype="bandpass", fs=sample_rate_hz, output="sos")
    return sosfiltfilt(sos, values)


def process_adc(samples: np.ndarray) -> tuple[np.ndarray, float]:
    codes = np.asarray(samples)
    if codes.ndim != 1 or len(codes) == 0:
        raise ValueError("ADC input must contain at least one sample.")
    clip_fraction = float(np.count_nonzero((codes == 0) | (codes == 4095)) / len(codes))
    return filter_acoustic_signal(normalize_adc(codes)), clip_fraction
