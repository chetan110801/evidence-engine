// Answers that we saved, with all their events: the page can play them without the API.

import type { Answer, Event, Papers, Step } from "./api.ts";
import fastRadioBursts from "./examples/fast-radio-bursts.json";
import ganymedeMercury from "./examples/ganymede-mercury.json";
import powerPosing from "./examples/power-posing.json";
import twoLanguages from "./examples/two-languages.json";

export type Example = { text: string; by: string; steps: Step[]; papers: Papers; answer: Answer };

// The type check compares the API's real events with what this page expects of them.
export const EXAMPLES = [
  powerPosing,
  twoLanguages,
  fastRadioBursts,
  ganymedeMercury,
] as Example[];

export const FASTER = 4;

/** The events of a saved answer in their order, with their real pauses, four times as fast. */
export async function* play(example: Example, stop: AbortSignal): AsyncGenerator<Event> {
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  for (const step of example.steps) {
    await pause(still ? 0 : (step.seconds * 1000) / FASTER, stop);
    if (stop.aborted) return;
    yield { name: "step", data: step };
    if (step.name === "prepare") yield { name: "papers", data: example.papers };
  }
  yield { name: "answer", data: example.answer };
}

/** Ends early when the visitor stops it. */
function pause(length: number, stop: AbortSignal): Promise<void> {
  return new Promise((go) => {
    const timer = setTimeout(go, length);
    stop.addEventListener("abort", () => (clearTimeout(timer), go()), { once: true });
  });
}
