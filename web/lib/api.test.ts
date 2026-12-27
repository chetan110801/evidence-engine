import assert from "node:assert/strict";
import { test } from "node:test";

import { ask, read, type Event, type Out, type Shown, type Step } from "./api.ts";
import { price, result, states, STEPS, trouble } from "./steps.ts";
import { countsText, problemText, statusText } from "./texts.ts";

const STREAM =
  'event: papers\ndata: {"kind": "claim", "papers": []}\n\n' +
  ": still here\n\n" +
  'event: step\ndata: {"name": "judge", "out": {}}\n\n' +
  'event: answer\ndata: {"label": "Supported", "sentences": [{"text": "Größe 5 µm"}]}\n\n';

/** A stream that arrives in pieces of `size` bytes. */
function pieces(text: string, size: number): ReadableStream<Uint8Array> {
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

test("events are read, wherever the network cuts them", async () => {
  for (const size of [1, 7, 10_000]) {
    const [papers, step, answer, ...rest] = await all(read(pieces(STREAM, size)));
    assert.deepEqual([papers?.name, step?.name], ["papers", "step"]);
    assert.deepEqual(answer?.data, { label: "Supported", sentences: [{ text: "Größe 5 µm" }] });
    assert.deepEqual(rest, []);
  }
});

test("a stream that ends too early and a dead network are problems, not silence", async (t) => {
  const half = STREAM.slice(0, STREAM.indexOf("event: answer")); // the last thing it says is a step
  const fetch = t.mock.method(globalThis, "fetch", async () => new Response(pieces(half, 50)));
  assert.deepEqual((await all(ask("x"))).at(-1)?.data, { reason: "broken", until: null });

  fetch.mock.mockImplementation(async () => Promise.reject(new TypeError("no network")));
  assert.deepEqual((await all(ask("x"))).at(-1)?.data, { reason: "offline", until: null });
});

test("one paper supports, five contradict", () => {
  assert.equal(countsText(1, 5), "1 supports · 5 contradict");
  assert.equal(countsText(0, 1), "0 support · 1 contradicts");
});

test("every problem has a text, also one that the page doesn't know yet", () => {
  assert.match(problemText({ reason: "used_up", until: "2027-01-01T09:00:00Z" }), /New ones from \S/);
  assert.match(problemText({ reason: "something new", until: null }), /our side/);
});

// ---------------------------------------------------------------- the steps

function step(name: string, out: Out = {}, more: Partial<Step> = {}): Step {
  const nothing = { seconds: 0, calls: 0, tokens_read: 0, tokens_written: 0, cost: 0, problem: null };
  return { ...nothing, name, out, ...more };
}

/** A question that has come as far as this. */
function after(...names: string[]): Shown {
  return { text: "x", steps: names.map((name) => step(name)) };
}

const list = (shown: Shown | null, busy: boolean) => Object.values(states(shown, busy)).join(" ");

test("the steps light up one after the other", () => {
  assert.equal(list(null, false), "waiting waiting waiting waiting waiting waiting waiting");
  assert.equal(list(after("limit", "query"), true), "done done running waiting waiting waiting waiting");
  const all = after(...STEPS.map(({ name }) => name).filter((name) => name !== "record"));
  assert.equal(list(all, true), "done done done done done done running");
  assert.equal(list(all, false), "done done done done done done done");
});

test("a failure is shown where it happened, and nothing after it", () => {
  const problem = (reason: string) => ({ reason, until: null });
  const down = { ...after("limit", "query", "search"), problem: problem("search_down") };
  assert.equal(list(down, false), "done done failed skipped skipped skipped done");
  const tooMany = { ...after("limit"), problem: problem("slow_down") };
  assert.equal(list(tooMany, false), "failed skipped skipped skipped skipped skipped done");
  const bug = { ...after("limit", "query"), problem: problem("broken") }; // the search never came back
  assert.equal(list(bug, false), "done done failed skipped skipped skipped done");
  const offline = { ...after(), problem: problem("offline") };
  assert.equal(list(offline, false), "skipped skipped skipped skipped skipped skipped skipped");
});

test("every step says in one line what came out of it", () => {
  const steps = [
    step("search", { found: 1019, best: 25 }),
    step("prepare", { kept: 12, retracted: 1, left_out: { copy: 2 } }),
    step("judge", { supports: 1, contradicts: 4, doesnt_say: 7, sentences: 1 }),
    step("check", { quotes: 4, refused: [{ what: "row", why: "it isn't there", paper: 1 }] }),
  ];
  const shown: Shown = { text: "x", steps };
  assert.equal(result("search", shown), "1,019 papers match. We got the best 25.");
  assert.equal(result("prepare", shown), "12 to read. Set aside: 1 retracted, 2 copy.");
  assert.equal(result("judge", shown), "1 supports, 4 contradict, 7 don't say. 1 sentence written.");
  assert.equal(result("check", shown), "4 quotes stand in their papers, 1 refused.");
  assert.equal(result("query", shown), null);
});

test("a price only where somebody was asked, and a reason wherever something went wrong", () => {
  const paid = step("judge", { sentences: 1 }, { calls: 2, tokens_read: 14000, tokens_written: 900, cost: 0.00185 });
  assert.equal(price(paid), "2 calls, 14,000 tokens read, 900 written, $0.0019");
  assert.equal(price(step("check")), null);
  assert.equal(trouble(paid), null);
  assert.match(trouble({ ...paid, problem: "the form is broken" }) ?? "", /The second worked/);
  assert.match(trouble(step("judge", {}, { problem: "out of time" })) ?? "", /It failed \(out of time\)/);
  assert.match(trouble(step("query", { query: "a" }, { problem: "HTTP 502" })) ?? "", /Our code wrote/);
});

test("the line under the button says what happens right now", () => {
  assert.equal(statusText({ text: "x", steps: [] }, false), "Waking up…");
  assert.equal(statusText(after("limit"), true), "Writing the search query…");
  assert.equal(statusText(after("limit", "query"), true), "Searching for papers…");
  const papers = { kind: "claim", papers: [], retracted: [], incomplete: false } as const;
  const reading = { ...after("limit", "query", "search", "prepare"), papers: { ...papers, papers: [], retracted: [] } };
  assert.equal(statusText(reading, true), "Reading 0 papers…");
});
