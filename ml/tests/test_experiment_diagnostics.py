import numpy as np
import pytest

from ml.experiments.diagnostics import feature_subsets, scores, stratified_prefixes
from ml.generate_synthetic_data import LABELS, SEED, schema_for


def test_feature_subsets_use_explicit_node_and_context_boundaries():
    features = schema_for(SEED)["features"]
    groups = feature_subsets(features)
    assert {key: len(group) for key, group in groups.items()} == {
        "A": 42, "B": 31, "C": 8, "D": 17, "E": 34, "F": 39, "G": 6,
    }
    assert set(groups["E"]) < set(groups["F"]) < set(groups["A"])
    assert set(groups["G"]) < set(groups["B"])
    assert "feeding_minute_of_day" not in groups["D"]
    with pytest.raises(ValueError, match="schema differs"):
        feature_subsets([*features[:-1], "unexpected"])


def test_ordinal_metrics_follow_manuscript_order():
    result = scores(LABELS, (LABELS[1], LABELS[2], LABELS[0], LABELS[3]), LABELS)
    assert result["ordinal_mae"] == 1
    assert result["within_one_category_pct"] == 75
    assert result["per_class"]["Moderate Response"]["recall"] == 0


def test_learning_curve_subsets_are_balanced_and_nested():
    y = np.repeat(LABELS, 5)
    candidates = np.array([index for index in range(20) if index % 5 != 0])
    prefixes = stratified_prefixes(candidates, y, LABELS, [4, 8, 16], np.random.default_rng(42))
    assert set(prefixes[0]) < set(prefixes[1]) < set(prefixes[2]) == set(candidates)
    for prefix in prefixes:
        assert [int((y[prefix] == label).sum()) for label in LABELS] == [len(prefix) // 4] * 4
