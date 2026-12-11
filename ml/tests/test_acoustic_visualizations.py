from datetime import datetime, timezone
import json

import numpy as np
import pytest

from ml.worker.config import SAMPLE_RATE_HZ, SAMPLES_PER_WINDOW
from ml.worker.visualizations import summarize_spectrum, summarize_window, waveform_envelope
from ml.worker.waveform_loader import WaveformWindow, decode_adc_samples


def test_waveform_envelope_preserves_transients_on_each_side_of_bucket_boundary():
    signal = np.zeros(SAMPLES_PER_WINDOW)
    signal[319] = 0.91
    signal[320] = -0.87
    envelope = waveform_envelope(signal)
    assert len(envelope) == 250
    assert envelope[:3] == [[0.0, 0.91], [-0.87, 0.0], [0.0, 0.0]]


def test_fft_preserves_peak_bins_and_single_sided_magnitude():
    time = np.arange(SAMPLES_PER_WINDOW) / SAMPLE_RATE_HZ
    signal = 0.25 * np.sin(2 * np.pi * 1000.4 * time) + 0.08 * np.sin(2 * np.pi * 2718.2 * time)
    spectrum, metrics = summarize_spectrum(signal, SAMPLE_RATE_HZ)
    assert spectrum["resolution_hz"] == 0.2
    assert spectrum["nyquist_hz"] == 8_000
    assert len(spectrum["points"]) <= 321
    assert metrics["dominant_hz"] == pytest.approx(1000.4)
    assert spectrum["peaks"][:2] == [[1000.4, 0.25], [2718.2, 0.08]]
    assert spectrum["peaks"][0] in spectrum["points"]
    assert 0 <= metrics["spectral_entropy"] <= 1


def test_window_summary_uses_matched_adc_and_filtered_waveforms_and_actual_metrics():
    time = np.arange(SAMPLES_PER_WINDOW) / SAMPLE_RATE_HZ
    signal = 0.2 * np.sin(2 * np.pi * 1200 * time) + 0.2 * np.sin(2 * np.pi * 7000 * time)
    payload = np.rint(2048 + 2048 * signal).astype("<u2").tobytes()
    window = WaveformWindow("reference", 10, "introduction", datetime.now(timezone.utc), decode_adc_samples(payload))
    summary = summarize_window("event-id", 2, window)
    assert (summary["node_number"], summary["window_index"], summary["phase"]) == (2, 10, "feeding")
    assert summary["metrics"]["duration_seconds"] == 5
    assert summary["metrics"]["sample_count"] == 80_000
    assert summary["metrics"]["clipped_sample_fraction"] == 0
    assert summary["metrics"]["raw_rms"] == pytest.approx(0.2, abs=0.002)
    assert summary["metrics"]["filtered_rms"] == pytest.approx(0.2 / np.sqrt(2), abs=0.002)
    assert summary["metrics"]["dominant_hz"] == pytest.approx(1200)
    assert summary["raw_envelope"] != summary["filtered_envelope"]
    json.dumps(summary, allow_nan=False)


def test_constant_fft_leaves_frequency_descriptors_unavailable():
    spectrum, metrics = summarize_spectrum(np.ones(SAMPLES_PER_WINDOW), SAMPLE_RATE_HZ)
    assert spectrum["peaks"] == []
    assert all(value is None for value in metrics.values())
