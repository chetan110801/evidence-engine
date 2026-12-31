// How the page draws the text of a document. It comes in passages, one after the other
// (src/evidence_engine/documents/reading/cut.py). Here they become headings, paragraphs and tables again.

import type { Piece } from "./documents.ts";

/** A few words. `yellow`: the answer rests on them. `page`: this page begins here. */
export type Part = { text: string; yellow: boolean; page?: number };

/** What isn't a table has one row with one cell. `place`: of the passage in which it begins. */
export type Block = { kind: "heading" | "text" | "table"; level: number; place: number; rows: Part[][][] };

/** The letters of a passage that are yellow. */
export type Yellow = { place: number; start: number; end: number };

export function layout(pieces: Piece[], yellow?: Yellow): Block[] {
  const blocks: Block[] = [];
  let page: number | null = null; // the last one that has begun
  for (const piece of pieces) {
    const { place, text } = piece;
    const letter = counter(text);
    const marks = piece.marks.map(([at, what, number]) => ({ at: letter(at), what, number }));
    if (piece.page !== null && piece.page !== page) marks.unshift({ at: 0, what: "page", number: piece.page });
    const [start, end] = yellow?.place === place ? [letter(yellow.start), letter(yellow.end)] : [0, 0];
    const pages = marks.filter(({ what }) => what === "page");
    page = pages.at(-1)?.number ?? page;

    /** The text between two letters, cut wherever a page or the yellow begins or ends. */
    const parts = (from: number, to: number): Part[] => {
      const inside = [start, end, ...pages.map(({ at }) => at)].filter((at) => from < at && at < to);
      const cuts = [...new Set([from, ...inside, to])].sort((a, b) => a - b);
      return cuts.slice(1).map((stop, n) => {
        const begin = cuts[n]!;
        const turned = pages.find(({ at }) => at === begin);
        return { text: text.slice(begin, stop), yellow: start <= begin && stop <= end, page: turned?.number };
      });
    };

    for (const [from, to] of pairs(text, "\n\n", 0, text.length)) {
      const here = (what: string) => marks.find((mark) => mark.at === from && mark.what === what);
      const heading = here("heading");
      const kind = heading ? "heading" : here("table") ? "table" : "text";
      const rows =
        kind === "table"
          ? pairs(text, "\n", from, to).map(([a, b]) => pairs(text, "\t", a, b).map(([c, d]) => parts(c, d)))
          : [[parts(from, to)]];
      const before = blocks.at(-1);
      if (!here("on")) {
        blocks.push({ kind, level: heading?.number ?? 0, place, rows });
      } else if (before?.kind !== kind) {
        // What came before it isn't shown here.
        if (kind === "text") rows[0]![0]!.unshift({ text: "… ", yellow: false });
        blocks.push({ kind, level: 0, place, rows });
      } else if (kind === "table") {
        before.rows.push(...rows);
      } else {
        before.rows[0]![0]!.push({ text: " ", yellow: false }, ...rows[0]![0]!);
      }
    }
  }
  return blocks;
}

/** Where the parts between two of these signs begin and end. */
function pairs(text: string, sign: string, from: number, to: number): [number, number][] {
  const found: [number, number][] = [];
  let begin = from;
  for (const part of text.slice(from, to).split(sign)) {
    found.push([begin, begin + part.length]);
    begin += part.length + sign.length;
  }
  return found;
}

/** The API counts letters. JavaScript counts an "𝑥" or a "🏠" as two. */
function counter(text: string): (letter: number) => number {
  if (!/[\ud800-\udbff]/.test(text)) return (letter) => letter;
  const at = [0];
  for (const letter of text) at.push(at.at(-1)! + letter.length);
  return (letter) => at[letter] ?? text.length;
}
