import assert from "node:assert/strict";
import { test } from "node:test";

import { ask, read, type Event } from "./api.ts";
import { countsText, problemText } from "./texts.ts";

const STREAM =
  'event: papers\ndata: {"kind": "claim", "papers": []}\n\n' +
  ": still here\n\n" +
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
    const [papers, answer, ...rest] = await all(read(pieces(STREAM, size)));
    assert.equal(papers?.name, "papers");
    assert.deepEqual(answer?.data, { label: "Supported", sentences: [{ text: "Größe 5 µm" }] });
    assert.deepEqual(rest, []);
  }
});

test("a stream that ends too early and a dead network are problems, not silence", async (t) => {
  const half = STREAM.slice(0, STREAM.indexOf("event: answer"));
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
