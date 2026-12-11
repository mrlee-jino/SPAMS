import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

from ml.worker.acoustic_features import summarize_power, spectrum_25hz
from ml.worker.config import load_model_contract
from ml.worker.event_fusion import build_event_features
from ml.worker.model_runner import load_model, predict_features
from ml.worker.result_publisher import publish_local_result, upsert_supabase_result
from ml.worker.signal_processing import filter_acoustic_signal, normalize_adc
from ml.worker.supabase_client import (
    _decode_bytea, _execute, create_supabase_client, upload_generated_event,
)
from ml.worker.waveform_generator import generate_batch, _window_samples
from ml.worker.waveform_loader import (
    IncompleteWaveformError,
    LoadedEvent,
    WaveformWindow,
    decode_adc_samples,
    load_local_event,
    validate_paired_windows,
)

START = datetime(2026, 12, 11, tzinfo=timezone.utc)


def test_binary_decode_is_little_endian_and_checks_sample_count_and_adc_range():
    decoded = decode_adc_samples(bytes.fromhex("0008ff0f"), 2)
    assert decoded.tolist() == [2048, 4095]
    assert _decode_bytea("\\x0008ff0f") == bytes.fromhex("0008ff0f")
    with pytest.raises(IncompleteWaveformError, match="bytes"):
        decode_adc_samples(b"\x00", 1)
    with pytest.raises(IncompleteWaveformError, match="bytea"):
        _decode_bytea("not-bytea")
    with pytest.raises(IncompleteWaveformError, match="12-bit"):
        decode_adc_samples(bytes.fromhex("00000010"), 2)


def test_adc_midpoint_normalization_and_bandpass():
    assert normalize_adc(np.array([0, 2048, 4095])).tolist() == pytest.approx(
        [-1, 0, 2047 / 2048]
    )
    time = np.arange(16_000) / 16_000
    tone = np.sin(2 * np.pi * 1000 * time) + np.sin(2 * np.pi * 7000 * time)
    filtered = filter_acoustic_signal(tone)
    assert np.std(filtered[1000:-1000]) == pytest.approx(1 / np.sqrt(2), rel=0.04)


def test_known_frequency_features_follow_v2_frequency_and_mel_definitions():
    time = np.arange(80_000) / 16_000
    power = spectrum_25hz(np.sin(2 * np.pi * 1000 * time))
    result = summarize_power(power, 0.1, 12)
    assert result["dominant_hz"] == 1000
    assert result["centroid_hz"] == pytest.approx(1000, abs=1)
    assert result["zcr"] == pytest.approx(0.125, abs=0.003)
    assert result["detected_events_per_min"] == 12
    assert all(np.isfinite(value) for value in result.values())


def test_paired_window_alignment_rejects_missing_and_out_of_tolerance_windows():
    feeding = tuple(
        WaveformWindow("feeding", i, "baseline", START + timedelta(seconds=i * 5), np.array([]))
        for i in range(50)
    )
    reference = tuple(
        WaveformWindow("reference", i, "baseline", START + timedelta(seconds=i * 5), np.array([]))
        for i in range(50)
    )
    validate_paired_windows(START, {"feeding": feeding, "reference": reference})
    late = list(reference)
    late[7] = WaveformWindow(
        "reference", 7, "baseline", late[7].started_at + timedelta(milliseconds=101), np.array([])
    )
    with pytest.raises(IncompleteWaveformError, match="grid|alignment"):
        validate_paired_windows(START, {"feeding": feeding, "reference": tuple(late)})
    with pytest.raises(IncompleteWaveformError, match="50 complete"):
        validate_paired_windows(START, {"feeding": feeding[:-1], "reference": reference})


