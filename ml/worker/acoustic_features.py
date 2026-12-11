"""Extract event-level acoustic features using the frozen V2 definitions."""

from collections.abc import Sequence

import numpy as np
from scipy.ndimage import uniform_filter1d
from scipy.signal import find_peaks, periodogram

from ml.generate_synthetic_data import DCT, FILTER_BANK, FREQUENCIES, LAG_ONE

from .config import BASELINE_WINDOWS, SAMPLE_RATE_HZ, SAMPLES_PER_WINDOW
from .signal_processing import process_adc
from .waveform_loader import WaveformWindow

FEATURE_MAPPING_STATUS = (
    "Experimental extraction. Spectral descriptors follow the V2 synthetic generator's "
    "25 Hz power-grid and mel/DCT definitions; transient counts use a waveform detector "
    "(baseline envelope median + 6 MAD, 3-MAD prominence, 1 s peak separation) because "
    "the synthetic generator did not specify a waveform detector."
)


def spectrum_25hz(signal: np.ndarray) -> np.ndarray:
    frequencies, power_density = periodogram(
        signal, fs=SAMPLE_RATE_HZ, window="hann", detrend="constant", scaling="density"
    )
    step = frequencies[1] - frequencies[0]
    bins = []
    for center in FREQUENCIES:
        selected = (frequencies >= center - 12.5) & (frequencies < center + 12.5)
        bins.append(float(power_density[selected].sum() * step))
    return np.asarray(bins, dtype=np.float64)


def summarize_power(power: np.ndarray, baseline_power: float, detections_per_min: float) -> dict[str, float]:
    total = float(power.sum())
    if not np.isfinite(power).all() or total <= 0 or baseline_power <= 0:
        raise ValueError("Acoustic power and baseline power must be positive finite values.")
    normalized = power / total
    centroid = float(normalized @ FREQUENCIES)
    mfcc = DCT @ np.log(np.maximum(FILTER_BANK @ power, 1e-15))
    return {
        "rms": float(np.sqrt(total)),
        "zcr": float(np.arccos(np.clip(normalized @ LAG_ONE, -1, 1)) / np.pi),
        "centroid_hz": centroid,
        "bandwidth_hz": float(np.sqrt(normalized @ (FREQUENCIES - centroid) ** 2)),
        "rolloff85_hz": float(FREQUENCIES[min(np.searchsorted(np.cumsum(normalized), 0.85), len(FREQUENCIES) - 1)]),
        "dominant_hz": float(FREQUENCIES[int(np.argmax(power))]),
        "spectral_entropy": float(-np.sum(normalized * np.log(np.maximum(normalized, 1e-15))) / np.log(len(FREQUENCIES))),
        **{f"mfcc_{index}": float(value) for index, value in enumerate(mfcc, 1)},
        "detected_events_per_min": float(detections_per_min),
        "baseline_contrast_db": float(10 * np.log10(total / baseline_power)),
    }


def _count_transients(filtered: np.ndarray, threshold: float, robust_scale: float) -> int:
    envelope = uniform_filter1d(np.abs(filtered), size=max(1, SAMPLE_RATE_HZ // 100))
    peaks, _ = find_peaks(
        envelope,
        height=threshold,
        prominence=max(robust_scale * 3, 1e-6),
        distance=SAMPLE_RATE_HZ,
    )
    return int(len(peaks))


def extract_node_features(windows: Sequence[WaveformWindow]) -> tuple[dict[str, float], dict]:
    if len(windows) != 50 or [window.window_index for window in windows] != list(range(50)):
        raise ValueError("Each node must have all 50 time-ordered windows.")
    processed = []
    clip_fractions = []
    for window in windows:
        if len(window.samples) != SAMPLES_PER_WINDOW:
            raise ValueError("Waveform sample count differs from the configured five-second window.")
        signal, clipped = process_adc(window.samples)
        processed.append((signal, spectrum_25hz(signal)))
        clip_fractions.append(clipped)
    baseline_spectra = np.stack([spectrum for _, spectrum in processed[:BASELINE_WINDOWS]])
    analysis_spectra = np.stack([spectrum for _, spectrum in processed[BASELINE_WINDOWS:]])
    baseline_power_vector = baseline_spectra.mean(axis=0)
    analysis_power_vector = analysis_spectra.mean(axis=0)
    baseline_power = float(baseline_power_vector.sum())
    baseline_envelopes = np.concatenate([
        uniform_filter1d(np.abs(signal), size=SAMPLE_RATE_HZ // 100)
        for signal, _ in processed[:BASELINE_WINDOWS]
    ])
    median = float(np.median(baseline_envelopes))
    robust_scale = float(1.4826 * np.median(np.abs(baseline_envelopes - median)))
    threshold = median + max(6 * robust_scale, 0.001)
    transient_count = sum(
        _count_transients(signal, threshold, robust_scale)
        for signal, _ in processed[BASELINE_WINDOWS:]
    )
    analysis_seconds = len(analysis_spectra) * 5
    features = summarize_power(
        analysis_power_vector, baseline_power, transient_count * 60 / analysis_seconds
    )
    diagnostics = {
        "baseline_power": baseline_power,
        "baseline_transient_threshold": threshold,
        "analysis_transient_count": transient_count,
        "clipped_sample_fraction": float(max(clip_fractions)),
        "window_count": len(windows),
        "feature_mapping_status": FEATURE_MAPPING_STATUS,
    }
    return features, diagnostics
