"""Classify a prepared feeding event locally using a trusted model bundle."""

import argparse
import json
from pathlib import Path
import re

import joblib
from sklearn.ensemble import RandomForestClassifier
from sklearn.pipeline import Pipeline
from sklearn.utils.validation import check_is_fitted

from ..validate_dataset import CONFIG, DATASET_TYPES, load_json, ordered_vector, validate_schema


def load_bundle(path):
    bundle = joblib.load(path)
    if not isinstance(bundle, dict) or set(bundle) != {"pipeline", "metadata"}:
        raise ValueError("Expected a model bundle produced by the SPAMS training CLI.")
    pipeline, metadata = bundle["pipeline"], bundle["metadata"]
    if not isinstance(pipeline, Pipeline) or not isinstance(
        pipeline.named_steps.get("forest"), RandomForestClassifier
    ):
        raise ValueError("Model bundle must contain a Random Forest pipeline.")
    if not isinstance(metadata, dict) or metadata.get("format_version") != 1:
        raise ValueError("Unsupported metadata format.")
    check_is_fitted(pipeline)
    features = validate_schema(metadata.get("schema"))
    if len(features) != pipeline.n_features_in_:
        raise ValueError("Saved feature schema does not match the fitted model.")
    if metadata.get("dataset_type") not in DATASET_TYPES:
        raise ValueError("Model bundle must identify its dataset type.")
    if not isinstance(metadata.get("run_id"), str) or not re.fullmatch(
        r"\d{8}T\d{6}Z-[a-f0-9]{8}", metadata["run_id"]
    ):
        raise ValueError("Invalid model run ID.")
    labels = load_json(CONFIG)["class_labels"]
    if metadata.get("class_labels") != labels or set(pipeline.classes_) != set(labels):
        raise ValueError("Saved model classes do not match the four study classes.")
    return pipeline, metadata


def predict_event(pipeline, metadata, event):
    inputs = ordered_vector(metadata["schema"]["features"], event).reshape(1, -1)
    scores = dict(zip(pipeline.classes_.tolist(), pipeline.predict_proba(inputs)[0].tolist()))
    return {
        "response_class": str(pipeline.predict(inputs)[0]),
        "class_scores": {label: scores[label] for label in metadata["class_labels"]},
        "score_kind": "Uncalibrated Random Forest mean class scores",
        "dataset_type": metadata["dataset_type"],
        "run_id": metadata["run_id"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path, help="Trusted local joblib bundle")
    parser.add_argument("event", type=Path, help="JSON object of feature names and numbers")
    args = parser.parse_args()
    try:
        pipeline, metadata = load_bundle(args.model)
        result = predict_event(pipeline, metadata, load_json(args.event))
    except (OSError, ValueError) as error:
        parser.exit(1, f"Prediction failed: {error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
