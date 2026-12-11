begin;

create table if not exists public.acoustic_window_visualizations (
  event_id uuid not null,
  node_number smallint not null,
  window_index integer not null,
  phase text not null check (phase in ('baseline', 'feeding', 'observation')),
  sample_rate_hz integer not null check (sample_rate_hz > 0),
  raw_envelope jsonb not null,
  filtered_envelope jsonb not null,
  spectrum jsonb not null,
  metrics jsonb not null,
  processed_at timestamptz not null default now(),
  schema_version smallint not null check (schema_version > 0),
  primary key (event_id, node_number, window_index),
  foreign key (event_id, node_number, window_index)
    references public.adc_waveform_windows (event_id, node_number, window_index) on delete cascade
);

alter table public.acoustic_window_visualizations enable row level security;
revoke all on public.acoustic_window_visualizations from public, anon, authenticated, service_role;
grant select, insert, update on public.acoustic_window_visualizations to service_role;

commit;
