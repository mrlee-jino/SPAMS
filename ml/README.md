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

## Generated ADC waveform processing demo

The approved development-only worker generates provenance-marked ADC records (no response or observer label is assigned), uploads binary windows in bounded batches to the existing `adc_waveform_windows.adc_samples` bytea column, reconstructs the paired event, filters 200–6,000 Hz, extracts features, and runs the frozen synthetic V2 model as an experimental demonstration. It reuses the existing `acquisition_events` and `adc_waveform_windows` tables, and never writes to the existing `feeding_predictions` tree-vote table. Generated sensor and feeding-context fields are simulated, and this workflow does not validate field feature compatibility or response accuracy.

One event contains 100 binary windows with 50 per node, 80,000 samples per window, uint16 little-endian storage and 16 MB of raw bytes. Forty events need at least 640 MB before storage overhead. Measure available PostgreSQL database capacity before generating and uploading additional events.

```powershell
# Generate one deterministic paired event and process locally without Supabase credentials
.\ml\.venv\Scripts\python.exe ml\run.py worker generate-one --pattern-index 23 --seed 20261211
.\ml\.venv\Scripts\python.exe ml\run.py worker process-local ml\data\generated_acquisition\v1\adc-demo-v1-0024

# If migration history shows this migration is pending, apply the additive migration.
# Confirm sufficient database capacity before uploading any generated event.
supabase db push
$env:SUPABASE_SECRET_KEY = "<server-only project secret>"
$env:SPAMS_DEMO_TOKEN = "<at least 32 random characters; configure in the Vercel server environment>"
.\ml\.venv\Scripts\python.exe ml\run.py worker upload ml\data\generated_acquisition\v1\adc-demo-v1-0024
.\ml\.venv\Scripts\python.exe ml\run.py worker process-one
.\ml\.venv\Scripts\python.exe ml\run.py worker process-all
.\ml\.venv\Scripts\python.exe ml\run.py worker retry-failed
.\ml\.venv\Scripts\python.exe ml\run.py worker poll --interval-seconds 30

# Only after measuring sufficient free database capacity; estimates 640 MB raw for all 40 events.
.\ml\.venv\Scripts\python.exe ml\run.py worker generate-batch --start-pattern-index 0 --count 40 --available-database-capacity-mb <measured-free-database-capacity-mb>
```

The deployed schema already contains `acquisition_events` and `adc_waveform_windows`. The former migration attempted to create incompatible versions of these tables. The corrected migration uses `CREATE TABLE IF NOT EXISTS`, adds only worker metadata, preserves existing records and RLS, and adds `acoustic_processing_results` plus atomic claim/status functions. Existing ADC data is stored as one `bytea` per five-second window—not one row per sample. The expected raw size is 16 MB per event (about 32 MB transferred as JSON hex for all 100 windows, batched five at a time); 40 events require at least 640 MB of database payload before PostgreSQL overhead. No private Storage bucket is used by this integration path.

The first local integration event completed with a `Strong Response` prediction and uncalibrated scores (No Detectable 0.0725, Weak 0.0598, Moderate 0.2745, Strong 0.5931). No response/observer label exists for this generated event, so the prediction has no accuracy interpretation. It verifies only local pipeline execution.

For the original cloud integration, the user applied the corrected migration and the laptop worker completed `adc-demo-v1-0024` with 100 windows and one experimental `Strong Response` output. The production API returned HTTP 200 with authorization and HTTP 401 without it. The authenticated response passed the dashboard parser. The subsequent ten-event workflow is documented below.

Apply `supabase/migrations/202612110002_generated_waveform_processing.sql` after verifying migration history. The SQL is additive and repeat-safe for the inspected event/window schema; it preserves existing rows and RLS, and adds no Storage bucket. If the migration is already marked applied, do not edit migration history blindly—verify that the results table, checksum column, and worker functions exist first. Set `NEXT_PUBLIC_SUPABASE_URL` to the project API URL from Supabase project settings (usually `https://<project-ref>.supabase.co`), not the `supabase.com` website. Keep `SUPABASE_SECRET_KEY` server-side and out of Git. Public `/development/acoustic` demo summaries use the anonymous, allowlisted `public_acoustic_examples` view and require no token; private processing and signal-window diagnostics still require `SPAMS_DEMO_TOKEN`, sent only as an Authorization header and never persisted. Do not copy secret values into command history or documentation; use the OS secret store or a protected environment in normal operation.

