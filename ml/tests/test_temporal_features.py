from dataclasses import replace
from datetime import datetime, timedelta, timezone

from jsonschema import Draft202012Validator, FormatChecker
import pytest

from ml.features.temporal_features import (
    ActivityRule, Baseline, EventGrid, FEATURE_NAMES, WindowSummary, aggregate_node,
    detect_activity, fuse_event, select_model_features,
)
from ml.validate_dataset import CONFIG, load_json, ordered_vector, validate_schema

START = datetime(2026, 12, 11, tzinfo=timezone.utc)
BASELINE = Baseline("simulated", 1, 0, 0, 0)


def grid(count):
    return EventGrid.from_config("sample", START, count * 5, load_json(CONFIG)["acoustic"])


def window(index, rms=1, count=0, *, node="feeding", jitter_ms=0, bursts=None):
    return WindowSummary("sample", node, START + timedelta(seconds=5 * index, milliseconds=jitter_ms),
                         5, rms, count, burst_intervals_s=bursts)


def test_no_detected_activity_and_annotated_zero_bursts():
    features = aggregate_node(grid(2), [window(0, bursts=[]), window(1, bursts=[])], "feeding", BASELINE)
    assert features["active_window_ratio"] == features["longest_active_run_s"] == 0
    assert features["burst_count"] == 0
    assert features["activity_persistence"] is None
    assert features["mean_burst_duration_s"] is None
    assert features["max_burst_duration_s"] is None
    assert features["mean_inactive_gap_s"] is None


def test_continuous_activity_and_window_only_bursts():
    windows = [window(i, rms=2) for i in range(4)]
    features = aggregate_node(grid(4), list(reversed(windows)), "feeding", BASELINE)
    assert features["active_window_ratio"] == features["activity_persistence"] == 1
    assert features["longest_active_run_s"] == 20
    assert features["burst_count"] is features["max_burst_duration_s"] is None


def test_intermittent_detection_and_population_statistics():
    windows = [window(i, count=count) for i, count in enumerate([1, 0, 0, 2, 1, 0])]
    features = aggregate_node(grid(6), windows, "feeding", BASELINE)
    assert features["active_window_ratio"] == 0.5
    assert features["longest_active_run_s"] == features["mean_inactive_gap_s"] == 10
    assert features["activity_persistence"] == pytest.approx(1 / 3)
    assert features["mean_acoustic_event_rate_per_min"] == 8
    assert features["acoustic_event_rate_sd_per_min"] == pytest.approx(80 ** 0.5)


def test_single_subwindow_burst_has_independent_duration():
    windows = [window(0, count=1, bursts=[(1.0, 1.75)]), window(1, bursts=[])]
    features = aggregate_node(grid(2), windows, "feeding", BASELINE)
    assert features["burst_count"] == 1
    assert features["mean_burst_duration_s"] == features["max_burst_duration_s"] == 0.75
    assert features["longest_active_run_s"] == 5
    assert features["activity_persistence"] == 0


def test_missing_slots_break_runs_and_unavailable_burst_totals():
    windows = [window(0, rms=2, bursts=[]), window(2, rms=3, bursts=[])]
    with pytest.raises(ValueError, match="missing"):
        aggregate_node(grid(3), windows, "feeding", BASELINE)
    features = aggregate_node(grid(3), windows, "feeding", BASELINE, allow_missing=True)
    assert features["active_window_ratio"] == 1
    assert features["longest_active_run_s"] == 5
    assert features["activity_persistence"] is None
    assert features["burst_count"] is None
    assert features["rms_sd"] == 0.5 and features["rms_cv"] == 0.2
    with pytest.raises(ValueError, match="No usable"):
        aggregate_node(grid(3), [], "feeding", BASELINE, allow_missing=True)


@pytest.mark.parametrize(("change", "message"), [
    ({"rms": float("nan")}, "RMS"),
    ({"rms": -1}, "RMS"),
    ({"acoustic_event_count": True}, "count"),
    ({"burst_intervals_s": [(0, 3), (2, 4)]}, "nonoverlapping"),
    ({"started_at": START.replace(tzinfo=None)}, "timezone-aware"),
    ({"spectral_features": {"zcr": 2}}, "domain"),
])
def test_invalid_windows(change, message):
    with pytest.raises(ValueError, match=message):
        replace(window(0), **change)


