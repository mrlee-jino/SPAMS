"""Combine paired node features and generated water/context into model order."""

import math

from .config import load_model_contract
from .waveform_loader import LoadedEvent
from .acoustic_features import extract_node_features


def build_event_features(event: LoadedEvent) -> tuple[dict[str, float], dict]:
    manifest = event.manifest
    feeding, feeding_quality = extract_node_features(event.windows["feeding"])
    reference, reference_quality = extract_node_features(event.windows["reference"])
    water = manifest["water_quality"]
    context = manifest["feeding_context"]
    values = {}
    for role, source in (("feeding", feeding), ("reference", reference)):
        for feature in (
            "rms", "zcr", "centroid_hz", "bandwidth_hz", "rolloff85_hz",
            "dominant_hz", "spectral_entropy", "mfcc_1", "mfcc_2", "mfcc_3",
            "mfcc_4", "detected_events_per_min", "baseline_contrast_db",
        ):
            values[f"{role}_{feature}"] = float(source[feature])
        for feature in ("temperature_c", "ph", "tds_ppm", "turbidity_ntu"):
            values[f"{role}_{feature}"] = float(water[role][feature])
    for feature in ("rms", "centroid_hz", "spectral_entropy", "detected_events_per_min", "baseline_contrast_db"):
        values[f"delta_{feature}"] = values[f"feeding_{feature}"] - values[f"reference_{feature}"]
    for feature in ("feeding_minute_of_day", "estimated_feed_g", "days_after_stocking"):
        values[feature] = float(context[feature])
    ordered, _, _ = load_model_contract()
    if set(values) != set(ordered) or len(values) != 42:
        missing, extra = set(ordered) - set(values), set(values) - set(ordered)
        raise ValueError(f"Extracted model schema mismatch; missing={sorted(missing)}, extra={sorted(extra)}.")
    features = {name: values[name] for name in ordered}
    if not all(math.isfinite(value) for value in features.values()):
        raise ValueError("Model features must all be finite.")
    return features, {
        "feeding": feeding,
        "reference": reference,
        "signal_quality": {"feeding": feeding_quality, "reference": reference_quality},
        "data_provenance": manifest["data_provenance"],
    }
