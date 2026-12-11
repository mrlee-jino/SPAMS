# SPAMS project context

Manuscript title: *SPAMS (Smart Pond Aqua-Quality Monitoring System): An ESP32-Based Two-Point Acoustic and Water-Quality Sensor-Fusion System for Nile Tilapia (Oreochromis niloticus) Feeding Response Classification*.

**Smart Pond Aqua-Quality Monitoring System (SPAMS)** studies observable Nile tilapia feeding responses using two-point acoustic and water-quality sensor fusion. The four classes are No Detectable Response, Weak Response, Moderate Response, and Strong Response. Feeding classification and water-quality assessment serve separate purposes. The classifier does not diagnose health, stress, disease, or appetite.

- Node 1 monitors the feeding zone. Node 2 monitors the reference zone. The shore ESP32 gateway relays data over the ESP-NOW and Wi-Fi monitoring chain.
- Current telemetry includes water measurements and scalar piezo readings. The intended signal path is paired waveform acquisition → local Python processing → supervised Random Forest inference → Supabase → Vercel dashboard. Laptop inference comes first. Raspberry Pi is a future deployment target.
- The manuscript targets 16 kHz capture, intended 24-bit sampling, a 200–6,000 Hz analysis band, five-second windows, and 100 ms alignment. Treat these as design targets pending hardware validation. Scalar piezo data cannot reconstruct the waveform features.
- The manuscript baseline in `ml/config/model_config.json` uses 200 trees, unlimited depth, minimum leaf size 2, balanced class weights, and seed 42. The sample is a feeding event. Keep all windows from each event in the same partition and keep synthetic and actual data separate.
- Use the existing Python 3.11 virtual environment and `ml/run.py`. The root firmware file `code.py` can otherwise shadow Python’s standard-library module. See [ML README](ml/README.md). The legacy Supabase publishing worker expects its original fitted forest and manifest. Offline model bundles require an explicit integration decision before live publishing.

Read [development progress](DEVELOPMENT_PROGRESS.md) for evidence and blockers, and [research decisions](RESEARCH_DECISIONS.md) for methodology. Preserve V1 artifacts and the two-node architecture. Keep credentials, private telemetry, virtual environments, and generated models out of Git. Untracking a credential file does not remove it from history.
