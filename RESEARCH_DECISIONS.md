# SPAMS research decisions

## Established methodology

- **Event-level supervised classification.** Preserve the manuscript forest as the primary baseline. Use independent observer labels for field data. Fit preprocessing and select features and settings inside training partitions. The already inspected V1 test data are exploratory.
- **Keep both nodes.** The synthetic ablation motivates a paired comparison, while the utility of reference-zone monitoring remains a research question. Model shared background, node-specific interference and gain, reference leakage, and missed and false detections.
- **Keep waveform and window claims separate.** Window summaries and threshold outputs are simulation or preprocessing products. Neither confirms waveform acquisition, 24-bit effective resolution, calibrated amplitude, or biological performance.

## Proposed V2 design for approval

| Decision | Proposed setting and rationale |
| --- | --- |
| Events and independence | 2,000 synthetic events, with 375 development and 125 test events per class. Use separate RNG streams seeded 42 and 2026, disjoint event IDs, and no shared session draws across partitions. This controls random-stream independence within one simulator. Separate scenarios would be needed to test robustness to simulator assumptions. |
| Timing and cutoff | Follow manuscript §2.3 with 50 s pre-feeding, 50 s feed introduction and 150 s afterward. Use 10 baseline and 40 analysis windows per node at 5 s each, full paired coverage and 100 ms tolerance. Freeze the cutoff at the end of the 200 s analysis interval. This yields 40,000 baseline and 160,000 analysis window records. The proposed 60/120 s transfer settings describe a different protocol. |
| Window simulation | Generate latent, time-correlated bouts plus background and disturbance components. Use paired windows with shared conditions and node-local effects. Draw independent observer-style labels from latent behavior with observation noise, before and separately from acoustic thresholding. Avoid deterministic label rules based on exported feature values. |
| Detector and units | Start with normalized linear full-scale RMS and baseline-relative thresholds at three population SDs as a provisional engineering setting. Freeze minimum increases after a baseline-only false-trigger check on development data. Zero added floors are the initial sensitivity case. Record the exact rule and keep the test partition outside calibration. The extractor's current default is two SDs. |
| Finite feature policy | For the first comparator use active-window ratio, longest active run, RMS SD, and acoustic event-rate SD for each node. Use differences in ratio, longest run, and RMS SD for the fusion comparison. Exclude duplicate mean detection-rate terms when the same windows already supply the original rate. Preserve undefined burst durations, bounded gaps, RMS CV and persistence as nullable audit values. This retains inactive events and avoids making structural absence look like measured zero. |
| Burst timing | Defer 10 ms annotations until the simulator or waveform detector can represent onset, offset, and cross-window bursts consistently. The current interval interface supports complete within-window annotations, so a burst crossing a boundary cannot be safely counted by splitting it. |
| Comparisons | Derive the V1-style and V2 representations from the same simulated windows. Compute event RMS from pooled power over equal windows, rate from counts divided by observed time, and spectral descriptors from documented pooled band powers. Use paired training-only folds and a training-size comparison within V2. Propose macro F1 as primary with Moderate recall and ordinal errors reported explicitly. Freeze any Moderate acceptance criterion before testing. |

## Checks to finalize

Freeze exact feature names, threshold floors, simulated detector and disturbance settings, and time-dependent label assumptions. Confirm the phase-aware aggregation and numeric projection with fixture tests before a research run. The current JSON output schema guarantees shape, while the Python extractor enforces pairing and coverage. Preserve event IDs and coverage for audit. Attach split and provenance metadata separately from features. Use the existing finite dataset validator after export. Approve the design before generating V2 or training a new model.

## V2 implementation recovered and frozen

- The approved V2 generator, 53-feature export, 2,000-event split, 40,000 baseline windows, and 160,000 observation windows are implemented and reproducible.
- Development calibration selected a three-SD rule with a 48 detections/min event-rate floor and a zero RMS floor. This setting was frozen before independent test generation.
- The first finite temporal comparator uses 11 selected temporal features: 8 per-node active ratio, longest run, RMS SD and event-rate SD features plus 3 feeding-minus-reference differences.
- Burst timing is excluded because no consistent cross-window burst representation is available.
- Mean acoustic event-rate features are omitted from the temporal selection because they duplicate original detected-events-per-minute features.
- Undefined burst, gap and persistence audit values remain null and are not silently converted to zero.
- V2 model selection remains development-only. Macro F1 is primary. A preselected Moderate-Response guard will prevent selecting a model that sacrifices Moderate recall to improve overall accuracy; exact cutoff values must be frozen before model selection opens the test partition.

## V2 development-only result

- Selection rule: prefer the highest macro-F1 candidate that improves the original 42-feature baseline and reduces Moderate recall by no more than 1 percentage point.
- Identical repeated stratified 5-fold folds were reused across all eight feature configurations.
- The original 42-feature configuration was selected: 71.0% mean accuracy, 70.7% ± 2.2% macro F1 and 67.0% ± 3.3% Moderate recall.
- The 53-feature model scored 69.8% mean accuracy, 69.6% ± 1.8% macro F1 and 66.1% ± 3.9% Moderate recall.
- Development evidence did not support temporal-feature or derived-delta improvement.
- Feeding-node-only monitoring scored 68.9% mean accuracy and 68.7% macro F1.
- The learning curve improved from 65.8% validation macro F1 at 300 events to 70.7% at 1,200 events; full-training macro F1 remained near 99.7–99.8%.
- The independent test partition was not scored.
