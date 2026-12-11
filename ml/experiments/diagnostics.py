"""Descriptive, ordinal and graphical diagnostics for the SPAMS benchmark."""

from itertools import combinations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.inspection import permutation_importance
from sklearn.metrics import (
    accuracy_score, confusion_matrix, precision_recall_fscore_support,
)

from ..generate_synthetic_data import ACOUSTIC, CONTEXT, DIFFERENCES, WATER_QUALITY

RECALL_KEYS = ("recall_no_detectable", "recall_weak", "recall_moderate", "recall_strong")
SIGNALS = (
    "feeding_detected_events_per_min", "reference_detected_events_per_min",
    "delta_detected_events_per_min", "feeding_baseline_contrast_db",
    "reference_baseline_contrast_db", "delta_baseline_contrast_db",
)


def feature_subsets(features):
    nodes = ("feeding", "reference")
    acoustic = {f"{zone}_{name}" for zone in nodes for name in ACOUSTIC}
    water = {f"{zone}_{name}" for zone in nodes for name in WATER_QUALITY}
    fusion = {f"delta_{name}" for name in DIFFERENCES}
    expected = acoustic | water | fusion | CONTEXT.keys()
    if set(features) != expected or len(features) != len(expected):
        raise ValueError("The benchmark schema differs from the explicit ablation definitions.")
    groups = {
        "A": expected,
        "B": acoustic | fusion,
        "C": water,
        "D": {name for name in acoustic | water if name.startswith("feeding_")},
        "E": acoustic | water,
        "F": acoustic | water | fusion,
        "G": set(SIGNALS),
    }
    return {key: [name for name in features if name in selected] for key, selected in groups.items()}


def scores(actual, predicted, labels):
    precision, recall, f1, support = precision_recall_fscore_support(
        actual, predicted, labels=labels, zero_division=0,
    )
    ranks = {label: rank for rank, label in enumerate(labels)}
    distance = np.abs([ranks[a] - ranks[b] for a, b in zip(actual, predicted, strict=True)])
    return {
        "accuracy": float(accuracy_score(actual, predicted)),
        "balanced_accuracy": float(recall[support > 0].mean()),
        "macro_precision": float(precision.mean()),
        "macro_recall": float(recall.mean()),
        "macro_f1": float(f1.mean()),
        "ordinal_mae": float(distance.mean()),
        "within_one_category_pct": float(100 * (distance <= 1).mean()),
        "per_class": {
            label: {"precision": float(p), "recall": float(r), "f1": float(f), "support": int(n)}
            for label, p, r, f, n in zip(labels, precision, recall, f1, support, strict=True)
        },
        "confusion_matrix": confusion_matrix(actual, predicted, labels=labels).tolist(),
    }


def describe_features(x, y, names, labels):
    correlations = np.corrcoef(x, rowvar=False)
    pairs = sorted(
        ((names[i], names[j], float(correlations[i, j]))
         for i, j in combinations(range(len(names)), 2) if abs(correlations[i, j]) >= 0.9),
        key=lambda pair: -abs(pair[2]),
    )
    ranges = {}
    for index, name in enumerate(names):
        ranges[name] = {
            "range": [float(x[:, index].min()), float(x[:, index].max())],
            "by_class_p10_median_p90": {
                label: np.percentile(x[y == label, index], [10, 50, 90]).tolist()
                for label in labels
            },
        }
    bounds = {
        "temperature_c": (25, 32), "ph": (6.5, 8.5), "tds_ppm": (90, 320),
        "turbidity_ntu": (5, 85), "rms": (0, 1), "zcr": (0, 1),
        "centroid_hz": (200, 6000), "bandwidth_hz": (0, 2900),
        "rolloff85_hz": (200, 6000), "dominant_hz": (200, 6000),
        "spectral_entropy": (0, 1), "detected_events_per_min": (0, np.inf),
    }
    violations = {}
    for zone in ("feeding", "reference"):
        for suffix, (low, high) in bounds.items():
            name = f"{zone}_{suffix}"
            values = x[:, names.index(name)]
            violations[name] = int(((values < low) | (values > high)).sum())
    for name, (low, high) in {
        "feeding_minute_of_day": (360, 1080), "estimated_feed_g": (25, 450),
        "days_after_stocking": (25, 120),
    }.items():
        values = x[:, names.index(name)]
        violations[name] = int(((values < low) | (values > high)).sum())
    deltas = {
        name: float(np.max(np.abs(
            x[:, names.index(f"delta_{name}")] - x[:, names.index(f"feeding_{name}")]
            + x[:, names.index(f"reference_{name}")]
        )))
        for name in DIFFERENCES
    }
    return {
        "ranges": ranges, "correlations": correlations.tolist(),
        "pairs_abs_r_ge_0_90": pairs, "sanity_bound_violations": violations,
        "maximum_delta_reconstruction_error": deltas,
    }


