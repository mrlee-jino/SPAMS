begin;

-- The view owner can read private processing records. Anonymous readers get
-- only this fixed cohort and the explicitly selected publication columns.
create or replace view public.public_acoustic_examples
with (security_barrier = true, security_invoker = false) as
select
  a.event_id,
  a.started_at,
  a.source,
  r.predicted_response,
  r.model_version,
  r.class_scores,
  (r.node_features -> 'feeding' ->> 'rms')::double precision as feeding_rms,
  (r.node_features -> 'reference' ->> 'rms')::double precision as reference_rms,
  (r.node_features -> 'feeding' ->> 'dominant_hz')::double precision as feeding_dominant_hz,
  (r.node_features -> 'reference' ->> 'dominant_hz')::double precision as reference_dominant_hz,
  (r.node_features -> 'feeding' ->> 'detected_events_per_min')::double precision as feeding_events_per_min,
  (r.node_features -> 'reference' ->> 'detected_events_per_min')::double precision as reference_events_per_min
from public.acquisition_events a
join public.acoustic_processing_results r on r.acquisition_event_id = a.id
where a.source = 'generated_demo'
  and a.upload_status = 'complete'
  and a.processing_status = 'completed'
  and r.processing_status = 'completed'
  and r.data_provenance = 'generated_demo'
  and r.model_provenance = 'synthetic-only'
  and r.deployment_status = 'experimental-generated-demo'
  and r.model_version = '20261211T032522Z-5713cd17'
  and a.event_id in (
    'adc-demo-v1-0003', 'adc-demo-v1-0009', 'adc-demo-v1-0012',
    'adc-demo-v1-0017', 'adc-demo-v1-0021', 'adc-demo-v1-0024',
    'adc-demo-v1-0028', 'adc-demo-v1-0031', 'adc-demo-v1-0035', 'adc-demo-v1-0039'
  );

revoke all on public.public_acoustic_examples from public, anon, authenticated;
grant select on public.public_acoustic_examples to anon;

commit;
