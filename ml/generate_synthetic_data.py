"""Generate a feature-level SPAMS benchmark. Requires NumPy; no model fitting."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np

SEED = 20261211
SCRIPT_DIR = Path(__file__).resolve().parent
CONFIG_PATH = SCRIPT_DIR / "config" / "model_config.json"
LABELS = (
    "No Detectable Response", "Weak Response", "Moderate Response", "Strong Response",
)
SAMPLE_RATE = 16000
FREQUENCIES = np.arange(200, 6001, 25)
MEL = 2595 * np.log10(1 + FREQUENCIES / 700)
MEL_EDGES = np.linspace(MEL[0], MEL[-1], 20)
FILTER_BANK = np.maximum(0, np.minimum(
    (MEL - MEL_EDGES[:-2, None]) / np.diff(MEL_EDGES)[:-1, None],
    (MEL_EDGES[2:, None] - MEL) / np.diff(MEL_EDGES)[1:, None],
))
DCT = np.sqrt(2 / 18) * np.cos(
    np.pi * np.arange(1, 5)[:, None] * (np.arange(18) + 0.5) / 18,
)
LAG_ONE = np.cos(2 * np.pi * FREQUENCIES / SAMPLE_RATE)
DISTURBANCES = ("low_background", "rain", "aerator", "pump", "platform")
DISTURBANCE_PROBABILITIES = (0.55, 0.14, 0.15, 0.10, 0.06)

ACOUSTIC = {
    "rms": ("FS fraction", "Square root of summed event-band power."),
    "zcr": ("crossings/sample", "Expected zero-crossing fraction from lag-one spectral autocorrelation."),
    "centroid_hz": ("Hz", "Power-weighted spectral center."),
    "bandwidth_hz": ("Hz", "Power-weighted standard deviation around the centroid."),
    "rolloff85_hz": ("Hz", "First bin reaching 85% cumulative band power."),
    "dominant_hz": ("Hz", "Maximum-power bin."),
    "spectral_entropy": ("unitless", "Shannon entropy divided by log of the number of bins."),
    **{f"mfcc_{index}": ("unitless", f"Coefficient {index} from log mel-band powers; C0 excluded.")
       for index in range(1, 5)},
    "detected_events_per_min": ("detections/min", "Noisy audible transient rate including false detections."),
    "baseline_contrast_db": ("dB ratio", "10 log10 of active-to-pre-feeding modeled band power."),
}
WATER_QUALITY = {
    "temperature_c": ("deg C", "Event-level water temperature."),
    "ph": ("pH", "Event-level pH."),
    "tds_ppm": ("ppm", "Event-level instrument-reported TDS."),
    "turbidity_ntu": ("NTU", "Event-level turbidity on a simulated calibrated scale."),
}
CONTEXT = {
    "feeding_minute_of_day": ("min", "Synthetic feeding time as minutes since local midnight."),
    "estimated_feed_g": ("g", "Feed offered; no consumption measurement."),
    "days_after_stocking": ("days", "Synthetic production-stage proxy."),
}
DIFFERENCES = (
    "rms", "centroid_hz", "spectral_entropy", "detected_events_per_min", "baseline_contrast_db",
)
METADATA = ("event_id", "dataset_type", "split", "label", "disturbance")


def schema_for(seed):
    definitions = {}
    for zone in ("feeding", "reference"):
        definitions.update({f"{zone}_{name}": {"unit": unit, "definition": definition}
                            for name, (unit, definition) in (ACOUSTIC | WATER_QUALITY).items()})
    definitions.update({
        f"delta_{name}": {"unit": ACOUSTIC[name][0], "definition": "Feeding zone minus reference zone."}
        for name in DIFFERENCES
    })
    definitions.update({name: {"unit": unit, "definition": definition}
                        for name, (unit, definition) in CONTEXT.items()})
    return {
        "schema_version": 1,
        "dataset_type": "synthetic",
        "seed": seed,
        "features": list(definitions),
        "feature_definitions": definitions,
        "excluded_columns": list(METADATA),
    }


def unit_spectrum(weights):
    return weights / weights.sum()


def peak(center, width):
    return unit_spectrum(np.exp(-0.5 * ((FREQUENCIES - center) / width) ** 2))


def summarize(power, baseline_power, detections):
    total = power.sum()
    normalized = unit_spectrum(power)
    centroid = float(normalized @ FREQUENCIES)
    mfcc = DCT @ np.log(np.maximum(FILTER_BANK @ power, 1e-15))
    return {
        "rms": np.sqrt(total),
        "zcr": np.arccos(np.clip(normalized @ LAG_ONE, -1, 1)) / np.pi,
        "centroid_hz": centroid,
        "bandwidth_hz": np.sqrt(normalized @ (FREQUENCIES - centroid) ** 2),
        "rolloff85_hz": FREQUENCIES[np.searchsorted(np.cumsum(normalized), 0.85)],
        "dominant_hz": FREQUENCIES[np.argmax(power)],
        "spectral_entropy": -np.sum(normalized * np.log(normalized)) / np.log(len(FREQUENCIES)),
        **{f"mfcc_{index}": value for index, value in enumerate(mfcc, 1)},
        "detected_events_per_min": detections,
        "baseline_contrast_db": 10 * np.log10(total / baseline_power),
    }


def simulate_event(rng, category):
    disturbance = str(rng.choice(DISTURBANCES, p=DISTURBANCE_PROBABILITIES))
    median_rate = (2, 11, 28, 56)[category]
    rate = float(np.clip(rng.lognormal(np.log(median_rate), 0.65), 0, 140))
    if category == 0 and rng.random() < 0.35:
        rate = 0.0
    minute = int(np.clip(np.rint(rng.normal(rng.choice((480, 960)), 40)), 360, 1080))
    stage = int(rng.integers(25, 121))
    ration = float(np.clip(rng.lognormal(np.log(45 + 1.7 * stage), 0.35), 25, 450))
    temperature = rng.normal(28.7 + (0.6 if minute > 720 else -0.35)
                             - (0.65 if disturbance == "rain" else 0), 0.8)
    water = (
        temperature,
        rng.normal(7.48 + 0.09 * (temperature - 28.7), 0.27),
        rng.normal(184 + 0.23 * (stage - 70) - (10 if disturbance == "rain" else 0), 26),
        rng.lognormal(np.log(20 + (13 if disturbance == "rain" else 0)), 0.36),
    )
    water_bounds = ((25, 32), (6.5, 8.5), (90, 320), (5, 85))
    water_offsets = ((0.08, 0.12), (0.02, 0.045), (1.5, 4.0), (0.8, 2.2))
    ambient = unit_spectrum(1 / (FREQUENCIES + 200) ** rng.uniform(0.7, 1.6))
    ambient_power = float(rng.lognormal(np.log(1.4e-4), 0.62))
    feed_shape = unit_spectrum(
        0.66 * peak(rng.uniform(650, 2350), rng.uniform(350, 950))
        + 0.34 * peak(rng.uniform(2300, 4650), rng.uniform(600, 1250))
    )
    feed_power = 3.2e-6 * rate * rng.lognormal(0, 0.95)
    disturbance_shape, relative_power, false_per_min, persistence = {
        "low_background": (ambient, 0.15, 2, 0.80),
        "rain": (peak(3100, 1675), 2.3, 15, 0.60),
        "aerator": (0.6 * peak(620, 290) + 0.4 * peak(1450, 550), 2.7, 9, 0.95),
        "pump": (0.72 * peak(375, 125) + 0.28 * peak(925, 165), 1.8, 5, 0.90),
        "platform": (peak(1480, 985), 1.6, 21, 0.15),
    }[disturbance]
    disturbance_power = ambient_power * relative_power * rng.lognormal(0, 0.65)
    reference_leak = rng.uniform(0.09, 0.65)
    features = {}
    for zone, feed_fraction in (("feeding", 1.0), ("reference", reference_leak)):
        gain = rng.lognormal(0, 0.18)
        resonance = rng.normal(2600, 360)
        response = gain * (
            0.72 + rng.uniform(0.15, 0.85)
            * np.exp(-0.5 * ((FREQUENCIES - resonance) / 650) ** 2)
        )
        local_background = ambient_power * (
            ambient + rng.uniform(0.08, 0.38) * peak(rng.uniform(420, 3800), 420)
        )
        local_disturbance = disturbance_power * rng.lognormal(0, 0.42) * disturbance_shape
        baseline_power = ((local_background + persistence * local_disturbance) * response).sum()
        active_power = response * (
            local_background * rng.lognormal(0, 0.32) + local_disturbance
            + feed_fraction * feed_power * feed_shape
        )
        # Two minutes of usable activity summarized as a detector rate.
        detection_efficiency = rng.uniform(0.35, 0.92) / (1 + 0.19 * relative_power)
        false_rate = false_per_min * rng.lognormal(0, 0.60)
        detected = rng.poisson(2 * (rate * feed_fraction * detection_efficiency + false_rate)) / 2
        summaries = summarize(active_power, baseline_power, detected)
        for (name, value), (lower, upper), (offset, spread) in zip(
            zip(WATER_QUALITY, water), water_bounds, water_offsets,
        ):
            bias = offset if zone == "feeding" else 0
            summaries[name] = np.clip(rng.normal(value + bias, spread), lower, upper)
        features.update({f"{zone}_{name}": round(float(value), 6) for name, value in summaries.items()})
    for name in DIFFERENCES:
        features[f"delta_{name}"] = round(features[f"feeding_{name}"] - features[f"reference_{name}"], 6)
    features.update(feeding_minute_of_day=minute, estimated_feed_g=round(ration, 3), days_after_stocking=stage)
    return features, disturbance


def generate(output, seed):
    if CONFIG_PATH.is_file():
        config = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
        if (tuple(config["class_labels"]) != LABELS
                or config["acoustic"]["sample_rate_hz"] != SAMPLE_RATE
                or config["acoustic"]["analysis_band_hz"] != [200, 6000]):
            raise ValueError("SPAMS model configuration differs from this benchmark's versioned settings.")
    rng = np.random.Generator(np.random.PCG64(seed))
    schema = schema_for(seed)
    records = []
    for index, label in enumerate(LABELS):
        splits = rng.permutation(["train"] * 75 + ["test"] * 25)
        for split in splits:
            features, disturbance = simulate_event(rng, index)
            records.append({"dataset_type": "synthetic", "split": str(split), "label": label,
                            "disturbance": disturbance, **features})
    records = [records[index] for index in rng.permutation(len(records))]
    for index, record in enumerate(records, 1):
        record["event_id"] = f"syn-{index:04d}"
    output.mkdir(parents=True, exist_ok=True)
    events_path = output / "events.csv"
    with events_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=[*METADATA, *schema["features"]], lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    # Artifact keys must exactly match the inference validator's expected input.
    example = next(record for record in records if record["split"] == "train")
    schema["inference_example_event_id"] = example["event_id"]
    schema["numpy_version"] = np.__version__
    schema["events_sha256"] = hashlib.sha256(events_path.read_bytes()).hexdigest()
    for name, value in (
        ("schema.json", schema),
        ("event-features.json", {key: example[key] for key in schema["features"]}),
    ):
        with (output / name).open("w", newline="\n", encoding="utf-8") as handle:
            json.dump(value, handle, indent=2, allow_nan=False)
            handle.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    default_output = SCRIPT_DIR / "data" / "synthetic" if CONFIG_PATH.is_file() else Path.cwd()
    parser.add_argument("--output-dir", type=Path, default=default_output)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    generate(args.output_dir, args.seed)
