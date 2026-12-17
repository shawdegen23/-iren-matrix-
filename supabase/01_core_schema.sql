-- I-REN Matrix: core schema
-- Agencies -> buildings -> documents -> signals -> leads, plus a generic links table for the graph view.

create extension if not exists pg_trgm with schema extensions;

-- ---------- Agencies ----------
create table public.agencies (
  id                 bigint generated always as identity primary key,
  name               text not null unique,
  agency_type        text not null check (agency_type in
                       ('county','city','k12','college','water','special_district','tribal','cog')),
  county             text check (county in ('Riverside','San Bernardino','Both')),
  website            text,
  agenda_platform    text,          -- Legistar, Granicus, BoardDocs, CivicPlus, PDF list, ...
  agenda_url         text,
  cip_url            text,
  status             text not null default 'unknown'
                       check (status in ('active','inactive','unknown')),
  is_pilot           boolean not null default false,
  -- Utilities serving the agency's territory (may be several). Verified per building later.
  electric_utilities text[] not null default '{}',
  gas_utilities      text[] not null default '{}',
  utility_verified   boolean not null default false,
  utility_note       text,
  drive_folder_name  text,          -- name of the agency's folder in the team Drive
  notes              text,
  created_at         timestamptz not null default now(),
  updated_at         timestamptz not null default now()
);

-- ---------- Buildings / sites ----------
create table public.buildings (
  id                 bigint generated always as identity primary key,
  agency_id          bigint not null references public.agencies(id) on delete cascade,
  name               text not null,
  site_kind          text not null default 'building'
                       check (site_kind in ('building','sports_field','campus','other')),
  building_type      text,          -- office, library, jail, school, pool, fire_station, ...
  address            text,
  lat                double precision,
  lng                double precision,
  apn                text,          -- assessor parcel number
  sq_ft              integer,
  year_built         integer,
  has_pool           boolean,
  electric_utility   text,
  gas_utility        text,
  electric_eligible  boolean generated always as (electric_utility = 'SCE') stored,
  gas_eligible       boolean generated always as (gas_utility = 'SoCalGas') stored,
  four_walls         boolean,       -- NMEC needs an enclosed building
  est_eui_kbtu_sf    numeric,       -- estimated energy use intensity
  est_source         text,          -- how the estimate was made
  benchmarked        boolean not null default false, -- real data (e.g. 50k+ sf benchmarking)
  last_known_upgrade_year integer,
  data_confidence    text not null default 'low' check (data_confidence in ('low','medium','high')),
  notes              text,
  created_at         timestamptz not null default now(),
  updated_at         timestamptz not null default now()
);
create index on public.buildings (agency_id);
create index buildings_name_trgm on public.buildings using gin (name extensions.gin_trgm_ops);

-- ---------- Source documents (stored copies, not just links) ----------
create table public.documents (
  id                 bigint generated always as identity primary key,
  agency_id          bigint not null references public.agencies(id) on delete cascade,
  doc_type           text not null check (doc_type in
                       ('agenda','minutes','staff_report','cip','budget','facilities_report',
                        'energy_report','master_plan','other')),
  title              text not null,
  meeting_date       date,
  fiscal_year        text,          -- e.g. 'FY2025-26'
  source_url         text not null, -- original location, kept for reference
  storage_path       text,          -- our saved copy in the source-docs bucket
  sha256             text,          -- fingerprint; a changed file gets a new row
  page_count         integer,
  supersedes_id      bigint references public.documents(id),
  fetched_at         timestamptz not null default now(),
  link_checked_at    timestamptz,
  link_status        text not null default 'ok' check (link_status in ('ok','moved','dead')),
  processing_status  text not null default 'new'
                       check (processing_status in ('new','text_extracted','keyword_screened','ai_reviewed','error')),
  keyword_hits       integer,
  created_at         timestamptz not null default now(),
  unique (agency_id, sha256)
);
create index on public.documents (agency_id, meeting_date);

-- Page text for full-text search and for jumping straight to a cited page
create table public.document_pages (
  document_id        bigint not null references public.documents(id) on delete cascade,
  page_number        integer not null,
  body               text not null,
  tsv                tsvector generated always as (to_tsvector('english', body)) stored,
  primary key (document_id, page_number)
);
create index document_pages_tsv on public.document_pages using gin (tsv);

