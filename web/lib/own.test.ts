import assert from "node:assert/strict";
import { test } from "node:test";

import { carriedText, carry } from "./carry.ts";
import { askOwn, grown, type Own, type OwnAnswer, type OwnEvent, perDocument, type Spot } from "./own.ts";
import { madeTexts, openText, ownHeadline, ownMore, placeText, sourceText } from "./texts.ts";

const NEVER = new AbortController().signal;
const ticket = async (fresh?: boolean) => (fresh ? "fresh" : "old");

const spot = (document: string, place = 0): Spot => ({ document, name: `${document}.pdf`, place, page: 1, heading: "" });
const proof = { ...spot("lease"), quote: "Rent is due.", start: 0, end: 12 };
const answer = (sentences: number, headline: string | null = null): OwnAnswer => ({
  request_id: "r",
  headline,
  sentences: Array.from({ length: sentences }, () => ({ text: "The rent is due.", proof })),
  release: "",
  model: "",
});
const step = (name: string, out = {}): OwnEvent => ({
  name: "step",
  data: { name, out, seconds: 1, calls: 1, tokens_read: 0, tokens_written: 0, cost: 0.0004, problem: null },
});
const asked = (documents = 2, ...events: OwnEvent[]): Own =>
  events.reduce(grown, { text: "When is the rent due?", documents, steps: [] });
const found = (many: number): OwnEvent => ({
  name: "spots",
  data: { request_id: "r", spots: Array.from({ length: many }, (_, place) => spot("lease", place)) },
});
const said = (sentences: number, headline?: string): OwnEvent => ({ name: "answer", data: answer(sentences, headline) });
const problem = (reason: string, until: string | null = null): OwnEvent => ({ name: "problem", data: { reason, until } });

async function all(events: AsyncGenerator<OwnEvent>): Promise<OwnEvent[]> {
  const heard: OwnEvent[] = [];
  for await (const event of events) heard.push(event);
  return heard;
}

test("a question goes out with a token, and a second time with a fresh one", async (t) => {
  const sent: [string, RequestInit][] = [];
  const stream = `event: answer\ndata: ${JSON.stringify(answer(1))}\n\n`;
  t.mock.method(globalThis, "fetch", async (address: string, request: RequestInit) => {
    sent.push([address, request]);
    return sent.length === 1 ? new Response('{"detail": "log_in"}', { status: 401 }) : new Response(stream);
  });
  assert.deepEqual((await all(askOwn("7", "When?", NEVER, ticket))).map(({ name }) => name), ["answer"]);
  assert.match(sent[1]![0], /\/v1\/projects\/7\/ask$/);
  assert.deepEqual(sent.map(([, { headers }]) => new Headers(headers).get("Authorization")), ["Bearer old", "Bearer fresh"]);
  assert.deepEqual([sent[1]![1].method, sent[1]![1].body], ["POST", '{"text":"When?"}']);
  assert.equal(sent[1]![1].signal, NEVER);
});

test("whatever stops a question before its answer becomes one word", async (t) => {
  const cases: [Response | Error, string][] = [
    [new Response('{"detail": "not_there"}', { status: 404 }), "not_there"],
    [new Response('{"detail": "projects_down"}', { status: 503 }), "projects_down"],
    [new Response("unreadable", { status: 422 }), "unreadable"],
    [new Response("<html>somebody else</html>", { status: 502 }), "broken"],
    [new Response("event: step\ndata: {}\n\n"), "broken"], // it ends without an answer
    [new TypeError("no network"), "offline"],
  ];
  for (const [reply, reason] of cases) {
    t.mock.method(globalThis, "fetch", async () => (reply instanceof Error ? Promise.reject(reply) : reply));
    assert.deepEqual((await all(askOwn("7", "When?", NEVER, ticket))).at(-1), problem(reason));
  }
});

