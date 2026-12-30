import assert from "node:assert/strict";
import { test } from "node:test";

import { type Answer, ask, type Event, type Out, read, report, type Shown, type Stance, type Step } from "./api.ts";
import { funnel, groups, pieces, sides, sidesText } from "./papers.ts";
import { price, result, spent, states, STEPS, trouble } from "./steps.ts";
import { caption, doubts, headline, problemText } from "./texts.ts";

const STREAM =
  'event: papers\ndata: {"kind": "claim", "papers": []}\n\n' +
  ": still here\n\n" +
  'event: step\ndata: {"name": "judge", "out": {}}\n\n' +
  'event: answer\ndata: {"label": "Supported", "sentences": [{"text": "Größe 5 µm"}]}\n\n';

/** A stream that arrives in pieces of `size` bytes. */
function chunks(text: string, size: number): ReadableStream<Uint8Array> {
  const bytes = new TextEncoder().encode(text);
  return new ReadableStream({
    start(controller) {
      for (let at = 0; at < bytes.length; at += size) controller.enqueue(bytes.slice(at, at + size));
      controller.close();
    },
  });
}

async function all(events: AsyncGenerator<Event>): Promise<Event[]> {
  const found: Event[] = [];
  for await (const event of events) found.push(event);
  return found;
}

const NEVER = new AbortController().signal;

test("events are read, wherever the network cuts them", async () => {
  for (const size of [1, 7, 10_000]) {
    const [papers, step, answer, ...rest] = await all(read(chunks(STREAM, size)));
    assert.deepEqual([papers?.name, step?.name], ["papers", "step"]);
    assert.deepEqual(answer?.data, { label: "Supported", sentences: [{ text: "Größe 5 µm" }] });
    assert.deepEqual(rest, []);
  }
});

test("a stream that ends too early and a dead network are problems, not silence", async (t) => {
  const half = STREAM.slice(0, STREAM.indexOf("event: answer")); // the last thing it says is a step
  const fetch = t.mock.method(globalThis, "fetch", async () => new Response(chunks(half, 50)));
  assert.deepEqual((await all(ask("x", NEVER))).at(-1)?.data, { reason: "broken", until: null });

  fetch.mock.mockImplementation(async () => Promise.reject(new TypeError("no network")));
  assert.deepEqual((await all(ask("x", NEVER))).at(-1)?.data, { reason: "offline", until: null });
});

test("the answer is the end, also while the connection stays open", { timeout: 2000 }, async (t) => {
  // The API sends its trace before it closes the connection. This one never closes.
  const open = new ReadableStream<Uint8Array>({
    start: (controller) => controller.enqueue(new TextEncoder().encode(STREAM)),
  });
  t.mock.method(globalThis, "fetch", async () => new Response(open));
  assert.deepEqual((await all(ask("x", NEVER))).map(({ name }) => name), ["papers", "step", "answer"]);
});

test("a report that doesn't arrive isn't thanked for", async (t) => {
  const fetch = t.mock.method(globalThis, "fetch", async () => new Response(null, { status: 204 }));
  assert.equal(await report("abc", "wrong_side"), true);
  fetch.mock.mockImplementation(async () => new Response(null, { status: 429 }));
  assert.equal(await report("abc", "wrong_side"), false);
  fetch.mock.mockImplementation(async () => Promise.reject(new TypeError("no network")));
  assert.equal(await report("abc", "wrong_side"), false);
});

test("what a visitor stops is no problem", async (t) => {
  const stop = new AbortController();
  t.mock.method(globalThis, "fetch", async (_: string, { signal }: RequestInit) => {
    assert.equal(signal, stop.signal); // without it, the connection would stay open
    stop.abort();
    signal?.throwIfAborted();
  });
  assert.deepEqual(await all(ask("x", stop.signal)), []);
});

