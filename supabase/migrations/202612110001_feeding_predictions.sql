begin;
create table public.feeding_predictions (
  gateway_id uuid not null references public.gateways(id) on delete cascade,
  event_id text not null check (length(event_id) between 1 and 100),
  event_at timestamptz not null,
  classified_at timestamptz not null default now(),
  model_version text not null check (length(model_version) between 1 and 100),
  response_class text not null check (response_class in ('no_detectable', 'weak', 'moderate', 'strong')),
  consensus_label text check (consensus_label in ('no_detectable', 'weak', 'moderate', 'strong')),
  tree_votes smallint[] not null check (
    array_ndims(tree_votes) = 1 and array_lower(tree_votes, 1) = 1
    and cardinality(tree_votes) = 4
    and array_position(tree_votes, null) is null
    and 0 <= all(tree_votes)
    and tree_votes[1] + tree_votes[2] + tree_votes[3] + tree_votes[4] = 200
  ),
  primary key (gateway_id, event_id, model_version)
);
create index feeding_predictions_recent
  on public.feeding_predictions (gateway_id, event_at desc, classified_at desc, event_id, model_version);
alter table public.feeding_predictions enable row level security;
revoke all on public.feeding_predictions from public, anon, authenticated;
grant select on public.feeding_predictions to anon;
grant select, insert, update on public.feeding_predictions to service_role;
create policy public_feeding_predictions_read on public.feeding_predictions
  for select to anon using (exists (
    select 1 from public.gateways g join public.ponds p on p.id = g.pond_id
    where g.id = gateway_id and p.is_public
  ));
do $$
begin
  if exists (select 1 from pg_publication where pubname = 'supabase_realtime') then
    alter publication supabase_realtime add table public.feeding_predictions;
  end if;
end $$;
commit;
