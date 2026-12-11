"""Development-only V2 feature ablation and learning-curve experiments."""

import argparse
import csv
import json
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from uuid import uuid4

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import balanced_accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import RepeatedStratifiedKFold, cross_validate

from ..validate_dataset import CONFIG, ROOT, load_json, validate_dataset

SEED = 42
N_SPLITS = 5
N_REPEATS = 3
LABELS = ("No Detectable Response", "Weak Response", "Moderate Response", "Strong Response")
CONTEXT = ("feeding_minute_of_day", "estimated_feed_g", "days_after_stocking")


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def write_csv(path, records):
    headers = list(dict.fromkeys(key for row in records for key in row))
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=headers)
        writer.writeheader()
        writer.writerows(records)


def feature_groups(names):
    temporal = {
        "feeding_active_window_ratio", "feeding_longest_active_run_s", "feeding_rms_sd",
        "feeding_acoustic_event_rate_sd_per_min", "reference_active_window_ratio",
        "reference_longest_active_run_s", "reference_rms_sd",
        "reference_acoustic_event_rate_sd_per_min", "delta_active_window_ratio",
        "delta_longest_active_run_s", "delta_rms_sd",
    }
    original = [name for name in names if name not in temporal]
    if len(original) != 42:
        raise ValueError("The V2 export must contain 42 original features and 11 temporal features.")
    feeding = [name for name in names if name.startswith("feeding_")]
    water = [name for name in names if name.endswith(("_temperature_c", "_ph", "_tds_ppm", "_turbidity_ntu"))]
    acoustic_temporal = [
        name for name in names
        if name not in water and name not in CONTEXT
        and name not in {"feeding_temperature_c", "feeding_ph", "feeding_tds_ppm", "feeding_turbidity_ntu"}
    ]
    return {
        "A": (original, "Original 42 V1-style features"),
        "B": (names, "All 53 V2 features"),
        "C": (feeding, "Feeding-node features only"),
        "D": ([name for name in names if not name.startswith("delta_")], "Both nodes without derived delta features"),
        "E": (names, "Both nodes with derived delta features"),
        "F": (acoustic_temporal, "Acoustic and temporal features without water quality or context"),
        "G": (water, "Water-quality features only"),
        "H": (list(CONTEXT), "Contextual features only"),
    }


def calculate_scores(actual, predicted):
    ranks_actual = np.asarray([LABELS.index(value) for value in actual])
    ranks_predicted = np.asarray([LABELS.index(value) for value in predicted])
    distance = np.abs(ranks_actual - ranks_predicted)
    moderate_recall = recall_score(actual, predicted, labels=["Moderate Response"], average=None, zero_division=0)[0]
    return {
        "accuracy": float(np.mean(actual == predicted)),
        "balanced_accuracy": float(balanced_accuracy_score(actual, predicted)),
        "macro_precision": float(precision_score(actual, predicted, labels=LABELS, average="macro", zero_division=0)),
        "macro_recall": float(recall_score(actual, predicted, labels=LABELS, average="macro", zero_division=0)),
        "macro_f1": float(f1_score(actual, predicted, labels=LABELS, average="macro", zero_division=0)),
        "recall_moderate": float(moderate_recall),
        "ordinal_mae": float(distance.mean()),
        "within_one_category_pct": float(100 * np.mean(distance <= 1)),
    }


