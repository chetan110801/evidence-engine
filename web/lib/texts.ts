// What the page says in each case. Every reason the API can give has a text here.

import type { Problem, Shown } from "./api.ts";
import { count } from "./steps.ts";

export const WARNING =
  "Made from abstracts, not from whole papers. It can be wrong: open the papers before you rely on it.";

/** The largest line of the page: what happens right now, and later the conclusion. */
export function headline(shown: Shown, busy: boolean, awake: boolean): string {
  if (busy) return happening(shown, awake);
  if (shown.problem) return problemText(shown.problem).head;
  if (!shown.answer) return "Stopped";
  const { label, judgements } = shown.answer;
  return label ?? count(judgements.length, "paper answers it", "papers answer it");
}

/** Read from the steps that are done. */
function happening({ steps, papers, by }: Shown, awake: boolean): string {
  const done = new Set(steps.map((step) => step.name));
  if (done.has("judge")) return "Checking every quote";
  if (papers?.papers.length) return `Reading ${count(papers.papers.length, "paper", "papers")}`;
  if (done.has("query")) return "Searching for papers";
  return awake || by || done.has("limit") ? "Choosing the search words" : "Waking up";
}

/** The line below the squares: how to read them, or what to do now. */
export function caption(shown: Shown, busy: boolean): string {
  if (busy) {
    return shown.papers
      ? "You can open them already. A square gets its colour when its quote has been checked."
      : "The papers come first, the answer a few seconds later.";
  }
  if (shown.problem) return problemText(shown.problem).more;
  if (!shown.answer) return "Nothing more will come. Ask again whenever you like.";
  if (shown.answer.label === "Not enough evidence") {
    return "The papers we found don't answer this. It can also mean that we can't read the right one: for many papers, only the publisher has the abstract.";
  }
  return shown.answer.label
    ? "One square is one paper. The label counts the papers that we found. It doesn't say what is true."
    : "One square is one paper.";
}

export function savedText(by: string): string {
  return by === "hand"
    ? "A sample, played back: the papers and quotes are real, the model's part was written by a person."
    : "A real answer that we saved, played back four times as fast.";
}

export function problemText({ reason, until }: Problem): { head: string; more: string } {
  const time = until
    ? new Date(until).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
    : "later";
  switch (reason) {
    case "empty":
      return { head: "Nothing to look for yet", more: "Type a question or a claim first." };
    case "too_long":
      return { head: "That's too long", more: "Please use at most 500 characters." };
    case "slow_down":
      return { head: "Too many questions in a short time", more: `You can ask again from ${time}.` };
    case "search_down":
      return { head: "The paper search isn't answering", more: "Try again in a minute." };
    case "used_up":
      return { head: "Today's searches are used up", more: `New ones from ${time}. The saved answers still work.` };
    case "no_answer":
      return {
        head: "No answer this time",
        more: "We couldn't write one that passes our check. These are the papers that we found.",
      };
    case "offline":
      return { head: "The app can't be reached", more: "Are you online? The saved answers work without it." };
    default:
      return { head: "Something went wrong on our side", more: "We can see it in our log." };
  }
}
