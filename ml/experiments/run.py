"""Diagnose the saved SPAMS synthetic run and compare training-only models."""

import argparse
from collections import defaultdict
import csv
from datetime import datetime, timezone
from importlib.metadata import version
import json
from pathlib import Path

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import f1_score, make_scorer, recall_score
from sklearn.model_selection import RandomizedSearchCV, RepeatedStratifiedKFold, cross_validate

from ..inference.predict import load_bundle
from ..validate_dataset import CONFIG, ROOT, load_json, validate_dataset
from .diagnostics import (
    RECALL_KEYS, describe_features, feature_subsets, plot_features, plot_learning,
    scores, stratified_prefixes, validation_permutation,
)

RUN_ID = "20261211T011931Z-19520d03"
SEED = 42
N_SPLITS = 5
N_REPEATS = 3
GROUP_NAMES = {
    "A": "All features",
    "B": "Acoustics for both nodes and acoustic contrasts",
    "C": "Water quality for both nodes",
    "D": "Feeding-node acoustic and water-quality features",
    "E": "Both nodes without contrasts",
    "F": "Both nodes with contrasts",
    "G": "Activity counts and baseline contrasts",
}
PARAMETER_SPACE = {
    "n_estimators": [100, 200, 350, 500],
    "max_depth": [None, 4, 7, 12, 18],
    "min_samples_split": [2, 4, 8, 12, 20],
    "min_samples_leaf": [1, 2, 3, 5, 8, 12],
    "max_features": ["sqrt", "log2", 0.5, 1.0],
    "class_weight": [None, "balanced", "balanced_subsample"],
}


def json_text(value):
    return json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def write_csv(path, records):
    headers = list(dict.fromkeys(key for row in records for key in row))
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=headers)
        writer.writeheader()
        writer.writerows(records)


def cv_record(group, trial, parameters, fold_scores, scorers):
    row = {"feature_group": group, "trial": trial, "parameters": json.dumps(parameters)}
    for metric in scorers:
        values = fold_scores[metric]
        row[f"{metric}_mean"] = float(np.mean(values))
        row[f"{metric}_sd"] = float(np.std(values))
        for idx, score in enumerate(values):
            row[f"{metric}_r{idx // N_SPLITS + 1}_f{idx % N_SPLITS + 1}"] = float(score)
    return row


def optimize(x, y, names, labels, folds, params, jobs, iterations):
    scorers = {
        "accuracy": "accuracy", "balanced_accuracy": "balanced_accuracy",
        "macro_f1": make_scorer(f1_score, average="macro", labels=labels, zero_division=0),
        **{key: make_scorer(recall_score, average="macro", labels=[label], zero_division=0)
           for key, label in zip(RECALL_KEYS, labels, strict=True)},
    }
    subsets = feature_subsets(names)
    indices = {key: [names.index(name) for name in names_in_group]
               for key, names_in_group in subsets.items()}
    baseline = RandomForestClassifier(**params)
    fixed_rows = []
    baseline_models = None
    for key, columns in indices.items():
        print(f"Cross-validating {key} ({len(columns)} features)", flush=True)
        result = cross_validate(baseline, x[:, columns], y, cv=folds, scoring=scorers,
                                n_jobs=jobs, return_estimator=key == "A", error_score="raise")
        fixed_rows.append(cv_record(key, "manuscript_parameters", params,
                                    {s: result[f"test_{s}"] for s in scorers}, scorers))
        if key == "A":
            baseline_models = result["estimator"]

    best_fixed = max(fixed_rows, key=lambda row: row["macro_f1_mean"])
    group = best_fixed["feature_group"]
    print(f"Searching {iterations} parameter combinations on group {group}", flush=True)
    search = RandomizedSearchCV(
        baseline, PARAMETER_SPACE, n_iter=iterations, scoring=scorers, cv=folds,
        refit="macro_f1", random_state=SEED, n_jobs=jobs, error_score="raise",
    )
    search.fit(x[:, indices[group]], y)
    trials = []
    for index, parameters in enumerate(search.cv_results_["params"]):
        fold_scores = {
            metric: [search.cv_results_[f"split{i}_test_{metric}"][index] for i in range(len(folds))]
            for metric in scorers
        }
        trial = cv_record(group, f"random_search_{index + 1:02d}", parameters, fold_scores, scorers)
        trial["best_search_trial"] = bool(index == search.best_index_)
        trials.append(trial)
    best_tuned = trials[search.best_index_]
    if best_tuned["macro_f1_mean"] > best_fixed["macro_f1_mean"]:
        selected, model = best_tuned, search.best_estimator_
    else:
        selected = best_fixed
        model = baseline.fit(x[:, indices[group]], y)
    return {
        "fixed": fixed_rows, "trials": trials, "best_tuned": best_tuned,
        "best_fixed": best_fixed, "selected": selected, "selected_model": model,
        "subsets": subsets, "indices": indices, "baseline_models": baseline_models,
        "scorer": scorers["macro_f1"], "metric_names": list(scorers),
    }


