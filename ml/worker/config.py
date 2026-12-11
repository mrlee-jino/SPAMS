"""Frozen acquisition and model paths for the cloud-processing worker."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODEL_DIR = ROOT / "ml" / "models" / "synthetic" / "v2" / "20261211T032522Z-5713cd17"
MODEL_PATH = MODEL_DIR / "model.joblib"
MODEL_METADATA_PATH = MODEL_DIR / "metadata.json"
MODEL_SCHEMA_PATH = MODEL_DIR / "feature_schema.json"
CONFIG_PATH = ROOT / "ml" / "config" / "model_config.json"
DEFAULT_GENERATED_DIR = ROOT / "ml" / "data" / "generated_acquisition" / "v1"
SAMPLE_RATE_HZ = 16_000
ADC_BITS = 12
ADC_MIDPOINT = 2048
ADC_MAX = 4095
WINDOW_SECONDS = 5
SAMPLES_PER_WINDOW = SAMPLE_RATE_HZ * WINDOW_SECONDS
WINDOWS_PER_NODE = 50
BASELINE_WINDOWS = 10
ALIGNMENT_TOLERANCE_MS = 100
SAMPLE_FORMAT = "uint16_le"
MODEL_VERSION = "20261211T032522Z-5713cd17"
MODEL_PROVENANCE = "synthetic-only experimental demo; feature compatibility is unvalidated"


def load_model_contract():
    schema = json.loads(MODEL_SCHEMA_PATH.read_text(encoding="utf-8"))
    metadata = json.loads(MODEL_METADATA_PATH.read_text(encoding="utf-8"))
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    features = schema["features"]
    if len(features) != 42 or metadata["schema"]["features"] != features:
        raise ValueError("Frozen V2 model schema must contain the same ordered 42 features.")
    if metadata["dataset_type"] != "synthetic":
        raise ValueError("The configured demo model must identify as synthetic.")
    if metadata["class_labels"] != config["class_labels"]:
        raise ValueError("Model class labels do not match model_config.json.")
    return features, metadata, config
