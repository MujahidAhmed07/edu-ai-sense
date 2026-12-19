-- Run this in Supabase Dashboard -> SQL Editor to create the tracking table.
-- Follows Supabase Postgres best practices (identity PK, timestamptz, RLS enabled, indexes).

create table if not exists public.lesson_analysis_events (
  id bigint generated always as identity primary key,
  course_id integer,
  course_code text,
  title text not null,
  url_hash text not null,
  source text not null default 'extension',
  mode text not null default 'rule_based_fallback',
  classification text not null check (classification in ('valid', 'fake', 'abandoned', 'useless')),
  matched_topic text not null default 'Topic not confirmed',
  topic_confirmed boolean not null default false,
  confidence double precision not null default 0.0,
  is_fake boolean not null default false,
  is_abandoned boolean not null default false,
  is_useless boolean not null default false,
  reason text not null default '',
  created_at timestamptz not null default now()
);

create index if not exists idx_lesson_events_created_at
  on public.lesson_analysis_events (created_at desc);

create index if not exists idx_lesson_events_classification
  on public.lesson_analysis_events (classification);

alter table public.lesson_analysis_events enable row level security;

-- Recommended: use your Supabase secret / service_role key on the FastAPI backend
-- (service_role bypasses RLS safely on the server without opening public write access).