def learning_curve(x, y, labels, folds, params, estimators, scorer):
    sizes = [40, 80, 120, 180, 240]
    results = defaultdict(lambda: ([], []))
    for index, (train, valid) in enumerate(folds):
        prefixes = stratified_prefixes(train, y, labels, sizes, np.random.default_rng(SEED + index))
        for size, subset in zip(sizes, prefixes, strict=True):
            model = estimators[index] if size == len(train) else RandomForestClassifier(
                **params).fit(x[subset], y[subset])
            train_scores, valid_scores = results[size]
            train_scores.append(scorer(model, x[subset], y[subset]))
            valid_scores.append(scorer(model, x[valid], y[valid]))
    return [
        {"n_train": size, "train_mean": float(np.mean(train)), "train_sd": float(np.std(train)),
         "validation_mean": float(np.mean(valid)), "validation_sd": float(np.std(valid))}
        for size, (train, valid) in results.items()
    ]


def disturbance_diagnostic(path, training, x, y, folds, estimators):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        contexts = {row["event_id"].strip(): row["disturbance"] for row in csv.DictReader(handle)
                    if row["split"].strip() == "train"}
    matches = np.zeros(len(y), dtype=bool)
    for estimator, (_, valid) in zip(estimators[:N_SPLITS], folds[:N_SPLITS], strict=True):
        matches[valid] = estimator.predict(x[valid]) == y[valid]
    buckets = defaultdict(list)
    for group, correct in zip((contexts[event_id] for event_id in training.event_ids), matches, strict=True):
        buckets[group].append(bool(correct))
    return {
        group: {"n": len(values), "accuracy": float(np.mean(values))}
        for group, values in sorted(buckets.items())
    }


def write_comparison(output, result, baseline_test, selected_test):
    comparisons = []
    for row in [*result["fixed"], result["best_tuned"]]:
        fixed_baseline = row is result["fixed"][0]
        selected = row is result["selected"]
        test_score = baseline_test if fixed_baseline else selected_test if selected else None
        record = {
            "feature_group": row["feature_group"], "trial": row["trial"],
            "features": len(result["subsets"][row["feature_group"]]),
            "selected_by_training_cv": selected, "parameters": row["parameters"],
            **{f"cv_{key}_{stat}": row[f"{key}_{stat}"]
               for key in result["metric_names"] for stat in ("mean", "sd")},
        }
        if test_score is not None:
            record.update({f"exploratory_test_{key}": test_score[key]
                           for key in ("accuracy", "balanced_accuracy", "macro_f1")})
            record.update({f"exploratory_test_{key}": metrics["recall"]
                           for key, metrics in zip(RECALL_KEYS, test_score["per_class"].values(), strict=True)})
        comparisons.append(record)
    write_csv(output / "model_comparison.csv", comparisons)


