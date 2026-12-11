begin;

create table if not exists public.acquisition_events (
  id uuid primary key default gen_random_uuid(),
  started_at timestamptz not null,
  baseline_seconds integer not null,
  feeding_seconds integer not null,
  observation_seconds integer not null,
  estimated_feed_g double precision,
  days_after_stocking integer,
  source text not null,
  processing_status text not null default 'incomplete'
    check (processing_status in ('pending', 'processing', 'completed', 'incomplete', 'failed')),
  created_at timestamptz default now()
);

alter table public.acquisition_events
  add column if not exists event_id text,
  add column if not exists feeding_minute_of_day integer,
  add column if not exists generation_metadata jsonb not null default '{}'::jsonb,
  add column if not exists upload_status text not null default 'legacy'
    check (upload_status in ('legacy', 'uploading', 'complete', 'failed')),
  add column if not exists upload_error text,
  add column if not exists processing_attempts integer not null default 0
    check (processing_attempts >= 0),
  add column if not exists locked_by text,
  add column if not exists lease_expires_at timestamptz,
  add column if not exists processing_error text;

create unique index if not exists acquisition_events_event_id_key
  on public.acquisition_events (event_id)
  where event_id is not null;
create index if not exists acquisition_events_pending
  on public.acquisition_events (started_at, created_at)
  where upload_status = 'complete' and processing_status in ('pending', 'failed');

create table if not exists public.adc_waveform_windows (
  id uuid primary key default gen_random_uuid(),
  event_id uuid not null references public.acquisition_events(id) on delete cascade,
  node_number smallint not null check (node_number in (1, 2)),
  window_index integer not null,
  phase text not null check (phase in ('baseline', 'feeding', 'observation')),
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
  unique (event_id, node_number, window_index),
  check (octet_length(adc_samples) = sample_count * 2)
);

alter table public.adc_waveform_windows
  add column if not exists sha256 text;
alter table public.adc_waveform_windows
  drop constraint if exists adc_waveform_windows_sha256_check;
alter table public.adc_waveform_windows
  add constraint adc_waveform_windows_sha256_check
  check (sha256 is null or sha256 ~ '^[0-9a-f]{64}$');

create table if not exists public.acoustic_processing_results (
  id uuid primary key default gen_random_uuid(),
  acquisition_event_id uuid not null references public.acquisition_events(id) on delete cascade,
  event_id text not null,
  event_at timestamptz not null,
  processing_status text not null default 'completed' check (processing_status = 'completed'),
  model_version text not null,
  model_provenance text not null check (model_provenance in ('synthetic-only', 'actual-research')),
  deployment_status text not null check (deployment_status in ('experimental-generated-demo', 'validated-actual')),
  predicted_response text not null check (predicted_response in (
    'No Detectable Response', 'Weak Response', 'Moderate Response', 'Strong Response'
  )),
  class_scores jsonb not null,
  score_kind text not null check (score_kind = 'uncalibrated Random Forest mean class scores'),
  features jsonb not null,
  node_features jsonb not null,
  signal_quality_status text not null,
  signal_quality jsonb not null,
  feature_mapping_status text not null,
  processing_timestamp timestamptz not null,
  data_provenance text not null check (data_provenance in ('generated_demo', 'actual_research')),
  created_at timestamptz not null default now(),
  unique (acquisition_event_id, model_version)
);
create index if not exists acoustic_processing_results_recent
  on public.acoustic_processing_results (processing_timestamp desc);

create or replace function public.valid_acoustic_class_scores(p_scores jsonb)
returns boolean language plpgsql immutable set search_path = '' as $$
declare
  v_label text;
  v_total numeric := 0;
  v_score numeric;
  v_key_count integer;
begin
  if jsonb_typeof(p_scores) is distinct from 'object' then
    return false;
  end if;
  select count(*) into v_key_count from jsonb_object_keys(p_scores);
  if v_key_count <> 4 then
    return false;
  end if;
  foreach v_label in array array[
    'No Detectable Response', 'Weak Response', 'Moderate Response', 'Strong Response'
  ] loop
    if jsonb_typeof(p_scores -> v_label) is distinct from 'number' then return false; end if;
    v_score := (p_scores ->> v_label)::numeric;
    if v_score < 0 or v_score > 1 then return false; end if;
    v_total := v_total + v_score;
  end loop;
  return coalesce(abs(v_total - 1) < 0.00001, false);
end
$$;
revoke all on function public.valid_acoustic_class_scores(jsonb) from public;
grant execute on function public.valid_acoustic_class_scores(jsonb) to service_role;

alter table public.acoustic_processing_results
  drop constraint if exists acoustic_processing_results_class_scores_check;
alter table public.acoustic_processing_results
  add constraint acoustic_processing_results_class_scores_check
  check (public.valid_acoustic_class_scores(class_scores));

alter table public.acquisition_events enable row level security;
alter table public.adc_waveform_windows enable row level security;
alter table public.acoustic_processing_results enable row level security;
revoke all on public.acquisition_events, public.adc_waveform_windows,
  public.acoustic_processing_results from public, anon, authenticated;
grant select, insert, update on public.acquisition_events,
  public.adc_waveform_windows, public.acoustic_processing_results to service_role;

create or replace function public.claim_next_acquisition_event(
  p_worker_id text,
  p_retry_failed boolean default false
) returns uuid
language plpgsql security definer set search_path = '' as $$
declare
  v_event_id uuid;
begin
  if p_worker_id is null or length(p_worker_id) not between 1 and 200 then
    raise exception 'Invalid worker identifier';
  end if;
  select e.id into v_event_id
  from public.acquisition_events e
  where e.source = 'generated_demo'
    and e.upload_status = 'complete'
    and (
      e.processing_status = 'pending'
      or (p_retry_failed and e.processing_status = 'failed')
      or (e.processing_status = 'processing' and e.lease_expires_at < now())
    )
  order by e.started_at, e.created_at
  limit 1
  for update skip locked;
  if v_event_id is null then return null; end if;
  update public.acquisition_events
  set processing_status = 'processing',
      processing_attempts = processing_attempts + 1,
      locked_by = p_worker_id,
      lease_expires_at = now() + interval '15 minutes',
      processing_error = null
  where id = v_event_id;
  return v_event_id;
end
$$;
revoke all on function public.claim_next_acquisition_event(text, boolean) from public, anon, authenticated;
grant execute on function public.claim_next_acquisition_event(text, boolean) to service_role;

create or replace function public.set_acquisition_event_status(
  p_event_id uuid,
  p_worker_id text,
  p_status text,
  p_error text default null
) returns void
language plpgsql security definer set search_path = '' as $$
begin
  if p_status not in ('completed', 'incomplete', 'failed') then
    raise exception 'Invalid terminal processing status';
  end if;
  update public.acquisition_events
  set processing_status = p_status,
      processing_error = left(p_error, 1000),
      locked_by = null,
      lease_expires_at = null
  where id = p_event_id
    and source = 'generated_demo'
    and processing_status = 'processing'
    and locked_by = p_worker_id;
  if not found then raise exception 'Event is not leased to this worker'; end if;
end
$$;
revoke all on function public.set_acquisition_event_status(uuid, text, text, text) from public, anon, authenticated;
grant execute on function public.set_acquisition_event_status(uuid, text, text, text) to service_role;

commit;
