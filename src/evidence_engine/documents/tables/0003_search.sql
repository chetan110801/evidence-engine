-- What the search compares: the words of a passage, and its meaning.
--
-- Neither gets an index. A project has some hundred passages, and Postgres compares them all, so
-- nothing is missed.

create extension if not exists vector;

alter table passage
  -- Without their endings, so that "paying" finds "pays". Only English endings are known: in other
  -- languages, a word is found as it stands. The heading belongs to it, because "He pays for a new
  -- lock" doesn't say that it's about lost keys.
  add words tsvector not null
    generated always as (to_tsvector('english', heading || ' ' || text)) stored,
  -- Its meaning in numbers (an embedding), each with half the usual precision. They come a moment
  -- after the text. Without them, a passage is found by its words only.
  add embedding halfvec,
  -- Which model has made them. The numbers of two models can't be compared.
  add model text,
  add check ((embedding is null) = (model is null));

grant update (embedding, model) on passage to app;
