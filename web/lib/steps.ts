// The seven steps in the page's words, and how far a question has come. Everything here is read
// from the events, so the page can't show a step that didn't happen.

import type { Shown, Step } from "./api.ts";

export const STEPS = [
  {
    name: "limit",
    title: "Limit",
    does: "Plain code checks the length of the text, and how often this visitor has asked.",
    fails: "If it says no, you read why, and nothing was spent.",
  },
  {
    name: "query",
    title: "Query",
    does: "A small model turns your sentence into the words that papers use.",
    fails: "If the model fails, our code joins your own words instead: more papers, less exact.",
  },
  {
    name: "search",
    title: "Search",
    does: "OpenAlex finds papers with these words and sorts them by how well they fit.",
    fails: "If it fails, we ask once more, then stop. The model never fills the gap from memory.",
  },
  {
    name: "prepare",
    title: "Prepare",
    does: "Plain code sets retracted papers and copies aside and keeps the first 12.",
    fails: "It asks nobody, so nothing can fail on the way.",
  },
  {
    name: "judge",
    title: "Judge",
    does: "The model reads the 12 abstracts and fills in a form: each paper's side, with a quote.",
    fails: "If it fails, we ask once more. If that fails, too, you get the papers without an answer.",
  },
  {
    name: "check",
    title: "Check",
    does: "Plain code looks for every quote in its paper, and computes the label itself.",
    fails: "It asks nobody. What it can't find in the paper, it refuses.",
  },
  {
    name: "record",
    title: "Record",
    does: "One line with everything above goes into our log, without your name or address.",
    fails: "If it fails, our server's own log tells us.",
  },
] as const;

export type Name = (typeof STEPS)[number]["name"];
export type State = "waiting" | "running" | "done" | "failed" | "skipped";

/** How far each step is. */
export function states(shown: Shown | null, busy: boolean): Record<Name, State> {
  const found = Object.fromEntries(STEPS.map(({ name }) => [name, "waiting"])) as Record<Name, State>;
  if (!shown) return found;
  const done = new Set(shown.steps.map((step) => step.name));
  const next = STEPS.find(({ name }) => !done.has(name))?.name;
  for (const { name } of STEPS) {
    if (done.has(name)) found[name] = "done";
    else if (busy) found[name] = name === next ? "running" : "waiting";
    else found[name] = "skipped";
  }
  if (busy) return found;

  const reason = shown.problem?.reason;
  const last = shown.steps.at(-1)?.name as Name | undefined;
  if (reason === "broken" && next) found[next] = "failed"; // a bug: this step never came back
  else if (reason && last) found[last] = "failed"; // it said why, and the rest wasn't tried
  if (reason !== "offline") found.record = "done"; // written before the stream ends
  return found;
}

const count = (n: number, one: string, more: string) => `${n} ${n === 1 ? one : more}`;
const large = (n: number) => n.toLocaleString("en");

/** What came out of a step, in one line. Null: nothing yet. */
export function result(name: Name, shown: Shown): string | null {
  const out = shown.steps.find((step) => step.name === name)?.out ?? {};
  switch (name) {
    case "limit":
      return out.characters === undefined ? null : `${out.characters} of 500 characters`;
    case "query":
      return out.query ?? null;
    case "search":
      if (out.found === undefined) return null;
      return `${count(out.found, "paper matches", "papers match").replace(/^\d+/, large(out.found))}. ${
        out.best === out.found ? "We got them all." : `We got the best ${out.best}.`
      }`;
    case "prepare": {
      if (out.kept === undefined) return null;
      const aside = Object.entries(out.left_out ?? {}).map(([why, n]) => `${n} ${why}`);
      if (out.retracted) aside.unshift(`${out.retracted} retracted`);
      return `${out.kept} to read.${aside.length ? ` Set aside: ${aside.join(", ")}.` : ""}`;
    }
    case "judge": {
      if (out.sentences === undefined) return null;
      const sides = [
        out.supports && count(out.supports, "supports", "support"),
        out.contradicts && count(out.contradicts, "contradicts", "contradict"),
        out.answers && count(out.answers, "answers", "answer"),
        out.doesnt_say && count(out.doesnt_say, "doesn't say", "don't say"),
      ].filter(Boolean);
      return `${sides.join(", ")}. ${count(out.sentences, "sentence", "sentences")} written.`;
    }
    case "check": {
      if (out.quotes === undefined) return null;
      const quotes = count(out.quotes, "quote stands in its paper", "quotes stand in their papers");
      const label = shown.answer?.label ? ` Label: ${shown.answer.label}.` : "";
      return `${quotes}, ${out.refused?.length ?? 0} refused.${label}`;
    }
    case "record":
      return shown.answer ? `Request ${shown.answer.request_id}` : null;
  }
}

/** What a step cost, in one line. Null: it asked nobody. */
export function price(step: Step): string | null {
  if (!step.calls) return null;
  const tokens = step.tokens_read
    ? `, ${large(step.tokens_read)} tokens read, ${large(step.tokens_written)} written`
    : "";
  return `${count(step.calls, "call", "calls")}${tokens}, ${dollars(step.cost)}`;
}

export const dollars = (cost: number) => `$${cost.toFixed(4)}`;

/** Why a step failed, or had to go another way. The reason comes from our code, never from a model. */
export function trouble(step: Step): string | null {
  if (!step.problem) return null;
  if (step.name === "query") return `The model's query couldn't be used (${step.problem}). Our code wrote this one.`;
  const worked = Object.keys(step.out).length > 0;
  return worked ? `The first try failed (${step.problem}). The second worked.` : `It failed (${step.problem}).`;
}