test("after a stop nothing comes any more, also nothing that had arrived already", async (t) => {
  const stop = new AbortController();
  t.mock.method(globalThis, "fetch", async () => new Response(chunks(STREAM, 10_000))); // all at once
  const seen: string[] = [];
  for await (const { name } of ask("x", stop.signal)) {
    seen.push(name);
    stop.abort();
  }
  assert.deepEqual(seen, ["papers"]);
});

// ---------------------------------------------------------------- the steps

function step(name: string, out: Out = {}, more: Partial<Step> = {}): Step {
  const nothing = { seconds: 0, calls: 0, tokens_read: 0, tokens_written: 0, cost: 0, problem: null };
  return { ...nothing, name, out, ...more };
}

const shownWith = (steps: Step[], more: Partial<Shown> = {}): Shown => ({ text: "x", asked: 0, since: 0, steps, ...more });

/** A question that has come as far as this. */
const after = (...names: string[]) => shownWith(names.map((name) => step(name)));

const list = (shown: Shown, busy: boolean) => Object.values(states(shown, busy)).join(" ");
const problem = (reason: string) => ({ problem: { reason, until: null } });

test("the steps light up one after the other", () => {
  assert.equal(list(after(), true), "running waiting waiting waiting waiting waiting waiting");
  assert.equal(list(after("limit", "query"), true), "done done running waiting waiting waiting waiting");
  const all = after(...STEPS.map(({ name }) => name).filter((name) => name !== "record"));
  assert.equal(list(all, true), "done done done done done done running");
  assert.equal(list({ ...all, answer: answer([]) }, false), "done done done done done done done");
});

test("a failure is shown where it happened, and nothing after it", () => {
  const down = { ...after("limit", "query", "search"), ...problem("search_down") };
  assert.equal(list(down, false), "done done failed skipped skipped skipped done");
  const tooMany = { ...after("limit"), ...problem("slow_down") };
  assert.equal(list(tooMany, false), "failed skipped skipped skipped skipped skipped done");
  const bug = { ...after("limit", "query"), ...problem("broken") }; // the search never came back
  assert.equal(list(bug, false), "done done failed skipped skipped skipped done");
  const offline = { ...after(), ...problem("offline") };
  assert.equal(list(offline, false), "skipped skipped skipped skipped skipped skipped skipped");
  const stopped = after("limit", "query"); // nothing failed, and nobody has told us about the record
  assert.equal(list(stopped, false), "done done skipped skipped skipped skipped skipped");
});

test("every step says in one line what came out of it", () => {
  const shown = shownWith([
    step("query", { query: "a AND b", by: "model" }),
    step("search", { found: 1019, best: 25 }),
    step("prepare", { kept: 12, retracted: 1, left_out: { copy: 2 } }),
    step("judge", { supports: 1, contradicts: 4, doesnt_say: 7, sentences: 1 }),
    step("check", { quotes: 4, refused: [{ what: "row", why: "it isn't there", paper: 1 }] }),
  ]);
  assert.equal(result("query", shown), "Your sentence as search words:");
  assert.equal(result("search", shown), "1,019 papers match. We fetched the 25 that fit best.");
  assert.equal(result("prepare", shown), "12 to read. Set aside: 1 retracted, 2 copy.");
  assert.equal(result("judge", shown), "1 supports, 4 contradict, 7 don't say. 1 sentence written.");
  assert.equal(result("check", shown), "4 quotes stand in their papers, 1 refused.");
  assert.equal(result("limit", shown), null);
});

test("a price only where somebody was asked, and a reason wherever something went wrong", () => {
  const paid = step("judge", { sentences: 1 }, { calls: 2, tokens_read: 14000, tokens_written: 900, cost: 0.00185 });
  assert.equal(price(paid), "2 calls, 14,000 tokens read, 900 written, $0.0019");
  assert.equal(price(step("check")), null);
  assert.equal(spent(shownWith([paid, paid]), "cost"), 0.0037);
  assert.equal(trouble(paid), null);
  assert.match(trouble({ ...paid, problem: "the form is broken" }) ?? "", /The second worked/);
  assert.match(trouble(step("judge", {}, { problem: "out of time" })) ?? "", /It failed \(out of time\)/);
  assert.match(trouble(step("query", { query: "a" }, { problem: "HTTP 502" })) ?? "", /Our code wrote/);
});

