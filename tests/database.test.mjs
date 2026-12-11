import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { PGlite } from "@electric-sql/pglite";
const A = "11111111-1111-4111-8111-111111111111",
  B = "22222222-2222-4222-8222-222222222222";
const pondA = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
  pondB = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb";
const gateway = "cccccccc-cccc-4ccc-8ccc-cccccccccccc",
  otherGateway = "dddddddd-dddd-4ddd-8ddd-dddddddddddd";
const boot = "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee";
async function setup(publicAccess = false) {
  const db = new PGlite();
  await db.exec(
    `create role anon;create role authenticated;create role service_role bypassrls;create schema auth;create table auth.users(id uuid primary key);create function auth.uid() returns uuid language sql stable as $$ select nullif(current_setting('request.jwt.claim.sub',true),'')::uuid $$;grant usage on schema auth to authenticated,service_role;grant execute on function auth.uid() to authenticated,service_role;create schema storage;create table storage.buckets(id text primary key,name text not null,public boolean not null,file_size_limit bigint,allowed_mime_types text[]);`,
  );
  for (const file of [
    "202610310001_phase2.sql",
    "202610310002_device_workflows.sql",
    "202611180001_water_quality_telemetry.sql",
    "202612080001_vibration_telemetry.sql",
    "202612110002_generated_waveform_processing.sql",
  ])
    await db.exec(
      await readFile(
        new URL("../supabase/migrations/" + file, import.meta.url),
        "utf8",
      ),
    );
  if (publicAccess)
    for (const file of [
      "202610310003_public_monitoring.sql",
      "202610310004_research_jobs.sql",
      "202612110001_feeding_predictions.sql",
    ])
      await db.exec(
        await readFile(
          new URL("../supabase/migrations/" + file, import.meta.url),
          "utf8",
        ),
      );
  await db.exec(
    `insert into auth.users values('${A}'),('${B}');insert into ponds(id,name) values('${pondA}','A'),('${pondB}','B');insert into pond_admins values('${pondA}','${A}'),('${pondB}','${B}');insert into gateways(id,pond_id,name) values('${gateway}','${pondA}','Gateway A'),('${otherGateway}','${pondB}','Gateway B');`,
  );
  return db;
}
async function setupWaveform() {
  const db = new PGlite();
  await db.exec(
    `create role anon;create role authenticated;create role service_role bypassrls;create schema storage;create table storage.buckets(id text primary key,name text not null,public boolean not null,file_size_limit bigint,allowed_mime_types text[]);`,
  );
  await db.exec(
    `create table public.acquisition_events (
      id uuid primary key default gen_random_uuid(),
      started_at timestamptz not null,
      baseline_seconds integer not null,
      feeding_seconds integer not null,
      observation_seconds integer not null,
      estimated_feed_g double precision,
      days_after_stocking integer,
      source text not null,
      processing_status text not null default 'incomplete'
        check (processing_status in ('pending','processing','completed','incomplete','failed')),
      created_at timestamptz default now()
    );
    create table public.adc_waveform_windows (
      id uuid primary key default gen_random_uuid(),
      event_id uuid not null references public.acquisition_events(id) on delete cascade,
      node_number smallint not null check (node_number in (1,2)),
      window_index integer not null,
      phase text not null check (phase in ('baseline','feeding','observation')),
      sampled_at timestamptz not null,
      sample_rate_hz integer not null,
      adc_resolution_bits integer not null,
      sample_storage_bits integer not null,
      sample_count integer not null,
      sample_encoding text not null,
      adc_samples bytea not null,
      temperature_c double precision,
      ph_value double precision,
      tds_ppm double precision,
      turbidity_ntu double precision,
      created_at timestamptz default now(),
      unique (event_id,node_number,window_index),
      check (octet_length(adc_samples) = sample_count * 2)
    );
    alter table public.acquisition_events enable row level security;
    alter table public.adc_waveform_windows enable row level security;`,
  );
  await db.query(
    `insert into public.acquisition_events
      (id,started_at,baseline_seconds,feeding_seconds,observation_seconds,source,processing_status)
     values ('88888888-8888-4888-8888-888888888888',now(),50,50,150,'hardware','pending')`,
  );
  const migration = await readFile(
    new URL("../supabase/migrations/202612110002_generated_waveform_processing.sql", import.meta.url),
    "utf8",
  );
  await db.exec(migration);
  await db.exec(migration);
  const visualization = await readFile(new URL("../supabase/migrations/202612110003_acoustic_window_visualizations.sql", import.meta.url), "utf8");
  await db.exec(visualization);
  await db.exec(visualization);
  return db;
}
test("existing bytea waveform schema is preserved and workers claim/write idempotently", async (t) => {
  const db = await setupWaveform();
  try {
    await db.exec("set role service_role");
    const preserved = await db.query(
      "select event_id,upload_status,source from acquisition_events where id='88888888-8888-4888-8888-888888888888'",
    );
    assert.deepEqual(preserved.rows, [{
      event_id: null,
      upload_status: "legacy",
      source: "hardware",
    }]);
    const eventId = "99999999-9999-4999-8999-999999999999";
    await db.query(
      `insert into acquisition_events
        (id,event_id,started_at,baseline_seconds,feeding_seconds,observation_seconds,
         source,upload_status,processing_status)
       values ($1,'demo',now(),50,50,150,'generated_demo','complete','pending')`,
      [eventId],
    );
    const claim = await db.query(
      "select claim_next_acquisition_event('worker-a',false) as event_id",
    );
    assert.equal(claim.rows[0].event_id, eventId);
    assert.equal(
      (await db.query("select claim_next_acquisition_event('worker-b',false) as event_id")).rows[0].event_id,
      null,
    );
    await db.query(
      "select set_acquisition_event_status($1,'worker-a','completed',null)",
      [eventId],
    );
    const result = {
      acquisition_event_id: eventId,
      event_id: "demo",
      event_at: new Date().toISOString(),
      processing_status: "completed",
      model_version: "synthetic-v2",
      model_provenance: "synthetic-only",
      deployment_status: "experimental-generated-demo",
      predicted_response: "Moderate Response",
      class_scores: JSON.stringify({
        "No Detectable Response": 0.1,
        "Weak Response": 0.2,
        "Moderate Response": 0.6,
        "Strong Response": 0.1,
      }),
      score_kind: "uncalibrated Random Forest mean class scores",
      features: "{}",
      node_features: "{}",
      signal_quality_status: "usable_generated_demo",
      signal_quality: "{}",
      feature_mapping_status: "generated demo",
      processing_timestamp: new Date().toISOString(),
      data_provenance: "generated_demo",
    };
    const resultValues = [
      result.acquisition_event_id, result.event_id, result.event_at, result.processing_status,
      result.model_version, result.model_provenance,
      result.deployment_status, result.predicted_response, result.class_scores,
      result.score_kind, result.features, result.node_features, result.signal_quality_status,
      result.signal_quality, result.feature_mapping_status, result.processing_timestamp,
      result.data_provenance,
    ];
    await db.query(
      `insert into acoustic_processing_results
        (acquisition_event_id,event_id,event_at,processing_status,model_version,model_provenance,deployment_status,predicted_response,class_scores,
         score_kind,features,node_features,signal_quality_status,signal_quality,feature_mapping_status,
         processing_timestamp,data_provenance)
       values ($1,$2,$3,$4,$5,$6,$7,$8,$9::jsonb,$10,$11::jsonb,$12::jsonb,$13,$14::jsonb,$15,$16,$17)
       on conflict (acquisition_event_id,model_version) do update set class_scores=excluded.class_scores`,
      resultValues,
    );
    await db.query(
      `insert into acoustic_processing_results
        (acquisition_event_id,event_id,event_at,processing_status,model_version,model_provenance,deployment_status,predicted_response,class_scores,
         score_kind,features,node_features,signal_quality_status,signal_quality,feature_mapping_status,
         processing_timestamp,data_provenance)
       values ($1,$2,$3,$4,$5,$6,$7,$8,$9::jsonb,$10,$11::jsonb,$12::jsonb,$13,$14::jsonb,$15,$16,$17)
       on conflict (acquisition_event_id,model_version) do update set class_scores=excluded.class_scores`,
      resultValues,
    );
    assert.equal((await db.query("select * from acoustic_processing_results")).rows.length, 1);
    await assert.rejects(
      db.query(
        `insert into acoustic_processing_results
          (acquisition_event_id,event_id,event_at,model_version,model_provenance,deployment_status,predicted_response,class_scores,
           score_kind,features,node_features,signal_quality_status,signal_quality,feature_mapping_status,
           processing_timestamp,data_provenance)
         values ($1,'demo',now(),'bad','synthetic-only','experimental-generated-demo','Moderate Response','{}',
         'uncalibrated Random Forest mean class scores','{}','{}','bad','{}','bad',now(),'generated_demo')`,
        [eventId],
      ),
      /check constraint/,
    );
    await db.exec("reset role; set role anon");
    await assert.rejects(db.query("select * from acquisition_events"), /permission denied/);
    await assert.rejects(db.query("select * from adc_waveform_windows"), /permission denied/);
    await assert.rejects(db.query("select * from acoustic_processing_results"), /permission denied/);
    await db.exec("reset role");
    assert.equal(
      (await db.query("select * from storage.buckets where id='spams-adc-waveforms'")).rows.length,
      0,
    );
    await t.test("acoustic window summaries are private, unique, and tied to stored waveforms", async () => {
      await db.query(`insert into public.adc_waveform_windows
        (event_id,node_number,window_index,phase,sampled_at,sample_rate_hz,adc_resolution_bits,sample_storage_bits,sample_count,sample_encoding,adc_samples)
        values ($1,1,0,'baseline',now(),16000,12,16,1,'uint16_le',decode('0008','hex'))`, [eventId]);
      const insert = `insert into public.acoustic_window_visualizations
        (event_id,node_number,window_index,phase,sample_rate_hz,raw_envelope,filtered_envelope,spectrum,metrics,schema_version)
        values ($1,$2,0,'baseline',16000,'[[0,0]]','[[0,0]]','{}','{}',1)`;
      await db.exec("set role service_role");
      await db.query(insert, [eventId, 1]);
      await db.query(`${insert} on conflict (event_id,node_number,window_index) do nothing`, [eventId, 1]);
      assert.equal((await db.query("select count(*)::int as total from public.acoustic_window_visualizations")).rows[0].total, 1);
      await assert.rejects(db.query(insert, [eventId, 2]), /foreign key/);
      await assert.rejects(db.query("delete from public.acoustic_window_visualizations"), /permission denied/);
      for (const role of ["anon", "authenticated"]) {
        await db.exec(`reset role; set role ${role}`);
        await assert.rejects(db.query("select * from public.acoustic_window_visualizations"), /permission denied/);
      }
      await db.exec("reset role");
    });
    await t.test("public acoustic examples expose scalars only for the selected completed cohort", async () => {
      const publication = await readFile(new URL("../supabase/migrations/202612110004_public_acoustic_examples.sql", import.meta.url), "utf8");
      await db.exec(publication);
      await db.exec(publication);
      await db.exec("set role anon");
      assert.deepEqual((await db.query("select * from public_acoustic_examples")).rows, []);
      await db.exec("reset role");
      await db.query("update acquisition_events set event_id='adc-demo-v1-0003' where id=$1", [eventId]);
      await db.query(`update acoustic_processing_results set event_id='adc-v1-0003',
        model_version='20261211T032522Z-5713cd17', node_features=$2 where acquisition_event_id=$1`, [
        eventId, JSON.stringify({ feeding: { rms: 0.035, dominant_hz: 1025 }, reference: { rms: 0.012 } }),
      ]);
      await db.exec("set role anon");
      assert.deepEqual((await db.query(`select event_id,source,feeding_rms,reference_rms,feeding_dominant_hz,
        reference_dominant_hz,predicted_response from public_acoustic_examples`)).rows, [{
        event_id: "adc-demo-v1-0003", source: "generated_demo", feeding_rms: 0.035,
        reference_rms: 0.012, feeding_dominant_hz: 1025, reference_dominant_hz: null,
        predicted_response: "Moderate Response",
      }]);
      await assert.rejects(db.query("select * from adc_waveform_windows"), /permission denied/);
      await assert.rejects(db.query("select * from acoustic_processing_results"), /permission denied/);
      await assert.rejects(db.query("select * from acoustic_window_visualizations"), /permission denied/);
      await assert.rejects(db.query("update public_acoustic_examples set feeding_rms=2"), /permission denied|cannot update/);
      await db.exec("reset role");
      await db.query("update acquisition_events set processing_status='failed' where id=$1", [eventId]);
      await db.exec("set role anon");
      assert.deepEqual((await db.query("select * from public_acoustic_examples")).rows, []);
      await db.exec("reset role");
    });
  } finally {
    await db.close();
  }
});
test("feeding predictions are writable by the classifier and readable only for public ponds", async () => {
  const db = await setup(true);
  try {
    await db.exec(`update ponds set is_public=false where id='${pondB}'; set role service_role`);
    const insert = (id, votes) => db.query(
      `insert into feeding_predictions
        (gateway_id,event_id,event_at,model_version,response_class,tree_votes)
        values ($1,'event-1',now(),'study-v1','moderate',$2)
        on conflict (gateway_id,event_id,model_version)
        do update set tree_votes=excluded.tree_votes`,
      [id, votes],
    );
    await insert(gateway, [5, 25, 150, 20]);
    await insert(otherGateway, [5, 25, 150, 20]);
    await insert(gateway, [5, 25, 155, 15]);
    await assert.rejects(insert(gateway, [0, 0, 1, 0]), /check constraint/);
    await db.exec("set role anon");
    const { rows } = await db.query("select gateway_id, tree_votes from feeding_predictions");
    assert.deepEqual(rows, [{ gateway_id: gateway, tree_votes: [5, 25, 155, 15] }]);
    await assert.rejects(insert(gateway, [5, 25, 155, 15]), /permission denied/);
  } finally {
    await db.close();
  }
});
async function asUser(db, id, fn) {
  await db.exec(`set role authenticated;set request.jwt.claim.sub='${id}';`);
  try {
    return await fn();
  } finally {
    await db.exec("reset role;reset request.jwt.claim.sub;");
  }
}
async function packet(db, sequence = 1, options = {}) {
  const nodeIds = (
    await db.query("select id from nodes where gateway_id=$1 order by slot", [
      gateway,
    ])
  ).rows.map((n) => n.id);
  const now = new Date().toISOString();
  return {
    gateway: {
      boot_id: boot,
      sequence,
      sampled_at: now,
      battery_percent: 80,
      voltage: 12.7,
      charging: true,
      solar_watts: 10,
      solar_voltage: 16,
      pump_state: "off",
    },
    nodes: nodeIds.map((node_id) => ({
      node_id,
      boot_id: boot,
      sequence,
      sampled_at: now,
      temperature_c: 28.4,
      water_level_m: 1.2,
      battery_percent: 80,
      sensor_health: "healthy",
      ...options,
    })),
  };
}
async function twoNodes(db) {
  await db.exec(
    `insert into nodes(gateway_id,label,slot,ultrasonic_enabled) select '${gateway}','Node '||n,n,false from generate_series(1,2)n;`,
  );
}
test("RLS isolates ponds, descendant nodes and telemetry; membership and credentials cannot be self-granted", async () => {
  const db = await setup();
  try {
    await twoNodes(db);
    const p = await packet(db);
    await db.query("select ingest_telemetry($1,$2)", [
      gateway,
      JSON.stringify(p),
    ]);
    await asUser(db, A, async () => {
      assert.deepEqual((await db.query("select name from ponds")).rows, [
        { name: "A" },
      ]);
      assert.equal((await db.query("select * from nodes")).rows.length, 2);
      assert.equal(
        (await db.query("select * from node_telemetry")).rows.length,
        2,
      );
      await assert.rejects(
        db.exec(`insert into pond_admins values('${pondB}','${A}')`),
        /permission denied/,
      );
      await assert.rejects(
        db.query("select * from device_credentials"),
        /permission denied/,
      );
      await assert.rejects(
        db.query("select ingest_telemetry($1,$2)", [
          gateway,
          JSON.stringify(p),
        ]),
        /permission denied/,
      );
      await assert.rejects(
        db.exec(`update gateways set control_enabled=true`),
        /permission denied/,
      );
    });
    await asUser(db, B, async () => {
      assert.equal((await db.query("select * from nodes")).rows.length, 0);
      assert.equal(
        (await db.query("select * from node_telemetry")).rows.length,
        0,
      );
      await assert.rejects(
        db.query("select request_pump_command($1,$2,$3)", [
          gateway,
          "stop",
          crypto.randomUUID(),
        ]),
        /Not authorized/,
      );
    });
    await db.exec("set role anon");
    await assert.rejects(db.query("select * from ponds"), /permission denied/);
  } finally {
    await db.close();
  }
});
test("ingestion is transactional, deduplicated, gateway-scoped and capability checked", async () => {
  const db = await setup();
  try {
    await twoNodes(db);
    const p = await packet(db);
    Object.assign(p.nodes[0], {
      ph_value: 7.2,
      tds_ppm: 58.5,
      turbidity_voltage: 4.44,
      turbidity_ntu: null,
      water_level_raw: 1023,
      piezo_raw: 321,
      piezo_detected: true,
    });
    Object.assign(p.nodes[1], {
      temperature_c: 0,
      ph_value: 0,
      tds_ppm: 0,
      turbidity_voltage: 0,
      water_level_raw: 0,
      piezo_raw: 0,
      piezo_detected: false,
    });
    const result = await db.query("select ingest_telemetry($1,$2) as result", [
      gateway,
      JSON.stringify(p),
    ]);
    assert.equal(result.rows[0].result.duplicate, false);
    assert.equal(
      (
        await db.query("select ingest_telemetry($1,$2) as result", [
          gateway,
          JSON.stringify(p),
        ])
      ).rows[0].result.duplicate,
      true,
    );
    assert.equal(
      (await db.query("select * from node_telemetry")).rows.length,
      2,
    );
    assert.deepEqual(
      (
        await db.query(
          "select ph_value,tds_ppm,turbidity_voltage,turbidity_ntu,water_level_raw,piezo_raw,piezo_detected from node_telemetry where node_id=$1",
          [p.nodes[0].node_id],
        )
      ).rows[0],
      {
        ph_value: "7.2",
        tds_ppm: "58.5",
        turbidity_voltage: "4.44",
        turbidity_ntu: null,
        water_level_raw: "1023",
        piezo_raw: "321",
        piezo_detected: true,
      },
    );
    assert.deepEqual(
      (
        await db.query(
          "select temperature_c,ph_value,tds_ppm,turbidity_voltage,water_level_raw,piezo_raw,piezo_detected from node_telemetry where node_id=$1",
          [p.nodes[1].node_id],
        )
      ).rows[0],
      {
        temperature_c: "0",
        ph_value: "0",
        tds_ppm: "0",
        turbidity_voltage: "0",
        water_level_raw: "0",
        piezo_raw: "0",
        piezo_detected: false,
      },
    );
    const bad = await packet(db, 2);
    bad.nodes[0].node_id = crypto.randomUUID();
    await assert.rejects(
      db.query("select ingest_telemetry($1,$2)", [
        gateway,
        JSON.stringify(bad),
      ]),
      /not assigned/,
    );
    assert.equal(
      (await db.query("select * from gateway_telemetry")).rows.length,
      1,
    );
    const acoustic = await packet(db, 3);
    acoustic.nodes[1].acoustic = {
      echo_us: 1500,
      amplitude: 0.5,
      valid_returns: 80,
      quality: "usable",
    };
    await assert.rejects(
      db.query("select ingest_telemetry($1,$2)", [
        gateway,
        JSON.stringify(acoustic),
      ]),
      /not enabled/,
    );
  } finally {
    await db.close();
  }
});
test("commands enforce disabled control, two-node freshness and battery interlocks; requests are idempotent and audited", async () => {
  const db = await setup();
  try {
    await twoNodes(db);
    const send = async (action, key) =>
      asUser(db, A, () =>
        db.query(
          "select row_to_json(request_pump_command($1,$2,$3)) as command",
          [gateway, action, key],
        ),
      );
    await assert.rejects(send("start", crypto.randomUUID()), /disabled/);
    await db.exec(
      `update gateways set control_enabled=true,last_seen_at=now(),last_sample_at=now(),battery_percent=80 where id='${gateway}'`,
    );
    await assert.rejects(
      send("start", crypto.randomUUID()),
      /Water-level interlock/,
    );
    await db.query("select ingest_telemetry($1,$2)", [
      gateway,
      JSON.stringify(await packet(db)),
    ]);
    await db.exec(
      `update gateways set battery_percent=10 where id='${gateway}'`,
    );
    await assert.rejects(
      send("start", crypto.randomUUID()),
      /Battery interlock/,
    );
    await db.exec(
      `update gateways set battery_percent=80 where id='${gateway}'`,
    );
    const key = crypto.randomUUID();
    const first = (await send("start", key)).rows[0].command;
    assert.equal(first.status, "pending");
    assert.equal((await send("start", key)).rows[0].command.id, first.id);
    await assert.rejects(send("stop", key), /Idempotency key conflict/);
    await assert.rejects(send("start", crypto.randomUUID()), /unresolved/);
    assert.equal(
      (await db.query("select * from command_events")).rows.length,
      1,
    );
    await asUser(db, B, async () =>
      assert.equal(
        (await db.query("select * from pump_commands")).rows.length,
        0,
      ),
    );
    const claimed = (
      await db.query("select * from claim_pump_commands($1)", [gateway])
    ).rows;
    assert.equal(claimed[0].status, "delivered");
    assert.equal(
      (await db.query("select * from claim_pump_commands($1)", [gateway])).rows
        .length,
      0,
    );
    await db.query("select acknowledge_pump_command($1,$2,$3)", [
      gateway,
      first.id,
      "acknowledged",
    ]);
    await db.query("select acknowledge_pump_command($1,$2,$3)", [
      gateway,
      first.id,
      "completed",
    ]);
    assert.deepEqual(
      (
        await db.query(
          "select event from command_events order by created_at,id",
        )
      ).rows
        .map((e) => e.event)
        .sort(),
      ["requested", "delivered", "acknowledged", "completed"].sort(),
    );
    await assert.rejects(
      db.query("select acknowledge_pump_command($1,$2,$3)", [
        gateway,
        first.id,
        "rejected",
      ]),
      /Invalid transition/,
    );
  } finally {
    await db.close();
  }
});
test("delivery rechecks water safety, expires pending commands and prevents cross-gateway acknowledgments", async () => {
  const db = await setup();
  try {
    await twoNodes(db);
    await db.query("select ingest_telemetry($1,$2)", [
      gateway,
      JSON.stringify(await packet(db)),
    ]);
    await db.exec(
      `update gateways set control_enabled=true where id='${gateway}'`,
    );
    const c = (
      await asUser(db, A, () =>
        db.query(
          "select row_to_json(request_pump_command($1,$2,$3)) as command",
          [gateway, "start", crypto.randomUUID()],
        ),
      )
    ).rows[0].command;
    await db.exec(`update node_telemetry set water_level_m=0.1`);
    assert.equal(
      (await db.query("select * from claim_pump_commands($1)", [gateway])).rows
        .length,
      0,
    );
    assert.equal(
      (await db.query("select status from pump_commands")).rows[0].status,
      "rejected",
    );
    await assert.rejects(
      db.query("select acknowledge_pump_command($1,$2,$3)", [
        otherGateway,
        c.id,
        "completed",
      ]),
      /not found/,
    );
    await db.exec(
      `insert into pump_commands(gateway_id,requested_by,action,idempotency_key,requested_at,expires_at) values('${gateway}','${A}','stop',gen_random_uuid(),now()-interval '2 minutes',now()-interval '1 minute')`,
    );
    await db.query("select * from claim_pump_commands($1)", [gateway]);
    assert.equal(
      (
        await db.query(
          "select count(*)::integer as n from pump_commands where status='expired'",
        )
      ).rows[0].n,
      1,
    );
  } finally {
    await db.close();
  }
});
test("public monitoring exposes public measurements only; identities, credentials, writes and controls stay denied", async () => {
  const db = await setup(true);
  try {
    await twoNodes(db);
    await db.query("select ingest_telemetry($1,$2)", [
      gateway,
      JSON.stringify(await packet(db)),
    ]);
    await db.exec(
      `update ponds set is_public=false where id='${pondB}';set role anon;`,
    );
    assert.deepEqual((await db.query("select name from ponds")).rows, [
      { name: "A" },
    ]);
    assert.equal(
      (await db.query("select * from node_telemetry")).rows.length,
      2,
    );
    for (const table of [
      "pond_admins",
      "device_credentials",
      "pump_commands",
      "command_events",
    ])
      await assert.rejects(
        db.query("select * from " + table),
        /permission denied/,
      );
    await assert.rejects(
      db.exec("update gateways set control_enabled=true"),
      /permission denied/,
    );
    await assert.rejects(
      db.query("select request_pump_command($1,$2,$3)", [
        gateway,
        "start",
        crypto.randomUUID(),
      ]),
      /permission denied/,
    );
    await assert.rejects(
      db.query("select publish_research($1,$2,$3,$4)", [
        pondA,
        "hardware",
        null,
        "[]",
      ]),
      /permission denied/,
    );
    await db.exec("reset role");
    await asUser(db, A, () =>
      assert.rejects(
        db.query("select request_pump_command($1,$2,$3)", [
          gateway,
          "start",
          crypto.randomUUID(),
        ]),
        /permission denied/,
      ),
    );
  } finally {
    await db.close();
  }
});
test("simulation source is imposed by the registry and uninstrumented power can be null", async () => {
  const db = await setup(true);
  try {
    await twoNodes(db);
    await db.exec(
      `update gateways set data_source='simulation' where id='${gateway}'`,
    );
    const p = await packet(db);
    p.gateway.battery_percent = null;
    p.gateway.voltage = null;
    p.gateway.charging = null;
    await db.query("select ingest_telemetry($1,$2)", [
      gateway,
      JSON.stringify(p),
    ]);
    assert(
      (await db.query("select source from node_telemetry")).rows.every(
        (r) => r.source === "simulation",
      ),
    );
    assert.equal(
      (await db.query("select source from gateway_telemetry")).rows[0].source,
      "simulation",
    );
  } finally {
    await db.close();
  }
});
test("research publication is idempotent, preserves resolved alerts and isolates sources", async () => {
  const db = await setup(true);
  try {
    const forecast = {
      target_at: "2026-11-01T10:00:00Z",
      predicted_temperature_c: 28.5,
      model_version: "test",
      training_start: "2026-11-01T03:00:00Z",
      training_end: "2026-11-01T09:00:00Z",
      valid_nodes: 4,
      evaluation: { samples: 0 },
    };
    const alerts = [
      {
        rule_key: "node:test:heartbeat",
        title: "No sample",
        severity: "warning",
      },
    ];
    const publish = (source, items) =>
      db.query("select publish_research($1,$2,$3,$4)", [
        pondA,
        source,
        JSON.stringify(forecast),
        JSON.stringify(items),
      ]);
    await publish("hardware", alerts);
    await publish("hardware", alerts);
    assert.equal((await db.query("select * from forecasts")).rows.length, 1);
    assert.equal((await db.query("select * from alerts")).rows.length, 1);
    await publish("simulation", alerts);
    await publish("hardware", []);
    assert.equal(
      (
        await db.query(
          "select * from alerts where source='simulation' and resolved_at is null",
        )
      ).rows.length,
      1,
    );
    assert.equal(
      (
        await db.query(
          "select * from alerts where source='hardware' and resolved_at is not null",
        )
      ).rows.length,
      1,
    );
    await publish("hardware", alerts);
    assert.equal(
      (await db.query("select * from alerts where source='hardware'")).rows
        .length,
      2,
    );
  } finally {
    await db.close();
  }
});
