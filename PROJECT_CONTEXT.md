# SPAMS project context

Manuscript title: *SPAMS (Smart Pond Aqua-Quality Monitoring System): An ESP32-Based Two-Point Acoustic and Water-Quality Sensor-Fusion System for Nile Tilapia (Oreochromis niloticus) Feeding Response Classification*.

**Smart Pond Aqua-Quality Monitoring System (SPAMS)** studies observable Nile tilapia feeding responses using two-point acoustic and water-quality sensor fusion. The four classes are No Detectable Response, Weak Response, Moderate Response, and Strong Response. Feeding classification and water-quality assessment serve separate purposes. The classifier does not diagnose health, stress, disease, or appetite.

## Approved cloud-centered target architecture

```text
ESP32 Node 1 (Feeding Zone) ─┐
                             ├─ ESP-NOW ─> Central ESP32 Gateway
ESP32 Node 2 (Reference Zone)┘                  │
                                                ├─ Existing HTTPS telemetry upload
                                                └─ New authenticated binary-chunk upload
                                                        │
                                                        v
                                         Vercel device API / Supabase
                                         ├─ PostgreSQL telemetry + manifests/status
                                         └─ Existing bytea waveform windows (capacity-gated)
                                                        │
                                                        v
                                         Laptop Python processing worker
                                         ├─ DSP/filtering and feature extraction
                                         ├─ two-node synchronization/fusion
                                         ├─ water-quality join and schema validation
                                         ├─ Generated demo: frozen V2 model, experimental only
                                         └─ Actual records: compatible actual-data model required
                                                        │
                                                        v
                                         Supabase processed event results
                                                        │
                                                        v
                                         Vercel dashboard ── RLS-scoped Supabase reads
```

The laptop retrieves gateway-uploaded waveform chunks from Supabase; it does not connect directly to the ESP32 nodes. The deployed database already has event and waveform-window tables storing one binary window per bytea row. The generated-demo integration reuses these tables, with a database-capacity gate; evaluate a private Storage migration if measured capacity or scaling needs justify it. The laptop writes processed features and results back to Supabase, and the dashboard reads telemetry, processing status, and results from Supabase. The gateway's existing HTTPS connection and scalar telemetry behavior must remain working while the waveform path is added.

## Verified current state and boundaries

- Node 1 is the feeding-zone role; Node 2 is the reference-zone role. The tracked [`code.py`](code.py) is the central ESP32 gateway receiver/uploader. No node-side firmware source, board-specific ADC setup, analog front-end schematic, or wiring/BOM was found in the repository.
- Current telemetry consists of water-quality values and scalar `piezo_raw`/`piezo_detected` values. They are not raw sampled waveforms. The Supabase schema also has sparse `acoustic_samples` fields for echo time, amplitude, return count, and quality; these are not waveform chunks.
- The approved 16 kHz, intended 24-bit resolution, 200–6,000 Hz band, 5-second windows, and 100 ms node alignment are targets in [`model_config.json`](ml/config/model_config.json), not verified hardware capabilities. The 50/50/150-second event schedule is present in the V2 simulation configuration. The manuscript PDF itself was not present in the audited workspace; manuscript wording could not be independently checked in this audit.
- V2's final Random Forest and evaluation are synthetic-only. The result is not suitable for operational actual feeding-response predictions. Do not publish it as validated actual inference.
- Existing `feeding_predictions` storage and dashboard display are present, as is `ml/classify_feeding_event.py` with an explicit publish option for the original study-model bundle. That path expects precomputed event features and tree-vote counts; it is not a waveform processing worker. Do not use the synthetic model in the existing publisher.
- The current device telemetry API accepts bounded JSON (32 KiB default body cap), and gateway telemetry uploads every 30 seconds. Its present telemetry contract must not be used to carry raw ADC arrays.
- The tracked gateway source contains hard-coded Wi-Fi/device credentials. Treat them as exposed: rotate/revoke them and remove secrets from source/history before further sharing or field operation. Credential values are intentionally not repeated here; this audit did not edit firmware.
- Generated waveform processing is now approved as a temporary software-only stage. It does not change the physical acquisition boundary: real hardware capture and actual-data classification remain separately gated.
- Hosted-schema inspection found existing `acquisition_events` and `adc_waveform_windows` tables with RLS enabled, a UUID event foreign key, node numbers 1/2, and raw `adc_samples bytea`. Reuse these tables without replacing or backfilling existing rows. The initial script failed because it attempted to recreate an existing relation.
- The corrected migration has now been applied by the user and its results table, worker functions and RLS were verified. One generated event was uploaded and processed through Supabase; its 100 bytea windows and single experimental result were verified. The initial local development-server request timed out during route compilation; the production API and authorized response are verified in [`DEVELOPMENT_PROGRESS.md`](DEVELOPMENT_PROGRESS.md).
- The workspace implementation of `/development/acoustic` displays the approved completed generated-demo summaries from the read-only `public_acoustic_examples` view without a passkey. Detailed processing status, full paired-node features and waveform-window diagnostics remain behind the optional server-token access section. The public response contains only selected scalar features and class scores; raw waveforms and private processing tables remain protected. Local production-mode verification passed; Vercel deployment is still pending.
- The user subsequently verified authenticated access on the deployed Vercel dashboard. The acquisition expansion and signal analysis use this same route and worker. The separate, pre-existing Supabase record with `source = 'simulation'` is outside the ten-event acquisition dataset.
- The ten-event series is complete in Supabase with 1,000 waveform windows, 80 million ADC samples, 10 model results and 1,000 private visualization summaries. The database and dashboard use the existing acquisition and authentication architecture.
- Public Overview, Acoustic Monitoring, Feeding Events and Feeding Classification include a labeled simulation showcase for the ten-event series. The anonymous dashboard reads a fixed, read-only view of selected scalar features and scores. Gateway telemetry, field outcomes and the private waveform and processing tables stay in their existing paths.
- Continue using Python 3.11 and [`ml/run.py`](ml/run.py), which avoids the root firmware filename shadowing Python's standard-library `code` module. See [`ml/README.md`](ml/README.md).

## Acquisition and model boundaries

Use the target sampling and recording schedule as design requirements pending board/ADC verification. Distinguish ADC effective resolution from bytes per stored sample: storing a 12-bit ADC code in a 24-bit word does not create 24-bit measurement resolution. Preserve complete events and both node streams together. Validate actual feature compatibility and collect independently observed actual labels before training or enabling a field model. Keep synthetic and actual datasets, model bundles, and dashboard provenance separate.

The generated ADC acquisitions use 12-bit codes in 16-bit little-endian containers at 16 kHz. The worker uses the frozen V2 synthetic-only model with 42 features. The visualization worker uses stored windows to publish compact waveform envelopes and window FFT summaries through a private table and authenticated API. The model's synthetic holdout evaluation remains the extent of its validation. Physical waveform acquisition remains separately gated. See [`DEVELOPMENT_PROGRESS.md`](DEVELOPMENT_PROGRESS.md) and [`RESEARCH_DECISIONS.md`](RESEARCH_DECISIONS.md) for hosted counts, capacity, implementation status and limitations.

Read [development progress](DEVELOPMENT_PROGRESS.md) for evidence and blockers, and [research decisions](RESEARCH_DECISIONS.md) for methodology. Preserve V1 artifacts and the two-node architecture. Keep credentials, private telemetry, virtual environments, and generated models out of Git. Untracking a credential file does not remove it from history.