The V2 synthetic feature generator defines ZCR as the expected crossing fraction derived from lag-one spectral autocorrelation, and MFCCs as coefficients 1–4 from its 18-band log-mel filter bank with its fixed DCT. The worker preserves those definitions on the 25 Hz spectral grid. V2's noisy transient count is not defined by a raw waveform detector; the demo uses a documented median/MAD envelope peak approximation. Consequently feature compatibility is unvalidated and predictions remain experimental, synthetic-only outputs.

## Version 2 temporal feature engineering

The Version 1 generator draws an event-level spectrum and one transient-rate summary per zone. It cannot recover the sequence or duration of activity within an event. The Version 2 extractor takes time-ordered window summaries from either a simulator or a future waveform-processing pipeline. It emits exactly one candidate feature record per paired event.

### Inputs and activity detection

Use the [window JSON schema](config/window_acoustic_v2.schema.json) and parse each record with `WindowSummary.from_record`. Required fields are `event_id`, `node_id` (`feeding` or `reference`), timezone-aware `started_at`, `duration_s`, nonnegative linear `rms`, and integer `acoustic_event_count`. Optional fields carry `baseline_contrast_db`, an upstream `activity_detected` audit flag, `spectral_features` such as centroid and MFCCs, and `burst_intervals_s`. Map hardware identifiers to study roles before extraction. The detector uses RMS and count. The supplied status, spectral values, and contrast are available for upstream or downstream work.

Construct the analysis grid with `EventGrid.from_config(event_id, analysis_start, duration_s, config["acoustic"])`. Duration must be a positive multiple of the configured five-second window. Manuscript §2.3 describes a 250-second protocol with 50 seconds pre-feeding, 50 seconds feed introduction, and 150 seconds post-feeding. For example, use the first 50 seconds for baseline and a 200-second analysis grid when predicting after the whole protocol. For an earlier prediction, freeze an earlier cutoff and compute features using only windows available by that cutoff.

Compute a separate baseline for each node from screened pre-feeding windows with `Baseline.from_windows(windows, source, grid=grid)`, or supply statistics from a separately validated measured or simulated baseline. The method computes population mean and standard deviation for RMS and event rate, with at least two windows from the same event and node ending by the analysis start. `ActivityRule` sets the threshold for each quantity to `baseline mean + max(k × baseline SD, minimum increase)`. A window is active if **either** RMS or detections/min strictly exceeds its threshold. Default margins are two standard deviations and zero minimum increase. These are provisional detector choices. Fix or estimate detector settings from baseline or development data independently of response labels, then freeze them for validation.

### Exact feature names and definitions

Each per-node suffix below occurs twice, prefixed by `feeding_` and `reference_`. Let W be the configured window duration in seconds, r the window RMS, c the acoustic event count, and e = 60c/W the window detection rate. Standard deviations are population standard deviations on the retained windows.

| Per-node suffix | Definition | Unit |
| --- | --- | --- |
| `active_window_ratio` | Number of active observed windows divided by number of observed windows | Fraction |
| `burst_count` | Count of complete annotated sub-window bursts across the analysis interval | Count |
| `mean_burst_duration_s` | Average of annotated burst end minus start | Seconds |
| `max_burst_duration_s` | Largest annotated burst end minus start | Seconds |
| `mean_inactive_gap_s` | Mean length of observed inactive runs bounded by active runs on both sides, multiplied by W | Seconds |
| `longest_active_run_s` | Longest run of consecutive observed active windows, multiplied by W | Seconds |
| `rms_sd` | Population SD of r | RMS input units |
| `rms_cv` | Population SD of r divided by its mean | Dimensionless |
| `acoustic_event_rate_sd_per_min` | Population SD of e | Detections/min |
| `mean_acoustic_event_rate_per_min` | Arithmetic mean of e | Detections/min |
| `activity_persistence` | Number of adjacent active-to-active pairs divided by observed adjacent pairs whose first window is active | Fraction |

