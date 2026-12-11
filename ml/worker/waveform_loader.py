"""Load and validate complete paired uint16 little-endian event recordings."""

from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
from pathlib import Path

import numpy as np

from .config import (
    ADC_BITS, ADC_MAX, SAMPLE_FORMAT, SAMPLE_RATE_HZ, SAMPLES_PER_WINDOW,
    WINDOWS_PER_NODE, WINDOW_SECONDS,
)


class IncompleteWaveformError(ValueError):
    """Raised when an event cannot be safely reconstructed as a complete pair."""


@dataclass(frozen=True)
class WaveformWindow:
    node_role: str
    window_index: int
    phase: str
    started_at: datetime
    samples: np.ndarray


@dataclass(frozen=True)
class LoadedEvent:
    manifest: dict
    windows: dict[str, tuple[WaveformWindow, ...]]


def decode_adc_samples(payload: bytes, sample_count: int = SAMPLES_PER_WINDOW) -> np.ndarray:
    if len(payload) != sample_count * 2:
        raise IncompleteWaveformError(
            f"ADC payload has {len(payload)} bytes; expected {sample_count * 2}."
        )
    values = np.frombuffer(payload, dtype="<u2")
    if len(values) != sample_count or np.any(values > ADC_MAX):
        raise IncompleteWaveformError("ADC sample count or 12-bit code range is invalid.")
    return values.astype(np.float64, copy=True)


def validate_paired_windows(
    origin: datetime, windows: dict[str, tuple[WaveformWindow, ...]], tolerance_ms: int = 100
) -> None:
    if origin.utcoffset() is None:
        raise IncompleteWaveformError("Event and window timestamps must include a timezone.")
    if any(len(windows.get(role, ())) != WINDOWS_PER_NODE for role in ("feeding", "reference")):
        raise IncompleteWaveformError("Both nodes require 50 complete waveform windows.")
    tolerance = tolerance_ms / 1000
    for index, (feeding, reference) in enumerate(
        zip(windows["feeding"], windows["reference"], strict=True)
    ):
        expected_at = origin.timestamp() + index * WINDOW_SECONDS
        if abs(feeding.started_at.timestamp() - expected_at) > tolerance:
            raise IncompleteWaveformError(f"Feeding window {index} is outside event-grid tolerance.")
        if abs(reference.started_at.timestamp() - expected_at) > tolerance:
            raise IncompleteWaveformError(f"Reference window {index} is outside event-grid tolerance.")
        if abs((feeding.started_at - reference.started_at).total_seconds()) > tolerance:
            raise IncompleteWaveformError(f"Paired window {index} exceeds node alignment tolerance.")


def load_local_event(event_dir: Path) -> LoadedEvent:
    manifest = json.loads((event_dir / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("data_provenance") != "generated_demo":
        raise ValueError("This worker run mode is restricted to generated-demo event bundles.")
    if (manifest.get("sampling_rate_hz"), manifest.get("adc_resolution_bits"),
        manifest.get("sample_format"), manifest.get("windows_per_node")) != (
            SAMPLE_RATE_HZ, ADC_BITS, SAMPLE_FORMAT, WINDOWS_PER_NODE
        ):
        raise IncompleteWaveformError("Recording acquisition parameters do not match the worker contract.")
    rows = manifest.get("windows")
    if not isinstance(rows, list) or len(rows) != 2 * WINDOWS_PER_NODE:
        raise IncompleteWaveformError("Expected 100 waveform window manifests.")
    by_role: dict[str, dict[int, WaveformWindow]] = {"feeding": {}, "reference": {}}
    for row in rows:
        role = row.get("node_role")
        index = row.get("window_index")
        if role not in by_role or type(index) is not int or index in by_role[role]:
            raise IncompleteWaveformError("Unknown node role or duplicate waveform window.")
        if (row.get("sample_count"), row.get("sample_rate_hz"), row.get("adc_resolution_bits"),
            row.get("sample_format")) != (SAMPLES_PER_WINDOW, SAMPLE_RATE_HZ, ADC_BITS, SAMPLE_FORMAT):
            raise IncompleteWaveformError(f"Invalid waveform sample metadata for {role} window {index}.")
        filename = row.get("storage_file")
        if not isinstance(filename, str) or Path(filename).name != filename:
            raise IncompleteWaveformError("Waveform manifest contains an invalid local filename.")
        path = event_dir / filename
        payload = path.read_bytes()
        if len(payload) != row.get("byte_length") or hashlib.sha256(payload).hexdigest() != row.get("sha256"):
            raise IncompleteWaveformError(f"Waveform checksum/length mismatch for {path.name}.")
        samples = decode_adc_samples(payload, SAMPLES_PER_WINDOW)
        by_role[role][index] = WaveformWindow(
            role, index, row["phase"], datetime.fromisoformat(row["started_at"]), samples
        )
    expected = set(range(WINDOWS_PER_NODE))
    if any(set(indexed) != expected for indexed in by_role.values()):
        raise IncompleteWaveformError("One or both nodes have missing waveform windows.")
    ordered = {role: tuple(indexed[i] for i in range(WINDOWS_PER_NODE))
               for role, indexed in by_role.items()}
    origin = datetime.fromisoformat(manifest["started_at"])
    validate_paired_windows(origin, ordered, manifest["alignment_tolerance_ms"])
    return LoadedEvent(manifest, ordered)
