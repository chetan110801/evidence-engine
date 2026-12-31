import assert from "node:assert/strict";
import { afterEach, test } from "node:test";

import { type Document, shownNames, upload, wrongWith } from "./documents.ts";
import { Trouble } from "./projects.ts";
import { newsText, picturesText, troubleText } from "./texts.ts";
import { Uploads } from "./uploads.ts";

const bytes = (...numbers: number[]) => new Uint8Array(numbers);

test("what we can't read doesn't even leave, and the API decides about the rest", async () => {
  const goes: [string, BlobPart[]][] = [
    ["a text", ["Rent is due on the third."]],
    ["a PDF, although it's full of zeros", ["%PDF-1.7\n", bytes(0, 0, 0)]],
    ["one with something in front of it", ["\n\n junk %PDF-1.4", bytes(0)]],
    ["a Word file, which is a zip", [bytes(0x50, 0x4b, 3, 4, 0, 0)]],
    ["a text of Windows in UTF-16", [bytes(0xff, 0xfe, 0x52, 0, 0x65, 0)]],
    ["a file without anything: the API has the sentence for it", []],
    ["exactly 20 MB", [new Uint8Array(20_000_000).fill(65)]],
  ];
  for (const [what, parts] of goes) assert.equal(await wrongWith(new Blob(parts)), undefined, what);

  const stays: [string, Blob][] = [
    ["wrong_kind", new Blob([bytes(0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0)])], // a picture
    ["wrong_kind", new Blob([bytes(0xd0, 0xcf, 0x11, 0xe0, 0, 0)])], // a Word file from before 2007
    ["too_big", new Blob([new Uint8Array(20_000_001).fill(65)])],
  ];
  for (const [reason, file] of stays) assert.equal(await wrongWith(file), reason);

  const folder = { size: 4096, slice: () => ({ arrayBuffer: () => Promise.reject(new Error("a folder")) }) };
  assert.equal(await wrongWith(folder as unknown as Blob), "not_here");
});

test("a name is shown without its ending, unless two would look the same", () => {
  assert.deepEqual(shownNames(["The Enchiridion.pdf", "notes.txt", "Notes.DOCX", "v1.2 final.docx", "README", ".md"]), [
    "The Enchiridion",
    "notes",
    "Notes",
    "v1.2 final",
    "README",
    ".md",
  ]);
  assert.deepEqual(shownNames(["lease.pdf", "lease.docx", "other.pdf"]), ["lease.pdf", "lease.docx", "other"]);
  assert.deepEqual(shownNames([]), []);
});

// ---------------------------------------------------------------- one file, with a browser's own tool
type Reply = { status: number; body?: string } | "down" | "never";
let asked: Way[] = [];
let replies: Reply[] = [];

class Way {
  headers: Record<string, string> = {};
  upload: { onprogress?: (event: { loaded: number; total: number }) => void } = {};
  onload?: () => void;
  onerror?: () => void;
  onabort?: () => void;
  status = 0;
  responseText = "";
  address = "";
  sent?: File;
  open(_: string, address: string) {
    this.address = address;
  }
  setRequestHeader(name: string, value: string) {
    assert.match(value, /^[\x20-\x7e]*$/); // a browser refuses anything else
    this.headers[name] = value;
  }
  send(file: File) {
    asked.push(this);
    this.sent = file;
    this.upload.onprogress?.({ loaded: 5, total: 10 });
    const reply = replies.shift() ?? "down";
    if (reply === "never") return;
    if (reply === "down") return this.onerror?.();
    this.status = reply.status;
    this.responseText = reply.body ?? "";
    this.onload?.();
  }
  abort() {
    this.onabort?.();
  }
}
Object.assign(globalThis, { XMLHttpRequest: Way });
afterEach(() => {
  asked = [];
  replies = [];
});

const ticket = async (fresh?: boolean) => (fresh ? "fresh" : "old");
const never = new AbortController().signal;
const lease = new File(["The rent"], "Mietvertrag für „Ada“ 🏠.pdf");

test("a file goes with its name and a token, and says how much of it has left", async () => {
  replies = [{ status: 401, body: '{"detail": "log_in"}' }, { status: 201, body: '{"id": "7"}' }];
  const shares: number[] = [];
  const made = await upload("1", lease, (share) => shares.push(share), never, ticket);
  assert.equal(made.id, "7");
  assert.deepEqual(asked.map(({ headers }) => headers.Authorization), ["Bearer old", "Bearer fresh"]);
  assert.match(asked[0]!.address, /\/v1\/projects\/1\/documents$/);
  assert.equal(decodeURIComponent(asked[1]!.headers["X-File-Name"]!), lease.name);
  assert.equal(asked[1]!.sent, lease);
  assert.deepEqual(shares, [0.5, 0.5]);
});

test("whatever goes wrong on the way becomes one word", async () => {
  const cases: [Reply, string][] = [
    [{ status: 409, body: '{"detail": "already_there"}' }, "already_there"],
    [{ status: 422, body: '{"detail": "no_text"}' }, "no_text"],
    [{ status: 422, body: "unreadable" }, "unreadable"],
    [{ status: 502, body: "<html>a page of somebody else</html>" }, "broken"],
    ["down", "offline"],
  ];
  for (const [reply, reason] of cases) {
    replies = [reply];
    await assert.rejects(upload("1", lease, () => {}, never, ticket), { reason });
  }
  // Half of an emoji: it can stand in a name on Windows, and no address can hold it.
  replies = [{ status: 201, body: "{}" }];
  await upload("1", new File([], "\ud83c.pdf"), () => {}, never, ticket);
  assert.equal(asked.at(-1)!.headers["X-File-Name"], "%EF%BF%BD.pdf");
});

