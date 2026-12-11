"""Generate and validate the SPAMS V2 synthetic benchmark without fitting a model."""

import argparse
from collections import Counter
from contextlib import ExitStack
import csv
from datetime import datetime, timedelta, timezone
import gzip
from hashlib import sha256
import io
from itertools import product
import json
from pathlib import Path
import sys

import numpy as np
from jsonschema import Draft202012Validator, FormatChecker

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parents[3]))
from ml.features.temporal_features import (
    ActivityRule, Baseline, EventGrid, WindowSummary, fuse_event, select_model_features,
)
from ml.generate_synthetic_data import DIFFERENCES, FREQUENCIES, LABELS, peak, schema_for, summarize, unit_spectrum
from ml.validate_dataset import CONFIG, load_json, ordered_vector, validate_dataset

NODES = ("feeding", "reference")
BASIS = np.stack([
    unit_spectrum(1 / (FREQUENCIES + 200) ** 1.2),
    peak(3100, 1675), peak(620, 290), peak(375, 125), peak(1480, 985),
    peak(1450, 650), peak(3650, 920),
])
POWER_KEYS = ("ambient", "rain", "aerator", "pump", "platform", "feed_low", "feed_high")
TEMPORAL = [f"{node}_{name}" for node in NODES for name in (
    "active_window_ratio", "longest_active_run_s", "rms_sd", "acoustic_event_rate_sd_per_min",
)] + ["delta_active_window_ratio", "delta_longest_active_run_s", "delta_rms_sd"]
ORIGINAL = schema_for(0)["features"]
START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def dump(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def latent_behavior(rng, count, introduction_windows):
    """Draw bouts, then label through an independent noisy visual observer."""
    regime = int(rng.integers(4))
    start_probability = (0.05, 0.24, 0.40, 0.75)[regime]
    continuation = (0.42, 0.54, 0.72, 0.93)[regime]
    intensity = rng.lognormal(np.log((8, 23, 39, 63)[regime]), 0.34)
    active = False
    rate = []
    for i in range(count):
        active = rng.random() < (continuation if active else start_probability)
        phase_decay = np.exp(-0.014 * max(0, i - introduction_windows))
        rate.append(intensity * phase_decay * rng.lognormal(0, 0.28) if active else rng.uniform(0, 2))
    visual = rng.poisson(np.asarray(rate) / 12)
    visual_mean = max(0, 12 * visual.mean() + rng.normal(0, 4))
    sustained = float(np.mean(visual >= 4))
    label = 0 if visual_mean < 5 else 1 if visual_mean < 15 else 3 if visual_mean > 45 and sustained >= 0.5 else 2
    return rate, label


def acoustic_arrays(rng, rates, baseline_count, introduction_windows):
    """Return paired pre-feeding and observation band powers and noisy counts."""
    size = baseline_count + len(rates)
    latent = np.r_[np.zeros(baseline_count), rates]
    disturbance = int(rng.choice(5, p=[0.55, 0.14, 0.15, 0.10, 0.06]))
    shared_state = np.empty(size)
    previous = 0.0
    for i in range(size):
        previous = 0.72 * previous + rng.normal(0, 0.25)
        shared_state[i] = previous
    ambient = rng.lognormal(np.log(1.4e-4), 0.55) * np.exp(shared_state)
    noise = ambient * (0, 2.3, 2.7, 1.8, 1.6)[disturbance]
    if disturbance == 4:
        noise *= rng.random(size) < 0.22
    false_rate = (2, 15, 9, 5, 21)[disturbance]
    signal = 3.2e-6 * latent * rng.lognormal(0, 0.65, size)
    low_share = rng.uniform(0.45, 0.82)
    output = []
    for node, leakage in enumerate((1.0, rng.uniform(0.09, 0.65))):
        gain = rng.lognormal(0, 0.2)
        powers = np.zeros((size, len(POWER_KEYS)))
        powers[:, 0] = ambient * gain * rng.lognormal(0, 0.25, size)
        if disturbance:
            powers[:, disturbance] = noise * gain * rng.lognormal(0, 0.35, size)
        # Pellets can add sound during feed introduction even with weak biological activity.
        pellets = np.zeros(size)
        pellets[baseline_count:baseline_count + introduction_windows] = rng.lognormal(-11.7, 0.5, introduction_windows)
        powers[:, 5] = low_share * (signal * leakage + pellets * (1 if node == 0 else 0.3)) * gain
        powers[:, 6] = (1 - low_share) * signal * leakage * gain
        efficiency = rng.uniform(0.35, 0.9) / (1 + 0.22 * (disturbance != 0))
        background_counts = false_rate * np.exp(shared_state) * rng.lognormal(0, 0.4, size)
        counts = rng.poisson((latent * leakage * efficiency + background_counts) / 12)
        output.append((powers, counts))
    return output, disturbance


def calibrate(config):
    c = config["calibration"]
    baseline_count = config["baseline_seconds"] // config["window_seconds"]
    rate_factor = 60 / config["window_seconds"]
    rng = np.random.default_rng(c["seed"])
    selection, verification = [], []
    for portion, n in ((selection, c["selection_events"]), (verification, c["verification_events"])):
        for _ in range(n):
            arrays, _ = acoustic_arrays(rng, [0] * c["null_windows_per_node"], baseline_count, 0)
            for powers, counts in arrays:
                rms = np.sqrt(powers.sum(axis=1))
                rates = rate_factor * counts
                means = np.array([rms[:baseline_count].mean(), rates[:baseline_count].mean()])
                deviations = np.array([rms[:baseline_count].std(), rates[:baseline_count].std()])
                residuals = np.column_stack([rms[baseline_count:], rates[baseline_count:]]) - means
                portion.append((deviations, residuals))

    def false_rate(portion, floors):
        deviations, residuals = map(np.asarray, zip(*portion))
        hits = (residuals > np.maximum(c["sigma"] * deviations, floors)[:, None, :]).any(axis=2)
        return {"false_triggers": int(hits.sum()), "windows": hits.size, "rate": float(hits.mean())}

    candidates = []
    for rms, rate in product(c["rms_floors"], c["rate_floors_per_min"]):
        candidates.append({"rms_floor": rms, "rate_floor": rate, **false_rate(selection, [rms, rate])})
    eligible = [row for row in candidates if row["rate"] <= c["max_selection_false_trigger_rate"]]
    if not eligible:
        raise ValueError("No candidate met the baseline-only false-trigger criterion.")
    best = min(eligible, key=lambda row: (
        row["rms_floor"] / 0.002 + row["rate_floor"] / 12, row["rate_floor"], row["rms_floor"],
    ))
    floors = [best["rms_floor"], best["rate_floor"]]
    rule = ActivityRule(c["sigma"], c["sigma"], *floors)
    return rule, {
        "scope": "Development-only simulated null windows; no labels, accuracy, or test stream used.",
        "selection_rule": "Minimum rms_floor/0.002 + rate_floor/12 among candidates with <=5% false triggers; ties favor lower rate floor.",
        "chosen": best, "verification": false_rate(verification, floors),
        "no_floor_verification": false_rate(verification, [0, 0]), "candidates": candidates,
        "baseline_sd_median_rms_and_rate": np.median([sd for sd, _ in verification], axis=0).tolist(),
    }


def context(rng, disturbance):
    minute = int(np.clip(rng.normal(rng.choice([480, 960]), 40), 360, 1080))
    stage = int(rng.integers(25, 121))
    temperature = rng.normal(28.7 + (0.5 if minute > 720 else -0.35), 0.7)
    common = [temperature, rng.normal(7.48 + 0.09 * (temperature - 28.7), 0.24),
              rng.normal(184 + 0.23 * (stage - 70), 25),
              rng.lognormal(np.log(33 if disturbance == 1 else 20), 0.35)]
    water = {}
    for node in NODES:
        for key, center, sd, bounds in zip(
            ("temperature_c", "ph", "tds_ppm", "turbidity_ntu"), common,
            (0.12, 0.045, 4, 2.2), ((25, 32), (6.5, 8.5), (90, 320), (5, 85)),
        ):
            water[f"{node}_{key}"] = float(np.clip(rng.normal(center, sd), *bounds))
    return {**water, "feeding_minute_of_day": minute, "days_after_stocking": stage,
            "estimated_feed_g": float(np.clip(rng.lognormal(np.log(45 + 1.7 * stage), 0.35), 25, 450))}


def records(rng, event_id, start, rates, config, rule, validators):
    step = config["window_seconds"]
    pre = config["baseline_seconds"] // step
    introduction = config["introduction_seconds"] // step
    grid = EventGrid(event_id, start + timedelta(seconds=pre * step), len(rates) * step,
                     step, config["alignment_tolerance_ms"])
    arrays, disturbance = acoustic_arrays(rng, rates, pre, introduction)
    features = context(rng, disturbance)
    rows = []
    for node, (powers, counts) in zip(NODES, arrays, strict=True):
        baseline_power = float(powers[:pre].sum(axis=1).mean())
        windows, serialized = [], []
        for i, (power, count) in enumerate(zip(powers, counts, strict=True)):
            started_at = start + timedelta(seconds=i * step, milliseconds=int(rng.integers(-45, 46)))
            # Bound baseline timestamp jitter so the last pre-feeding window ends by cutoff start.
            if i == pre - 1:
                started_at = min(started_at, grid.started_at - timedelta(seconds=step))
            value = float(power.sum())
            row = {"event_id": event_id, "node_id": node, "started_at": started_at.isoformat(),
                   "duration_s": step, "rms": np.sqrt(value).item(), "acoustic_event_count": int(count),
                   "baseline_contrast_db": float(10 * np.log10(value / baseline_power)),
                   "spectral_features": {f"power_{key}": float(p) for key, p in zip(POWER_KEYS, power)}}
            validators[0].validate(row)
            serialized.append(row)
            windows.append(WindowSummary.from_record(row))
        rows.append((serialized, windows))
        observation = windows[pre:]
        pooled = powers[pre:].mean(axis=0) @ BASIS
        rate = sum(w.acoustic_event_count for w in observation) * 60 / grid.duration_s
        aggregate = summarize(pooled, baseline_power, rate)
        if not np.isclose(aggregate["rms"], np.sqrt(np.mean([w.rms ** 2 for w in observation]))):
            raise ValueError("Pooled spectrum and window RMS disagree.")
        features.update({f"{node}_{key}": float(value) for key, value in aggregate.items()})
    for key in DIFFERENCES:
        features[f"delta_{key}"] = features[f"feeding_{key}"] - features[f"reference_{key}"]
    series = [entry[1] for entry in rows]
    baselines = [Baseline.from_windows(windows[:pre], "simulated", grid=grid) for windows in series]
    event = fuse_event(grid, series[0][pre:], series[1][pre:], *baselines, rule)
    validators[1].validate(event)
    for node in NODES:
        if not np.isclose(event["features"][f"{node}_mean_acoustic_event_rate_per_min"],
                          features[f"{node}_detected_events_per_min"]):
            raise ValueError("The two acoustic event-rate calculations disagree.")
    return {**features, **select_model_features(event, TEMPORAL)}, event, rows, disturbance


def writer(stack, path):
    stream = stack.enter_context(path.open("wb"))
    compressed = stack.enter_context(gzip.GzipFile(filename="", mode="wb", fileobj=stream, mtime=0))
    return stack.enter_context(io.TextIOWrapper(compressed, encoding="utf-8", newline="\n"))


def generate(output, config):
    output.mkdir(parents=True, exist_ok=True)
    schemas = [CONFIG.parent / name for name in ("window_acoustic_v2.schema.json", "event_temporal_v2.schema.json")]
    validators = [Draft202012Validator(load_json(path), format_checker=FormatChecker()) for path in schemas]
    rule, calibration = calibrate(config)
    dump(output / "detector_calibration_report.json", calibration)
    dump(output / "simulation_config.json", {**config, "frozen_activity_rule": vars(rule),
         "spectral_power_components_in_order": POWER_KEYS})
    features = ORIGINAL + TEMPORAL
    schema = {"features": features, "schema_version": 2, "dataset_type": "synthetic"}
    dump(output / "schema.json", schema)
    unavailable = {"train": Counter(), "test": Counter()}
    window_counts = Counter()
    with ExitStack() as stack:
        baseline = writer(stack, output / "baseline_windows.jsonl.gz")
        observation = writer(stack, output / "observation_windows.jsonl.gz")
        audits = writer(stack, output / "event_temporal_audit.jsonl.gz")
        csv_handle = stack.enter_context((output / "events.csv").open("w", encoding="utf-8", newline=""))
        table = csv.DictWriter(csv_handle, ["event_id", "dataset_type", "split", "label", "disturbance", *features],
                               lineterminator="\n")
        table.writeheader()
        pre = config["baseline_seconds"] // config["window_seconds"]
        intro = config["introduction_seconds"] // config["window_seconds"]
        size = intro + config["post_introduction_seconds"] // config["window_seconds"]
        for split, prefix, seed, quota in (
            ("train", "dev", config["development_seed"], config["development_per_class"]),
            ("test", "test", config["test_seed"], config["test_per_class"]),
        ):
            print(f"Generating {split} partition using seed {seed}", flush=True)
            behavior_seed, measurement_seed = np.random.SeedSequence(seed).spawn(2)
            behavior_rng = np.random.default_rng(behavior_seed)
            measurement_rng = np.random.default_rng(measurement_seed)
            counts = Counter()
            while sum(counts.values()) < 4 * quota:
                rates, label = latent_behavior(behavior_rng, size, intro)
                if counts[label] == quota:
                    continue
                index = sum(counts.values())
                event_id = f"syn-v2-{prefix}-{index + 1:04d}"
                start = START + timedelta(minutes=5 * index, days=30 if split == "test" else 0)
                values, audit, rows, disturbance = records(
                    measurement_rng, event_id, start, rates, config, rule, validators)
                ordered_vector(features, values)
                table.writerow({"event_id": event_id, "dataset_type": "synthetic", "split": split,
                                "label": LABELS[label], "disturbance": POWER_KEYS[disturbance], **values})
                unavailable[split].update(key for key, value in audit["features"].items() if value is None)
                audits.write(json.dumps(audit, allow_nan=False) + "\n")
                for entry, _ in rows:
                    for i, record in enumerate(entry):
                        destination = baseline if i < pre else observation
                        destination.write(json.dumps(record, allow_nan=False) + "\n")
                        window_counts["baseline" if i < pre else "observation"] += 1
                if split == "train" and index == 0:
                    dump(output / "event-features.json", {key: values[key] for key in features})
                counts[label] += 1
    data = validate_dataset(output / "events.csv", "synthetic", schema, load_json(CONFIG))
    for split, quota_key in (("train", "development_per_class"), ("test", "test_per_class")):
        if set(data.distribution[split].values()) != {config[quota_key]}:
            raise ValueError("Partition quotas do not match specification.")
    dump(output / "dataset_validation_report.json", {
        "class_distribution": data.distribution, "window_counts": window_counts, "feature_count": len(features),
        "checks_passed": ["existing CSV validator", "window JSON schema per row", "event JSON schema per event",
                          "finite exact feature projection", "complete synchronized pairs", "pooled RMS and event-rate consistency"],
        "partition_isolation": "Separate partition PCG64 streams, independently spawned behavior and measurement substreams, disjoint IDs.",
        "direct_leakage": "Only acoustic summaries, temporal aggregates, water and context are numeric inputs; no identifiers, observer data or labels.",
    })
    dump(output / "feature_availability_redundancy_report.json", {
        "selected_features": features, "unavailable_counts_by_partition": unavailable,
        "exact_duplicates_omitted": {"feeding_mean_acoustic_event_rate_per_min": "feeding_detected_events_per_min",
                                     "reference_mean_acoustic_event_rate_per_min": "reference_detected_events_per_min",
                                     "delta_mean_acoustic_event_rate_per_min": "delta_detected_events_per_min"},
        "audit_only": "Undefined values retained as null. No burst timing simulated.",
    })
    names = ("generate_synthetic_v2.py", "DATASET_DOCUMENTATION.md", "events.csv", "schema.json", "simulation_config.json", "baseline_windows.jsonl.gz",
             "observation_windows.jsonl.gz", "event_temporal_audit.jsonl.gz", "event-features.json",
             "detector_calibration_report.json", "feature_availability_redundancy_report.json",
             "dataset_validation_report.json")
    (output / "SHA256SUMS.txt").write_text(
        "".join(f"{sha256((output / name).read_bytes()).hexdigest()}  {name}\n" for name in names),
        encoding="utf-8",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=HERE)
    args = parser.parse_args()
    generate(args.output_dir, load_json(HERE / "simulation_config.json"))