// ---------------------------------------------------------------- the papers and the answer

function answer(sides: [number, Stance][], label: string | null = "Papers disagree"): Answer {
  const judgements = sides.map(([paper, stance]) => ({ paper, stance, quote: "q" }));
  return { request_id: "r", label, supports: 0, contradicts: 0, judgements, sentences: [], release: "", model: "" };
}

/** Papers 1 to `count`, and what the steps have said about them. */
function withPapers(count: number, more: Partial<Shown> = {}, steps: Step[] = []): Shown {
  const papers = Array.from({ length: count }, (_, n) => ({
    n: n + 1,
    title: "t",
    year: null,
    journal: null,
    type: "article",
    link: "",
  }));
  return shownWith(steps, { papers: { kind: "claim", papers, retracted: [], incomplete: false }, ...more });
}

test("every paper stands in one group", () => {
  const titles = (shown: Shown, busy = false) => groups(shown, busy).map(({ title, papers }) => [title, ...papers]);
  assert.deepEqual(titles(withPapers(2), true), [["2 papers to read", 1, 2]]);
  assert.deepEqual(titles(withPapers(1)), [["1 paper found", 1]]);
  assert.deepEqual(titles(withPapers(0)), []);

  const sides: [number, Stance][] = [[4, "contradicts"], [2, "supports"], [1, "supports"]];
  const silent = withPapers(4, { answer: answer(sides) }, [step("judge", { doesnt_say: 1 })]);
  assert.deepEqual(titles(silent), [["2 support", 1, 2], ["1 contradicts", 4], ["1 doesn't say", 3]]);

  // Its quote was refused. So the paper may well say something, and we don't claim that it doesn't.
  const refused = withPapers(4, { answer: answer(sides) }, [step("judge", { doesnt_say: 0 })]);
  assert.deepEqual(titles(refused).at(-1), ["1 not counted", 3]);
  const question = withPapers(1, { answer: answer([[1, "answers"]], null) });
  assert.deepEqual(titles(question), [["1 answers it", 1]]);
});

test("the card of a saved answer says in a few words what its papers say", () => {
  const both = withPapers(4, { answer: answer([[4, "contradicts"], [2, "supports"], [1, "supports"]]) });
  assert.equal(sidesText(both), "2 support, 1 contradicts");
  assert.deepEqual(sides(both).map(({ side, papers }) => [side, papers.length]), [["supports", 2], ["contradicts", 1]]);
  const question = withPapers(3, { answer: answer([[1, "answers"], [2, "answers"]], null) });
  assert.equal(sidesText(question), "2 papers answer it");
  const silent = withPapers(2, { answer: answer([], "Not enough evidence") });
  assert.equal(sidesText(silent), "2 papers read, none says it");
  assert.deepEqual(sides(silent).map(({ side, papers }) => [side, papers.length]), [["rest", 2]]);
  assert.equal(sidesText(withPapers(0, { answer: answer([], "Not enough evidence") })), "No paper found");
});

test("only what an answer has can be called wrong", () => {
  const texts = (shown: Shown) => doubts(shown).map(([, text]) => text);
  const claim = withPapers(1, { answer: answer([[1, "supports"]]) });
  assert.deepEqual(texts(claim), [
    "A quote doesn't fit the claim",
    "A paper is on the wrong side",
    "The answer says more than its papers",
    "Something else",
  ]);
  const papers = claim.papers && { ...claim.papers, kind: "question" as const };
  assert.deepEqual(texts({ ...claim, papers }), [
    "A quote doesn't fit the question",
    "The answer says more than its papers",
    "Something else",
  ]);
  const silent = withPapers(1, { answer: answer([], "Not enough evidence") });
  assert.deepEqual(texts(silent), ["Papers about it are missing", "Something else"]);
});

