import test from "node:test";
import assert from "node:assert/strict";
import { bearerToken, validDemoToken } from "../src/lib/server/demo-auth.ts";
import { parseAcousticDemoResponse } from "../src/lib/dashboard.ts";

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
