// A question to my own documents, as the API answers it. The fields are those of
// src/evidence_engine/documents/asking/records.py.

import { follow, type Problem, type Step } from "./api.ts";
import { token } from "./login.ts";
import { send } from "./projects.ts";

/** Where a passage stands: which one it is in its document, counted from 0. */
export type Spot = { document: string; name: string; place: number; page: number | null; heading: string };

/** The words that a sentence rests on, cut out of the document. `start` and `end`: where they stand in
 *  the text of the passage. */
export type Proof = Spot & { quote: string; start: number; end: number };

export type OwnAnswer = {
  request_id: string;
  headline: string | null;
  sentences: { text: string; proof: Proof }[]; // none: the documents don't say
  release: string;
  model: string;
};

/** What came out of a step. Each step has a few of these, and one that failed has none. */
type Out = {
  characters?: number;
  passages?: number;
  by_words?: number;
  by_meaning?: number;
  documents?: number;
  best?: number | null; // null: the reranker is down
  sentences?: number;
  refused?: Record<string, number>; // why, and how many
};
type OwnStep = Omit<Step, "out"> & { out: Out };

export type OwnEvent =
  | { name: "step"; data: OwnStep }
  | { name: "spots"; data: { request_id: string; spots: Spot[] } }
  | { name: "answer"; data: OwnAnswer }
  | { name: "problem"; data: Problem };

/** Everything the page knows about one question. Whatever ends without an answer and without a problem
 *  was stopped by the person. */
export type Own = {
  text: string;
  documents: number; // so many could be asked
  steps: OwnStep[];
  spots?: Spot[]; // the places that fit best. The model reads these and nothing else
  answer?: OwnAnswer;
  problem?: Problem;
};

export const askOwn = (project: string, text: string, stop: AbortSignal, ticket = token) =>
  follow<OwnEvent>(
    () => send(`/projects/${project}/ask`, { method: "POST", body: { text }, signal: stop }, ticket),
    stop,
  );

/** The same question, after one more event. */
export function grown(own: Own, { name, data }: OwnEvent): Own {
  if (name === "step") return { ...own, steps: [...own.steps, data] };
  if (name === "spots") return { ...own, spots: data.spots };
  return { ...own, [name]: data };
}

export const outOfOwn = ({ steps }: Own, name: string): Out => steps.find((step) => step.name === name)?.out ?? {};

/** In which documents these places stand, and how many in each. The best one comes first. */
export function perDocument(spots: Spot[]): { spot: Spot; many: number }[] {
  const first = spots.filter((spot, n) => spots.findIndex(({ document }) => document === spot.document) === n);
  return first.map((spot) => ({ spot, many: spots.filter(({ document }) => document === spot.document).length }));
}
