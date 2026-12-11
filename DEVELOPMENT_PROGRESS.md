# SPAMS development progress

## Verified handover

- The repository contains the offline validator, training, evaluation, inference, and experiment runner. V1 has 400 synthetic events, 42 features, and a 300/100 split. The CSV SHA-256 matches saved model metadata. The saved baseline run is `20261211T011931Z-19520d03`.
- The saved baseline achieved 100% training accuracy and macro F1, 48% test accuracy, 45.92% test macro F1, and 12% test Moderate recall. The tuned feeding-node model improved exploratory test accuracy to 55%, macro F1 to 53.23%, and Moderate recall to 20%. Its training CV Moderate recall fell to 27.56%, versus 30.67% for the all-feature baseline and 34.22% for the untuned feeding-node subset. These results do not establish a reliable Moderate improvement. See the reports under `ml/reports/synthetic/experiments/20261211-baseline-diagnostics/`.
- V2 has a temporal extractor, two-node pairing, JSON schemas, tests, generated datasets, development reports, and a final synthetic-only model/evaluation. The extractor keeps consecutive active windows distinct from timed bursts; undefined features are nullable and rejected by the existing numeric model projection.
- The manuscript reports 9/10 correct (90.0%, 95% Wilson interval 59.6–98.2%), 91.4% macro F1, and 66.3% mean accuracy over 200 repeated runs. These are manuscript-reported results, distinct from V1 synthetic experiments. The historical hardware tests and the reported 504-row telemetry audit are handover claims that were not independently reproduced here.

## Current blockers and next milestone

The approved V2 synthetic experiment is complete. Do not treat its model as an actual-data classifier. Before the first actual acquisition experiment, obtain approval for a board/sensor-specific plan after resolving the missing board model, node firmware, piezo transducer and analog front-end specifications, electrical protection, sample clock, clock synchronization, and local buffering. The primary manuscript PDF was not found in the repository; its target parameters were checked against project configuration and V2 setup files, not against the PDF text itself.

The revised cloud-centered target and staged acceptance plan are below. No firmware, migration, cloud API, worker, or dashboard implementation was changed in this audit.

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

At this milestone no V2 model had yet been trained; the later V2 final evaluation section records the subsequent approved training and held-out evaluation.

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

## V2 final independent test evaluation

- Approved final fitting completed using all 1,500 V2 development events and frozen Group A's 42 features.
- Final model run: `20261211T032522Z-5713cd17`.
- Manuscript-configured forest: 200 trees, unlimited depth, minimum leaf size 2, balanced class weights, random seed 42.
- Independent test accuracy and balanced accuracy: 75.60%.
- Independent test macro precision: 75.36%; macro recall: 75.60%; macro F1: 75.09%; weighted F1: 75.09%.
- Moderate Response recall: 72.00%; 90 of 125 Moderate events classified correctly.
- Per-class test recall: No 84.00%, Weak 56.00%, Moderate 72.00%, Strong 90.40%.
- Ordinal MAE: 0.254 category steps; correct-or-adjacent predictions: 99.00%.
- Training accuracy 99.60% and training macro F1 99.60%; test gaps were 24.00 and 24.51 percentage points.
- Offline inference predicted `Weak Response` for the saved example with uncalibrated mean scores of 15.73%, 40.26%, 37.75%, and 6.26% for No/Weak/Moderate/Strong.
- Missing-feature and nonnumeric-feature inputs were rejected by the existing inference validator.
- Automated test suite passed 42/42 after adding frozen-candidate and final-run checks.
- Model saved under `ml/models/synthetic/v2/20261211T032522Z-5713cd17/`.
- Reports saved under `ml/reports/synthetic/v2/20261211T032522Z-5713cd17/`.
- No V3, firmware, Supabase, dashboard, or hardware acquisition changes were made.

## Revised cloud-centered waveform architecture audit

### Verified current system

