"""Fit and evaluate the frozen V2 candidate exactly once."""

import argparse
import csv
import json
import platform
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from uuid import uuid4

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    ConfusionMatrixDisplay,
    accuracy_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
)
from sklearn.pipeline import Pipeline

from ..validate_dataset import CONFIG, ROOT, load_json, validate_dataset

LABELS = (
    "No Detectable Response",
    "Weak Response",
    "Moderate Response",
    "Strong Response",
)


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def write_csv(path, records):
    headers = list(dict.fromkeys(key for row in records for key in row))
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=headers)
        writer.writeheader()
        writer.writerows(records)


def ordinal_metrics(actual, predicted):
    ranks = np.asarray([LABELS.index(value) for value in actual])
    predicted_ranks = np.asarray([LABELS.index(value) for value in predicted])
    distance = np.abs(ranks - predicted_ranks)
    return float(distance.mean()), float(100 * np.mean(distance <= 1))


def run(dataset_path, experiment_dir):
    dataset_path = Path(dataset_path)
    experiment_dir = Path(experiment_dir)
    frozen = load_json(experiment_dir / "frozen_candidate_config.json")
    full_schema = load_json(dataset_path.with_name("schema.json"))
    config = load_json(CONFIG)
    dataset = validate_dataset(dataset_path, "synthetic", full_schema, config)

    names = frozen["selected_features"]
    if frozen["selected_feature_group"] != "A" or len(names) != 42:
        raise ValueError("The final run requires the frozen Group A 42-feature candidate.")
    if frozen["parameters"] != config["parameters"]:
        raise ValueError("Frozen hyperparameters differ from the manuscript baseline.")
    if dataset.digest != load_json(experiment_dir / "diagnostics.json")["dataset_sha256"]:
        raise ValueError("Dataset checksum differs from the frozen development experiment.")
    if len(dataset.partitions["train"].labels) != 1500 or len(dataset.partitions["test"].labels) != 500:
        raise ValueError("Frozen V2 partition sizes are not present.")
    if frozen["independent_test_status"] != "untouched_not_scored":
        raise ValueError("Frozen candidate does not confirm that test was untouched.")

    all_names = full_schema["features"]
    columns = [all_names.index(name) for name in names]
    training = dataset.partitions["train"]
    test = dataset.partitions["test"]
    pipeline = Pipeline([("forest", RandomForestClassifier(**frozen["parameters"]))])
    pipeline.fit(training.features[:, columns], training.labels)

    train_predicted = pipeline.predict(training.features[:, columns])
    test_predicted = pipeline.predict(test.features[:, columns])
    precision, recall, f1, support = precision_recall_fscore_support(
        test.labels, test_predicted, labels=LABELS, zero_division=0,
    )
    matrix = confusion_matrix(test.labels, test_predicted, labels=LABELS)
    ordinal_mae, adjacent_pct = ordinal_metrics(test.labels, test_predicted)
    train_accuracy = accuracy_score(training.labels, train_predicted)
    train_macro_f1 = f1_score(training.labels, train_predicted, average="macro", labels=LABELS, zero_division=0)
    test_accuracy = accuracy_score(test.labels, test_predicted)
    test_macro_f1 = f1_score(test.labels, test_predicted, average="macro", labels=LABELS, zero_division=0)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_id = f"{timestamp}-{uuid4().hex[:8]}"
    model_dir = ROOT / "models" / "synthetic" / "v2" / run_id
    report_dir = ROOT / "reports" / "synthetic" / "v2" / run_id
    model_dir.mkdir(parents=True, exist_ok=False)
    report_dir.mkdir(parents=True, exist_ok=False)

    model_schema = {
        "features": names,
        "schema_version": 2,
        "dataset_type": "synthetic",
    }
    metadata = {
        "format_version": 1,
        "run_id": run_id,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "dataset_type": "synthetic",
        "dataset_sha256": dataset.digest,
        "algorithm": "RandomForestClassifier",
        "parameters": frozen["parameters"],
        "class_labels": list(LABELS),
        "schema": model_schema,
        "class_distribution": dataset.distribution,
        "python_version": platform.python_version(),
        "dependencies": {
            name: version(name)
            for name in ("numpy", "scipy", "scikit-learn", "joblib", "matplotlib")
        },
        "training_provenance": {
            "partition": "train",
            "event_count": len(training.labels),
            "source": "ml/data/synthetic/v2/events.csv",
            "frozen_experiment_dir": str(experiment_dir),
            "feature_selection": "Frozen Group A original 42 V1-style features",
            "independent_test_evaluated": True,
            "synthetic_only": True,
        },
    }

    joblib.dump({"pipeline": pipeline, "metadata": metadata}, model_dir / "model.joblib")
    write_json(model_dir / "metadata.json", metadata)
    write_json(model_dir / "feature_schema.json", model_schema)
    write_json(model_dir / "frozen_candidate_config.json", frozen)

    per_class = {
        label: {
            "precision": float(p),
            "recall": float(r),
            "f1": float(f),
            "support": int(n),
        }
        for label, p, r, f, n in zip(LABELS, precision, recall, f1, support, strict=True)
    }
    weighted_f1 = f1_score(test.labels, test_predicted, average="weighted")
    metrics = {
        "scope": "Final experimental pipeline validation on the independent 500-event synthetic test partition.",
        "dataset_type": "synthetic",
        "dataset_sha256": dataset.digest,
        "run_id": run_id,
        "accuracy": float(test_accuracy),
        "balanced_accuracy": float(balanced_accuracy_score(test.labels, test_predicted)),
        "macro_precision": float(precision.mean()),
        "macro_recall": float(recall.mean()),
        "macro_f1": float(test_macro_f1),
        "weighted_f1": float(weighted_f1),
        "per_class": per_class,
        "confusion_matrix": {"labels": list(LABELS), "actual_by_predicted": matrix.tolist()},
        "ordinal_mae": ordinal_mae,
        "correct_or_adjacent_prediction_pct": adjacent_pct,
        "training": {
            "event_count": len(training.labels),
            "accuracy": float(train_accuracy),
            "macro_f1": float(train_macro_f1),
        },
        "test": {
            "event_count": len(test.labels),
            "accuracy": float(test_accuracy),
            "macro_f1": float(test_macro_f1),
        },
        "accuracy_gap_training_minus_test": float(train_accuracy - test_accuracy),
        "macro_f1_gap_training_minus_test": float(train_macro_f1 - test_macro_f1),
        "class_distribution": dataset.distribution,
        "feature_importance": dict(zip(
            names,
            pipeline.named_steps["forest"].feature_importances_.tolist(),
        )),
    }
    write_json(report_dir / "metrics.json", metrics)

    classification_rows = [
        {"class": label, **per_class[label]}
        for label in LABELS
    ]
    write_csv(report_dir / "classification_report.csv", classification_rows)

    fig, ax = plt.subplots(figsize=(10, 6), layout="constrained")
    ConfusionMatrixDisplay(matrix, display_labels=LABELS).plot(
        ax=ax, colorbar=False, xticks_rotation=25, cmap="Blues",
    )
    ax.set_title("V2 final synthetic event confusion matrix")
    fig.savefig(report_dir / "confusion-matrix.png", dpi=150)
    plt.close(fig)

    importance = sorted(zip(names, pipeline.named_steps["forest"].feature_importances_), key=lambda item: item[1], reverse=True)[:20]
    fig, ax = plt.subplots(figsize=(10, max(3, len(importance) * 0.32)), layout="constrained")
    ax.barh([name for name, _ in importance][::-1], [value for _, value in importance][::-1])
    ax.set_xlabel("Mean decrease in impurity")
    ax.set_title("Top 20 V2 feature importances · synthetic-only")
    fig.savefig(report_dir / "feature-importance.png", dpi=150)
    plt.close(fig)

    predictions = []
    probability = pipeline.predict_proba(test.features[:, columns])
    for row, actual, predicted, scores in zip(test.event_ids, test.labels, test_predicted, probability, strict=True):
        predictions.append({
            "event_id": row,
            "actual_label": actual,
            "predicted_label": predicted,
            **{
                f"score_{label}": float(score)
                for label, score in zip(pipeline.classes_.tolist(), scores, strict=True)
            },
        })
    write_csv(report_dir / "predictions.csv", predictions)

    example_index = 0
    example = {
        name: float(test.features[example_index, all_names.index(name)])
        for name in names
    }
    write_json(report_dir / "inference_example.json", example)

    summary = [
        "# SPAMS V2 final synthetic independent test evaluation",
        "",
        "## Scope",
        "",
        "Synthetic-only final model evaluation on 500 previously held-out V2 test events.",
        "No model selection or threshold tuning was performed after opening this partition.",
        "",
        "## Frozen model",
        "",
        "| Setting | Value |",
        "| --- | --- |",
        "| Feature group | A: original 42 V1-style features |",
        "| Trees | 200 |",
        "| max_depth | null |",
        "| min_samples_leaf | 2 |",
        "| class_weight | balanced |",
        "| random_state | 42 |",
        "| Training events | 1,500 |",
        "| Test events | 500 |",
        "",
        "## Independent test metrics",
        "",
        f"- Accuracy: {test_accuracy:.2%}",
        f"- Balanced accuracy: {balanced_accuracy_score(test.labels, test_predicted):.2%}",
        f"- Macro precision: {precision.mean():.2%}",
        f"- Macro recall: {recall.mean():.2%}",
        f"- Macro F1: {test_macro_f1:.2%}",
        f"- Weighted F1: {weighted_f1:.2%}",
        f"- Ordinal MAE: {ordinal_mae:.3f} categories",
        f"- Correct-or-adjacent: {adjacent_pct:.2f}%",
        f"- Training accuracy gap: {train_accuracy - test_accuracy:.2%}",
        f"- Training macro-F1 gap: {train_macro_f1 - test_macro_f1:.2%}",
        "",
        "## Per-class performance",
        "",
        "| Class | Precision | Recall | F1 | Support |",
        "| --- | ---: | ---: | ---: | ---: |",
        *[
            f"| {label} | {per_class[label]['precision']:.2%} | "
            f"{per_class[label]['recall']:.2%} | {per_class[label]['f1']:.2%} | "
            f"{per_class[label]['support']} |"
            for label in LABELS
        ],
        "",
        "## Confusion matrix",
        "",
        "| Actual \\ Predicted | " + " | ".join(LABELS) + " |",
        "| --- | " + " | ".join("---" for _ in LABELS) + " |",
        *[
            "| " + label + " | " + " | ".join(str(value) for value in matrix[index]) + " |"
            for index, label in enumerate(LABELS)
        ],
        "",
        "## Scientific interpretation",
        "",
        "These results describe the supplied synthetic generator only.",
        "They do not establish Nile tilapia feeding-response classification, calibrated acoustic measurement,"
        "or field generalization. The manuscript's reported results and V1 experiments used different methods.",
        "The test results were not used to tune or change the frozen model.",
    ]
    (report_dir / "evaluation_summary.md").write_text("\n".join(summary) + "\n", encoding="utf-8")

    verification = {
        "model": str(model_dir / "model.joblib"),
        "example_event_id": test.event_ids[example_index],
        "feature_count": len(names),
        "independent_test_evaluated": True,
    }
    write_json(report_dir / "offline_verification.json", verification)
    print(json.dumps(metrics, indent=2), flush=True)
    print(f"Saved final model to {model_dir}", flush=True)
    print(f"Saved final evaluation to {report_dir}", flush=True)
    print(f"Example inference input: {report_dir / 'inference_example.json'}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset")
    parser.add_argument("--experiment-dir", type=Path, required=True)
    args = parser.parse_args()
    run(args.dataset, args.experiment_dir)
