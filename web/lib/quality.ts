// What the page Quality shows. `python -m evals.quality` writes the file, from the cases and the runs.

import data from "./quality.json";

/** A share: `part` of `whole`, and in percent between which two values the true one lies. */
type Between = number[];

/** One run with pairs of a claim and an abstract: what a visitor would have seen. */
export type Pairs = {
  set: string; // "exam", or "choosing" for the pairs that compare versions
  model: string;
  thinking: boolean;
  todays: boolean; // the version that visitors get
  pairs: number;
  right: number;
  wrong_side: number;
  between: Between;
  says_less: number;
  marked: number;
  seconds: number | null;
  day: string;
};

export type Tried = {
  id: string;
  text: string;
  why: string;
  label: string | null;
  needs_a_paper: boolean;
  mistake: string | null; // one that we know and haven't repaired
};

type Quality = {
  answers: { wrong: number; of: number; between: Between; model: string; day: string } | null;
  pairs: Pairs[];
  requests: {
    asked: number;
    answered: number;
    quotes: number;
    quotes_refused: number;
    seconds: number;
    papers_after: number;
    cost_model: number;
    cost_search: number;
    model: string;
    day: string;
  };
  cases: Tried[];
};

export const QUALITY = data as Quality;

/** "2026-12-29" as "29 December 2026". */
export function date(day: string): string {
  return new Date(day).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
}