def cross_validate_group(feature_names, names, x, y, folds, parameters):
    columns = [names.index(name) for name in feature_names]
    scores = cross_validate(
        RandomForestClassifier(**parameters),
        x[:, columns],
        y,
        cv=folds,
        scoring={
            "accuracy": "accuracy",
            "balanced_accuracy": "balanced_accuracy",
            "macro_precision": "precision_macro",
            "macro_recall": "recall_macro",
            "macro_f1": "f1_macro",
        },
        n_jobs=-1,
        return_estimator=True,
        error_score="raise",
    )
    moderate = []
    per_class = {label: [] for label in LABELS}
    ordinal_mae = []
    within_one = []
    for estimator, (_, validation) in zip(scores["estimator"], folds, strict=True):
        predicted = estimator.predict(x[:, columns][validation])
        fold_scores = calculate_scores(y[validation], predicted)
        moderate.append(fold_scores["recall_moderate"])
        ordinal_mae.append(fold_scores["ordinal_mae"])
        within_one.append(fold_scores["within_one_category_pct"])
        recalls = recall_score(
            y[validation], predicted, labels=LABELS, average=None, zero_division=0,
        )
        for label, recall in zip(LABELS, recalls, strict=True):
            per_class[label].append(float(recall))
    row = {
        "feature_count": len(columns),
        "feature_names": json.dumps(feature_names),
        "recall_moderate_mean": float(np.mean(moderate)),
        "recall_moderate_sd": float(np.std(moderate)),
    }
    recall_keys = ("recall_no_detectable", "recall_weak", "recall_moderate", "recall_strong")
    for label, key in zip(LABELS, recall_keys, strict=True):
        row[f"{key}_mean"] = float(np.mean(per_class[label]))
        row[f"{key}_sd"] = float(np.std(per_class[label]))
    row["ordinal_mae_mean"] = float(np.mean(ordinal_mae))
    row["ordinal_mae_sd"] = float(np.std(ordinal_mae))
    row["within_one_category_pct_mean"] = float(np.mean(within_one))
    row["within_one_category_pct_sd"] = float(np.std(within_one))
    for metric in ("accuracy", "balanced_accuracy", "macro_precision", "macro_recall", "macro_f1"):
        values = scores[f"test_{metric}"]
        row[f"{metric}_mean"] = float(np.mean(values))
        row[f"{metric}_sd"] = float(np.std(values))
    full_model = RandomForestClassifier(**parameters).fit(x[:, columns], y)
    full_scores = calculate_scores(y, full_model.predict(x[:, columns]))
    row["training_accuracy"] = full_scores["accuracy"]
    row["training_macro_f1"] = full_scores["macro_f1"]
    row["training_validation_accuracy_gap"] = row["training_accuracy"] - row["accuracy_mean"]
    row["training_validation_macro_f1_gap"] = row["training_macro_f1"] - row["macro_f1_mean"]
    return row, scores["estimator"], full_model


def learning_curve(x, y, folds, columns, parameters):
    records = []
    for size in (300, 600, 900, 1200):
        train_scores = []
        validation_scores = []
        quota = size // 4
        for index, (train, validation) in enumerate(folds):
            parts = []
            rng = np.random.default_rng(SEED + index)
            for label in LABELS:
                candidates = train[y[train] == label]
                parts.append(rng.choice(candidates, size=quota, replace=False))
            subset = np.sort(np.concatenate(parts))
            model = RandomForestClassifier(**parameters).fit(x[:, columns][subset], y[subset])
            train_scores.append(f1_score(
                y[subset], model.predict(x[:, columns][subset]),
                labels=LABELS, average="macro", zero_division=0,
            ))
            validation_scores.append(f1_score(
                y[validation], model.predict(x[:, columns][validation]),
                labels=LABELS, average="macro", zero_division=0,
            ))
        records.append({
            "n_train": size,
            "train_mean": float(np.mean(train_scores)),
            "train_sd": float(np.std(train_scores)),
            "validation_mean": float(np.mean(validation_scores)),
            "validation_sd": float(np.std(validation_scores)),
        })
    return records


def plot_learning(output, records):
    fig, ax = plt.subplots(figsize=(8, 5), layout="constrained")
    ax.plot([r["n_train"] for r in records], [r["train_mean"] for r in records], marker="o", label="Training subset")
    ax.plot([r["n_train"] for r in records], [r["validation_mean"] for r in records], marker="o", label="Validation folds")
    ax.set(xlabel="Stratified development events", ylabel="Macro F1", ylim=(0, 1),
           title="V2 learning curve · identical 15 folds")
    ax.legend()
    ax.grid(alpha=0.2)
    fig.savefig(output / "learning_curve.png", dpi=150)
    plt.close(fig)


def plot_moderate(output, rows):
    fig, ax = plt.subplots(figsize=(10, 5), layout="constrained")
    bars = ax.bar([row["feature_group"] for row in rows], [row["recall_moderate_mean"] for row in rows])
    ax.bar_label(bars, fmt="%.3f")
    ax.set(ylim=(0, 1), ylabel="Moderate Response recall", title="V2 development cross-validation")
    fig.savefig(output / "per_class_recall_comparison.png", dpi=150)
    plt.close(fig)


def plot_correlation(output, x, names):
    correlation = np.corrcoef(x, rowvar=False)
    fig, ax = plt.subplots(figsize=(16, 14), layout="constrained")
    image = ax.imshow(correlation, vmin=-1, vmax=1, cmap="RdBu_r")
    ax.set_xticks(range(len(names)), names, rotation=90, fontsize=6)
    ax.set_yticks(range(len(names)), names, fontsize=6)
    ax.set_title("V2 development feature correlation")
    fig.colorbar(image, ax=ax, shrink=0.75)
    fig.savefig(output / "feature_correlation.png", dpi=150)
    plt.close(fig)


