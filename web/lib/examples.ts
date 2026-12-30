// Answers that we saved, with all their steps: the page shows them without the API. Each one has an
// address of its own, for example /#power-posing.

import type { Answer, Papers, Shown, Step } from "./api.ts";
import fastRadioBursts from "./examples/fast-radio-bursts.json";
import ganymedeMercury from "./examples/ganymede-mercury.json";
import powerPosing from "./examples/power-posing.json";
import twoLanguages from "./examples/two-languages.json";

export type Example = { text: string; by: string; steps: Step[]; papers: Papers; answer: Answer };

// The type check compares the API's real events with what this page expects of them.
export const EXAMPLES = [
  twoLanguages,
  powerPosing,
  fastRadioBursts,
  ganymedeMercury,
] as Example[];

/** The one whose quote stands on the start page. */
export const SAMPLE = powerPosing as Example;

/** The saved answer at this address, as the page shows every answer. */
export function savedAt(address: string): Shown | undefined {
  const found = EXAMPLES.find((one) => `#${one.answer.request_id}` === address);
  return found && { ...found, asked: 0, since: 0 };
}
