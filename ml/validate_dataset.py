"""Validate a CSV with one row per event and explicitly assigned partitions."""

import argparse
import csv
from dataclasses import dataclass
from hashlib import sha256
import io
import json
from pathlib import Path
import re

import numpy as np

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "config" / "model_config.json"
METADATA = {"event_id", "dataset_type", "split", "label"}
DATASET_TYPES = ("synthetic", "actual")
SPLITS = ("train", "test")


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def validate_schema(schema):
    features = schema.get("features") if isinstance(schema, dict) else None
    if not isinstance(features, list) or not features:
        raise ValueError("Schema must provide a nonempty ordered features list.")
    if any(not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_]*", name)
           for name in features):
        raise ValueError("Use lowercase snake_case feature names.")
    if len(set(features)) != len(features):
        raise ValueError("Feature names must be unique.")
    reserved = {
        "target", "class", "response_class", "response_label", "consensus_label",
        "partition", "provenance", "id",
    }
    forbidden = [name for name in features if name in METADATA | reserved
                 or name.endswith("_id") or name.startswith(("observer_", "label_", "target_"))]
    if forbidden:
        raise ValueError(f"Metadata or label fields cannot be features: {', '.join(forbidden)}")
    return features


def ordered_vector(features, values):
    if not isinstance(values, dict) or set(values) != set(features):
        raise ValueError("Feature keys must match the saved schema exactly.")
    if any(type(value) not in (int, float) for value in values.values()):
        raise ValueError("Every feature must be numeric.")
    try:
        vector = np.asarray([values[name] for name in features], dtype=np.float64)
    except (ValueError, OverflowError) as error:
        raise ValueError("Feature values must fit in a finite float64.") from error
    if not np.isfinite(vector).all():
        raise ValueError("Missing and non-finite features are invalid.")
    if np.any(np.abs(vector) > np.finfo(np.float32).max):
        raise ValueError("Feature exceeds the Random Forest's float32 input range.")
    return vector


@dataclass
class Partition:
    event_ids: list[str]
    features: np.ndarray
    labels: list[str]


@dataclass
class Dataset:
    partitions: dict[str, Partition]
    digest: str
    distribution: dict[str, dict[str, int]]


def validate_dataset(path, dataset_type, schema, config, manuscript_split=False):
    if dataset_type not in DATASET_TYPES:
        raise ValueError("Dataset type must be synthetic or actual.")
    features = validate_schema(schema)
    raw = Path(path).read_bytes()
    rows = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    columns = rows.fieldnames
    if not columns or len(set(columns)) != len(columns):
        raise ValueError("CSV must have unique column headers.")
    missing = (METADATA | set(features)) - set(columns)
    if missing:
        raise ValueError(f"Missing CSV columns: {', '.join(sorted(missing))}")

    entries = {split: [] for split in SPLITS}
    counts = {split: dict.fromkeys(config["class_labels"], 0) for split in SPLITS}
    ids = set()
    vector_splits = {}
    for row in rows:
        line = rows.line_num
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"Line {line}: field count does not match the header.")
        event_id = row["event_id"].strip()
        key = event_id.casefold()
        if not key or key in ids:
            raise ValueError(f"Line {line}: missing or duplicate feeding-event ID.")
        ids.add(key)
        split, label = row["split"].strip(), row["label"].strip()
        if row["dataset_type"].strip() != dataset_type:
            raise ValueError(f"Line {line}: mixed or incorrect dataset provenance.")
        if split not in SPLITS or label not in counts[split]:
            raise ValueError(f"Line {line}: invalid split or classification label.")
        try:
            values = ordered_vector(features, {name: float(row[name]) for name in features})
        except ValueError as error:
            raise ValueError(f"Line {line}: missing, invalid or non-finite feature.") from error
        fingerprint = tuple(values)
        if vector_splits.setdefault(fingerprint, split) != split:
            raise ValueError(f"Line {line}: identical feature vector across splits; review possible leakage.")
        counts[split][label] += 1
        entries[split].append((event_id, values, label))

    partitions = {}
    for split, records in entries.items():
        if not records:
            raise ValueError(f"The {split} partition is empty.")
        if manuscript_split and len(records) != config["manuscript_split"][split]:
            raise ValueError(f"The manuscript {split} partition requires {config['manuscript_split'][split]} events.")
        event_ids, matrix, labels = zip(*records)
        partitions[split] = Partition(list(event_ids), np.stack(matrix), list(labels))
    if any(count == 0 for count in counts["train"].values()):
        raise ValueError("The training partition must contain all four classes.")
    return Dataset(partitions, sha256(raw).hexdigest(), counts)


def add_dataset_arguments(parser, *, schema_required=True):
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--dataset-type", choices=DATASET_TYPES, required=True)
    if schema_required:
        parser.add_argument("--schema", type=Path, required=True)
    parser.add_argument("--manuscript-split", action="store_true")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_dataset_arguments(parser)
    args = parser.parse_args()
    try:
        schema = load_json(args.schema)
        dataset = validate_dataset(args.dataset, args.dataset_type, schema, load_json(CONFIG), args.manuscript_split)
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(1, f"Dataset validation failed: {error}\n")
    print(json.dumps({"dataset_type": args.dataset_type,
                      "feature_count": len(schema["features"]),
                      "class_distribution": dataset.distribution}, indent=2))


if __name__ == "__main__":
    main()