def permutation_importance(output, estimators, folds, x, y, names):
    ranked_importances = np.zeros(len(names))
    for estimator, (_, validation) in zip(estimators[:N_SPLITS], folds[:N_SPLITS], strict=True):
        baseline = f1_score(y[validation], estimator.predict(x[validation]), labels=LABELS, average="macro", zero_division=0)
        rng = np.random.default_rng(SEED)
        for column in range(len(names)):
            shuffled = x[validation].copy()
            shuffled[:, column] = rng.permutation(shuffled[:, column])
            score = f1_score(y[validation], estimator.predict(shuffled), labels=LABELS, average="macro", zero_division=0)
            ranked_importances[column] += (baseline - score) / N_SPLITS
    ranked = sorted(
        [{"feature": name, "mean_macro_f1_decrease": float(value)}
         for name, value in zip(names, ranked_importances, strict=True)],
        key=lambda item: -item["mean_macro_f1_decrease"],
    )
    top = ranked[:18][::-1]
    fig, ax = plt.subplots(figsize=(10, 7), layout="constrained")
    ax.barh([item["feature"] for item in top], [item["mean_macro_f1_decrease"] for item in top], color="#356c88")
    ax.set_xlabel("Development validation macro F1 decrease")
    ax.set_title("Permutation importance · first repeat")
    fig.savefig(output / "permutation_importance.png", dpi=150)
    plt.close(fig)
    return ranked