-- ---------- Signals: what the AI found, always with a quote and page ----------
create table public.signals (
  id                 bigint generated always as identity primary key,
  document_id        bigint not null references public.documents(id) on delete cascade,
  page_number        integer not null,
  quote              text not null,  -- exact passage; no quote, no signal
  agency_id          bigint not null references public.agencies(id) on delete cascade,
  building_id        bigint references public.buildings(id) on delete set null,
  site_text          text,           -- site name as written, before matching to a building
  signal_type        text not null check (signal_type in
                       ('budgeted','pain','timing','old_equipment','completed_upgrade',
                        'deferred','champion','other')),
  measure            text check (measure in
                       ('hvac','lighting','sports_lighting','controls','pool','water_heating',
                        'envelope','kitchen','solar_storage','other')),
  fuel               text check (fuel in ('electric','gas','both','unknown')),
  program_fit        text check (program_fit in ('nmec','sports_lighting','none','unknown')),
  fiscal_year        text,
  amount_usd         numeric,
  timing_note        text,           -- e.g. 'design FY26, bid spring 2027'
  model              text,           -- which model produced it (haiku / sonnet)
  confidence         numeric check (confidence between 0 and 1),
  review_status      text not null default 'pending'
                       check (review_status in ('pending','confirmed','rejected')),
  reviewed_by        text,
  review_note        text,
  created_at         timestamptz not null default now()
);
create index on public.signals (agency_id);
create index on public.signals (building_id);
create index on public.signals (review_status);

-- ---------- Leads: scored opportunities built from signals ----------
create table public.leads (
  id                 bigint generated always as identity primary key,
  agency_id          bigint not null references public.agencies(id) on delete cascade,
  building_id        bigint references public.buildings(id) on delete set null,
  program            text not null check (program in ('nmec','sports_lighting')),
  title              text not null,
  score              numeric,
  score_breakdown    jsonb,          -- {budgeted: x, pain: x, age: x, timing: x, fit: x, champion: x}
  eligible_fuels     text[],         -- which fuels count for this site
  status             text not null default 'identified' check (status in
                       ('identified','researching','contacted','pursuing','enrolled','dropped')),
  drop_reason        text,
  owner              text,
  notes              text,
  created_at         timestamptz not null default now(),
  updated_at         timestamptz not null default now()
);
create table public.lead_signals (
  lead_id            bigint not null references public.leads(id) on delete cascade,
  signal_id          bigint not null references public.signals(id) on delete cascade,
  primary key (lead_id, signal_id)
);

-- ---------- People (champions, facilities managers) ----------
create table public.people (
  id                 bigint generated always as identity primary key,
  agency_id          bigint references public.agencies(id) on delete cascade,
  name               text not null,
  role               text,
  notes              text,
  created_at         timestamptz not null default now()
);

-- ---------- Generic links: the "brain" edges for the graph view ----------
-- e.g. a 2022 'deferred' signal follows up a 2019 'budgeted' signal.
create table public.links (
  id                 bigint generated always as identity primary key,
  from_type          text not null check (from_type in ('agency','building','document','signal','lead','person')),
  from_id            bigint not null,
  to_type            text not null check (to_type in ('agency','building','document','signal','lead','person')),
  to_id              bigint not null,
  relation           text not null,   -- mentions, follows_up, supersedes, same_project, champion_of ...
  note               text,
  created_at         timestamptz not null default now(),
  unique (from_type, from_id, to_type, to_id, relation)
);

-- ---------- updated_at triggers ----------
create or replace function public.touch_updated_at() returns trigger
language plpgsql set search_path = '' as $$
begin new.updated_at = now(); return new; end $$;

create trigger agencies_touch  before update on public.agencies  for each row execute function public.touch_updated_at();
create trigger buildings_touch before update on public.buildings for each row execute function public.touch_updated_at();
create trigger leads_touch     before update on public.leads     for each row execute function public.touch_updated_at();

-- ---------- Security: RLS on, signed-in team members can read; writes go through the service role ----------
do $$
declare t text;
begin
  foreach t in array array['agencies','buildings','documents','document_pages','signals',
                           'leads','lead_signals','people','links'] loop
    execute format('alter table public.%I enable row level security', t);
    execute format('create policy "team can read" on public.%I for select to authenticated using (true)', t);
  end loop;
end $$;

-- Reviewers can mark signals confirmed/rejected and update leads from the app
create policy "team can review signals" on public.signals for update to authenticated using (true) with check (true);
create policy "team can update leads"   on public.leads   for update to authenticated using (true) with check (true);

-- ---------- Private bucket for saved PDFs ----------
insert into storage.buckets (id, name, public) values ('source-docs', 'source-docs', false)
on conflict (id) do nothing;
create policy "team can read source docs" on storage.objects
  for select to authenticated using (bucket_id = 'source-docs');