def test_local_event_loader_rejects_missing_windows_and_bad_sample_counts(tmp_path):
    manifest = {
        "data_provenance": "generated_demo",
        "sampling_rate_hz": 16_000,
        "adc_resolution_bits": 12,
        "sample_format": "uint16_le",
        "windows_per_node": 50,
        "windows": [],
    }
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(IncompleteWaveformError, match="100 waveform"):
        load_local_event(tmp_path)
    manifest["windows"] = [{
        "node_role": "feeding", "window_index": 0, "sample_count": 79_999,
        "sample_rate_hz": 16_000, "adc_resolution_bits": 12, "sample_format": "uint16_le",
    }] * 100
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(IncompleteWaveformError, match="sample metadata"):
        load_local_event(tmp_path)


def test_ordered_42_feature_schema_and_model_scores_use_estimator_class_order():
    features, metadata, _ = load_model_contract()
    assert len(features) == 42
    pipeline, loaded_metadata, _ = load_model()
    assert loaded_metadata == metadata
    inputs = {name: 0.0 for name in features}
    result = predict_features(pipeline, metadata, inputs)
    raw_scores = pipeline.predict_proba([[inputs[name] for name in features]])[0]
    expected = dict(zip(pipeline.classes_, raw_scores, strict=True))
    assert list(result["class_scores"]) == metadata["class_labels"]
    assert result["class_scores"] == pytest.approx(
        {label: expected[label] for label in metadata["class_labels"]}
    )
    assert sum(result["class_scores"].values()) == pytest.approx(1)
    assert result["score_kind"].startswith("uncalibrated")
    assert result["deployment_status"] == "experimental-generated-demo"


def test_event_fusion_projects_only_the_exact_frozen_feature_schema(monkeypatch):
    import ml.worker.event_fusion as fusion

    acoustic = {
        "rms": 0.1, "zcr": 0.2, "centroid_hz": 1000, "bandwidth_hz": 300,
        "rolloff85_hz": 3000, "dominant_hz": 1000, "spectral_entropy": 0.6,
        "mfcc_1": 1, "mfcc_2": 2, "mfcc_3": 3, "mfcc_4": 4,
        "detected_events_per_min": 12, "baseline_contrast_db": 3,
    }
    monkeypatch.setattr(fusion, "extract_node_features", lambda _: (acoustic, {"clipped_sample_fraction": 0}))
    manifest = {
        "data_provenance": "generated_demo",
        "water_quality": {
            role: {"temperature_c": 28, "ph": 7.5, "tds_ppm": 180, "turbidity_ntu": 20}
            for role in ("feeding", "reference")
        },
        "feeding_context": {
            "feeding_minute_of_day": 600, "estimated_feed_g": 80, "days_after_stocking": 60,
        },
    }
    event = LoadedEvent(manifest, {"feeding": (), "reference": ()})
    features, _ = build_event_features(event)
    expected, _, _ = load_model_contract()
    assert list(features) == expected
    assert features["delta_rms"] == features["delta_centroid_hz"] == 0


def test_local_result_write_and_supabase_upsert_are_idempotent(tmp_path):
    result = {"event_id": "demo-1", "model_version": "frozen-v2", "class_scores": {}}
    first = publish_local_result(tmp_path, result)
    second = publish_local_result(tmp_path, result)
    assert first == second
    assert json.loads(first.read_text(encoding="utf-8")) == result

    class Query:
        def __init__(self):
            self.value = None
            self.conflict = None

        def upsert(self, value, on_conflict):
            self.value, self.conflict = value, on_conflict
            return self

        def execute(self):
            return type("Response", (), {"data": [], "error": None})()

    query = Query()
    class Client:
        def table(self, name):
            assert name == "acoustic_processing_results"
            return query

    upsert_supabase_result(Client(), result)
    upsert_supabase_result(Client(), result)
    assert query.conflict == "acquisition_event_id,model_version"


def test_supabase_client_rejects_website_url_and_html_api_responses(monkeypatch):
    monkeypatch.setenv("NEXT_PUBLIC_SUPABASE_URL", "https://supabase.com")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "not-a-real-secret")
    with pytest.raises(RuntimeError, match="project API URL"):
        create_supabase_client()

    class HtmlQuery:
        def execute(self):
            return type("Response", (), {"data": "<!DOCTYPE html><html></html>"})()

    with pytest.raises(RuntimeError, match="HTML page"):
        _execute(HtmlQuery())