A run is a sequence of windows crossing an event detector threshold. A burst is an independently resolved sub-window transient interval. Provide `burst_intervals_s` as ordered `[start, end]` offsets in seconds for complete bursts contained within each window. Use `[]` for a window confirmed to contain no bursts and `null` for unavailable timing. If annotations are partial, intervals cross a window boundary without reliable attribution, or a window is missing, the event's burst metrics are unavailable. With complete annotations and zero bursts, count is zero and both durations are `null`. Mean gap, persistence, and RMS CV are also `null` when there is no bounded gap, no eligible transition, or zero RMS mean, respectively. A window-level count alone cannot identify a burst duration.

### Pairing and model projection

Use `fuse_event(grid, feeding, reference, feeding_baseline, reference_baseline)`. Timestamps are assigned to their closest nominal slots. Each start must fall within the configured 100 ms of that slot, and the two node timestamps must be within 100 ms of one another. Repeated slots, conflicting event identifiers, unequal window lengths, invalid values, and nonaligned timestamps raise errors. Both nodes must use the same amplitude scale.

The default requires a complete grid. Opt in to `allow_missing=True` to summarize the common matched slots with coverage metadata. Missing slots interrupt runs and prevent a transition or bounded gap from spanning unobserved intervals. No values are filled with zeros. When using partial coverage for comparisons, specify a minimum coverage rule before generating the dataset.

Five additional columns are feeding minus reference on the **same paired slots**:

| Feature | Unit |
| --- | --- |
| `delta_active_window_ratio` | Fraction difference |
| `delta_rms_sd` | RMS input units |
| `delta_mean_acoustic_event_rate_per_min` | Detections/min |
| `delta_longest_active_run_s` | Seconds |
| `delta_activity_persistence` | Fraction difference |

The [event JSON schema](config/event_temporal_v2.schema.json) defines all 27 candidates under `features` and keeps IDs, clock fields and coverage in separate fields. Use `select_model_features(event, feature_names)` to project a frozen ordered feature list. It rejects metadata keys and unavailable values. Join labels, split, and provenance separately as event-table metadata, keeping all windows from each event in one partition. For the existing CSV validator and inference interface, export the selected finite feature values and their ordered schema. If a candidate is commonly unavailable, decide its eligibility or missing-data strategy using development data before evaluation.

### Before generating the Version 2 synthetic dataset

Freeze the event phases and prediction cutoff, per-node baselines, activity parameters, acoustic units, and annotation resolution. Simulate temporally correlated activity with intermittent and sustained bouts, shared disturbances, node-dependent gain and missed detections, and realistic alignment or completeness failures. Document join keys and event-level provenance. Define response labels independently of the exported activity thresholds, keeping adjudicated observations or a distinct latent label process separate from detector outputs. Set aside independent synthetic conditions for evaluation and preserve the existing manuscript-configured forest as the comparison baseline.

The current interfaces consume summaries. Future field use requires waveform acquisition, calibrated or comparable amplitude scales, reliable transient timing, synchronized node clocks, and chronologically valid baselines. Scalar ESP32 piezo telemetry does not supply those inputs. Candidate features have not yet been evaluated for discrimination between response classes.

## Acoustic demo dashboard and Vercel preparation

The `/development/acoustic` page implementation shows the allowlisted completed generated-demo results through `public_acoustic_examples` without a passkey: latest classification, raw uncalibrated class scores, paired scalar features and event history. It clearly identifies the data as simulated and the V2 synthetic model as experimental, not field-validated. Detailed processing-state records and waveform-window diagnostics remain behind the optional server-token section. Generated predictions remain outside `feeding_predictions`; Vercel deployment is still pending.

Final local verification:

```powershell
.\ml\.venv\Scripts\python.exe ml\run.py test
node --experimental-strip-types --test --test-concurrency=1 tests/*.test.mjs
npm run typecheck
npx eslint src tests scripts
npm run build
npm run start -- --port 3100
```

Results: 53 Python tests and 30 sequential Node tests passed; TypeScript, source/test/script ESLint, and the production build passed. The production page and authorized API returned HTTP 200; the API rejected an unauthenticated request with HTTP 401 and returned `adc-demo-v1-0024` completed with one result. The response was accepted by `parseAcousticDemoResponse`. The integrated browser verified the access/empty state, invalid-token error, and research navigation; its authenticated event visualization remains unverified. The repository-wide `npm run lint` scan was stopped after running for several minutes; concurrent full tests also caused an OOM, while the sequential full Node test command passed.

For Vercel, configure these project environment variables:

| Variable | Exposure |
| --- | --- |
| `NEXT_PUBLIC_SUPABASE_URL` | Public; used by dashboard clients |
| `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | Public publishable key; RLS still applies |
| `SUPABASE_SECRET_KEY` | Server-only; required by protected diagnostics and server ingestion |
| `SPAMS_DEMO_TOKEN` | Server-only, high entropy, at least 32 characters; required only by private demo diagnostics, not the public result summary |

Keep the secret key and demo token unprefixed and out of Git/browser bundles. `.env` is Git-ignored, and neither server-secret variable name appeared in `.next/static/chunks`. Prefer enabling the demo token only for a protected Preview deployment unless private production access is explicitly required. No commit or deployment was made.

### Ten-event acquisition dataset

The original `adc-demo-v1-0024` is one of ten acquisition events. Fixed additional pattern indices `2, 8, 11, 16, 20, 27, 30, 34, 38` represent the generator's quiet, intermittent, bouts and sustained families. A paired event stores 16,000,000 binary bytes across 100 windows before PostgreSQL overhead. The nine additions require 144 MB before overhead. The live capacity check uses `select sum(pg_database_size(datname)) from pg_database` against the Supabase project. Generation, upload and `process-one` run one event at a time against the same frozen random forest bundle. The separate legacy simulation event is outside this dataset.

### Backfill acoustic window visualizations

Apply `supabase/migrations/202612110003_acoustic_window_visualizations.sql` to a database that already has the waveform-processing migration. Backfill completed acquisition events with the laptop's configured service credentials:

```powershell
.\ml\.venv\Scripts\python.exe ml\run.py worker visualize
```

Use `visualize --event-id adc-demo-v1-0024` to target one completed event. The command verifies ADC checksums, recording metadata, pairing, and phase alignment before publishing summaries. It skips already published schema 1 summaries and can resume after an interrupted batch. It does not rerun classification. Supabase stores only one summary per event, node and zero-based window index.

The stored indices are 0–9 for Baseline, 10–19 for Feeding Introduction and 20–49 for Post-Introduction Observation. Bounds are checked against each event's 50/50/150-second metadata. Each envelope stores 250 min/max pairs, one pair per 320 samples (20 ms), for both the normalized raw signal and the 200–6,000 Hz filtered waveform. The full-resolution waveform remains in the original `bytea` column.

The spectrum uses the full 80,000-point filtered signal with the mean removed and a periodic Hann taper. Single-sided magnitude is `abs(rfft(x * hann)) / sum(hann)`, doubled for positive-frequency bins except Nyquist. The FFT resolution is 0.2 Hz and Nyquist is 8,000 Hz. Each 25 Hz display bucket retains its strongest original bin and the preview lists up to five full-resolution local peaks. Window spectral centroid, bandwidth and normalized Shannon entropy come from the one-sided power distribution. These metrics are independent of event-level aggregate model features.

The dashboard uses the existing access token with `/api/development/acoustic/signal`. The API lists window metadata for the selected node and sends only one selected visualization summary at a time.

The first hosted backfill published 1,000 summaries occupying about 9.43 MB of PostgreSQL storage including indexes and TOAST. A second run wrote zero summaries. The ten frozen-model results and measured database usage are in [development progress](../DEVELOPMENT_PROGRESS.md).