def write_summary(output, report, result):
    train, test = report["baseline_train"], report["baseline_exploratory_test"]
    candidate = report["selected_exploratory_test"]
    cv = result["fixed"][0]
    best = result["selected"]
    moderate = "Moderate Response"
    intervals = report["training_features"]["ranges"]["feeding_detected_events_per_min"]["by_class_p10_median_p90"]
    pairs = report["training_features"]["pairs_abs_r_ge_0_90"]
    water = result["fixed"][2]
    reduced = result["fixed"][-1]
    curves = report["learning_curve"]
    lines = [
        "# SPAMS synthetic model diagnostic",
        "",
        f"Saved model `{report['baseline_run_id']}` · 300 training and 100 previously inspected test events.",
        "These are results for the synthetic generator. Field accuracy requires independent field recordings.",
        "",
        "## Baseline and Moderate Response",
        "",
        f"The saved model scored **{train['accuracy']:.1%} training accuracy** and **{train['macro_f1']:.1%} training macro F1**, "
        f"versus **{test['accuracy']:.1%} exploratory test accuracy** and **{test['macro_f1']:.1%} test macro F1**. "
        f"The accuracy gap was **{100 * report['baseline_gap_train_minus_test']['accuracy']:.1f} percentage points**.",
        f"The same settings averaged **{cv['macro_f1_mean']:.1%} macro F1 ± {cv['macro_f1_sd']:.1%} SD** over the 15 training-only validation folds "
        f"({cv['accuracy_mean']:.1%} ± {cv['accuracy_sd']:.1%} accuracy). Fold SD describes variability across reused folds.",
        f"Baseline test ordinal error averaged **{test['ordinal_mae']:.2f} category steps**. "
        f"**{test['within_one_category_pct']:.1f}%** of predictions were correct or adjacent.",
        "",
        "| Response | Test precision | Test recall | Test F1 | Count |",
        "| --- | ---: | ---: | ---: | ---: |",
        *[f"| {label} | {m['precision']:.1%} | {m['recall']:.1%} | {m['f1']:.1%} | {m['support']} |"
          for label, m in test["per_class"].items()],
        "",
        f"Of 25 Moderate events, the saved model predicted None / Weak / Moderate / Strong "
        f"**{' / '.join(map(str, test['confusion_matrix'][2]))}** times. Errors on both sides point to overlapping measured signals.",
        "",
        "## What the generator and training data show",
        "",
        "The feeding-zone detector's 10th–90th percentile intervals overlap across neighboring classes. "
        "Moderate has an intermediate signal on average, but many individual events sit inside the Weak and Strong ranges.",
        "",
        "| Response | 10th percentile | Median | 90th percentile |",
        "| --- | ---: | ---: | ---: |",
        *[f"| {label} | {p10:.1f} | {median:.1f} | {p90:.1f} |" for label, (p10, median, p90) in intervals.items()],
        "",
        "The simulator draws Moderate's latent rate at a median of 28 events/min with log-space SD 0.65. "
        "Nominal feeding power at that median is 8.96e-5 versus 1.4e-4 median ambient power, before disturbance and sensor response. "
        "Rain and machinery add power, the transient detector misses signals in noise, and background transients can resemble activity. "
        "This explains why Moderate is hard to detect consistently. The disturbance comparison is descriptive and cannot isolate a causal noise effect.",
        "",
        "A separate sustained-activity or duty-cycle feature could help test the manuscript's distinction between intermittent and sustained response. "
        "The generator summarizes one mixed spectrum and detector rate per zone and lacks that temporal distinction.",
        "",
        f"Training rows had **{sum(report['training_features']['sanity_bound_violations'].values())}** violations of the documented generator bounds. "
        "These checks establish unit and range consistency. They cannot establish calibrated SPL, waveform realism, or sensor accuracy.",
        f"There were **{len(pairs)}** pairs with absolute Pearson correlation of at least 0.90. "
        "Both zones share an event water state and acoustic background. Subtraction features can be reconstructed from the two inputs. "
        "Permutation importance can understate any one variable when a related feature can substitute for it.",
        "",
        f"The water-only model averaged **{water['macro_f1_mean']:.1%} macro F1**. "
        f"The six activity and baseline features averaged **{reduced['macro_f1_mean']:.1%}**. "
        "IDs, split, provenance, disturbance flags and labels are outside the feature schema. The activity features still inherit "
        "the simulator's class-conditioned latent rate. That is an intentional synthetic signal and a shortcut risk for field transfer. "
        "Water quality and operational context have no direct class dependence in the generator.",
        "",
        "| Disturbance | Training validation events | Baseline accuracy, first repeat |",
        "| --- | ---: | ---: |",
        *[f"| {name} | {item['n']} | {item['accuracy']:.1%} |"
          for name, item in report["first_repeat_disturbance"].items()],
        "",
        f"The learning curve moved from **{curves[0]['validation_mean']:.1%}** validation macro F1 with {curves[0]['n_train']} events "
        f"to **{curves[-1]['validation_mean']:.1%}** with {curves[-1]['n_train']} events. At the largest size the fitted subset averaged "
        f"**{curves[-1]['train_mean']:.1%}**. The size points share folds and are useful for checking the direction and size of the gap.",
        "",
        "## Ablation and tuning",
        "",
        "| Group | Inputs | Features | CV accuracy | CV macro F1 ± SD | CV balanced accuracy | Recall None / Weak / Moderate / Strong |",
        "| --- | --- | ---: | ---: | ---: | ---: | --- |",
        *[f"| {row['feature_group']} | {GROUP_NAMES[row['feature_group']]} | {len(result['subsets'][row['feature_group']])} "
          f"| {row['accuracy_mean']:.1%} | {row['macro_f1_mean']:.1%} ± {row['macro_f1_sd']:.1%} "
          f"| {row['balanced_accuracy_mean']:.1%} | {' / '.join(format(row[key + '_mean'], '.1%') for key in RECALL_KEYS)} |"
          for row in result["fixed"]],
        "",
        f"Randomized search used {len(result['trials'])} combinations on group **{result['best_fixed']['feature_group']}**, "
        "the strongest fixed-settings ablation by training CV macro F1. All groups and search trials reused the same 15 folds.",
        f"The top search trial averaged **{result['best_tuned']['macro_f1_mean']:.1%} macro F1**. The selected configuration "
        f"was **{best['feature_group']} / {best['trial']}** at **{best['macro_f1_mean']:.1%} CV macro F1**.",
        f"Moderate recall averaged **{best['recall_moderate_mean']:.1%}** for the selected configuration, "
        f"versus **{cv['recall_moderate_mean']:.1%}** for the all-feature baseline and "
        f"**{result['best_fixed']['recall_moderate_mean']:.1%}** for the strongest fixed-settings group. "
        "Macro F1 was the selection metric, so the winner can score lower on an individual category.",
        f"Its exploratory test accuracy was **{candidate['accuracy']:.1%}**, macro F1 was **{candidate['macro_f1']:.1%}**, "
        f"and Moderate recall was **{candidate['per_class'][moderate]['recall']:.1%}**.",
        "",
        "Feature and parameter choices were frozen before scoring the previously inspected test rows. "
        "The CV score of the winner can be optimistic because the same folds guided selection. "
        "Use a fresh independently seeded synthetic test set for final synthetic evaluation. Include distinct simulated conditions "
        "if testing robustness. No new dataset was generated by this experiment.",
        "",
        "Exact feature membership, fold event IDs, learning-curve values, ordinal scores and the full permutation ranking are in "
        "`diagnostics.json`. The search candidates and per-fold scores are in `cross_validation_results.csv`.",
    ]
    (output / "experiment_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run(dataset_path, model_path, output, jobs, iterations):
    baseline_model, metadata = load_bundle(model_path)
    config = load_json(CONFIG)
    schema = metadata["schema"]
    dataset = validate_dataset(dataset_path, "synthetic", schema, config)
    if metadata["dataset_type"] != "synthetic" or metadata["dataset_sha256"] != dataset.digest:
        raise ValueError("The dataset must be the original synthetic CSV for the saved model.")
    if metadata["parameters"] != config["parameters"]:
        raise ValueError("The saved model settings differ from the manuscript configuration.")
    train, test = (dataset.partitions[key] for key in ("train", "test"))
    names, labels = schema["features"], config["class_labels"]
    if dataset.distribution != {"train": dict.fromkeys(labels, 75), "test": dict.fromkeys(labels, 25)}:
        raise ValueError("These experiments require the original 75/25 events per class.")

    x, y = train.features, np.asarray(train.labels)
    splitter = RepeatedStratifiedKFold(n_splits=N_SPLITS, n_repeats=N_REPEATS, random_state=SEED)
    folds = list(splitter.split(x, y))
    result = optimize(x, y, names, labels, folds, config["parameters"], jobs, iterations)
    selected_columns = result["indices"][result["selected"]["feature_group"]]
    baseline_train = scores(y, baseline_model.predict(x), labels)
    baseline_test = scores(test.labels, baseline_model.predict(test.features), labels)
    selected_test = scores(test.labels, result["selected_model"].predict(test.features[:, selected_columns]), labels)

    output.mkdir(parents=True, exist_ok=False)
    write_comparison(output, result, baseline_test, selected_test)
    write_csv(output / "cross_validation_results.csv", [*result["fixed"], *result["trials"]])
    print("Computing validation-fold permutation importance and learning curves", flush=True)
    description = describe_features(x, y, names, labels)
    plot_features(output, x, y, names, labels, description)
    ranked = validation_permutation(output, result["baseline_models"][:N_SPLITS], folds[:N_SPLITS],
                                    x, y, names, result["scorer"], SEED)
    points = learning_curve(x, y, labels, folds, config["parameters"],
                            result["baseline_models"], result["scorer"])
    plot_learning(output, points)
    diagnostics = {
        "scope": "Synthetic diagnostics. Previously inspected test results are exploratory.",
        "baseline_run_id": metadata["run_id"],
        "dataset_sha256": dataset.digest,
        "class_order": labels, "feature_order": names, "dataset_distribution": dataset.distribution,
        "model_config": config,
        "dependency_versions": {name: version(name) for name in ("numpy", "scikit-learn", "matplotlib")},
        "feature_subsets": {key: {"description": GROUP_NAMES[key], "features": values}
                            for key, values in result["subsets"].items()},
        "cv": {"n_splits": N_SPLITS, "n_repeats": N_REPEATS, "seed": SEED,
               "folds": [{"repeat": index // N_SPLITS + 1, "fold": index % N_SPLITS + 1,
                          "validation_event_ids": [train.event_ids[i] for i in validation]}
                         for index, (_, validation) in enumerate(folds)]},
        "search": {"parameter_space": PARAMETER_SPACE, "n_iter": iterations,
                   "best_tuned": result["best_tuned"], "selected": result["selected"]},
        "baseline_train": baseline_train, "baseline_exploratory_test": baseline_test,
        "baseline_gap_train_minus_test": {k: baseline_train[k] - baseline_test[k]
                                           for k in ("accuracy", "macro_f1")},
        "selected_exploratory_test": selected_test, "training_features": description,
        "learning_curve": points,
        "permutation_importance": {"metric": "macro_f1", "validation_folds": N_SPLITS,
                                   "permutations_per_fold": 4, "features": ranked},
        "first_repeat_disturbance": disturbance_diagnostic(
            dataset_path, train, x, y, folds, result["baseline_models"]),
    }
    (output / "diagnostics.json").write_text(json_text(diagnostics), encoding="utf-8")
    write_summary(output, diagnostics, result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=ROOT / "data/synthetic/events.csv")
    parser.add_argument("--model", type=Path, default=ROOT / "models/synthetic" / RUN_ID / "model.joblib")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--search-iterations", type=int, default=18)
    args = parser.parse_args()
    if args.jobs < 1 or not 1 <= args.search_iterations <= 500:
        parser.error("Use at least one job and 1–500 search iterations.")
    base = ROOT / "reports/synthetic/experiments"
    output = (args.output_dir or base / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")).resolve()
    if base.resolve() not in output.parents or output.exists():
        parser.error("Choose a new directory under ml/reports/synthetic/experiments/.")
    try:
        run(args.dataset, args.model, output, args.jobs, args.search_iterations)
    except (ValueError, OSError, csv.Error) as error:
        parser.exit(1, f"Experiment failed: {error}\n")
    print(f"Saved reports to {output}")