def test_generated_upload_uses_existing_bytea_schema_and_idempotent_metadata(tmp_path):
    payload = np.full(80_000, 2048, dtype="<u2").tobytes()
    file_path = tmp_path / "window.bin"
    file_path.write_bytes(payload)
    digest = hashlib.sha256(payload).hexdigest()
    rows = []
    for role in ("feeding", "reference"):
        for index in range(50):
            rows.append({
                "node_role": role, "window_index": index,
                "phase": "baseline" if index < 10 else "observation",
                "started_at": (START + timedelta(seconds=5 * index)).isoformat(),
                "sample_rate_hz": 16_000, "adc_resolution_bits": 12,
                "sample_format": "uint16_le", "sample_count": 80_000,
                "storage_file": file_path.name, "byte_length": len(payload), "sha256": digest,
            })
    manifest = {
        "event_uuid": "00000000-0000-4000-8000-000000000001",
        "event_id": "demo-upload",
        "started_at": START.isoformat(),
        "sampling_rate_hz": 16_000, "window_seconds": 5, "windows_per_node": 50,
        "samples_per_window": 80_000, "adc_resolution_bits": 12, "sample_format": "uint16_le",
        "data_provenance": "generated_demo", "generation_pattern": {},
        "baseline_windows": 10, "introduction_windows": 10, "post_introduction_windows": 30,
        "water_quality": {
            role: {
                "temperature_c": 28.0, "ph": 7.5, "tds_ppm": 180.0, "turbidity_ntu": 20.0,
            }
            for role in ("feeding", "reference")
        },
        "feeding_context": {
            "feeding_minute_of_day": 600, "estimated_feed_g": 80.0, "days_after_stocking": 60,
        },
        "windows": rows,
    }
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    class Table:
        def __init__(self, client, name):
            self.client, self.name = client, name
            self.data = None
            self.filters = {}

        def upsert(self, data, on_conflict):
            self.data = data
            self.client.operations.append((self.name, data, on_conflict))
            return self

        def select(self, *_):
            return self

        def limit(self, *_):
            return self

        def insert(self, data):
            self.data = data
            self.client.operations.append((self.name, data, None))
            return self

        def update(self, data):
            self.data = data
            self.client.operations.append((self.name, data, None))
            return self

        def eq(self, *_):
            self.filters[_[0]] = _[1]
            return self

        def execute(self):
            return type("Response", (), {"data": [], "error": None})()

    class Client:
        def __init__(self):
            self.operations = []

        def table(self, name):
            return Table(self, name)

    client = Client()
    event_uuid = upload_generated_event(client, tmp_path)
    assert event_uuid == manifest["event_uuid"]
    window_batches = [op[1] for op in client.operations if op[0] == "adc_waveform_windows"]
    uploaded_rows = [row for batch in window_batches for row in batch]
    assert len(uploaded_rows) == 100
    assert all(len(batch) <= 5 for batch in window_batches)
    assert uploaded_rows[0]["event_id"] == event_uuid
    assert uploaded_rows[0]["node_number"] == 1
    assert uploaded_rows[0]["adc_samples"].startswith("\\x")
    assert uploaded_rows[0]["phase"] == "baseline"
    event_updates = [op[1] for op in client.operations if op[0] == "acquisition_events"]
    assert event_updates[-1]["upload_status"] == "complete"
    assert event_updates[-1]["processing_status"] == "pending"


def test_generator_checks_capacity_before_batch_creation(tmp_path):
    with pytest.raises(ValueError, match="needs at least"):
        generate_batch(tmp_path, 1, 39, 20261211, 10)
    assert not list(tmp_path.iterdir())
    samples = _window_samples(np.random.default_rng(42), "feeding", 23, 12, 0)
    assert samples.dtype == np.dtype("<u2")
    assert int(samples.min()) >= 0 and int(samples.max()) <= 4095
