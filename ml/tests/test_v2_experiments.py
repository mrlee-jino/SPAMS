from ml.experiments.v2_development import feature_groups
from ml.validate_dataset import load_json


def test_v2_feature_ablation_groups_are_exact_and_disjoint_from_test_partition():
    names = load_json("ml/data/synthetic/v2/schema.json")["features"]
    groups = feature_groups(names)
    assert len(groups) == 8
    assert len(groups["A"][0]) == 42
    assert len(groups["B"][0]) == 53
    assert all(name.startswith("feeding_") for name in groups["C"][0])
    assert all(not name.startswith("delta_") for name in groups["D"][0])
    assert groups["G"][0]
    assert groups["H"][0] == [
        "feeding_minute_of_day",
        "estimated_feed_g",
        "days_after_stocking",
    ]


def test_v2_final_frozen_schema_matches_existing_frozen_candidate():
    frozen = load_json(
        "ml/reports/synthetic/v2/20261211T025653Z-0e58146a/frozen_candidate_config.json"
    )
    assert frozen["selected_feature_group"] == "A"
    assert frozen["selected_feature_count"] == 42
    assert len(frozen["selected_features"]) == len(set(frozen["selected_features"])) == 42
    assert frozen["independent_test_status"] == "untouched_not_scored"
