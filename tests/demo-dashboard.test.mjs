import test from "node:test";
import assert from "node:assert/strict";
import { bearerToken, validDemoToken } from "../src/lib/server/demo-auth.ts";
import { acquisitionTimestamp, parseAcousticSelection, recordingPhase } from "../src/lib/acoustic-signal.ts";
import {
  completedAcousticDemoResult,
  parseAcousticDemoResponse,
  parsePublicAcousticDemoResponse,
} from "../src/lib/dashboard.ts";

test("development demo token requires a long exact bearer secret", () => {
  const secret = "a".repeat(32);
  assert.equal(bearerToken(`Bearer ${secret}`), secret);
  assert.equal(bearerToken(secret), null);
  assert.equal(bearerToken(`Bearer ${secret} `), null);
  assert.equal(validDemoToken(secret, secret), true);
  assert.equal(validDemoToken("b".repeat(32), secret), false);
  assert.equal(validDemoToken(secret, "short"), false);
  assert.equal(validDemoToken(null, secret), false);
});

test("demo dashboard response requires generated records and valid processing states", () => {
  assert.deepEqual(parseAcousticDemoResponse({ events: [] }), []);
  const event = {
    id: "uuid",
    event_id: "adc-demo-0001",
    started_at: "2026-12-11T00:00:00Z",
    processing_status: "pending",
    upload_status: "complete",
    upload_error: null,
    processing_error: null,
    data_provenance: "generated_demo",
    acoustic_processing_results: [],
  };
  assert.deepEqual(parseAcousticDemoResponse({ events: [event] }), [event]);
  assert.throws(() => parseAcousticDemoResponse({ events: [{ ...event, data_provenance: "actual_research" }] }));
  assert.throws(() => parseAcousticDemoResponse({ events: [{ ...event, processing_status: "published" }] }));
  assert.throws(() => parseAcousticDemoResponse({ events: [{ ...event, acoustic_processing_results: [{}] }] }));
});

test("public acoustic response only accepts generated demo summaries", () => {
  const example = {
    event_id: "adc-demo-v1-0003",
    started_at: "2026-12-11T00:00:00Z",
    source: "generated_demo",
    predicted_response: "Moderate Response",
    model_version: "synthetic-v2",
    class_scores: {
      "No Detectable Response": 0.1,
      "Weak Response": 0.2,
      "Moderate Response": 0.6,
      "Strong Response": 0.1,
    },
    feeding_rms: 0.25,
    reference_rms: 0.1,
    feeding_dominant_hz: 1025,
    reference_dominant_hz: null,
    feeding_events_per_min: 5,
    reference_events_per_min: 2,
  };
  assert.deepEqual(
    parsePublicAcousticDemoResponse({ events: [example] }),
    [example],
  );
  assert.deepEqual(parsePublicAcousticDemoResponse({ events: [] }), []);
  assert.throws(() =>
    parsePublicAcousticDemoResponse({ events: [{ ...example, source: "actual_research" }] }),
  );
  assert.throws(() =>
    parsePublicAcousticDemoResponse({
      events: [{
        ...example,
        class_scores: { ...example.class_scores, "Moderate Response": Number.NaN },
      }],
    }),
  );
  assert.throws(() =>
    parsePublicAcousticDemoResponse({
      events: [{ ...example, feeding_rms: Number.POSITIVE_INFINITY }],
    }),
  );
});

test("demo dashboard accepts missing measurements but rejects invalid model provenance and values", () => {
  const result = {
    predicted_response: "Moderate Response",
    class_scores: {
      "No Detectable Response": 0.1,
      "Weak Response": 0.2,
      "Moderate Response": 0.6,
      "Strong Response": 0.1,
    },
    model_version: "synthetic-v2",
    processing_timestamp: "2026-12-11T00:00:00Z",
    signal_quality_status: "usable_generated_demo",
    node_features: {
      feeding: { rms: 0.25, dominant_hz: null },
      reference: { rms: 0.1 },
    },
    features: { delta_rms: 0.15, delta_dominant_hz: null },
    signal_quality: {
      feeding: { clipped_sample_fraction: 0, window_count: 50 },
      reference: { clipped_sample_fraction: 0, window_count: 50 },
    },
    model_provenance: "synthetic-only",
    deployment_status: "experimental-generated-demo",
    score_kind: "uncalibrated Random Forest mean class scores",
    feature_mapping_status: "experimental mapping",
  };
  const event = {
    id: "uuid",
    event_id: "adc-demo-0001",
    started_at: "2026-12-11T00:00:00Z",
    processing_status: "completed",
    upload_status: "complete",
    upload_error: null,
    processing_error: null,
    data_provenance: "generated_demo",
    acoustic_processing_results: [result],
  };

  assert.deepEqual(parseAcousticDemoResponse({ events: [event] }), [event]);
  assert.equal(completedAcousticDemoResult(event), result);
  assert.equal(
    completedAcousticDemoResult({ ...event, processing_status: "incomplete" }),
    undefined,
  );
  assert.equal(completedAcousticDemoResult({ ...event, upload_status: "failed" }), undefined);
  assert.throws(() =>
    parseAcousticDemoResponse({
      events: [{
        ...event,
        acoustic_processing_results: [{
          ...result,
          deployment_status: "validated",
        }],
      }],
    }),
  );
  assert.throws(() =>
    parseAcousticDemoResponse({
      events: [{
        ...event,
        acoustic_processing_results: [{
          ...result,
          node_features: { feeding: { rms: Number.NaN }, reference: {} },
        }],
      }],
    }),
  );
});

test("acoustic recording selection respects node, phase and zero-based window boundaries", () => {
  const event = "22d264e2-3e7d-5c7a-9e6e-554d67d72f96";
  const parse = (query) => parseAcousticSelection(new URLSearchParams(`event=${event}&${query}`));
  assert.deepEqual(parse("node=1"), { event, node: 1, phase: null, window: null });
  assert.deepEqual(parse("node=2&phase=feeding&window=10"), { event, node: 2, phase: "feeding", window: 10 });
  assert.equal(parse("node=3"), null);
  assert.equal(parse("node=1&phase=baseline"), null);
  assert.equal(parse("node=1&phase=unknown&window=0"), null);
  assert.equal(parse("node=2&phase=observation&window=-1"), null);
  assert.deepEqual([0, 9, 10, 19, 20, 49, 50].map((index) => recordingPhase(index, 50, 50, 150)), [
    "baseline", "baseline", "feeding", "feeding", "observation", "observation", null,
  ]);
  assert.equal(recordingPhase(0, 51, 50, 150), null);
  assert.equal(recordingPhase(7, 35, 60, 155), "feeding");
});

test("acoustic timestamps distinguish same-day events in Philippine local time", () => {
  const early = acquisitionTimestamp("2026-12-11T00:00:00Z", true);
  const late = acquisitionTimestamp("2026-12-11T00:15:00Z", true);
  assert.match(early, /08:00/);
  assert.match(late, /08:15/);
});
