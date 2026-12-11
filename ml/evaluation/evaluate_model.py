"""Report performance on the saved model's original held-out events."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np
from sklearn.metrics import accuracy_score, confusion_matrix, precision_recall_fscore_support

from ..inference.predict import load_bundle
from ..validate_dataset import ROOT, add_dataset_arguments, validate_dataset


def write_report(pipeline, metadata, dataset):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from sklearn.metrics import ConfusionMatrixDisplay

    labels = metadata["class_labels"]
    test = dataset.partitions["test"]
    predicted = pipeline.predict(test.features)
    precision, recall, f1, support = precision_recall_fscore_support(
        test.labels, predicted, labels=labels, zero_division=0,
    )
    matrix = confusion_matrix(test.labels, predicted, labels=labels)
    features = metadata["schema"]["features"]
    importance = dict(zip(features, pipeline.named_steps["forest"].feature_importances_.tolist()))
    scope = {
        "synthetic": "Experimental pipeline validation on synthetic events; no biological or field validation.",
        "actual": "Held-out actual events from the supplied dataset; generalization depends on the study design.",
    }[metadata["dataset_type"]]
    summary = {
        "scope": scope,
        "dataset_type": metadata["dataset_type"],
        "dataset_sha256": dataset.digest,
        "run_id": metadata["run_id"],
        "accuracy": accuracy_score(test.labels, predicted),
        "balanced_accuracy": float(np.mean(recall[support > 0])),
        "macro_precision": float(precision.mean()),
        "macro_recall": float(recall.mean()),
        "macro_f1": float(f1.mean()),
        "macro_average_scope": "All four configured classes; undefined per-class metrics are recorded as 0.",
        "balanced_accuracy_scope": "Mean recall across classes present in the test partition.",
        "per_class": {
            label: {"precision": float(p), "recall": float(r), "f1": float(f), "support": int(n)}
            for label, p, r, f, n in zip(labels, precision, recall, f1, support)
        },
        "confusion_matrix": {"labels": labels, "actual_by_predicted": matrix.tolist()},
        "class_distribution": dataset.distribution,
        "feature_importance": importance,
    }
    output = ROOT / "reports" / metadata["dataset_type"] / metadata["run_id"]
    output.mkdir(parents=True, exist_ok=True)
    (output / "metrics.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    figure, axis = plt.subplots(figsize=(10, 6), layout="constrained")
    ConfusionMatrixDisplay(matrix, display_labels=labels).plot(
        ax=axis, colorbar=False, xticks_rotation=25, cmap="Blues",
    )
    axis.set_title(f"Event confusion matrix · {metadata['dataset_type']}")
    figure.savefig(output / "confusion-matrix.png", dpi=150)
    plt.close(figure)

    top = sorted(importance.items(), key=lambda pair: pair[1], reverse=True)[:20]
    figure, axis = plt.subplots(figsize=(10, max(3, len(top) * 0.32)), layout="constrained")
    axis.barh([name for name, _ in top][::-1], [value for _, value in top][::-1])
    axis.set_xlabel("Mean decrease in impurity")
    axis.set_title(f"Top feature importances · {metadata['dataset_type']}")
    figure.savefig(output / "feature-importance.png", dpi=150)
    plt.close(figure)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_dataset_arguments(parser, schema_required=False)
    parser.add_argument("--model", type=Path, required=True)
    args = parser.parse_args()
    try:
        pipeline, metadata = load_bundle(args.model)
        if metadata["dataset_type"] != args.dataset_type:
            raise ValueError("Requested dataset type does not match the model.")
        dataset = validate_dataset(args.dataset, args.dataset_type, metadata["schema"], metadata,
                                   args.manuscript_split)
        if dataset.digest != metadata["dataset_sha256"]:
            raise ValueError("Evaluation requires the original CSV and held-out split used by this run.")
        report = write_report(pipeline, metadata, dataset)
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(1, f"Evaluation failed: {error}\n")
    print(f"Saved evaluation to {report}")


if __name__ == "__main__":
    main()