test("the largest line says what happens right now, and then what the documents say", () => {
  const busy = (own: Own) => ownHeadline(own, true);
  assert.equal(busy(asked(1)), "Searching your document");
  assert.equal(busy(asked(3, step("limit"), step("search"))), "Searching your 3 documents");
  assert.equal(busy(asked(3, found(8))), "Reading the 8 passages that fit best");
  assert.equal(busy(asked(3, found(1))), "Reading the passage that fits best");
  assert.equal(busy(asked(3, found(8), step("answer"))), "Checking every quote");

  const done = (own: Own) => [ownHeadline(own, false), ownMore(own)];
  assert.deepEqual(done(asked(2, found(8), said(2, "On the third."))), ["On the third.", ""]);
  // The headline goes when a sentence goes. The others stay.
  assert.deepEqual(done(asked(2, found(8), said(1))), ["Here is what your documents say.", ""]);
  assert.deepEqual(done(asked(1, found(8), said(1))), ["Here is what your document says.", ""]);
  assert.deepEqual(done(asked()), ["Stopped", "You can ask it again."]);
});

test("no answer in the documents is an answer, too", () => {
  const more = "So you get no answer, instead of a guess.";
  const silent = (documents: number, ...events: OwnEvent[]) => asked(documents, ...events, said(0));
  assert.equal(ownHeadline(silent(1, found(8)), false), "Your document doesn't say.");
  assert.equal(ownHeadline(silent(2, found(8)), false), "Your documents don't say.");
  assert.equal(ownMore(silent(2, found(8))), `None of the 8 passages that fit best answers it. ${more}`);
  assert.equal(ownMore(silent(2, found(1))), `The passage that fits best doesn't answer it. ${more}`);
  assert.equal(ownMore(silent(2)), more); // the search has found nothing at all
});

test("every problem has a text of its own, also one that the page doesn't know yet", () => {
  const reasons = "slow_down used_up no_answer projects_down not_there log_in offline empty too_long broken";
  const heads = reasons.split(" ").map((reason) => ownHeadline(asked(2, problem(reason)), false));
  assert.equal(new Set(heads).size, heads.length);
  assert.equal(ownHeadline(asked(2, problem("something new")), false), "Something went wrong on our side");
  const until = "2027-01-01T09:00:00Z";
  for (const reason of ["slow_down", "used_up"]) assert.match(ownMore(asked(2, problem(reason, until))), /from \d/);
  assert.notEqual(openText("not_there"), openText("offline"));
});

test("how an answer was made", () => {
  const made = (own: Own) => Object.values(madeTexts(own));
  const checked = (sentences: number, refused = {}) => step("check", { sentences, refused });
  assert.deepEqual(made(asked(2, found(8), checked(3), said(3))), [
    "Searched your 2 documents, by words and by meaning",
    "Read the 8 passages that fit best",
    "Found every quote in its document, word for word",
  ]);
  const one = madeTexts(asked(1, found(1), checked(1, { "the quote is too short": 1 })));
  assert.equal(one.searched, "Searched your document, by words and by meaning");
  assert.equal(one.checked, "Found the quote in its document, word for word. 1 sentence that didn't pass is left out");
  const two = { "the quote is too short": 1, "there is no text": 1 };
  assert.match(madeTexts(asked(1, found(8), checked(2, two))).checked, /2 sentences that didn't pass are left out$/);
  assert.equal(madeTexts(asked(2, found(8), checked(0))).checked, "None of them answers the question");
  assert.equal(madeTexts(asked(2, found(1), checked(0))).checked, "It doesn't answer the question");
});

test("places and documents by their names", () => {
  assert.equal(placeText({ heading: "3. Rent", page: 2 }), "3. Rent, page 2");
  assert.equal(placeText({ heading: "", page: 2 }), "page 2");
  assert.equal(placeText({ heading: "", page: null }), "");
  const spots = [spot("lease", 3), spot("list"), spot("lease", 1)];
  assert.deepEqual(perDocument(spots), [
    { spot: spots[0], many: 2 },
    { spot: spots[1], many: 1 },
  ]);
  const sources: [number, number, string][] = [
    [0, 1, "You can ask as soon as it has been read"],
    [0, 3, "You can ask as soon as one of them has been read"],
    [1, 3, "Only from the one that's ready"],
    [2, 3, "Only from the 2 that are ready"],
    [1, 1, "Only from your document"],
    [3, 3, "Only from your 3 documents"],
  ];
  for (const [ready, of, text] of sources) assert.equal(sourceText(ready, of), text);
});

test("a question that somebody takes along arrives once", () => {
  carry("When is the rent due?");
  assert.deepEqual([carriedText(), carriedText()], ["When is the rent due?", ""]);
});
