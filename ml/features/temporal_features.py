"""Aggregate synchronized window summaries without using response labels."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from itertools import groupby
from math import isfinite
from statistics import mean, pstdev
from typing import Literal


NODE_FEATURES = (
    "active_window_ratio", "burst_count", "mean_burst_duration_s",
    "max_burst_duration_s", "mean_inactive_gap_s", "longest_active_run_s",
    "rms_sd", "rms_cv", "acoustic_event_rate_sd_per_min",
    "mean_acoustic_event_rate_per_min", "activity_persistence",
)
FUSION = {
    "delta_active_window_ratio": "active_window_ratio",
    "delta_rms_sd": "rms_sd",
    "delta_mean_acoustic_event_rate_per_min": "mean_acoustic_event_rate_per_min",
    "delta_longest_active_run_s": "longest_active_run_s",
    "delta_activity_persistence": "activity_persistence",
}
FEATURE_NAMES = tuple(
    f"{node}_{name}" for node in ("feeding", "reference") for name in NODE_FEATURES
) + tuple(FUSION)
Number = int | float
_MICROSECOND = timedelta(microseconds=1)
_MILLISECOND = timedelta(milliseconds=1)


def _finite(value):
    try:
        return type(value) in (int, float) and isfinite(value)
    except OverflowError:
        return False


def _nonnegative(*values):
    return all(_finite(value) and value >= 0 for value in values)


def _utc(value):
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("Use a timezone-aware timestamp.")
    return value.astimezone(timezone.utc)


@dataclass(frozen=True)
class EventGrid:
    event_id: str
    started_at: datetime
    duration_s: Number
    window_seconds: int = 5
    alignment_tolerance_ms: int = 100

    def __post_init__(self):
        _utc(self.started_at)
        if not isinstance(self.event_id, str) or not self.event_id.strip():
            raise ValueError("An event ID is required.")
        if (type(self.window_seconds) is not int or self.window_seconds <= 0
                or type(self.alignment_tolerance_ms) is not int
                or not 0 <= self.alignment_tolerance_ms < self.window_seconds * 500):
            raise ValueError("Invalid grid window duration or alignment tolerance.")
        if not _nonnegative(self.duration_s) or not self.duration_s or self.duration_s % self.window_seconds:
            raise ValueError("Event duration must be a positive multiple of the window duration.")

    @classmethod
    def from_config(cls, event_id, started_at, duration_s, acoustic_config):
        """Read window duration and tolerance from model_config.json's acoustic object."""
        return cls(event_id, started_at, duration_s, acoustic_config["window_seconds"],
                   acoustic_config["alignment_tolerance_ms"])

    @property
    def expected_windows(self):
        return int(self.duration_s // self.window_seconds)


@dataclass(frozen=True)
class WindowSummary:
    event_id: str
    node_id: Literal["feeding", "reference"]
    started_at: datetime
    duration_s: Number
    rms: Number
    acoustic_event_count: int
    baseline_contrast_db: Number | None = None
    activity_detected: bool | None = None
    spectral_features: Mapping[str, Number] | None = None
    burst_intervals_s: Sequence[tuple[Number, Number]] | None = None

    def __post_init__(self):
        _utc(self.started_at)
        if not isinstance(self.event_id, str) or not self.event_id.strip() or self.node_id not in ("feeding", "reference"):
            raise ValueError("A nonempty event ID and a recognized node ID are required.")
        if not _nonnegative(self.duration_s, self.rms) or self.duration_s == 0:
            raise ValueError("Window duration must be positive and RMS finite and nonnegative.")
        if type(self.acoustic_event_count) is not int or self.acoustic_event_count < 0:
            raise ValueError("Acoustic event count must be a nonnegative integer.")
        if self.baseline_contrast_db is not None and not _finite(self.baseline_contrast_db):
            raise ValueError("Baseline contrast must be finite when provided.")
        if self.activity_detected is not None and type(self.activity_detected) is not bool:
            raise ValueError("Activity status must be Boolean when provided.")
        if self.spectral_features is not None and (
            not isinstance(self.spectral_features, Mapping)
            or any(not isinstance(key, str) or not _finite(value)
                   for key, value in self.spectral_features.items())
        ):
            raise ValueError("Spectral descriptors must be named finite numbers.")
        for key, value in (self.spectral_features or {}).items():
            if ((key in ("zcr", "spectral_entropy") and not 0 <= value <= 1)
                    or (key in ("centroid_hz", "bandwidth_hz", "rolloff85_hz", "dominant_hz") and value < 0)):
                raise ValueError("Spectral descriptor falls outside its domain.")
        previous_end = 0
        if self.burst_intervals_s is not None:
            for interval in self.burst_intervals_s:
                if not isinstance(interval, (list, tuple)) or len(interval) != 2:
                    raise ValueError("Each burst requires a start and end offset.")
                start, end = interval
                if not _nonnegative(start, end) or not previous_end <= start < end <= self.duration_s:
                    raise ValueError("Burst intervals must be ordered, nonoverlapping and inside the window.")
                previous_end = end

    @classmethod
    def from_record(cls, record):
        """Parse a JSON-compatible record with an ISO-8601 timezone offset."""
        data = dict(record)
        timestamp = data["started_at"]
        if not isinstance(timestamp, str):
            raise ValueError("Window timestamps must be ISO-8601 strings.")
        data["started_at"] = datetime.fromisoformat(timestamp)
        return cls(**data)

    @property
    def event_rate_per_min(self):
        return 60 * self.acoustic_event_count / self.duration_s


@dataclass(frozen=True)
class Baseline:
    source: Literal["measured", "simulated"]
    rms_mean: Number
    rms_sd: Number
    event_rate_mean_per_min: Number
    event_rate_sd_per_min: Number

    def __post_init__(self):
        if self.source not in ("measured", "simulated") or not _nonnegative(
            self.rms_mean, self.rms_sd, self.event_rate_mean_per_min, self.event_rate_sd_per_min,
        ):
            raise ValueError("Baseline needs a source and finite nonnegative statistics.")

    @classmethod
    def from_windows(cls, windows: Sequence[WindowSummary], source: Literal["measured", "simulated"],
                     *, grid: EventGrid):
        """Compute population statistics from two or more screened pre-feeding windows."""
        if len(windows) < 2 or len({(w.event_id, w.node_id, w.duration_s) for w in windows}) != 1:
            raise ValueError("Baseline windows must share an event, node and duration.")
        if len({_utc(w.started_at) for w in windows}) != len(windows):
            raise ValueError("Duplicate baseline windows.")
        duration = timedelta(seconds=grid.window_seconds)
        if any(w.event_id != grid.event_id or w.duration_s != grid.window_seconds
               or _utc(w.started_at) + duration > _utc(grid.started_at) for w in windows):
            raise ValueError("Baseline windows must belong to the event and end before or at aggregation start.")
        rms = [w.rms for w in windows]
        rates = [w.event_rate_per_min for w in windows]
        return cls(source, mean(rms), pstdev(rms), mean(rates), pstdev(rates))


@dataclass(frozen=True)
class ActivityRule:
    rms_sigma: Number = 2
    event_rate_sigma: Number = 2
    rms_minimum_increase: Number = 0
    event_rate_minimum_increase_per_min: Number = 0

    def __post_init__(self):
        if not _nonnegative(self.rms_sigma, self.event_rate_sigma, self.rms_minimum_increase,
                            self.event_rate_minimum_increase_per_min):
            raise ValueError("Activity margins must be finite and nonnegative.")

    def thresholds(self, baseline: Baseline):
        return (
            baseline.rms_mean + max(self.rms_sigma * baseline.rms_sd, self.rms_minimum_increase),
            baseline.event_rate_mean_per_min + max(
                self.event_rate_sigma * baseline.event_rate_sd_per_min, self.event_rate_minimum_increase_per_min,
            ),
        )


def detect_activity(window: WindowSummary, baseline: Baseline, rule: ActivityRule = ActivityRule()):
    """A window is active when RMS or the detected-event rate strictly exceeds its baseline threshold."""
    rms_threshold, rate_threshold = rule.thresholds(baseline)
    return window.rms > rms_threshold or window.event_rate_per_min > rate_threshold


def _index_windows(grid, windows, node_id):
    indexed = {}
    event_start = _utc(grid.started_at)
    window_length = timedelta(seconds=grid.window_seconds)
    window_us = window_length // _MICROSECOND
    tolerance = grid.alignment_tolerance_ms * _MILLISECOND
    for window in windows:
        if window.event_id != grid.event_id or window.node_id != node_id:
            raise ValueError("Window event or node does not match the requested series.")
        if window.duration_s != grid.window_seconds:
            raise ValueError("Window duration differs from the configured acoustic window.")
        elapsed = _utc(window.started_at) - event_start
        slot = (elapsed // _MICROSECOND + window_us // 2) // window_us
        if not 0 <= slot < grid.expected_windows or abs(elapsed - slot * window_length) > tolerance:
            raise ValueError("Window timestamp is outside the event grid alignment tolerance.")
        if slot in indexed:
            raise ValueError("Duplicate acoustic window slot.")
        indexed[slot] = window
    return indexed


def _reduce(grid, indexed, baseline, rule):
    if not indexed:
        raise ValueError("No usable windows remain for aggregation.")
    states = [
        detect_activity(indexed[i], baseline, rule) if i in indexed else None
        for i in range(grid.expected_windows)
    ]
    runs = [(value, sum(1 for _ in group)) for value, group in groupby(states)]
    gaps = [length * grid.window_seconds for i, (value, length) in enumerate(runs)
            if value is False and 0 < i < len(runs) - 1
            and runs[i - 1][0] is True and runs[i + 1][0] is True]
    successors = [b for a, b in zip(states, states[1:]) if a is True and b is not None]
    rms = [indexed[slot].rms for slot in sorted(indexed)]
    rates = [window.event_rate_per_min for window in indexed.values()]
    rms_mean, rms_sd = mean(rms), pstdev(rms)
    # Event totals require both complete coverage and complete sub-window annotations.
    bursts = None
    if len(indexed) == grid.expected_windows and all(w.burst_intervals_s is not None for w in indexed.values()):
        bursts = [end - start for window in indexed.values() for start, end in window.burst_intervals_s]
    return {
        "active_window_ratio": states.count(True) / len(indexed),
        "burst_count": len(bursts) if bursts is not None else None,
        "mean_burst_duration_s": mean(bursts) if bursts else None,
        "max_burst_duration_s": max(bursts) if bursts else None,
        "mean_inactive_gap_s": mean(gaps) if gaps else None,
        "longest_active_run_s": max((length * grid.window_seconds for value, length in runs if value is True), default=0),
        "rms_sd": rms_sd,
        "rms_cv": rms_sd / rms_mean if rms_mean else None,
        "acoustic_event_rate_sd_per_min": pstdev(rates),
        "mean_acoustic_event_rate_per_min": mean(rates),
        "activity_persistence": sum(successors) / len(successors) if successors else None,
    }


def aggregate_node(grid: EventGrid, windows: Sequence[WindowSummary], node_id: Literal["feeding", "reference"],
                   baseline: Baseline, rule: ActivityRule = ActivityRule(), *, allow_missing=False):
    """Compute features on one grid. Missing slots split runs and transitions."""
    indexed = _index_windows(grid, windows, node_id)
    if not allow_missing and len(indexed) != grid.expected_windows:
        raise ValueError("Event contains missing windows.")
    return _reduce(grid, indexed, baseline, rule)


def fuse_event(grid: EventGrid, feeding: Sequence[WindowSummary], reference: Sequence[WindowSummary],
               feeding_baseline: Baseline, reference_baseline: Baseline,
               rule: ActivityRule = ActivityRule(), *, allow_missing=False):
    """Return one feature record for an event using only its synchronized paired slots."""
    left = _index_windows(grid, feeding, "feeding")
    right = _index_windows(grid, reference, "reference")
    slots = sorted(left.keys() & right.keys())
    if not slots or (not allow_missing and len(slots) != grid.expected_windows):
        raise ValueError("Event contains missing paired windows.")
    for i in slots:
        if abs(_utc(left[i].started_at) - _utc(right[i].started_at)) > grid.alignment_tolerance_ms * _MILLISECOND:
            raise ValueError("Paired node timestamps exceed the alignment tolerance.")
    left_features = _reduce(grid, {i: left[i] for i in slots}, feeding_baseline, rule)
    right_features = _reduce(grid, {i: right[i] for i in slots}, reference_baseline, rule)
    features = {f"{node}_{name}": value for node, values in (
        ("feeding", left_features), ("reference", right_features),
    ) for name, value in values.items()}
    for feature, name in FUSION.items():
        a, b = left_features[name], right_features[name]
        features[feature] = a - b if a is not None and b is not None else None
    return {
        "event_id": grid.event_id,
        "schema_version": 2,
        "started_at": _utc(grid.started_at).isoformat(),
        "duration_s": grid.duration_s,
        "window_seconds": grid.window_seconds,
        "coverage": {
            "expected_windows": grid.expected_windows,
            "paired_windows": len(slots),
            "missing_feeding_slots": sorted(set(range(grid.expected_windows)) - left.keys()),
            "missing_reference_slots": sorted(set(range(grid.expected_windows)) - right.keys()),
        },
        "features": features,
    }


def select_model_features(event, feature_names: Sequence[str]):
    """Project a frozen feature list, rejecting metadata keys and unavailable values."""
    if not feature_names or len(set(feature_names)) != len(feature_names) or not set(feature_names) <= set(FEATURE_NAMES):
        raise ValueError("Use a nonempty unique list of supported temporal feature names.")
    vector = {name: event["features"].get(name) for name in feature_names}
    if any(not _finite(value) for value in vector.values()):
        raise ValueError("Selected temporal feature is unavailable or non-finite.")
    return vector
