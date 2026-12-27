// What the page says in each case. Every reason the API can give has a sentence here.

import type { Problem, Shown } from "./api.ts";

export const WARNING =
  "Made from paper abstracts. It can be wrong. Open the papers before you rely on it.";

export const LABELS: Record<string, string> = {
  "Not enough evidence":
    "The papers we found don't answer this. It can also mean that we can't read the right one: for many papers, only the publisher has the abstract.",
};
export const ANY_LABEL = "The label describes the papers we found. It doesn't say what is true.";

/** "1 supports · 5 contradict" */
export function countsText(supports: number, contradicts: number): string {
  const count = (n: number, one: string, more: string) => `${n} ${n === 1 ? one : more}`;
  return `${count(supports, "supports", "support")} · ${count(contradicts, "contradicts", "contradict")}`;
}

/** What happens right now, read from the steps that are done. */
export function statusText(shown: Shown | null, awake: boolean): string {
  const done = new Set(shown?.steps.map((step) => step.name));
  if (done.has("judge")) return "Looking for every quote in its paper…";
  if (shown?.papers) return `Reading ${shown.papers.papers.length} papers…`;
  if (done.has("query")) return "Searching for papers…";
  return awake || done.has("limit") ? "Writing the search query…" : "Waking up…";
}

export function savedText(by: string): string {
  return by === "hand"
    ? "A sample, played back: the papers and quotes are real, the model's part was written by a person."
    : "A real answer that we saved, played back four times as fast.";
}

export function problemText({ reason, until }: Problem): string {
  const time = until
    ? new Date(until).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
    : "later";
  switch (reason) {
    case "empty":
      return "Type a question or a claim first.";
    case "too_long":
      return "That's too long. Please use at most 500 characters.";
    case "slow_down":
      return `That was a lot of questions in a short time. You can ask again from ${time}.`;
    case "search_down":
      return "The paper search isn't answering. Try again in a minute.";
    case "used_up":
      return `Today's searches are used up. New ones from ${time}. The examples below still work.`;
    case "no_answer":
      return "We couldn't write a checked answer this time. These are the papers we found.";
    case "offline":
      return "The app can't be reached. Are you online?";
    default:
      return "Something went wrong on our side. We can see it in our log.";
  }
}