test("the numbers of the papers stand where the model names them", () => {
  const cut = (text: string, ...papers: number[]) => pieces({ text, papers });
  assert.deepEqual(cut("It helps (papers 4, 5 and 9), but not at once (7).", 4, 5, 7, 9), [
    "It helps ",
    [4, 5, 9],
    ", but not at once ",
    [7],
    ".",
  ]);
  assert.deepEqual(cut("Paper 3 found no effect.", 3), ["Paper ", [3], " found no effect."]);
  assert.deepEqual(cut("Papers 1, 2, and 4 agree.", 1, 2, 4, 8), ["Papers ", [1, 2, 4], " agree. ", [8]]);
  assert.deepEqual(cut("Nobody is named.", 2), ["Nobody is named. ", [2]]);

  // No checked quote stands behind paper 6. And these other numbers are no papers at all.
  for (const text of ["It helps (papers 4, 6).", "Papers 4-9 agree.", "In 2019 (4.5 years), 4 of 9 fell ill (4%)."]) {
    assert.deepEqual(cut(text, 4), [`${text} `, [4]]);
  }
});

test("from many papers to a few quotes", () => {
  const steps = (found: number, best: number, kept: number, quotes: number, refused: string[] = []) => [
    step("search", { found, best }),
    step("prepare", { kept }),
    step("check", { quotes, refused: refused.map((what) => ({ what, why: "", paper: null })) }),
  ];
  const large = funnel(shownWith(steps(1019, 25, 12, 11)));
  assert.equal(large.title, "From 1,019 papers to 11 quotes");
  assert.deepEqual(large.rows.map(([n]) => n), [1019, 25, 12, 11, 0]);
  assert.match(large.rows.at(-1)?.[1] ?? "", /^quotes refused: each one stands in its paper/);

  const small = funnel(shownWith(steps(2, 2, 1, 1, ["row", "sentence"])));
  assert.deepEqual(small.rows.map(([n, text]) => `${n} ${text}`), [
    "2 match the search",
    "1 was read by the model",
    "1 says something about the claim",
    "1 quote refused, because our code can't stand behind it",
    "1 sentence of the answer refused",
  ]);
  assert.deepEqual(funnel(shownWith(steps(0, 0, 0, 0))), { title: "No paper matches the search", rows: [] });
});

test("the largest line says what happens right now, and then the conclusion", () => {
  assert.equal(headline(after(), true, false), "Waking up");
  assert.equal(headline(after("limit"), true, false), "Choosing the search words");
  assert.equal(headline(after("limit", "query"), true, true), "Searching for papers");
  assert.equal(headline(withPapers(12), true, true), "Reading 12 papers");
  assert.equal(headline(withPapers(12, {}, [step("judge")]), true, true), "Checking every quote");

  assert.equal(headline(withPapers(1, { answer: answer([]) }), false, true), "Papers disagree");
  assert.equal(headline(withPapers(1, { answer: answer([[1, "answers"]], null) }), false, true), "1 paper answers it");
  assert.equal(headline(after("limit"), false, true), "Stopped");
  assert.match(caption(withPapers(1, { answer: answer([]) }), false), /It doesn't say what is true/);
});

test("every problem has a text, also one that the page doesn't know yet", () => {
  assert.match(problemText({ reason: "used_up", until: "2027-01-01T09:00:00Z" }).more, /New ones from \d/);
  assert.match(problemText({ reason: "something new", until: null }).head, /our side/);
  const down = { ...after("limit"), ...problem("search_down") };
  assert.equal(headline(down, false, true), "The paper search isn't answering");
  assert.equal(caption(down, false), "Try again in a minute.");
});