test("who stops a file before it has left sends nothing", async () => {
  const stop = new AbortController();
  replies = ["never", "never"];
  const going = upload("1", lease, () => {}, stop.signal, ticket);
  await new Promise(setImmediate);
  stop.abort();
  await assert.rejects(going, { reason: "stopped" });
  await assert.rejects(upload("1", lease, () => {}, stop.signal, ticket));
  assert.equal(asked.length, 1);
});

// ---------------------------------------------------------------- all of them
/** The API, but each file waits until the test lets it arrive. */
function line() {
  const going = new Map<string, { arrive: () => void; fail: (reason: string) => void; sent: (share: number) => void }>();
  const all = new Uploads((_, file, sent, stop) => {
    return new Promise<Document>((resolve, reject) => {
      const over = () => going.delete(file.name);
      going.set(file.name, {
        sent,
        arrive: () => (over(), resolve({ id: `of ${file.name}` } as Document)),
        fail: (reason) => (over(), reject(new Trouble(reason))),
      });
      stop.addEventListener("abort", () => going.get(file.name)?.fail("stopped"));
    });
  });
  const add = (...names: string[]) => all.add("1", names.map((name) => new File(["x"], name)));
  const state = () =>
    all.now().map(({ file, sent, reason, document }) => `${file.name} ${reason ?? document?.id ?? sent}`);
  return { all, add, going, state };
}
const soon = () => new Promise((resolve) => setTimeout(resolve, 5));

test("two files travel at a time, and the next one goes when one has arrived", async () => {
  const { all, add, going, state } = line();
  let told = 0;
  const stop = all.watch(() => (told += 1));
  add("a", "b", "c", "d");
  await soon();
  assert.deepEqual([...going.keys()], ["a", "b"]);
  going.get("a")!.sent(0.4);
  assert.deepEqual(state(), ["a 0.4", "b 0", "c 0", "d 0"]);
  going.get("b")!.arrive();
  await soon();
  assert.deepEqual([...going.keys()], ["a", "c"]);
  assert.deepEqual(state(), ["a 0.4", "b of b", "c 0", "d 0"]);
  assert.ok(told >= 3);
  stop();
  const before = told;
  add("e");
  assert.equal(told, before);
});

test("one that failed waits for a word, and doesn't stop the others", async () => {
  const { all, add, going, state } = line();
  add("a", "b", "c");
  all.add("1", [new File([bytes(0, 1, 2)], "film.mp4")]);
  await soon();
  going.get("a")!.fail("offline");
  going.get("b")!.arrive();
  await soon();
  assert.deepEqual(state(), ["a offline", "b of b", "c 0", "film.mp4 wrong_kind"]);
  all.again(all.now()[0]!.key);
  await soon();
  going.get("a")!.arrive();
  going.get("c")!.arrive();
  await soon();
  assert.deepEqual(state(), ["a of a", "b of b", "c of c", "film.mp4 wrong_kind"]);
});

test("whoever stops one makes room for the next, and never hears of it again", async () => {
  const { all, add, going, state } = line();
  add("a", "b", "c", "d");
  await soon();
  const late = going.get("a")!;
  all.drop(all.now()[0]!.key);
  late.sent(0.9);
  await soon();
  assert.deepEqual(state(), ["b 0", "c 0", "d 0"]);
  assert.deepEqual([...going.keys()], ["b", "c"]);
  all.clear(); // somebody has logged out
  await soon();
  assert.deepEqual([state(), [...going.keys()]], [[], []]);
});

test("the browser asks before the page closes, as long as a file is on its way", async () => {
  const listening = new Set<unknown>();
  Object.assign(globalThis, {
    addEventListener: (_: string, listener: unknown) => listening.add(listener),
    removeEventListener: (_: string, listener: unknown) => listening.delete(listener),
  });
  const { all, add, going } = line();
  add("a", "b", "c");
  await soon();
  assert.equal(listening.size, 1);
  let asks = false;
  ([...listening][0] as (event: object) => void)({ preventDefault: () => (asks = true) });
  assert.ok(asks);
  for (const name of ["a", "b", "c"]) {
    going.get(name)!.arrive();
    assert.equal(listening.size, 1);
    await soon();
  }
  assert.equal(listening.size, 0);

  add("d", "e", "f");
  await soon();
  all.clear(); // somebody has logged out, and leaves the page before anything else can happen
  assert.equal(listening.size, 0);
});

test("what the page says about them", () => {
  assert.equal(newsText({ "on the way": 2, "being read": 0, ready: 1 }), "Documents: 2 on the way, 1 ready");
  assert.equal(newsText({ ready: 0 }), "");
  assert.equal(picturesText(1, 9), "1 of its 9 pages is a picture, which we can't read.");
  assert.equal(picturesText(3, 40), "3 of its 40 pages are pictures, which we can't read.");
  // Each reason has a sentence of its own.
  const reasons = "too_big wrong_kind not_here already_there too_many_documents no_room confirm_first no_text locked damaged too_many_pages too_hard lost our_mistake broken";
  const said = reasons.split(" ").map(troubleText);
  assert.equal(new Set(said).size, said.length);
});