- The tracked [`code.py`](code.py) is the central ESP32 gateway receiver/uploader. It receives a packed fixed-size `SensorPacket`, including a `uint16_t vibrationRaw` scalar, node boot ID and sequence. It does not configure or sample the node ADC; no node firmware source, board-specific ADC configuration, DMA/sample clock, analog front-end schematic, or wiring/BOM was found.
- The gateway stamps node telemetry at gateway receive time; the packet has no acquisition timestamp. Thus the current timestamp path cannot substantiate 100 ms acquisition alignment between the two nodes.
- The gateway uses an ESP-NOW receive queue of 16 packets, retains only the newest cached sample per node, uploads JSON every 30 seconds, and retries a pending HTTP packet. The receive queue send result is not used for a loss counter. It does not reassemble waveform fragments, persist recordings, or implement sample-level ACK/retransmission.
- The current Vercel `POST /api/device/telemetry` is bearer-authenticated and forwards JSON to `ingest_telemetry`. Its body reader defaults to 32 KiB; the telemetry parser supports at most two nodes and scalar `piezo_raw` (0–4095) / `piezo_detected`.
- SQL includes `node_telemetry`, scalar `acoustic_samples` (echo time, amplitude, return count and quality), and `feeding_predictions`. No waveform Storage bucket, chunk manifest, recording status table, event-level processed feature table, or chunk upload/download API is defined in the repository migrations. Hosted Supabase buckets and applied migrations were not inspected and remain unverified.
- `feeding_predictions` stores class, observer consensus, model version, and four per-class tree-vote counts summing to 200. The public dashboard fetches that table and currently labels rows “Classified”; it does not display raw waveform quality, event processing state, feature values, an explicit experimental/validated status, or a probability-calibration status.
- `ml/classify_feeding_event.py --publish` is a precomputed-feature publisher to that table, not a waveform worker. The V2 model remains synthetic-only and must not be used for actual operational classifications.
- The repository does not contain the referenced manuscript PDF. The acoustic targets are confirmed in `ml/config/model_config.json`; phase durations are confirmed in `ml/data/synthetic/v2/simulation_config.json`. Exact manuscript wording remains unverified.
- The hardware commissioning note records an ESP32 and DS18B20 module as reported inventory at the time it was written, not as a verified current inventory. Exact ESP32 variant, ADC design, piezo model, preamp, protection and node deployment are unknown.
- Tracked gateway firmware contains hard-coded Wi-Fi/device credential material. Values are intentionally omitted from this record. Treat them as exposed: rotate the device credential and Wi-Fi password, remove secrets from source, and review Git history before further sharing/field use. No firmware or credential was changed in this audit.

### Acoustic requirements and storage throughput

The configured targets are 16,000 samples/s per node, intended 24-bit acquisition, 200–6,000 Hz analysis, 5-second windows, 100 ms alignment, and event schedule 50-second baseline + 50-second feed introduction + 150-second post-introduction. These are targets, not verified ESP32 capability. Data rate below is uncompressed sample payload only (decimal units), with two simultaneous nodes.

| Stored representation | Per-node rate | Two-node rate | Two-node payload / 5 s | Two-node payload / 250 s event | Two-node / hour |
| --- | ---: | ---: | ---: | ---: | ---: |
| 16-bit (2 B/sample) | 32 kB/s | 64 kB/s (512 kbit/s) | 320 kB | 16 MB | 230.4 MB |
| Packed 24-bit (3 B/sample) | 48 kB/s | 96 kB/s (768 kbit/s) | 480 kB | 24 MB | 345.6 MB |
| 32-bit (4 B/sample) | 64 kB/s | 128 kB/s (1.024 Mbit/s) | 640 kB | 32 MB | 460.8 MB |

Two 250-second feeding events per day would be 32/48/64 MB/day respectively before headers, retries, or filesystem overhead. Continuous recording would instead be about 5.53/8.29/11.06 GB/day. Use event-triggered recording with a 50-second pre-trigger ring buffer if operationally suitable, and confirm the exact capture timing protocol before implementation.

Espressif's [ESP-NOW v5.2 reference](https://docs.espressif.com/projects/esp-idf/en/v5.2/esp32/api-reference/network/esp_now.html) describes 1 Mbit/s as the default bit rate and limits application data to 250 bytes per send; application-level ACK/retransmission is required if needed. At an illustrative 200 sample bytes/fragment (leaving 50 bytes for app metadata), the paired streams require 320, 480, or 640 fragments/s for 16/24/32-bit payloads. At 250 bytes with zero app overhead the theoretical minima are 256/384/512 frames/s. These are arithmetic lower bounds, not measured goodput. The 16-bit stream alone consumes 512 kbit/s before Wi-Fi/MAC/CCMP overhead; packed 24-bit leaves little headroom and 32-bit exceeds the nominal 1 Mbit/s PHY rate before overhead. The present once-per-30-second scalar path has no demonstrated continuous-stream capacity. Do not send every fragment through a separate Vercel request.

