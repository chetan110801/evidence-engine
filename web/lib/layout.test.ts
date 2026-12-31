import assert from "node:assert/strict";
import { test } from "node:test";

import type { Piece } from "./documents.ts";
import { type Block, layout } from "./layout.ts";

type Marks = Piece["marks"];

const piece = (place: number, text: string, marks: Marks = [], page: number | null = null): Piece => ({
  place,
  page,
  heading: "",
  text,
  marks,
});

/** Each block in one line: "¶" where a page begins, and [what is yellow]. */
function drawn(blocks: Block[]): string[] {
  const part = ({ text, yellow, page }: Block["rows"][0][0][0]) =>
    `${page ? `¶${page} ` : ""}${yellow ? `[${text}]` : text}`;
  return blocks.map(({ kind, level, rows }) => {
    const text = rows.map((cells) => cells.map((parts) => parts.map(part).join("")).join(" | ")).join(" / ");
    return `${kind}${level || ""}: ${text}`;
  });
}

const RENT = "3. Rent\n\nDue on the third. By bank.\n\nFlat\t900 €\nGarage\t80 €";
const MARKS: Marks = [
  [0, "heading", 2],
  [37, "table", 0],
];

test("a passage becomes headings, paragraphs and tables again", () => {
  assert.deepEqual(drawn(layout([piece(4, RENT, MARKS, 2)])), [
    "heading2: ¶2 3. Rent",
    "text: Due on the third. By bank.",
    "table: Flat | 900 € / Garage | 80 €",
  ]);
  assert.deepEqual(layout([]), []);
});

test("the words of a quote are yellow, and in a table each cell of its row", () => {
  const yellow = (start: number, end: number, place = 4) => drawn(layout([piece(4, RENT, MARKS)], { place, start, end }));
  assert.equal(yellow(9, 26)[1], "text: [Due on the third.] By bank.");
  assert.equal(yellow(27, 35)[1], "text: Due on the third. [By bank.]");
  assert.equal(yellow(48, 59)[2], "table: Flat | 900 € / [Garage] | [80 €]");
  assert.deepEqual(yellow(9, 26, 5), drawn(layout([piece(4, RENT, MARKS)]))); // it stands in another passage
});

test("a page is named where it begins, also in the middle of a sentence, and only once", () => {
  const pieces = [
    piece(0, "The rent is due on the third day.", [[16, "page", 2]], 1),
    piece(1, "It includes the garage.", [], 2),
    piece(2, "Pets are welcome.", [], 3),
  ];
  assert.deepEqual(drawn(layout(pieces, { place: 0, start: 0, end: 33 })), [
    "text: ¶1 [The rent is due ]¶2 [on the third day.]",
    "text: It includes the garage.",
    "text: ¶3 Pets are welcome.",
  ]);
});

test("a paragraph and a table that were cut are whole again, and one without its beginning says so", () => {
  const long = [
    piece(0, "The tenant pays"),
    piece(1, "for a new lock.\n\nFlat\t900 €", [
      [0, "on", 0],
      [17, "table", 0],
    ]),
    piece(2, "Garage\t80 €", [
      [0, "on", 0],
      [0, "table", 0],
    ]),
  ];
  const whole = layout(long, { place: 1, start: 0, end: 15 });
  assert.deepEqual(drawn(whole), ["text: The tenant pays [for a new lock.]", "table: Flat | 900 € / Garage | 80 €"]);
  assert.deepEqual(whole.map(({ place }) => place), [0, 1]);
  assert.deepEqual(drawn(layout(long.slice(1))), ["text: … for a new lock.", "table: Flat | 900 € / Garage | 80 €"]);
  assert.deepEqual(drawn(layout(long.slice(2))), ["table: Garage | 80 €"]);
});

test("a sign that JavaScript counts as two moves nothing", () => {
  const text = "🏠 𝑥 = 2\n\nThe key 🔑 is yours."; // the API counts 7 signs, 2 for the gap, and 20 more
  const [first, second] = layout([piece(0, text, [[0, "heading", 1]])], { place: 0, start: 9, end: 18 });
  assert.equal(first!.kind, "heading");
  assert.deepEqual(second!.rows[0]![0]!.map(({ text, yellow }) => [text, yellow]), [
    ["The key 🔑", true],
    [" is yours.", false],
  ]);
});

test("whatever a document is made of, no word gets lost, and exactly the quote is yellow", () => {
  let seed = 7;
  const random = (most: number) => (seed = (seed * 48271) % 2147483647) % most; // the same ones in each run
  const words = ["rent", "key", "🔑", "𝑥", "flat", "é"];
  for (let round = 0; round < 300; round++) {
    const text: string[] = [];
    const marks: Marks = [];
    for (let block = 0; block <= random(4); block++) {
      if (block) text.push("\n", "\n");
      const kind = random(3);
      if (kind === 0) marks.push([text.length, "heading", 1 + random(3)]);
      if (kind === 1) marks.push([text.length, "table", 0]);
      for (let word = 0; word <= random(6); word++) {
        if (word) text.push(kind === 1 ? "\t\n"[random(2)]! : " ");
        if (random(9) === 0) marks.push([text.length, "page", 5 + round]);
        text.push(...words[random(words.length)]!);
      }
    }
    const [start, end] = [random(text.length), random(text.length + 1)].sort((a, b) => a - b) as [number, number];
    const blocks = layout([piece(3, text.join(""), marks, 1)], { place: 3, start, end });
    const parts = blocks.flatMap(({ rows }) => rows.flat(2));
    const bare = (signs: string) => signs.replace(/[\n\t]/g, "");
    assert.equal(parts.map(({ text }) => text).join(""), bare(text.join("")));
    const yellow = parts.filter(({ yellow }) => yellow).map(({ text }) => text);
    assert.equal(yellow.join(""), bare(text.slice(start, end).join("")));
  }
});