def run(dataset_path, output):
    config = load_json(CONFIG)
    schema = load_json(Path(dataset_path).with_name("schema.json"))
    dataset = validate_dataset(dataset_path, "synthetic", schema, config)
    development = dataset.partitions["train"]
    x = development.features
    y = np.asarray(development.labels)
    names = schema["features"]
    groups = feature_groups(names)
    folds = list(RepeatedStratifiedKFold(
        n_splits=N_SPLITS, n_repeats=N_REPEATS, random_state=SEED,
    ).split(x, y))
    parameters = dict(config["parameters"])
    rows = []
    estimators = {}

    for group, (feature_names, description) in groups.items():
        print(f"Cross-validating V2 group {group}: {len(feature_names)} features", flush=True)
        row, group_estimators, _ = cross_validate_group(feature_names, names, x, y, folds, parameters)
        row.update({
            "feature_group": group,
            "description": description,
            "parameters": json.dumps(parameters),
        })
        rows.append(row)
        estimators[group] = group_estimators

    baseline = next(row for row in rows if row["feature_group"] == "A")
    eligible = [
        row for row in rows
        if row["macro_f1_mean"] >= baseline["macro_f1_mean"]
        and row["recall_moderate_mean"] >= baseline["recall_moderate_mean"] - 0.01
    ]
    selected = max(eligible, key=lambda row: (row["macro_f1_mean"], row["recall_moderate_mean"])) if eligible else max(
        rows, key=lambda row: (row["macro_f1_mean"], row["recall_moderate_mean"])
    )

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_id = f"{timestamp}-{uuid4().hex[:8]}"
    output.mkdir(parents=True, exist_ok=False)
    write_csv(output / "feature_ablation_results.csv", rows)
    write_csv(output / "model_comparison.csv", rows)
    write_csv(output / "cross_validation_results.csv", rows)

    selected_names = groups[selected["feature_group"]][0]
    selected_columns = [names.index(name) for name in selected_names]
    learning_records = learning_curve(x, y, folds, selected_columns, parameters)
    write_csv(output / "learning_curve.csv", learning_records)
    plot_learning(output, learning_records)
    plot_moderate(output, rows)
    plot_correlation(output, x[:, selected_columns], selected_names)
    ranked = permutation_importance(output, estimators[selected["feature_group"]], folds,
                                    x[:, selected_columns], y, selected_names)

    selection_rule = {
        "primary_metric": "macro_f1_mean",
        "secondary_metric": "recall_moderate_mean",
        "baseline_feature_group": "A",
        "rule": "Choose the highest macro F1 among candidates that improve the original 42-feature baseline macro F1 and reduce Moderate recall by no more than 1 percentage point.",
    }
    frozen = {
        "run_id": run_id,
        "selection_status": "frozen_from_development_only",
        "independent_test_status": "untouched_not_scored",
        "selection_rule": selection_rule,
        "selected_feature_group": selected["feature_group"],
        "selected_description": groups[selected["feature_group"]][1],
        "selected_feature_count": len(selected_names),
        "selected_features": selected_names,
        "parameters": parameters,
        "selection_metrics": {
            "macro_f1_mean": selected["macro_f1_mean"],
            "macro_f1_sd": selected["macro_f1_sd"],
            "recall_moderate_mean": selected["recall_moderate_mean"],
            "recall_moderate_sd": selected["recall_moderate_sd"],
        },
    }
    write_json(output / "frozen_candidate_config.json", frozen)

    diagnostics = {
        "scope": "Development-only V2 model selection. Independent test partition is untouched.",
        "run_id": run_id,
        "dataset_sha256": dataset.digest,
        "class_order": list(LABELS),
        "development_event_count": len(y),
        "test_event_count": len(dataset.partitions["test"].labels),
        "cv": {
            "n_splits": N_SPLITS,
            "n_repeats": N_REPEATS,
            "seed": SEED,
            "folds": [
                {"repeat": index // N_SPLITS + 1, "fold": index % N_SPLITS + 1,
                 "validation_event_ids": [development.event_ids[i] for i in validation]}
                for index, (_, validation) in enumerate(folds)
            ],
        },
        "feature_groups": {
            group: {"description": description, "feature_count": len(feature_names), "feature_names": feature_names}
            for group, (feature_names, description) in groups.items()
        },
        "feature_ablation": rows,
        "learning_curve": learning_records,
        "permutation_importance": ranked,
        "selected_candidate": frozen,
        "independent_test_evaluated": False,
        "dependency_versions": {name: version(name) for name in ("numpy", "scikit-learn", "matplotlib")},
    }
    write_json(output / "diagnostics.json", diagnostics)

    summary = [
        "# SPAMS V2 development-only model selection",
        "",
        "## Scope",
        "Used 1,500 development events and identical repeated stratified 5-fold folds.",
        "The 500-event independent test partition was not loaded into a model or evaluated.",
        "",
        "## Selection rule",
        "Macro F1 mean is primary. Candidates must improve the original 42-feature baseline macro F1",
        "and reduce Moderate recall by no more than 1 percentage point.",
        "",
        "## Feature ablations",
        "",
        "| Group | Features | Accuracy | Macro F1 | Moderate recall | Training accuracy | Training macro F1 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        *[
            f"| {row['feature_group']} | {row['feature_count']} | "
            f"{row['accuracy_mean']:.1%} ± {row['accuracy_sd']:.1%} | "
            f"{row['macro_f1_mean']:.1%} ± {row['macro_f1_sd']:.1%} | "
            f"{row['recall_moderate_mean']:.1%} ± {row['recall_moderate_sd']:.1%} | "
            f"{row['training_accuracy']:.1%} | {row['training_macro_f1']:.1%} |"
            for row in rows
        ],
        "",
        f"Selected: **group {selected['feature_group']}**, {selected['feature_count']} features, ",
        f"macro F1 {selected['macro_f1_mean']:.1%} ± {selected['macro_f1_sd']:.1%}, ",
        f"Moderate recall {selected['recall_moderate_mean']:.1%}.",
        "",
        "## Learning curve",
        "",
        "| Development events | Training macro F1 | Validation macro F1 |",
        "| ---: | ---: | ---: |",
        *[
            f"| {row['n_train']} | {row['train_mean']:.1%} ± {row['train_sd']:.1%} | "
            f"{row['validation_mean']:.1%} ± {row['validation_sd']:.1%} |"
            for row in learning_records
        ],
        "",
        "The learning curve reaches 1,200 events because each five-fold training partition contains 1,200 events.",
        "The 1,500-event full development result is the ablation cross-validation.",
        "",
        "## Limitations",
        "- Synthetic-only; no biological or field inference.",
        "- Repeated folds are reused observations and are not independent.",
        "- No independent test result is reported.",
        "- Simulated RMS is not calibrated underwater sound pressure.",
        "- No hyperparameter search was applied.",
    ]
    (output / "experiment_summary.md").write_text("\n".join(summary) + "\n", encoding="utf-8")
    print(f"Development-only V2 experiments saved to {output}", flush=True)
    print(json.dumps(frozen, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = args.output or ROOT / "reports" / "synthetic" / "v2" / f"{timestamp}-{uuid4().hex[:8]}"
    run(args.dataset, output)