def test_unequal_duration_duplicate_and_invalid_grid():
    with pytest.raises(ValueError, match="Window duration differs"):
        aggregate_node(grid(2), [window(0), replace(window(1), duration_s=4)], "feeding", BASELINE)
    with pytest.raises(ValueError, match="Duplicate"):
        aggregate_node(grid(2), [window(0), window(0)], "feeding", BASELINE)
    with pytest.raises(ValueError, match="positive multiple"):
        EventGrid("sample", START, 7)


def test_zero_rms_mean_is_unavailable_cv():
    features = aggregate_node(grid(2), [window(0, rms=0), window(1, rms=0)], "feeding", BASELINE)
    assert features["rms_sd"] == 0
    assert features["rms_cv"] is None


def test_baseline_is_derived_from_pre_feeding_windows_and_upstream_flag_is_audit_only():
    pre = [window(-2, rms=1), window(-1, rms=3)]
    baseline = Baseline.from_windows(pre, "simulated", grid=grid(3))
    assert baseline.rms_mean == 2 and baseline.rms_sd == 1
    rule = ActivityRule(rms_sigma=1, rms_minimum_increase=2, event_rate_minimum_increase_per_min=12)
    assert not detect_activity(replace(window(0, rms=4, count=1), activity_detected=True), baseline, rule)
    assert detect_activity(window(0, rms=1, count=2), baseline, rule)
    with pytest.raises(ValueError, match="aggregation start"):
        Baseline.from_windows([pre[0], window(0)], "measured", grid=grid(3))


def test_paired_alignment_enforces_inclusive_100ms_with_submillisecond_precision():
    event = grid(1)
    feeding = [window(0, jitter_ms=-50)]
    reference = window(0, node="reference", jitter_ms=50)
    assert fuse_event(event, feeding, [reference], BASELINE, BASELINE)["coverage"]["paired_windows"] == 1
    with pytest.raises(ValueError, match="Paired node timestamps"):
        fuse_event(event, feeding, [replace(reference, started_at=reference.started_at + timedelta(microseconds=1))],
                   BASELINE, BASELINE)
    with pytest.raises(ValueError, match="grid alignment tolerance"):
        fuse_event(event, feeding, [window(0, node="reference", jitter_ms=101)], BASELINE, BASELINE)


def test_fusion_uses_only_common_slots_and_rejects_undefined_model_values():
    feeding = [window(0, rms=2, count=1), window(1, rms=100), window(2, rms=4, count=3)]
    reference = [window(0, node="reference"), window(2, node="reference")]
    with pytest.raises(ValueError, match="missing paired"):
        fuse_event(grid(3), feeding, reference, BASELINE, BASELINE)
    event = fuse_event(grid(3), feeding, reference, BASELINE, BASELINE, allow_missing=True)
    assert event["coverage"] == {"expected_windows": 3, "paired_windows": 2,
                                  "missing_feeding_slots": [], "missing_reference_slots": [1]}
    assert set(event["features"]) == set(FEATURE_NAMES)
    differences = [name for name in FEATURE_NAMES if name.startswith("delta_")]
    assert select_model_features(event, differences[:-1]) == dict(zip(differences, [1, 1, 24, 5]))
    assert event["features"]["delta_activity_persistence"] is None
    with pytest.raises(ValueError, match="unavailable"):
        select_model_features(event, differences)
    with pytest.raises(ValueError, match="supported"):
        select_model_features(event, ["event_id"])
    names = validate_schema({"features": differences[:-1]})
    assert ordered_vector(names, select_model_features(event, names)).tolist() == [1, 1, 24, 5]


def test_json_contract_round_trip_and_complete_fusion():
    record = {"event_id": "sample", "node_id": "feeding", "started_at": START.isoformat(),
              "duration_s": 5, "rms": 2.0, "acoustic_event_count": 1, "spectral_features": {"centroid_hz": 1200}}
    config = CONFIG.parent
    checker = FormatChecker()
    window_validator = Draft202012Validator(load_json(config / "window_acoustic_v2.schema.json"), format_checker=checker)
    window_validator.validate(record)
    parsed = WindowSummary.from_record(record)
    result = fuse_event(grid(2), [parsed, window(1, rms=2)], [window(0, node="reference", rms=2),
                        window(1, node="reference")], BASELINE, BASELINE)
    event_validator = Draft202012Validator(load_json(config / "event_temporal_v2.schema.json"), format_checker=checker)
    event_validator.validate(result)
    assert result["features"]["delta_activity_persistence"] == 1
    assert result["features"]["delta_active_window_ratio"] == 0.5
