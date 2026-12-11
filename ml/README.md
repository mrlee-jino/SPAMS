# SPAMS feeding-response machine learning

This offline Python workflow classifies one feeding event at a time. The four responses are No Detectable Response, Weak Response, Moderate Response, and Strong Response. The Random Forest settings and study recording requirements live in [model_config.json](config/model_config.json).

## Set up on Windows

Run these commands in PowerShell from the repository root. In VS Code, select `ml\.venv\Scripts\python.exe` with **Python Select Interpreter**. You can call that interpreter directly, including when PowerShell script activation is unavailable.

```powershell
.\ml\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r ml/requirements.txt
python -m pip check
python ml/check_environment.py
python ml/run.py test
```

Use `python -m pip install -r ml/requirements-lock.txt` to recreate the recorded Windows Python 3.11 package set. Review wheel availability and generate a separate lock when moving to another platform.

Use the `ml/run.py` launcher from the repository root. It keeps Python's standard-library `code` module available alongside the firmware file named `code.py`.

## Workspace layout

| Folder | Contents |
| --- | --- |
| `config/` | Random Forest settings, class vocabulary, and recording targets |
| `data/raw/`, `data/synthetic/`, `data/processed/` | Local waveform files, supplied synthetic data, and prepared event-level data |
| `features/` | Waveform extraction and two-zone fusion interfaces |
| `training/`, `evaluation/`, `inference/` | Commands for fitting, reporting, and local prediction |
| `models/synthetic/`, `models/actual/` | Separate model bundles and metadata by run |
| `reports/synthetic/`, `reports/actual/` | Separate JSON metrics and plots by run |
| `notebooks/`, `tests/` | Notebook workspace and automated input validation |

## Prepare the dataset and schema

Supply a UTF-8 CSV with one row per distinct feeding event. Decide the train/test assignment before fitting. Keep repeated windows, paired-node data, and alternate representations of an event within that event's assigned partition. Group related events by session or pond during partition design where the study calls for held-out sessions or ponds.

| Required column | Format |
| --- | --- |
| `event_id` | Unique nonempty event identifier |
| `dataset_type` | `synthetic` or `actual`, identical for every row in the file |
| `split` | `train` or `test` |
| `label` | Exact study category from `class_labels` in the model configuration |
| Features named in the schema | Finite numeric event-level values with documented units |

Save an ordered JSON feature list alongside the dataset. This short illustration shows the format and leaves the final feature list for the supplied dataset:

```json
{
  "features": [
    "feeding_rms",
    "reference_rms",
    "rms_difference",
    "feeding_temperature_c",
    "reference_temperature_c",
    "feeding_minute_of_day",
    "estimated_feed_g",
    "days_after_stocking"
  ]
}
```

Confirm the final schema before training. It can include paired acoustic summaries and feeding-minus-reference differences, temperature, pH, TDS, calibrated turbidity, numeric feeding-time encoding, estimated feed amount, and days after stocking. The model uses only explicitly listed features. Keep IDs, source and split columns, observer labels, post-outcome measurements, and derived label proxies out of the feature schema. Dataset provenance is checked against the declared type; verify that the source itself is documented. The validator also checks for duplicate event IDs, non-finite values, overlapping feature vectors, and four-class coverage in training.

## Run after your dataset arrives

Replace the paths with your files and use `actual` for field data. Append `--manuscript-split` to require the 30-training/10-testing event design.

```powershell
python ml/run.py validate ml/data/synthetic/events.csv --dataset-type synthetic --schema ml/data/synthetic/schema.json
python ml/run.py train ml/data/synthetic/events.csv --dataset-type synthetic --schema ml/data/synthetic/schema.json
python ml/run.py evaluate ml/data/synthetic/events.csv --dataset-type synthetic --model ml/models/synthetic/RUN_ID/model.joblib
python ml/run.py predict ml/models/synthetic/RUN_ID/model.joblib ml/data/synthetic/event-features.json
```

Training fits the Random Forest on the training partition and generates the held-out report. The evaluation command regenerates that report from the original CSV, which is identified by its SHA-256 digest. View `metrics.json`, `confusion-matrix.png`, and `feature-importance.png` in the printed reports directory. Synthetic reports are pipeline checks. Actual reports describe the supplied held-out events.

The inference input is a single JSON object with exactly the saved feature keys. Inference identifies the model's dataset type and returns the predicted class and uncalibrated mean class scores. Only load trusted local joblib files. The offline workflow does not publish results. The existing dashboard publishing worker is separate and expects its original fitted forest and manifest.

## Future acquisition and deployment

The acoustic interface expects recorded waveforms at a target 16 kHz, with intended 24-bit capture, analysis from 200 to 6,000 Hz, five-second windows, and two-node alignment within 100 ms. Confirm hardware recording, saturation limits, time synchronization, filtering, baseline/noise levels, and feature definitions before implementing RMS energy, zero-crossing rate, spectral descriptors, MFCCs, event detection, and SNR. The current scalar piezo telemetry cannot supply those waveform features.

For Raspberry Pi deployment, use a compatible Python and model dependency set, check the available ARM wheels, and verify predictions against known laptop outputs before measuring latency on the target device. Keep private recordings, credentials, trained artifacts, and generated reports outside Git.
