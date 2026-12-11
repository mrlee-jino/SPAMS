"""Summarize validated ADC windows for the acoustic dashboard."""

from datetime import timezone
from itertools import islice

import numpy as np
from scipy.signal import find_peaks, windows

from .config import ADC_BITS, SAMPLE_RATE_HZ, WINDOW_SECONDS, WINDOWS_PER_NODE
from .signal_processing import BANDPASS_HZ, normalize_adc, process_adc
from .supabase_client import _execute, fetch_cloud_event
from .waveform_loader import IncompleteWaveformError, LoadedEvent, WaveformWindow

SCHEMA_VERSION = 1
TABLE = "acoustic_window_visualizations"
ENVELOPE_BINS = 250
SPECTRUM_BUCKET_HZ = 25
DB_PHASES = {"baseline": "baseline", "introduction": "feeding", "observation": "observation"}


def waveform_envelope(signal: np.ndarray) -> list[list[float]]:
    # The fixed recording contract yields 320 samples per 20 ms bucket.
    buckets = signal.reshape(ENVELOPE_BINS, -1)
    limits = np.column_stack((buckets.min(axis=1), buckets.max(axis=1)))
    return limits.round(7).tolist()


def summarize_spectrum(signal: np.ndarray, sample_rate_hz: int) -> tuple[dict, dict]:
    count = len(signal)
    taper = windows.hann(count, sym=False)
    transform = np.fft.rfft((signal - np.mean(signal)) * taper)
    frequency = np.fft.rfftfreq(count, 1 / sample_rate_hz)
    magnitude = np.abs(transform) / taper.sum()
    interior_bins = slice(1, None if count % 2 else -1)
    magnitude[interior_bins] *= 2
    power = np.abs(transform) ** 2
    power[interior_bins] *= 2
    total_power = float(power.sum())

    # Preserve the exact full-resolution bin of the largest magnitude in each bucket.
    starts = np.searchsorted(frequency, np.arange(0, frequency[-1] + 1, SPECTRUM_BUCKET_HZ))
    winners = [
        start + np.argmax(magnitude[start:end])
        for start, end in zip(starts, [*starts[1:], len(frequency)], strict=True)
        if start < end
    ]

    def point(index):
        return [round(float(frequency[index]), 6), round(float(magnitude[index]), 8)]

    dominant = None
    centroid = None
    bandwidth = None
    entropy = None
    peaks = []
    if total_power > 0:
        dominant_index = int(np.argmax(magnitude))
        dominant = float(frequency[dominant_index])
        peak_indices, _ = find_peaks(magnitude, prominence=0.02 * magnitude[dominant_index])
        top_indices = sorted(set(peak_indices) | {dominant_index}, key=lambda i: (-magnitude[i], i))[:5]
        peaks = [point(index) for index in top_indices]
        weights = power / total_power
        centroid = float(np.sum(weights * frequency))
        bandwidth = float(np.sqrt(np.sum(weights * (frequency - centroid) ** 2)))
        positive = weights[weights > 0]
        entropy = float(-np.sum(positive * np.log(positive)) / np.log(len(weights)))

    return {
        "points": [point(index) for index in winners],
        "peaks": peaks,
        "resolution_hz": sample_rate_hz / count,
        "bucket_hz": SPECTRUM_BUCKET_HZ,
        "nyquist_hz": sample_rate_hz / 2,
        "bandpass_hz": list(BANDPASS_HZ),
    }, {
        "dominant_hz": dominant,
        "centroid_hz": centroid,
        "bandwidth_hz": bandwidth,
        "spectral_entropy": entropy,
    }


def summarize_window(event_id: str, node: int, window: WaveformWindow) -> dict:
    raw = normalize_adc(window.samples)
    filtered, clipped = process_adc(window.samples)
    spectrum, spectral_metrics = summarize_spectrum(filtered, SAMPLE_RATE_HZ)
    return {
        "event_id": event_id,
        "node_number": node,
        "window_index": window.window_index,
        "phase": DB_PHASES[window.phase],
        "sample_rate_hz": SAMPLE_RATE_HZ,
        "raw_envelope": waveform_envelope(raw),
        "filtered_envelope": waveform_envelope(filtered),
        "spectrum": spectrum,
        "metrics": {
            "sampled_at": window.started_at.astimezone(timezone.utc).isoformat(),
            "adc_resolution_bits": ADC_BITS,
            "sample_count": len(raw),
            "duration_seconds": len(raw) / SAMPLE_RATE_HZ,
            "raw_rms": float(np.sqrt(np.mean(raw ** 2))),
            "filtered_rms": float(np.sqrt(np.mean(filtered ** 2))),
            "clipped_sample_fraction": clipped,
            **spectral_metrics,
        },
        "schema_version": SCHEMA_VERSION,
    }


def validate_recording_phases(row: dict, event: LoadedEvent) -> None:
    durations = [row["baseline_seconds"], row["feeding_seconds"], row["observation_seconds"]]
    if any(type(value) is not int or value <= 0 or value % WINDOW_SECONDS for value in durations):
        raise IncompleteWaveformError("Recording phase durations are not aligned to five-second windows.")
    expected_phases = [
        phase for phase, duration in zip(DB_PHASES, durations, strict=True)
        for _ in range(duration // WINDOW_SECONDS)
    ]
    if len(expected_phases) != WINDOWS_PER_NODE or any(
        [window.phase for window in node] != expected_phases for node in event.windows.values()
    ):
        raise IncompleteWaveformError("Recording window phases do not match acquisition metadata.")


def publish_missing_visualizations(client, event_id: str, load_cloud_event) -> int:
    existing = _execute(client.table(TABLE).select("node_number,window_index")
                        .eq("event_id", event_id).eq("schema_version", SCHEMA_VERSION))
    keys = {(row["node_number"], row["window_index"]) for row in existing}
    expected = {(node, index) for node in (1, 2) for index in range(WINDOWS_PER_NODE)}
    if expected <= keys:
        return 0

    payload = fetch_cloud_event(client, event_id)
    event = load_cloud_event(payload)
    validate_recording_phases(payload["event"], event)
    rows = (
        summarize_window(event_id, node, window)
        for node, role in ((1, "feeding"), (2, "reference"))
        for window in event.windows[role]
        if (node, window.window_index) not in keys
    )
    while batch := list(islice(rows, 10)):
        _execute(client.table(TABLE).upsert(
            batch, on_conflict="event_id,node_number,window_index", returning="minimal"
        ))
    return len(expected - keys)
