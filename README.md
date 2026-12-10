# SPAMS

Smart Pond Aqua-Quality Monitoring System: a two-functional-node aquaculture monitoring research platform.

## Current status

The home page and `/live` provide public, read-only monitoring. `/demo` redirects to the research dashboard. Device ingestion requires private machine credentials; physical pump controls are disabled. Follow [public monitoring setup](docs/public-monitoring.md) before activating hosted data.

## Research dashboard

The public research dashboard presents records for two monitoring positions, Feeding Zone and Reference Zone, with a separate shore gateway. Hardware and simulated records are labeled by gateway. The classification worker runs a fitted study model on prepared feeding events and publishes its results to Supabase.

### Run

Requires Node.js 22.18+ (validated with Node 24.19.0) and npm.

```sh
npm ci
npm run dev
```

Open the development server on port 3000. Production:

```sh
npm run lint
npm run typecheck
npm test
npm run build
npm start
```

Build and development scripts use Next.js's supported webpack mode for compatibility with this cloud environment's Turbopack process/port restrictions. No environment variables or secrets are needed for Phase 1.

### Included

- Overview with system status and two monitoring-node statuses.
- Separate Node 1 and Node 2 details with connection and sensor health.
- Monitoring pages for Node 1 (Feeding Zone) and Node 2 (Reference Zone).
- Water-quality readings for temperature, pH, TDS, and turbidity voltage.
- An acoustic page that explicitly labels feature extraction as pending.
- Published feeding-event results scoped to the selected gateway, including response class, tree vote shares, model version, and optional observer consensus.
- Manuscript-reported model evaluation, confusion matrix, sensor agreement, and record delivery.
- App Router loading, error/retry and not-found pages, plus empty command and research-observation states.

The dashboard labels hardware and simulated database records separately. Missing readings remain unavailable.

### Run the study classifier

Apply `supabase/migrations/202612110001_feeding_predictions.sql` after the existing migrations. The Python worker uses the original fitted scikit-learn `RandomForestClassifier` saved with joblib. Use the training environment's Python and dependency versions to load that artifact. Install the worker dependencies with `python -m pip install -r ml/requirements.txt`. Load only the project's trusted model artifact.

Provide a JSON model manifest containing:

| Key | Value |
| --- | --- |
| `model_version` | Stable identifier for the fitted artifact and its preprocessing |
| `feature_order` | Exact ordered list of feature names used during fitting |
| `class_map` | Object mapping string forms of the model's fitted labels to `no_detectable`, `weak`, `moderate`, and `strong` |

Pass one event JSON file with `gateway_id` (the registered gateway UUID), `event_id`, an ISO 8601 `event_at` with UTC offset, optional `consensus_label` in the study vocabulary, and `features` (an object mapping those exact feature names to finite numbers). Prepare features with the original study pipeline, including quality screening, synchronized two-zone acoustic summaries and their differences, water-quality measurements, feeding context, and any transformations used during fitting. The manuscript describes the feature families. The precise column order and preprocessing parameters come from the original training workflow. Live scalar piezo ADC readings lack the waveform detail required to derive those features.

```sh
python ml/classify_feeding_event.py study-model.joblib model-manifest.json event.json
python ml/classify_feeding_event.py study-model.joblib model-manifest.json event.json --publish
```

The first command prints the result. Publishing requires `SUPABASE_URL` and `SUPABASE_SECRET_KEY` in the worker's environment. The worker upserts by gateway, event ID, and model version. Selecting that gateway in the dashboard displays the result. Public ponds expose the published event ID, time, prediction, vote counts, model version, and any supplied consensus label. Keep unpublished features and recordings local. The displayed class is the forest's scikit-learn prediction. The score is the share of individual trees voting for a class, which can differ from the ensemble's averaged class estimate.

### Structure

```text
src/app/                 App Router routes, shared layout, loading/error/404 boundaries
src/components/          Workspace shell, shared UI and reusable domain panels
src/lib/                 Typed models, aggregation, validation, Supabase and server helpers
supabase/                Migrations and public workspace provisioning
tests/                   PostgreSQL/RLS, command, telemetry, CSRF and regression tests
docs/public-monitoring.md Current Supabase/Vercel setup and research processing
docs/hardware-first-node.md DS18B20 commissioning plan
```

Dependencies are locked in `package-lock.json`: Next.js 16.4.3, React 19.3.1, Tailwind 4.3.3, Recharts 3.10.1, Lucide React 1.66.0, TypeScript 5.9.3. The backend uses `@supabase/supabase-js`, `server-only`, and a development-only PGlite PostgreSQL test engine.

### Validation

Lint, TypeScript, the automated PostgreSQL/RLS, research, simulator and regression tests and an optimized production build are required checks. Browser smoke validation covers every implemented route at desktop and mobile sizes, chart range selection, sample export, notifications, mobile navigation and invalid-node 404 behavior. Loading and error boundaries are implemented; forced runtime error recovery has not been automated.

### Backend activation and next steps

Apply all migrations and provision a public workspace using [the current setup guide](docs/public-monitoring.md). No administrator account is required. Forecast and alert processing is implemented but needs an authorized scheduler configuration. Physical hardware integration and field validation remain future work. Vercel deployment has not been performed by this agent.