def plot_features(output, x, y, names, labels, description):
    fig, ax = plt.subplots(figsize=(14, 13), layout="constrained")
    image = ax.imshow(description["correlations"], vmin=-1, vmax=1, cmap="RdBu_r")
    ax.set_xticks(range(len(names)), names, rotation=90, fontsize=7)
    ax.set_yticks(range(len(names)), names, fontsize=7)
    ax.set_title("Pearson correlations · 300 synthetic training events")
    fig.colorbar(image, ax=ax, shrink=0.8)
    fig.savefig(output / "feature_correlation.png", dpi=150)
    plt.close(fig)

    fig, axes = plt.subplots(7, 6, figsize=(20, 19), layout="constrained")
    short_labels = ["None", "Weak", "Moderate", "Strong"]
    for index, (ax, name) in enumerate(zip(axes.flat, names, strict=True)):
        ax.boxplot([x[y == label, index] for label in labels], tick_labels=short_labels)
        ax.set_title(name, fontsize=9, wrap=True)
        ax.tick_params(axis="both", labelsize=7)
        ax.grid(axis="y", alpha=0.2)
    fig.suptitle("Distributions by response category · synthetic training events")
    fig.savefig(output / "class_feature_distributions.png", dpi=150)
    plt.close(fig)


def validation_permutation(output, estimators, folds, x, y, names, scorer, seed):
    decreases = np.concatenate([
        permutation_importance(model, x[valid], y[valid], scoring=scorer,
                               n_repeats=4, random_state=seed + index).importances
        for index, (model, (_, valid)) in enumerate(zip(estimators, folds, strict=True))
    ], axis=1)
    ranked = sorted(
        ({"feature": name, "mean": float(row.mean()), "sd": float(row.std())}
         for name, row in zip(names, decreases, strict=True)),
        key=lambda item: -item["mean"],
    )
    top = ranked[:18][::-1]
    fig, ax = plt.subplots(figsize=(10, 7), layout="constrained")
    ax.barh([item["feature"] for item in top], [item["mean"] for item in top],
            xerr=[item["sd"] for item in top], color="#356c88", capsize=3)
    ax.axvline(0, color="black", linewidth=0.8)
    ax.set_xlabel("Macro F1 decrease after shuffling ± SD")
    ax.set_title("Permutation importance · first repeat's five training validation folds")
    fig.savefig(output / "permutation_importance.png", dpi=150)
    plt.close(fig)
    return ranked


def stratified_prefixes(indices, y, labels, sizes, rng):
    per_class = [rng.permutation(indices[y[indices] == label]) for label in labels]
    if any(size % len(labels) or size > len(labels) * min(map(len, per_class)) for size in sizes):
        raise ValueError("Learning curve sizes must fit equal class quotas.")
    return [np.sort(np.concatenate([group[:size // len(labels)] for group in per_class]))
            for size in sizes]


def plot_learning(output, points):
    sizes = [point["n_train"] for point in points]
    fig, ax = plt.subplots(figsize=(8, 5), layout="constrained")
    for key, label in [("train", "Fitted training subset"), ("validation", "Validation fold")]:
        mean = np.array([point[f"{key}_mean"] for point in points])
        sd = np.array([point[f"{key}_sd"] for point in points])
        ax.plot(sizes, mean, marker="o", label=label)
        ax.fill_between(sizes, np.clip(mean - sd, 0, 1), np.clip(mean + sd, 0, 1), alpha=0.15)
    ax.set(xlabel="Stratified training events used", ylabel="Macro F1", ylim=(0, 1),
           title="Manuscript baseline learning curve · 15 training-only folds")
    ax.legend()
    fig.savefig(output / "learning_curve.png", dpi=150)
    plt.close(fig)
