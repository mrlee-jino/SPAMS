-- Run AFTER both migrations and AFTER creating an administrator in Supabase Auth.
-- Replace the placeholder UUID with that existing Auth user's ID.
-- This script creates one pond, one gateway, two functional nodes and membership.
-- It never creates fake telemetry, device credentials, or enables pump control.
begin;
do $$
declare
 admin_user uuid := '00000000-0000-0000-0000-000000000000'; -- REPLACE
 pond uuid := gen_random_uuid();
 gateway uuid := gen_random_uuid();
begin
 if not exists(select 1 from auth.users where id=admin_user) then
  raise exception 'Replace admin_user with the existing Supabase Auth user UUID';
 end if;
 insert into public.ponds(id,name) values(pond,'Research pond A');
 insert into public.pond_admins(pond_id,user_id) values(pond,admin_user);
 insert into public.gateways(id,pond_id,name) values(gateway,pond,'Central gateway 01');
 insert into public.nodes(gateway_id,slot,label,position,ultrasonic_enabled)
 select gateway,n,
  case n when 1 then 'Node 1' else 'Node 2' end,
  case n when 1 then 'Feeding Zone' else 'Reference Zone' end,
  false
 from generate_series(1,2)n;
end $$;
commit;
-- To grant an additional existing user access, a project owner can insert a
-- (pond_id,user_id) pair into public.pond_admins through secure administration.
