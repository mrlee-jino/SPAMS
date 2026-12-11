# SPAMS development progress

## Verified handover

- The repository contains the offline validator, training, evaluation, inference, and experiment runner. V1 has 400 synthetic events, 42 features, and a 300/100 split. The CSV SHA-256 matches saved model metadata. The saved baseline run is `20261211T011931Z-19520d03`.
- The saved baseline achieved 100% training accuracy and macro F1, 48% test accuracy, 45.92% test macro F1, and 12% test Moderate recall. The tuned feeding-node model improved exploratory test accuracy to 55%, macro F1 to 53.23%, and Moderate recall to 20%. Its training CV Moderate recall fell to 27.56%, versus 30.67% for the all-feature baseline and 34.22% for the untuned feeding-node subset. These results do not establish a reliable Moderate improvement. See the reports under `ml/reports/synthetic/experiments/20261211-baseline-diagnostics/`.
- V2 has a temporal extractor, two-node pairing, JSON schemas, tests, and separate output directories. The V2 data and model directories contain only placeholders. The extractor keeps consecutive active windows distinct from timed bursts; undefined features are nullable and rejected by the existing numeric model projection.
- The manuscript reports 9/10 correct (90.0%, 95% Wilson interval 59.6–98.2%), 91.4% macro F1, and 66.3% mean accuracy over 200 repeated runs. These are manuscript-reported results, distinct from V1 synthetic experiments. The historical hardware tests and the reported 504-row telemetry audit are handover claims that were not independently reproduced here.

## Blockers and next milestone

Approve the proposed V2 design and freeze the detector settings, feature list, aggregation horizon, label process, and evaluation criteria before generating data. The [research decision log](RESEARCH_DECISIONS.md) records the proposal and outstanding choices. After approval, implement window generation and validation, then compare representations on the same events using training-only folds before opening the independently seeded test split.

Field deployment depends on reliable waveform acquisition, acoustic coupling and calibration, synchronized clocks, and independently labeled actual feeding events. Historical scalar telemetry lacks the inputs required to train the feeding-response classifier. The future dashboard bridge must preserve actual versus synthetic provenance.

## Recovered V2 implementation status

- Recovered the interrupted implementation and verified that it was not a partial restart: a complete V2 window generator, 2,000-event CSV, JSON schemas, temporal audit, calibration report, redundancy report, validation report, and SHA-256 manifest were already present.
- The implementation preserved V1 and did not train or evaluate a V2 Random Forest.
- Regenerated the V2 benchmark successfully with the existing `ml\.venv` and the existing generator. The output remained deterministic for the recovered artifact checksum set.
- Existing automated tests pass: 40/40.
- The existing CSV validator passes the V2 export with 53 features.
- Dedicated V2 documentation was added and the checksum manifest was extended to cover the generator and documentation.

## Verified V2 generated artifacts

- Events: 2,000 total; 1,500 development and 500 independent test.
- Four-class distribution: 375 development and 125 test events per class.
- Baseline windows: 40,000.
- Observation windows: 160,000.
- Temporal audit events: 2,000.
- Numeric CSV features: 53.
- Temporal feature exports: 11 finite features selected for the first comparator.
- Detector: three-SD RMS and event-rate thresholds, with 48 detections/min minimum event-rate increase and zero RMS minimum increase.
- Baseline-only development selection false-trigger rate: 4.9375% (395/8,000).
- Independent development verification false-trigger rate: 5.05% (404/8,000); 8.15% without the frozen floor.

No V2 model was trained. The independent test partition remains untouched for final evaluation.

## V2 development-only experiments

- Implemented a separate `experiment-v2` development runner so the 500-event test partition cannot be scored during model selection.
- Used 1,500 development events and identical repeated stratified 5-fold cross-validation with three repetitions (15 folds), seed 42.
- Evaluated feature groups A-H with the manuscript-configured forest.
- Frozen selection rule: improve the original 42-feature baseline macro F1 and reduce Moderate recall by no more than 1 percentage point; choose the highest eligible macro F1.
- Selected candidate: group A, the original 42 V1-style features, because no temporal-inclusive candidate improved macro F1 under the policy.
- Development cross-validation: group A accuracy 71.0% ± 2.1%, macro F1 70.7% ± 2.2%, Moderate recall 67.0% ± 3.3%.
- Group B 53-feature accuracy was 69.8% ± 1.8% and macro F1 69.6% ± 1.8%; Moderate recall was 66.1% ± 3.9%.
- Per-class development recall for group A: No Detectable 74.9%, Weak 53.8%, Moderate 67.0%, Strong 88.3%.
- Group A mean ordinal MAE was 0.298 category steps and correct-or-adjacent prediction was 99.18%.
- Learning curve macro F1 at 300, 600, 900 and 1,200 development events was 65.8%, 69.1%, 69.2% and 70.7% respectively.
- Training macro F1 remained approximately 99.6–99.8% across the feature ablations and learning-curve sizes, indicating substantial synthetic overfitting.
- No hyperparameter search was applied.
- No independent test partition result was produced.
- Next action: wait for approval before independent test evaluation and final candidate fitting/reporting.
