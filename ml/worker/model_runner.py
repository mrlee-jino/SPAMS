"""Load the immutable synthetic V2 model and return its uncalibrated scores."""

import joblib
from sklearn.ensemble import RandomForestClassifier
from sklearn.pipeline import Pipeline
from sklearn.utils.validation import check_is_fitted

from .config import MODEL_PATH, MODEL_VERSION, load_model_contract


def load_model():
    bundle = joblib.load(MODEL_PATH)
    if not isinstance(bundle, dict) or set(bundle) != {"pipeline", "metadata"}:
        raise ValueError("Frozen model bundle has an unexpected structure.")
    pipeline, bundle_metadata = bundle["pipeline"], bundle["metadata"]
    if not isinstance(pipeline, Pipeline) or not isinstance(
        pipeline.named_steps.get("forest"), RandomForestClassifier
    ):
        raise ValueError("Frozen model bundle does not contain a Random Forest pipeline.")
    check_is_fitted(pipeline)
    features, metadata, _ = load_model_contract()
    if bundle_metadata != metadata or pipeline.n_features_in_ != len(features):
        raise ValueError("Model bundle, JSON metadata, and frozen feature schema disagree.")
    return pipeline, metadata, features


def predict_features(pipeline, metadata, features: dict[str, float]) -> dict:
    ordered, _, _ = load_model_contract()
    if list(features) != ordered:
        raise ValueError("Inference input keys are not in the exact frozen order.")
    model_features = metadata["schema"]["features"]
    prediction = str(pipeline.predict([[features[name] for name in model_features]])[0])
    scores = pipeline.predict_proba([[features[name] for name in model_features]])[0]
    score_by_class = {
        str(label): float(score)
        for label, score in zip(pipeline.classes_, scores, strict=True)
    }
    return {
        "predicted_response": prediction,
        "class_scores": {
            label: score_by_class[label] for label in metadata["class_labels"]
        },
        "score_kind": "uncalibrated Random Forest mean class scores",
        "model_version": MODEL_VERSION,
        "model_provenance": "synthetic-only",
        "deployment_status": "experimental-generated-demo",
    }
