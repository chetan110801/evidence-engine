-- Who somebody is, their projects, and the wall between people.
--
-- The program comes in with the role "app". It owns nothing in here, so it can't switch a rule off.
-- Each request is one transaction and begins with enter(), which tells the database who is asking.
-- From then on, only the rows of this person exist for the program. Without enter() there are none.

create table account (
  id uuid primary key default gen_random_uuid(),
  -- The number that Firebase gives them. It stands in this column only, so that another company
  -- could take over the logins.
  login text not null unique check (login <> ''),
  since timestamptz not null default now()
);

create table project (
  id uuid primary key default gen_random_uuid(),
  owner uuid not null references account on delete cascade,
  name text not null check (char_length(name) between 1 and 80),
  since timestamptz not null default now(),
  changed timestamptz not null default now()
);

create index project_of on project (owner);

-- Who is asking? The setting is missing at first, and an empty text once a transaction has used it.
create function me() returns uuid language sql stable
  return nullif(current_setting('app.me', true), '')::uuid;

-- The first visit makes the account. This function has the rights of the owner of the tables,
-- because the program itself may neither read nor write "account".
create function enter(who text) returns void
language plpgsql security definer set search_path = '' as $$
declare
  found uuid;
begin
  select id into found from public.account where login = who;
  if found is null then
    -- Two first visits at the same moment: both get the same account.
    insert into public.account (login) values (who)
      on conflict (login) do update set login = excluded.login
      returning id into found;
  end if;
  perform set_config('app.me', found::text, true);  -- true: until this transaction ends
end $$;

alter table account enable row level security;
alter table project enable row level security;
create policy mine on account using (id = me());
create policy mine on project using (owner = me()) with check (owner = me());

-- Without the first line, everybody who can log in to the database could call them.
revoke execute on function enter(text), me() from public;
grant execute on function enter(text), me() to app;
grant select, insert (owner, name), update (name, changed), delete on project to app;