Five-second per-node files are 160/240/320 kB, small enough for Supabase Storage standard uploads. Supabase recommends resumable uploads for files over 6 MB ([Storage upload guidance](https://supabase.com/docs/guides/storage/uploads/standard-uploads)); immutable 5-second objects also give convenient retry boundaries. Upload limits, quotas, region, retention, and the hosted project’s actual configuration remain to be verified.

### Hardware feasibility and protection

- Existing firmware exposes a scalar integer constrained to 0–4095, consistent with a 12-bit code domain in the API, but the firmware does not identify which ADC generated it or its effective number of bits. This is not evidence for 24-bit acquisition.
- A 16 kHz sample rate gives an 8 kHz Nyquist frequency. A real analog anti-alias low-pass must sufficiently reject content above Nyquist; the desired 6 kHz passband needs a characterized transition band. The 200 Hz lower band edge requires documented filtering/response if it is to be claimed.
- Obtain exact board/SoC/revision, ADC mode/channel/attenuation/clock/ENOB/noise/linearity, sensor part and sensitivity/capacitance, cable length/shielding, power/ground topology, and analog front-end schematic before selecting a capture implementation. A high-impedance piezo front end, bounded gain, bias/coupling, anti-alias filtering, series current limiting and appropriately rated clamps are required design topics. Keep every input within the selected ADC’s absolute maximum and common-mode range; no values can be responsibly selected without hardware data.
- For higher effective resolution or robust continuous sampling, evaluate a dedicated audio ADC/codec or external ADC with a supported digital stream interface rather than assuming an ESP32 internal ADC meets the intended 24-bit target. Record actual measured ENOB/noise and calibration, not nominal container bits.
- Sampling likely needs hardware-timed ADC/DMA or an audio peripheral; actual support is chip- and ESP-IDF-version-specific. External PSRAM or microSD availability is unknown. A single 250-second event requires 8/12/16 MB per node in the three formats. This is too large to assume can be kept in ordinary internal SRAM; use bounded DMA buffers plus qualified local nonvolatile storage and measure peak RAM/throughput.
- The V2 event grid’s 100 ms tolerance is not guaranteed by gateway receive timestamps. Add acquisition-time monotonic counters and periodic clock synchronization or shared trigger; log offset/drift and align from sample clocks. NTP at the gateway is wall-clock time, not node sample-clock synchronization.
- Current ESP-NOW checks a non-cryptographic checksum and the gateway source does not configure ESP-NOW peer encryption. Verify peer identity/encryption, replay/dedup policy, and key provisioning in a separately approved protocol update.

### Supabase schema, API and worker proposal

Keep individual samples in binary files, never one PostgreSQL row per sample. Retain `node_telemetry` for current low-rate telemetry and `acoustic_samples` only for its existing sparse acoustic summary. Add, after a separate implementation approval:

1. A `feeding_events`/recording manifest keyed by stable `event_id`, gateway, scheduled phase timestamps, processing state (`pending`, `processing`, `completed`, `incomplete`, `failed`), lease/attempt/error fields, and source/provenance.
2. `acoustic_recordings` with recording ID, event ID, node ID, boot ID, start/end acquisition time, nominal sample rate, ADC resolution, sample format/endian, expected/received sample count, completeness, quality status and synchronization metadata.
3. `acoustic_chunks` with recording ID, monotonically increasing chunk sequence, acquisition start/sample offset, sample count, Storage object path, byte length, SHA-256, upload/verification status and unique `(recording_id, sequence)` constraint.
4. Event-level processed feature records keyed by event and processor/schema version, with ordered schema/version, per-node feature JSON, water-quality join provenance, quality flags and processing timestamp. Keep feature payloads separate from labels and model scores.
5. Extend or version `feeding_predictions` with source/domain (`actual` only for operational output), status (`experimental`, `validated`, `unavailable`), model/preprocess version, score vector and quality/provenance. Its current `tree_votes` counts are not calibrated probabilities. Never publish V2 synthetic predictions as actual results.

Create a **private** Storage bucket and metadata-controlled policies; waveform files must not be publicly readable. Object paths should be deterministic, opaque and immutable, e.g. event/recording/chunk identifiers, not user-provided arbitrary paths. Use checksums of exact binary bytes and content length. Maintain consistency between object writes and metadata using staged states/finalize operation because Storage and PostgreSQL are not one transaction. Reconcile orphan objects/manifests.

Preserve `POST /api/device/telemetry` and the existing 32 KiB JSON contract. Add a separate authenticated binary chunk flow: gateway requests an authorized short-lived upload URL or submits bounded batch chunks through a protected Vercel route; API binds object path to assigned gateway/node/event, reserves idempotent sequence metadata, verifies finalization, and rejects duplicate sequence with conflicting checksum. Add event-completion/finalization only after both node manifests are complete. Verify hosting request-body/runtime limits before choosing proxy versus signed-URL upload. Do not put Supabase service keys in firmware.

Implement a Python console/background worker (not Flask) in a later stage. It should atomically claim eligible complete events with a lease; download private chunks; verify checksums, byte format, sequences, sample counts, timestamps and node completeness; reconstruct per-node signals; flag gaps/clipping/saturation/noise; apply versioned DSP and feature extraction; synchronize nodes and join time-appropriate water quality; validate a frozen actual model schema; infer only when a compatible actual-trained model exists; upload features/results; then mark complete. Use deterministic event+recording+processor+model version keys and database uniqueness/upsert to make retries idempotent. Return incomplete for missing/unaligned data and failed with bounded retry/explicit error metadata; recover expired processing leases after crashes. Store large working files on disk/mmap, not unbounded RAM.

Run on the laptop first through a Windows scheduled task or supervised console process; later port the same worker package to a Raspberry Pi service after ARM dependency/latency checks. Read Supabase credentials from the OS secret store or protected environment, never source control. Prefer a narrowly scoped worker API/credential to broad service-role access. Do not introduce Flask absent a separately justified requirement.

### Dashboard target

Continue querying Supabase through current Vercel dashboard/API and RLS. Add event-level views joining existing telemetry to acoustic recording/feature status and prediction records. Show measured water-quality values separately from inferred/model fields. Display node-specific signal quality and feature summaries; feeding/reference zone roles; response class and four scores with score calibration semantics; event and prediction time; processing state; model/preprocess version; and history/trends.

Every result should carry source (`hardware`/`simulation`), prediction status (`unavailable`/`experimental`/`validated`), and model version. Label experimental results conspicuously; only mark validated after actual-data model validation and an approved deployment decision. Do not conflate four tree-vote counts with calibrated probabilities or treat missing prediction as “No Detectable Response.” Ensure public policy/API excludes private raw waveform objects and never mixes synthetic and actual records.

### Security and credential requirements

- Rotate/revoke the exposed device token and Wi-Fi credential present in tracked firmware; scrub current source and review history before any public release. The audit did not print their values or alter firmware.
- Keep server/service keys only in protected laptop/Vercel secret stores. Firmware gets a revocable per-gateway token only where required by the existing authenticated gateway endpoint; never a Supabase key. Use short-lived signed Storage URLs for binary writes, TLS verification, payload size/rate limits, path scoping and replay-safe sequence validation.
- Use private bucket access, least-privilege policies, event/node/gateway ownership checks, secret rotation and audit logs. Avoid recording tokens, signed URLs, raw sensitive payloads or credentials in logs.
- Avoid public exposure of raw acoustic recordings and unreviewed labels. Keep predictions marked synthetic/experimental/validated explicitly and enforce status in API and database policies, not only UI presentation.

### Recommended implementation sequence and acceptance gates

| Stage | Work (requires approval before first acquisition implementation) | Acceptance tests |
| --- | --- | --- |
| 0. Credential/hardware inventory | Rotate exposed credentials; identify exact boards, piezos, analog interface, wiring, power and firmware versions; obtain manuscript PDF or document its absence. | No secrets in tracked source/history; board/pin/BOM record complete; ADC input protection reviewed against component datasheets. |
| 1. Single-node bench acquisition | Prototype analog front end and timed capture; store a short local binary reference recording. | Correct 16 ksample/s timing; verify actual effective bits/noise; 200–6,000 Hz response and alias rejection with test signals; no ADC clipping/out-of-range; exact sample count/checksum/format; no drops over target-duration capture. |
| 2. Two-node event timing | Add baseline/event phases, monotonic sample counters and clock-sync/trigger; preserve low-rate telemetry. | 50/50/150 s schedule; paired timestamps within 100 ms over full event and measured drift; 250 s sample counts exact; both streams retained under radio stress. |
| 3. Gateway transport/local buffering | Add bounded fragments/chunks with boot/recording/sequence/offset, CRC plus final SHA-256, ACK/retry/backoff, duplicate/reorder detection, queue/drop counters, local SD spool and resumable upload. | Inject loss, duplicate, reorder, retry, gateway reboot and Wi-Fi outage; exact reconstruction/checksum after recovery; incomplete events never finalized; queue/RAM and storage exhaustion handled explicitly. |
| 4. Supabase Storage and metadata/API | Private bucket, manifest/chunk schema, signed/bounded upload route, event finalize/claim RPCs; keep current telemetry endpoint unchanged. | Anonymous cannot fetch raw files; valid gateway can upload only assigned paths; invalid/expired/replayed token denied; duplicate chunk idempotent; sequence/checksum mismatch rejected; upload retry/orphan reconciliation; existing telemetry tests still pass. |
| 5. Laptop worker | Secure polling/claim, verify/reconstruct/DSP/features, statuses and idempotent result persistence. | Restart at each processing stage without duplicate output; lease expiry recovery; missing/late chunks -> incomplete; corrupt checksum, malformed format, misaligned clocks and bad signal quality -> explicit status; repeated processing same versions stable; synthetic model rejected for actual source. |
| 6. Actual model readiness | Freeze actual feature schema and preprocessing; independently label events; split by event/session/pond as appropriate; fit only actual data after sufficient data and protocol approval. | Schema compatibility checked on held-out actual fixtures; no event leakage; four classes preserved; validation/Moderate recall policy documented; model/version provenance tied to result. |
| 7. Dashboard | Add Supabase queries/types and plots/status provenance. | Empty/unavailable/processing/failed/experimental/validated states tested; source split verified; no synthetic-as-actual UI; tree votes not called calibrated probabilities; public raw files inaccessible; event history consistent with DB. |
| 8. Raspberry Pi deployment | Port after laptop worker is stable. | Dependency/wheel check, parity predictions/features against laptop fixtures, latency/RAM/disk monitoring, restart recovery, credential storage and network interruption tests. |

At the architecture-audit milestone the first acquisition experiment remained unimplemented and no implementation changes had been authorized. The later approved generated-waveform integration stage is recorded below; physical acquisition remains unimplemented.

## Generated waveform worker and dashboard integration

### Implemented software scope

- The hosted database schema was subsequently inspected by the user. It already contains `acquisition_events` and `adc_waveform_windows`, with RLS enabled. Events store phase durations, context, source and processing status; waveform windows use node numbers 1/2, `feeding` phase values, and `adc_samples bytea`. The existing unique event/node/window constraint and `octet_length(adc_samples)=sample_count*2` check were verified. The initial migration conflicted because it tried to create incompatible table definitions.
- Reworked `202612110002_generated_waveform_processing.sql` as an additive migration over that deployed schema: existing event/window tables and rows are retained; event IDs and upload/lease metadata are added without backfilling existing rows; waveform SHA-256 metadata is added; a separate results table and restricted claim/status/score functions are introduced. No Storage bucket is created for this integration path.
- Adapted the worker to map feeding/reference roles to node numbers 1/2, map `introduction` to the deployed `feeding` phase, and upload five-second binary windows into the existing bytea column in bounded batches. The dashboard API filters on the deployed `source` field. Existing scalar telemetry and `feeding_predictions` remain unchanged.
- Added `ml/worker/` modules for deterministic uint16-LE ADC generation, manifest and checksum validation, baseline/pair/window reconstruction, ADC midpoint removal, full-scale normalization, 200–6,000 Hz filtering, V2-compatible spectral features, two-node fusion, ordered model input validation, frozen V2 inference, Supabase upload/claim/result publication, and local development execution.
- Added `ml/run.py worker` commands for generating one event or a guarded batch, local processing, upload, processing one/all pending events, retrying a failed event, and polling. Generated event data lives under the ignored `ml/data/generated_acquisition/` directory, not in the research CSV datasets.
- Added the isolated `/development/acoustic` private demo view and `/api/development/acoustic` API. The API requires a server-configured, high-entropy `SPAMS_DEMO_TOKEN` and reads generated records through the server-only Supabase client. The token is entered in memory and sent as a bearer header; it is not stored. Generated results are never added to the existing public dashboard or `feeding_predictions`.
- Added worker, database/RLS, and development dashboard response tests. `ml/README.md` documents setup, feature definition caveats and commands.

### First generated event and model result

- The first final-version bundle is `ml/data/generated_acquisition/v1/adc-demo-v1-0024/`; it represents pattern index 23 (`bouts` family), not a response label. It has 100 windows, 50 per node, 80,000 samples/window, 16,000 samples/s, 12-bit code values stored as uint16 little-endian, and 16,000,000 bytes of raw binary. The manifest contains no observer or response label.
- Local processing uses the frozen `20261211T032522Z-5713cd17` model and exact ordered Group A schema of 42 features. It stores `experimental-generated-demo`, synthetic-only provenance, all four uncalibrated class scores, node summaries, signal diagnostics, and feature compatibility notes.
- Final local result (`processed_result.json`): predicted **Strong Response** with uncalibrated scores No Detectable 0.0725, Weak 0.0598, Moderate 0.2745, Strong 0.5931. The event has no observer/response label, so this output has no correctness assessment; it is not an actual response measurement or validated prediction.
- Signal checks: 50 windows per node, no clipped samples, feeding/reference transient counts 97/43 across the 200-second analysis interval (29.1/12.9 detections per minute), and `usable_generated_demo` status. The transient detector and synthetic feature compatibility remain experimental and unvalidated.
- No remaining event patterns were generated. Forty raw event bundles require 640 MB in raw database payload before PostgreSQL overhead; JSON hex encoding approximately doubles bytes sent over the API, mitigated by five-window batches. The batch generator requires a manually measured free database capacity value and refuses an undersized value; it does not remotely query or verify quota.

### Feature compatibility and scientific boundary

- The model metadata freezes 42 features: paired-node RMS, ZCR, spectral centroid/bandwidth/rolloff/dominant frequency/entropy, MFCC 1–4, detected events/min, baseline contrast, four water-quality fields per node, five feeding-minus-reference deltas, and three feeding-context fields.
- The worker follows V2's normalized full-scale RMS, 25 Hz spectral grid, normalized entropy, rolloff and peak-bin definitions, expected ZCR formula derived from lag-one spectral autocorrelation, and the same 18-band log-mel filter bank/DCT for MFCCs. Event-level analysis power is averaged across the 40 introduction/observation windows and contrasted with the 10 baseline windows.
- The V2 simulator did not define a raw-waveform transient detector; its count feature was generated as a noisy event-rate variable. The demo detector uses baseline envelope median + 6 MAD, 3-MAD prominence and a one-second peak-separation rule. This is a declared approximation, not an equivalent validated definition. Generated water-quality and feeding-context values are simulated manifest inputs, not live telemetry measurements. Feature-space compatibility with the synthetic model is unvalidated; actual-data inference is disabled.
- `feeding_predictions.tree_votes` is not reused or populated. A separate results table stores floating-point scores tied to the model version; scores are described as uncalibrated.

### Cloud and hardware blockers

- The user applied the corrected migration. A follow-up Supabase query confirmed `acoustic_processing_results`, `valid_acoustic_class_scores`, `claim_next_acquisition_event`, `set_acquisition_event_status`, and RLS enabled on the results table.
- The user reports 46 MB used of a 500 MB database quota. This leaves approximately 454 MB, enough for the single 16 MB raw event plus overhead, but not all 40 events (640 MB raw). No other event bundles were generated.
- The first upload attempt wrote no rows because the configured API URL pointed to `supabase.com` and returned HTML. The worker now reports this configuration error explicitly. After the user corrected the local project URL, upload of `adc-demo-v1-0024` succeeded.
- The cloud worker claimed and completed the event. Direct post-upload verification found one event row (`source=generated_demo`, upload and processing completed), exactly 100 waveform rows (50 per node), expected sample metadata and checksums, and exactly one processed result. The result is `Strong Response`; scores are No Detectable 0.0725, Weak 0.0598, Moderate 0.2745, Strong 0.5931. The model is `20261211T032522Z-5713cd17`, synthetic-only, `experimental-generated-demo`; scores are uncalibrated. The event has no observer label and no correctness interpretation.
- A direct Supabase query using the dashboard's nested event/results selection returned the generated event and its processed result. The first development-server request timed out during route compilation; production-server verification is recorded in the later dashboard milestone below.
- No firmware, hardware, existing telemetry, preexisting Supabase records, V1/V2 datasets, model artifact, or model training was changed. One new generated event and its experimental processing result were added to Supabase. Physical acoustic acquisition remains separately approval-gated.

### Reproduction

```powershell
.\ml\.venv\Scripts\python.exe ml\run.py worker generate-one --pattern-index 23 --seed 20261211
.\ml\.venv\Scripts\python.exe ml\run.py worker process-local ml\data\generated_acquisition\v1\adc-demo-v1-0024
.\ml\.venv\Scripts\python.exe ml\run.py test
npm run typecheck
npm run lint
npm test
```

At this earlier milestone, Python regression suite 53/53 passed; `npm run typecheck` passed; and focused Node tests passed after correcting a fixture. The latest full regression results and production verification are recorded below.

After hosted-schema reconciliation, the migration was tested twice against a local fixture matching the user-reported existing bytea tables and constraints. The test verifies an existing hardware event remains unchanged, legacy rows are not claimed, generated-event claim/result writes are idempotent, and browser-role access is denied. The adapted worker suite passes 53/53, the local generated event still processes to the same prediction/scores, TypeScript typecheck passes, and targeted ESLint passes. These are local compatibility checks; separate hosted migration and one-event upload/processing were also verified above.

Do not generate or upload the remaining 39 event records: the reported remaining database quota is below their estimated 640 MB raw requirement. Keep the synthetic-only result isolated from actual classifications. Physical waveform acquisition remains approval-gated.

## Acoustic dashboard integration and deployment preparation

- Expanded the private generated-data view with seven acoustic metrics per node, available fused node differences, selected-event inspection, last-successful-processing time, counts for all five processing states, prediction history, class distribution, response history, paired-node RMS/activity trends, and explicit unavailable/experimental/model provenance. All chart points and event details come from the API response; no chart values are hardcoded. Added a Development navigation link in the existing research sidebar.
- Kept the demo endpoint restricted to `source=generated_demo` and protected by the server-side `SPAMS_DEMO_TOKEN` check. The browser never receives `SUPABASE_SECRET_KEY`; the parser rejects non-generated provenance, non-synthetic model provenance, non-experimental deployment status, invalid class scores, invalid timestamps, and non-finite feature values while allowing unavailable (`null`) measurements. No generated result was added to `feeding_predictions`.
- **Production API verification:** `npm run build` completed successfully on Next.js 16.4.6. `next start` served `/development/acoustic` with HTTP 200. An authorized request to `/api/development/acoustic` returned HTTP 200 and the existing `adc-demo-v1-0024` event (`completed`, one result); an unauthenticated request returned HTTP 401. The real authorized response also passed `parseAcousticDemoResponse` with 13 feature values for each node. No database rows were written during these checks.
- **Timeout assessment:** The earlier request stalled while the development server was compiling the route, before an API result was observed. Production compilation/build succeeded and the production API successfully queried Supabase, so the database query and route logic are not the cause demonstrated by current evidence. Initial Next.js compilation on the constrained 4 GB laptop is the most likely source of the timeout; the original timeout was not isolated to one subsystem. A concurrent full test/lint run caused Node's database-test process to run out of memory, confirming that validation must be sequential here.
- **Browser verification:** The integrated browser rendered the private access/empty state, the invalid-token error, and the research dashboard's new Development navigation link. The authenticated event payload was verified against the actual API and parser. The authenticated event visualization itself was not completed in the integrated browser; attempts to bridge the local credential to browser automation were not retained or added to the application. Do not report the event as browser-render verified.
- **Validation:** Python `ml/run.py test`: 53 passed. Sequential Node regression run (`node --experimental-strip-types --test --test-concurrency=1 tests/*.test.mjs`): 30 passed. TypeScript check passed. `npx eslint src tests scripts` passed. Final `npm run build` passed. The repository-wide `npm run lint` scan remained slow and was stopped; an initial concurrent Node run aborted with an out-of-memory error, but the sequential full Node suite passed. The final production server and temporary test bridge are stopped.
- **Credential/deployment preparation:** `.env` is ignored by Git. The production browser chunks contain neither `SUPABASE_SECRET_KEY` nor `SPAMS_DEMO_TOKEN`; the Supabase admin module is marked `server-only`. Required Vercel variables are `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SECRET_KEY`, and a high-entropy `SPAMS_DEMO_TOKEN` (at least 32 characters). Only the first two are public; keep the latter two in Vercel server environment variables. No commit or deployment was made.
- At this earlier milestone, no additional event was uploaded and the previous capacity estimate predated the existing upload. The later expansion kept the same preselected quiet, intermittent, bouts and sustained patterns documented in `ml/README.md`.

## Ten-event acquisition, monitoring and signal analysis

- The live pre-expansion size was 62,782,161 bytes across PostgreSQL databases, including 47,666,867 bytes in the project database. The configured Free Plan quota is 500 MB. The batch required 144,000,000 additional raw waveform bytes before database and visualization overhead. The laptop rechecked capacity before each upload and sequenced generation, upload and processing one event at a time.
- The additive visualization migration was applied with approval. RLS is enabled. Anonymous and authenticated database roles have no direct read grant. The service role has select, insert and update grants. The foreign key requires an existing raw waveform, and the primary key allows a single summary per event, node and window.
- The acoustic dashboard keeps its existing authenticated route and dark layout. It presents readable statuses, percentage-formatted Random Forest class scores, chronological Philippine local timestamps, consistent node and response colors, a stored fusion-difference table and consolidated dataset and model information. The acquisition series and separate legacy simulation record remain distinct.
- Acoustic Signal Analysis selects an event, node, recording phase and zero-based window. The backend reads only metadata or one compact summary per request. The worker reuses the existing decoder, normalization, filter and Supabase input for raw and filtered envelopes, a full-window FFT and window measurements. Summarization is a separate restart-safe worker action.
- The ten-event series completed with 1,000 waveform windows, 500 from each node, and 80,000,000 ADC samples. Every event has one result from `20261211T032522Z-5713cd17`, four valid scores, and the complete ordered feature contract. The legacy simulation event remains in Supabase outside the series.
- The hosted backfill wrote 1,000 visualization summaries. A second run wrote zero rows. The membership, metadata, phase, waveform length, scores and stored summary counts were verified against Supabase. The final cluster size was 222,370,513 bytes of the 500 MB quota, including 207,255,219 bytes in the project database. The visualization relation occupied 9,428,992 bytes, including indexes and TOAST storage. The waveform relation, which includes the legacy event, occupied 183,328,768 bytes.

| Acquisition event | Started (PHT, 11 Dec 2026) | Predicted response |
| --- | --- | --- |
| `adc-demo-v1-0003` | 08:10 | Weak Response |
| `adc-demo-v1-0009` | 08:40 | Weak Response |
| `adc-demo-v1-0012` | 08:55 | Moderate Response |
| `adc-demo-v1-0017` | 09:20 | Moderate Response |
| `adc-demo-v1-0021` | 09:40 | Strong Response |
| `adc-demo-v1-0024` | 09:55 | Strong Response |
| `adc-demo-v1-0028` | 10:15 | Strong Response |
| `adc-demo-v1-0031` | 10:30 | Strong Response |
| `adc-demo-v1-0035` | 10:50 | Strong Response |
| `adc-demo-v1-0039` | 11:10 | Strong Response |

The classification distribution is 0 No Detectable, 2 Weak, 2 Moderate and 6 Strong.

Python passed 57 regression tests. Node passed 33 tests with one test process at a time and one WebAssembly compilation task after an initial database-test run exhausted the laptop's available memory. `npm run typecheck` and `npx eslint src tests scripts` passed.

`npm run build` passed on Next.js 16.4.6. The local production server passed authenticated and unauthenticated API checks, phase and window validation, and missing-event handling against Supabase. Headless Chrome exercised all four signal selectors, waveform and spectrum rendering, the min/max tooltip, missing-summary and failed-request states, retry, and widths from 320 through 1,440 pixels without horizontal page overflow. The largest sampled summary response was 18,029 bytes. The deployed Vercel results API also returned all ten acquisition events. The refreshed interface and signal route were verified locally, with Vercel deployment held for approval. The configured server credential values were absent from the 43 browser JavaScript chunks checked.

### Commit and deployment

The Supabase SQL migration `202612110003_acoustic_window_visualizations.sql` is already applied to the existing project. For another environment, apply it after `202612110002_generated_waveform_processing.sql` and run `ml/run.py worker visualize` against that environment's completed acquisition recordings before deployment.

After approval, run the following from the repository root to create and push the commit:

```powershell
git add -- PROJECT_CONTEXT.md DEVELOPMENT_PROGRESS.md RESEARCH_DECISIONS.md ml/README.md ml/worker/run_worker.py ml/worker/visualizations.py ml/tests/test_acoustic_visualizations.py src/app/api/development/acoustic/route.ts src/app/api/development/acoustic/signal/route.ts src/app/development/acoustic/page.tsx src/app/research.css src/components/acoustic-signal-analysis.tsx src/components/research-workspace.tsx src/lib/acoustic-signal.ts src/lib/dashboard.ts supabase/migrations/202612110003_acoustic_window_visualizations.sql tests/database.test.mjs tests/demo-dashboard.test.mjs
git diff --cached --check
git commit -m "Expand SPAMS acoustic acquisitions and add signal analysis"
git push origin main
```

Use the existing Vercel project serving `spams-tawny.vercel.app`. If it deploys from `main`, verify the deployment for the new commit. For manual deployment, authenticate with `vercel login`, run `vercel link` and select the existing project, then run `vercel --prod` from that checkout. The Production environment needs `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SECRET_KEY` and `SPAMS_DEMO_TOKEN`. Open `/development/acoustic`, load results, and check the ten-event history plus a node, phase and window selection in Acoustic Signal Analysis.

## Public acoustic monitoring showcase

- Migration `202612110004_public_acoustic_examples.sql` provides a read-only anonymous view of the ten selected generated acquisitions. Results require a completed upload, completed processing and the frozen model version. The view publishes paired scalar acoustic features and class scores, with no waveform bytes or worker metadata.
- Acoustic Monitoring replaces the outdated development banner with scalar features computed from the stored generated input. The Overview, Feeding Events and Feeding Classification pages show the corresponding simulation panels. Gateway and field readings remain in their existing panels.
- The approved migration was applied. Anonymous Supabase requests returned exactly ten generated summaries and were denied direct reads of acquisitions, ADC windows, waveform visualizations and processing results. The projection joins by acquisition UUID because display identifiers differ between the existing acquisition and result tables. TypeScript, source lint and 34 sequential Node tests passed.

## Public development demo results

- `/development/acoustic` now fetches completed demo summaries from a public read-only API backed only by `public_acoustic_examples`. It requires no passkey to show the selected event, class scores, paired scalar feature summaries and history.
- The full processing diagnostics and waveform visualization remain optional and token-protected. The public route never reads or returns raw waveform bytes, acquisition UUIDs, private processing errors/statuses or window summaries; the UI continues to identify these predictions as simulated and experimental.
- No migration or database change was needed. TypeScript, scoped ESLint, the production build and all six focused dashboard tests passed. The local production-server API returned HTTP 200 without authorization, with exactly 10 generated records and only allowlisted fields; the private endpoint still returned HTTP 401 without a token. Browser verification confirmed the public result panels load without a token. The full Node suite was attempted but `database.test.mjs` hit a native out-of-memory error with about 348 MB available; the other 24 tests passed. Vercel was not deployed.
