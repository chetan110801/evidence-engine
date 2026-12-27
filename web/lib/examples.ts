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

const FASTER = 4;

/** The events of a saved answer in their order, with their real pauses, four times as fast. */
export async function* play(example: Example): AsyncGenerator<Event> {
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  for (const step of example.steps) {
    const pause = still ? 0 : (step.seconds * 1000) / FASTER;
    await new Promise((go) => setTimeout(go, pause));
    yield { name: "step", data: step };
    if (step.name === "prepare") yield { name: "papers", data: example.papers };
  }
  yield { name: "answer", data: example.answer };
}
