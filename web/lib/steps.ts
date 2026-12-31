// The seven steps in the page's words, and how far a question has come. Everything here is read
// from the events, so the page can't show a step that didn't happen.

import type { Out, Shown, Step } from "./api.ts";

export const STEPS = [
  {
    name: "limit",
    title: "Limit",
    who: "plain code",
    does: "Plain code checks the length of the text, and how often this visitor has asked.",
    fails: "If it says no, you read why, and nothing was spent.",
  },
  {
    name: "query",
    title: "Query",
    who: "a small model",
    does: "A small model turns your sentence into the words that papers use.",
    fails: "If the model fails, our code joins your own words instead: more papers, less exact.",
  },
  {
    name: "search",
    title: "Search",
    who: "OpenAlex",
    does: "OpenAlex finds papers with these words and sorts them by how well they fit.",
    fails: "If it fails, we ask once more, then stop. The model never fills the gap from memory.",
  },
  {
    name: "prepare",
    title: "Prepare",
    who: "plain code",
    does: "Plain code sets retracted papers and copies aside and keeps the first 12.",
    fails: "It asks nobody, so nothing can fail on the way.",
  },
  {
    name: "judge",
    title: "Judge",
    who: "a small model",
    does: "The model reads the 12 abstracts and fills in a form: each paper's side, with a quote.",
    fails: "If it fails, we ask once more. If that fails, too, you get the papers without an answer.",
  },
  {
    name: "check",
    title: "Check",
    who: "plain code",
    does: "Plain code looks for every quote in its paper, and computes the label itself.",
    fails: "It asks nobody. What it can't find in the paper, it refuses.",
  },
  {
    name: "record",
    title: "Record",
    who: "plain code",
    does: "One line with everything above goes into our log, without your name or address.",
    fails: "If it fails, our server's own log tells us.",
  },
] as const;

export type Name = (typeof STEPS)[number]["name"];
export type State = "waiting" | "running" | "done" | "failed" | "skipped";

/** How far each step is. */
export function states(shown: Shown, busy: boolean): Record<Name, State> {
  const done = new Set(shown.steps.map((step) => step.name));
  const next = STEPS.find(({ name }) => !done.has(name))?.name;
  const found = {} as Record<Name, State>;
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
  // Written before the stream ends. After "Stop", nobody has told us.
  if (shown.answer || (reason && reason !== "offline")) found.record = "done";
  return found;
}

export const count = (n: number, one: string, more: string) => `${n} ${n === 1 ? one : more}`;
export const large = (n: number) => n.toLocaleString("en");

/** What came out of a step. Nothing, if it hasn't come that far. */
export const outOf = (shown: Shown, name: Name): Out =>
  shown.steps.find((step) => step.name === name)?.out ?? {};

/** What all the steps have taken together, so far. */
export const spent = ({ steps }: { steps: Pick<Step, "seconds" | "cost">[] }, of: "seconds" | "cost") =>
  steps.reduce((all, step) => all + step[of], 0);

/** What came out of a step, in one line. Null: nothing yet. */
export function result(name: Name, shown: Shown): string | null {
  const out = outOf(shown, name);
  switch (name) {
    case "limit":
      return out.characters === undefined ? null : `${out.characters} of 500 characters.`;
    case "query":
      if (!out.query) return null;
      return out.by === "code" ? "The words of your own sentence:" : "Your sentence as search words:";
    case "search":
      if (out.found === undefined) return null;
      return `${large(out.found)} ${out.found === 1 ? "paper matches" : "papers match"}. ${
        out.best === out.found ? "We fetched them all." : `We fetched the ${out.best} that fit best.`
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
      return shown.answer ? "One line went into our log, without your name or address." : null;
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
