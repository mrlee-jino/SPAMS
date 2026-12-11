"""Train one event-level Random Forest on an explicitly partitioned CSV."""

import argparse
import csv
from datetime import datetime, timezone
from importlib.metadata import version
import json
import platform
from uuid import uuid4

import joblib
from sklearn.ensemble import RandomForestClassifier
from sklearn.pipeline import Pipeline

from ..evaluation.evaluate_model import write_report
from ..validate_dataset import CONFIG, ROOT, add_dataset_arguments, load_json, validate_dataset


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_dataset_arguments(parser)
    args = parser.parse_args()
    try:
        config, schema = load_json(CONFIG), load_json(args.schema)
        dataset = validate_dataset(args.dataset, args.dataset_type, schema, config, args.manuscript_split)
        pipeline = Pipeline([("forest", RandomForestClassifier(**config["parameters"]))])
        training = dataset.partitions["train"]
        pipeline.fit(training.features, training.labels)
        now = datetime.now(timezone.utc)
        run_id = f"{now:%Y%m%dT%H%M%SZ}-{uuid4().hex[:8]}"
        metadata = {
            "format_version": 1,
            "run_id": run_id,
            "trained_at": now.isoformat(),
            "dataset_type": args.dataset_type,
            "dataset_sha256": dataset.digest,
            "algorithm": config["algorithm"],
            "parameters": config["parameters"],
            "class_labels": config["class_labels"],
            "schema": schema,
            "class_distribution": dataset.distribution,
            "manuscript_split": config["manuscript_split"],
            "python_version": platform.python_version(),
            "dependencies": {name: version(name) for name in ("numpy", "scipy", "scikit-learn", "joblib")},
        }
        report = write_report(pipeline, metadata, dataset)
        output = ROOT / "models" / args.dataset_type / run_id
        output.mkdir(parents=True)
        joblib.dump({"pipeline": pipeline, "metadata": metadata}, output / "model.joblib")
        (output / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        (output / "feature_schema.json").write_text(json.dumps(schema, indent=2), encoding="utf-8")
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(1, f"Training failed: {error}\n")
    print(f"Saved model to {output} and evaluation to {report}")


if __name__ == "__main__":
    main()
