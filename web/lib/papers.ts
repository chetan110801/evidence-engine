// Which paper stands where, and how many were left after each step. Counted from the events only.

import type { Answer, Paper, Shown, Stance } from "./api.ts";
import { count, large, outOf } from "./steps.ts";

export type Side = Stance | "rest";
export type Group = { side: Side; title: string; papers: number[] };

const TITLES: [Stance, string, string][] = [
  ["supports", "supports", "support"],
  ["contradicts", "contradicts", "contradict"],
  ["answers", "answers it", "answer it"],
];

/** Which side a paper is on. The rest counts for none. */
export function sideOf(shown: Shown, paper: number): Side {
  return shown.answer?.judgements.find((row) => row.paper === paper)?.stance ?? "rest";
}

/** What stands behind a number: the paper, and its checked sentence if it has one. */
export function paperOf(shown: Shown, n: number): { paper?: Paper; quote?: string } {
  return {
    paper: shown.papers?.papers.find((paper) => paper.n === n),
    quote: shown.answer?.judgements.find((row) => row.paper === n)?.quote,
  };
}

/** "2019 · article · PeerJ" */
export const facts = ({ year, type, journal }: Paper) => [year, type, journal].filter(Boolean).join(" · ");

/** The papers in groups, one for each side. Before the answer they're all in one. */
export function groups(shown: Shown, busy: boolean): Group[] {
  const numbers = shown.papers?.papers.map((paper) => paper.n) ?? [];
  const rest = numbers.filter((n) => sideOf(shown, n) === "rest");
  if (!shown.answer) {
    const title = count(rest.length, "paper", "papers") + (busy ? " to read" : " found");
    return rest.length ? [{ side: "rest", title, papers: rest }] : [];
  }
  const found: Group[] = TITLES.map(([side, one, more]) => {
    const papers = numbers.filter((n) => sideOf(shown, n) === side);
    return { side, title: count(papers.length, one, more), papers };
  });
  // Among the rest are papers that say nothing about it, and some whose quote was refused.
  const silent = rest.length === outOf(shown, "judge").doesnt_say;
  const title = silent ? count(rest.length, "doesn't say", "don't say") : `${rest.length} not counted`;
  return [...found, { side: "rest" as const, title, papers: rest }].filter((group) => group.papers.length);
}

type Read = Pick<Shown, "text" | "steps" | "papers" | "answer">;

/** The papers of an answer that count. If none does: all that were read. */
export function sides(read: Read): Group[] {
  const all = groups({ ...read, asked: 0, since: 0 }, false);
  const counting = all.filter(({ side }) => side !== "rest");
  return counting.length ? counting : all;
}

/** The same in a few words. */
export function sidesText(read: Read): string {
  const found = sides(read);
  const papers = found.flatMap((group) => group.papers).length;
  if (found.some(({ side }) => side === "answers")) return count(papers, "paper answers it", "papers answer it");
  if (found.some(({ side }) => side === "rest")) return `${count(papers, "paper", "papers")} read, none says it`;
  return found.length ? found.map(({ title }) => title).join(", ") : "No paper found";
}

// "(papers 4, 5 and 9)", "(4)", "Paper 4 found". Never a part of a longer list.
const LIST = String.raw`\d+(?:(?:\s*,\s*|\s+)(?:(?:and|&)\s+)?\d+)*`;
const NAMED = new RegExp(
  String.raw`\s*[([](?:papers?\s+)?${LIST}[)\]]|\b(papers?\s+)${LIST}(?!\d|\s*[-–,]\s*\d|\s+(?:and|&)\s+\d)`,
  "gi",
);

/** A sentence in pieces: its words, and the numbers of its papers right where the model names them.
 *  Those that it doesn't name come at the end. */
export function pieces({ text, papers }: Answer["sentences"][number]): (string | number[])[] {
  const found: (string | number[])[] = [];
  const named = new Set<number>();
  let at = 0;
  for (const match of text.matchAll(NAMED)) {
    const numbers = [...match[0].matchAll(/\d+/g)].map(Number);
    // With a number that has no checked quote, it stays as the model wrote it.
    if (!numbers.every((n) => papers.includes(n))) continue;
    found.push(text.slice(at, match.index) + (match[1] ?? " "), numbers);
    numbers.forEach((n) => named.add(n));
    at = match.index + match[0].length;
  }
  const others = papers.filter((n) => !named.has(n));
  if (!others.length) return [...found, text.slice(at)].filter((piece) => piece.length);
  return [...found, `${text.slice(at)} `, others];
}

/** From many papers to a few quotes. */
export function funnel(shown: Shown): { title: string; rows: [number, string][] } {
  const { found = 0, best = 0 } = outOf(shown, "search");
  const { kept = 0 } = outOf(shown, "prepare");
  const { quotes = 0, refused = [] } = outOf(shown, "check");
  const about = shown.papers?.kind === "question" ? "question" : "claim";
  const refusedQuotes = refused.filter(({ what }) => what === "row").length;
  const refusedSentences = refused.length - refusedQuotes;

  const rows: [number, string][] = [[found, found === 1 ? "matches the search" : "match the search"]];
  if (best < found) rows.push([best, "fit best, so we fetched them"]);
  rows.push([kept, kept === 1 ? "was read by the model" : "were read by the model"]);
  rows.push([quotes, `${quotes === 1 ? "says" : "say"} something about the ${about}`]);
  rows.push([refusedQuotes, refusedText(quotes, refusedQuotes)]);
  if (refusedSentences) {
    rows.push([refusedSentences, `${refusedSentences === 1 ? "sentence" : "sentences"} of the answer refused`]);
  }
  const title = `From ${large(found)} ${found === 1 ? "paper" : "papers"} to ${count(quotes, "quote", "quotes")}`;
  return { title: found ? title : "No paper matches the search", rows: found ? rows : [] };
}

function refusedText(quotes: number, refused: number): string {
  if (refused) return `${refused === 1 ? "quote" : "quotes"} refused, because our code can't stand behind it`;
  if (!quotes) return "quotes refused";
  return quotes === 1
    ? "quotes refused: it stands in its paper, word for word"
    : "quotes refused: each one stands in its paper, word for word";
}
