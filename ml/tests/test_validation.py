import csv

import pytest

from ml.validate_dataset import CONFIG, load_json, ordered_vector, validate_dataset, validate_schema

CONFIGURATION = load_json(CONFIG)
FEATURES = {"features": ["feeding_rms", "reference_rms"]}


@pytest.fixture
def csv_fixture(tmp_path):
    def write(change=None):
        # Small validation-only table; tests never fit an estimator.
        rows = [
            [f"event-{index}", "synthetic", "train", label, index + 1, 1]
            for index, label in enumerate(CONFIGURATION["class_labels"])
        ]
        rows.append(["test-1", "synthetic", "test", "Strong Response", 8, 2])
        if change:
            change(rows[-1])
        path = tmp_path / "validation.csv"
        with path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(["event_id", "dataset_type", "split", "label", *FEATURES["features"]])
            writer.writerows(rows)
        return path
    return write


def test_dataset_accepts_explicit_partitions(csv_fixture):
    result = validate_dataset(csv_fixture(), "synthetic", FEATURES, CONFIGURATION)
    assert result.partitions["train"].features.shape == (4, 2)
    assert result.partitions["test"].event_ids == ["test-1"]
    assert result.distribution["test"]["Strong Response"] == 1


@pytest.mark.parametrize(("column", "value", "message"), [
    (0, " EVENT-0 ", "duplicate"),
    (1, "actual", "provenance"),
    (2, "validation", "invalid split"),
    (3, "Unknown Response", "classification label"),
    (4, "", "invalid"),
    (4, "inf", "non-finite"),
])
def test_dataset_rejects_bad_rows(csv_fixture, column, value, message):
    path = csv_fixture(lambda row: row.__setitem__(column, value))
    with pytest.raises(ValueError, match=message):
        validate_dataset(path, "synthetic", FEATURES, CONFIGURATION)


def test_dataset_rejects_matching_vectors_across_partitions(csv_fixture):
    path = csv_fixture(lambda row: row.__setitem__(slice(4, 6), [1, 1]))
    with pytest.raises(ValueError, match="possible leakage"):
        validate_dataset(path, "synthetic", FEATURES, CONFIGURATION)


def test_manuscript_counts_are_optional(csv_fixture):
    with pytest.raises(ValueError, match="30 events"):
        validate_dataset(csv_fixture(), "synthetic", FEATURES, CONFIGURATION, manuscript_split=True)


@pytest.mark.parametrize("features", [["label"], ["observer_response"], ["event_id"], ["x", "x"], []])
def test_schema_rejects_leakage_fields_and_bad_names(features):
    with pytest.raises(ValueError):
        validate_schema({"features": features})


def test_feature_order_and_zero_are_preserved():
    assert ordered_vector(FEATURES["features"], {"reference_rms": 0, "feeding_rms": 2}).tolist() == [2, 0]


@pytest.mark.parametrize("values", [
    {"feeding_rms": 2},
    {"feeding_rms": 2, "reference_rms": 1, "extra": 3},
    {"feeding_rms": True, "reference_rms": 1},
    {"feeding_rms": 2, "reference_rms": None},
    {"feeding_rms": 2, "reference_rms": float("nan")},
])
def test_inference_schema_rejects_invalid_vectors(values):
    with pytest.raises(ValueError):
        ordered_vector(FEATURES["features"], values)
