"""Run the study Random Forest on a quality-screened event and optionally publish it."""

import argparse
import json
import math
import os
import sys
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from uuid import UUID
from warnings import catch_warnings, filterwarnings

import joblib
from sklearn.ensemble import RandomForestClassifier
from sklearn.utils.validation import check_is_fitted

CLASSES = ("no_detectable", "weak", "moderate", "strong")


def classify(model, manifest, event):
    if not isinstance(model, RandomForestClassifier):
        raise ValueError("Expected the fitted study RandomForestClassifier.")
    check_is_fitted(model)
    if (
        len(model.estimators_) != 200
        or model.max_depth is not None
        or model.min_samples_leaf != 2
        or model.class_weight != "balanced"
        or model.random_state != 42
    ):
        raise ValueError("The fitted forest does not match the manuscript settings.")

    order = manifest["feature_order"]
    if (
        not isinstance(order, list)
        or any(not isinstance(name, str) or not name for name in order)
        or len(set(order)) != model.n_features_in_
        or len(order) != model.n_features_in_
        or list(getattr(model, "feature_names_in_", order)) != order
    ):
        raise ValueError("Feature order must match the fitted forest.")
    labels = manifest["class_map"]
    classes = [str(label) for label in model.classes_]
    if len(classes) != 4 or set(labels) != set(classes) or set(labels.values()) != set(CLASSES):
        raise ValueError("Map each fitted class to one of the four study response classes.")

    features = event["features"]
    if not isinstance(features, dict) or features.keys() != set(order):
        raise ValueError("Event features must match the manifest exactly.")
    values = [features[name] for name in order]
    if any(type(value) not in (float, int) or not math.isfinite(value) for value in values):
        raise ValueError("All event features must be finite numbers.")
    event_at = datetime.fromisoformat(event["event_at"])
    if event_at.utcoffset() is None:
        raise ValueError("Event time must include a time zone.")
    consensus = event.get("consensus_label")
    if consensus is not None and consensus not in CLASSES:
        raise ValueError("Unknown observer consensus label.")
    for value in (manifest["model_version"], event["event_id"]):
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= 100:
            raise ValueError("Event ID and model version must contain 1 to 100 characters.")

    inputs = [values]
    with catch_warnings():
        # The manifest and fitted column order were already checked above.
        filterwarnings(
            "ignore",
            message=r"X does not have valid feature names, but RandomForestClassifier was fitted with feature names",
            category=UserWarning,
        )
        prediction = labels[str(model.predict(inputs)[0])]
    votes = dict.fromkeys(CLASSES, 0)
    for tree in model.estimators_:
        class_index = int(tree.predict(inputs)[0])
        votes[labels[classes[class_index]]] += 1
    return {
        "gateway_id": str(UUID(event["gateway_id"])),
        "event_id": event["event_id"].strip(),
        "event_at": event_at.isoformat(),
        "classified_at": datetime.now().astimezone().isoformat(),
        "model_version": manifest["model_version"].strip(),
        "response_class": prediction,
        "consensus_label": consensus,
        "tree_votes": list(votes.values()),
    }


def publish(result):
    url = os.environ["SUPABASE_URL"].rstrip("/")
    key = os.environ["SUPABASE_SECRET_KEY"]
    parsed = urlsplit(url)
    if parsed.scheme != "https" and not (
        parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1", "::1")
    ):
        raise ValueError("Use an HTTPS Supabase URL or a local development instance.")
    headers = {
        "apikey": key,
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates,return=minimal",
    }
    if not key.startswith("sb_secret_"):
        headers["Authorization"] = f"Bearer {key}"
    request = Request(
        f"{url}/rest/v1/feeding_predictions?on_conflict=gateway_id,event_id,model_version",
        data=json.dumps(result).encode(),
        headers=headers,
    )
    try:
        with urlopen(request, timeout=15):
            pass
    except HTTPError as error:
        raise ValueError(f"Supabase rejected the prediction (HTTP {error.code}).") from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path, help="Trusted local joblib model from the study")
    parser.add_argument("manifest", type=Path, help="Model version, fitted feature order and class map")
    parser.add_argument("event", type=Path, help="One quality-screened event feature vector")
    parser.add_argument("--publish", action="store_true", help="Write the prediction to Supabase")
    args = parser.parse_args()
    try:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
        event = json.loads(args.event.read_text(encoding="utf-8-sig"))
        result = classify(joblib.load(args.model), manifest, event)
        if args.publish:
            publish(result)
    except (OSError, KeyError, TypeError, ValueError, OverflowError) as error:
        print(f"Classification failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
