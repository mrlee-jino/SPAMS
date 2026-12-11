"""Create deterministic, provenance-marked ADC waveform event bundles."""

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
import uuid

import numpy as np

from .config import (
    ADC_MAX, ADC_MIDPOINT, ADC_BITS, DEFAULT_GENERATED_DIR, SAMPLE_FORMAT,
    SAMPLE_RATE_HZ, SAMPLES_PER_WINDOW, WINDOWS_PER_NODE, WINDOW_SECONDS,
)

PATTERNS = ("quiet", "intermittent", "bouts", "sustained")
BASELINE_WINDOWS = 10
INTRODUCTION_WINDOWS = 10
EVENT_ORIGIN = datetime(2026, 12, 11, 0, 0, tzinfo=timezone.utc)


def _event_id(pattern_index: int, seed: int) -> str:
    event_id = f"adc-demo-v1-{pattern_index + 1:04d}"
    return event_id if seed == 20261211 else f"{event_id}-s{seed}"


def _activity_amplitude(pattern_index: int, window: int, rng: np.random.Generator) -> float:
    family = PATTERNS[pattern_index // 10]
    variation = rng.lognormal(0, 0.22)
    if window < BASELINE_WINDOWS:
        return 0.0
    phase_window = window - BASELINE_WINDOWS
    if family == "quiet":
        return (0.003 if rng.random() < 0.18 else 0.0) * variation
    if family == "intermittent":
        active = (phase_window + pattern_index % 3) % (5 + pattern_index % 4) < 2
        return (0.012 if active else 0.002) * variation
    if family == "bouts":
        active = (phase_window // (4 + pattern_index % 3)) % 2 == 0
        return (0.025 if active else 0.004) * variation
    return (0.05 + 0.01 * np.sin(phase_window / 7)) * variation


def _water_quality(rng: np.random.Generator) -> dict[str, dict[str, float]]:
    temperature = float(np.clip(rng.normal(28.7, 0.65), 25, 32))
    ph = float(np.clip(rng.normal(7.48, 0.2), 6.5, 8.5))
    tds = float(np.clip(rng.normal(184, 22), 90, 320))
    turbidity = float(np.clip(rng.lognormal(np.log(21), 0.3), 5, 85))
    result = {}
    for role, offsets in (("feeding", (0.08, 0.02, 1.5, 0.8)), ("reference", (0, 0, 0, 0))):
        result[role] = {
            "temperature_c": float(np.clip(rng.normal(temperature + offsets[0], 0.12), 25, 32)),
            "ph": float(np.clip(rng.normal(ph + offsets[1], 0.045), 6.5, 8.5)),
            "tds_ppm": float(np.clip(rng.normal(tds + offsets[2], 4), 90, 320)),
            "turbidity_ntu": float(np.clip(rng.normal(turbidity + offsets[3], 2.2), 5, 85)),
        }
    return result


def _window_samples(
    rng: np.random.Generator, role: str, pattern_index: int, window: int, disturbance: float
) -> np.ndarray:
    start = window * WINDOW_SECONDS
    time = start + np.arange(SAMPLES_PER_WINDOW, dtype=np.float64) / SAMPLE_RATE_HZ
    activity = _activity_amplitude(pattern_index, window, rng)
    reference_gain = 0.30
    scale = 1.0 if role == "feeding" else reference_gain
    carrier = (
        0.004 * np.sin(2 * np.pi * 315 * time)
        + 0.006 * np.sin(2 * np.pi * 740 * time + 0.31)
        + 0.008 * np.sin(2 * np.pi * 1520 * time + 0.73)
        + 0.007 * np.sin(2 * np.pi * 2875 * time + 1.17)
        + 0.004 * np.sin(2 * np.pi * 4300 * time + 1.91)
    )
    signal = scale * (carrier + activity * np.sin(2 * np.pi * (620 + pattern_index * 23) * time))
    signal += scale * disturbance * np.sin(2 * np.pi * 1850 * time + 0.2)
    if window >= BASELINE_WINDOWS and rng.random() < (0.10 + activity * 0.8):
        pulse_start = int(rng.integers(0, SAMPLES_PER_WINDOW - 400))
        pulse_width = int(rng.integers(80, 320))
        pulse_time = (np.arange(pulse_width) - pulse_width / 2) / SAMPLE_RATE_HZ
        pulse_frequency = float(rng.uniform(500, 4500))
        pulse = rng.uniform(0.03, 0.12) * np.sin(2 * np.pi * pulse_frequency * pulse_time)
        pulse *= np.exp(-0.5 * (pulse_time / max(pulse_width / SAMPLE_RATE_HZ / 5, 1e-4)) ** 2)
        signal[pulse_start:pulse_start + pulse_width] += scale * pulse
    noise = rng.normal(0, 0.009 if role == "feeding" else 0.011, SAMPLES_PER_WINDOW)
    adc = np.rint(ADC_MIDPOINT + 2048 * (signal + noise))
    if np.any((adc < 0) | (adc > ADC_MAX)):
        raise ValueError("Generated waveform exceeded the configured ADC range.")
    return adc.astype("<u2")


def generate_event(
    output_dir: Path = DEFAULT_GENERATED_DIR,
    *,
    pattern_index: int = 0,
    seed: int = 20261211,
) -> Path:
    if not 0 <= pattern_index < 40:
        raise ValueError("pattern_index must be in [0, 39].")
    rng = np.random.default_rng(np.random.SeedSequence([seed, pattern_index]))
    timestamp = EVENT_ORIGIN + timedelta(minutes=5 * pattern_index)
    event_id = _event_id(pattern_index, seed)
    event_uuid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"spams:{event_id}:{seed}"))
    event_dir = output_dir / event_id
    if event_dir.exists():
        raise FileExistsError(f"Refusing to overwrite generated event directory: {event_dir}")
    event_dir.mkdir(parents=True)
    disturbance = float(rng.uniform(0.0, 0.008))
    water = _water_quality(rng)
    context = {
        "feeding_minute_of_day": int(rng.integers(360, 1081)),
        "estimated_feed_g": float(np.clip(rng.lognormal(np.log(160), 0.35), 25, 450)),
        "days_after_stocking": int(rng.integers(25, 121)),
    }
    windows = []
    for role in ("feeding", "reference"):
        for index in range(WINDOWS_PER_NODE):
            samples = _window_samples(rng, role, pattern_index, index, disturbance)
            path = event_dir / f"{role}_window_{index:03d}.bin"
            samples.tofile(path)
            timestamp_offset_ms = int(rng.integers(-30, 31))
            window_start = timestamp + timedelta(seconds=index * WINDOW_SECONDS, milliseconds=timestamp_offset_ms)
            windows.append({
                "node_role": role,
                "window_index": index,
                "phase": "baseline" if index < BASELINE_WINDOWS else (
                    "introduction" if index < BASELINE_WINDOWS + INTRODUCTION_WINDOWS else "observation"
                ),
                "started_at": window_start.isoformat(),
                "sample_rate_hz": SAMPLE_RATE_HZ,
                "adc_resolution_bits": ADC_BITS,
                "sample_format": SAMPLE_FORMAT,
                "sample_count": len(samples),
                "storage_file": path.name,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "byte_length": path.stat().st_size,
            })
    manifest = {
        "event_uuid": event_uuid,
        "event_id": event_id,
        "started_at": timestamp.isoformat(),
        "data_provenance": "generated_demo",
        "generation_pattern": {
            "generator_version": "adc-waveform-v1",
            "family": PATTERNS[pattern_index // 10],
            "replicate": pattern_index % 10 + 1,
            "pattern_index": pattern_index,
            "seed": seed,
        },
        "sampling_rate_hz": SAMPLE_RATE_HZ,
        "adc_resolution_bits": ADC_BITS,
        "sample_format": SAMPLE_FORMAT,
        "window_seconds": WINDOW_SECONDS,
        "samples_per_window": SAMPLES_PER_WINDOW,
        "windows_per_node": WINDOWS_PER_NODE,
        "baseline_windows": BASELINE_WINDOWS,
        "introduction_windows": INTRODUCTION_WINDOWS,
        "post_introduction_windows": 30,
        "alignment_tolerance_ms": 100,
        "water_quality": water,
        "feeding_context": context,
        "windows": windows,
        "classification_label": None,
        "observer_label": None,
    }
    manifest_path = event_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return manifest_path


def generate_batch(
    output_dir: Path,
    start_pattern_index: int,
    count: int,
    seed: int,
    available_database_capacity_mb: float,
) -> list[Path]:
    if (
        type(start_pattern_index) is not int
        or type(count) is not int
        or count < 1
        or start_pattern_index < 0
        or start_pattern_index + count > 40
    ):
        raise ValueError("Batch must select one or more of the 40 configured patterns.")
    pattern_indices = range(start_pattern_index, start_pattern_index + count)
    missing = [
        index for index in pattern_indices
        if not (output_dir / _event_id(index, seed)).exists()
    ]
    estimated_bytes = len(missing) * 2 * WINDOWS_PER_NODE * SAMPLES_PER_WINDOW * 2
    required_mb = estimated_bytes / 1_000_000
    if (
        not math.isfinite(available_database_capacity_mb)
        or available_database_capacity_mb < required_mb
    ):
        raise ValueError(
            f"Insufficient verified database capacity: batch needs at least {required_mb:.1f} MB."
        )
    paths = []
    for index in pattern_indices:
        event_dir = output_dir / _event_id(index, seed)
        if event_dir.exists():
            manifest_path = event_dir / "manifest.json"
            if not manifest_path.is_file():
                raise FileExistsError(f"Incomplete output directory exists: {event_dir}")
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if (
                manifest.get("event_id") != _event_id(index, seed)
                or manifest.get("generation_pattern", {}).get("pattern_index") != index
                or manifest.get("generation_pattern", {}).get("seed") != seed
            ):
                raise ValueError(f"Existing generated event provenance does not match pattern {index}.")
            paths.append(manifest_path)
        else:
            paths.append(generate_event(output_dir, pattern_index=index, seed=seed))
    return paths


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_GENERATED_DIR)
    parser.add_argument("--pattern-index", type=int, default=0)
    parser.add_argument("--seed", type=int, default=20261211)
    args = parser.parse_args()
    print(generate_event(args.output_dir, pattern_index=args.pattern_index, seed=args.seed))


if __name__ == "__main__":
    main()
