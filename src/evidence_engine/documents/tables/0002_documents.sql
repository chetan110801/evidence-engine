-- Documents, their passages, and the names of files that still have to go.

-- The owner travels along in every reference. Postgres checks a reference past the rules of the
-- tables: with the number alone, somebody could put a document into a stranger's project.
alter table project add unique (id, owner);

create table document (
  id uuid primary key default gen_random_uuid(),
  owner uuid not null,
  project uuid not null,
  name text not null check (char_length(name) between 1 and 200),
  kind text not null check (kind in ('pdf', 'word', 'text')),
  bytes int not null check (bytes > 0),
  fingerprint bytea not null check (length(fingerprint) = 32),  -- SHA-256: is it the same file?
  state text not null default 'waiting' check (state in ('waiting', 'reading', 'ready', 'failed')),
  problem text check (problem ~ '^[a-z_]{1,40}$'),  -- why it failed, in one word
  pages int not null default 0,
  pictures int not null default 0,  -- so many of its pages have no text
  tries int not null default 0,  -- how often somebody has begun to read it
  since timestamptz not null default now(),
  changed timestamptz not null default now(),
  foreign key (project, owner) references project (id, owner) on delete cascade,
  unique (id, owner),
  unique (project, fingerprint),
  check ((state = 'failed') = (problem is not null))
);

create index document_of on document (owner);

-- All passages of a document, in the order of their places, are its whole text.
create table passage (
  owner uuid not null,
  document uuid not null,
  place int not null check (place >= 0),
  page int,  -- where it begins. Word files and plain texts have no pages
  heading text not null,  -- where it stands: "3. Methods › 3.2 Patients"
  text text not null check (text <> ''),
  marks jsonb not null,  -- what is where in the text: reading/cut.py
  primary key (document, place),
  foreign key (document, owner) references document (id, owner) on delete cascade
);

-- The files lie somewhere else (documents/files.py), and no transaction reaches there. So when a
-- document goes, by whichever way, the name of its file waits in here until the file has gone, too.
create table trash (
  file text primary key,
  since timestamptz not null default now()
);

create function throw_away() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  insert into public.trash (file) values (old.owner || '/' || old.id);
  return old;
end $$;
create trigger thrown_away after delete on document
  for each row execute function throw_away();

-- Who empties it does so for everybody. The program sees names of files and nothing else.
create function waiting_in_trash(most int) returns setof text
language sql stable security definer set search_path = '' as $$
  select file from public.trash order by since limit most
$$;
create function out_of_trash(files text[]) returns void
language sql security definer set search_path = '' as $$
  delete from public.trash where file = any(files)
$$;

-- The queue names a document, and not a person: then no login lies in there. Whoever reads this
-- document acts for its owner. If it's gone, for nobody, and nobody sees nothing.
create function enter_for(one uuid) returns void
language plpgsql security definer set search_path = '' as $$
begin
  perform set_config(
    'app.me', coalesce((select owner::text from public.document where id = one), ''), true
  );
end $$;

alter table document enable row level security;
alter table passage enable row level security;
alter table trash enable row level security;  -- without a rule: for nobody but these functions
create policy mine on document using (owner = me()) with check (owner = me());
create policy mine on passage using (owner = me()) with check (owner = me());

revoke execute on function
  throw_away(), waiting_in_trash(int), out_of_trash(text[]), enter_for(uuid) from public;
grant execute on function waiting_in_trash(int), out_of_trash(text[]), enter_for(uuid) to app;
grant select, delete,
  insert (owner, project, name, kind, bytes, fingerprint),
  update (state, problem, pages, pictures, tries, changed) on document to app;
grant select, insert, delete on passage to app;
