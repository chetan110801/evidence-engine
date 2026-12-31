import assert from "node:assert/strict";
import { test } from "node:test";

import { Trouble } from "./api.ts";
import { reasonOf } from "./login.ts";
import { call, next } from "./projects.ts";
import { troubleText } from "./texts.ts";

type Reply = { status: number; body?: unknown };

/** The API gives these replies in order. Returns what it was asked. */
function api(...replies: (Reply | "down")[]) {
  const asked: { url: string; init: RequestInit }[] = [];
  globalThis.fetch = (async (url: string, init: RequestInit) => {
    asked.push({ url, init });
    const reply = replies.shift();
    if (!reply || reply === "down") throw new TypeError("Failed to fetch");
    return new Response(reply.status === 204 ? null : JSON.stringify(reply.body), { status: reply.status });
  }) as typeof fetch;
  return asked;
}

const ticket = async (fresh?: boolean) => (fresh ? "fresh" : "old");
const auth = ({ init }: { init: RequestInit }) => (init.headers as Record<string, string>).Authorization;

test("every request brings the token, and a refused one is tried once more with a fresh one", async () => {
  let asked = api({ status: 200, body: [] });
  assert.deepEqual(await call("/projects", {}, ticket), []);
  assert.equal(auth(asked[0]!), "Bearer old");
  assert.ok(!asked[0]!.url.includes("old")); // an address ends up in logs, and a token mustn't

  asked = api({ status: 401 }, { status: 201, body: { id: "1" } });
  assert.deepEqual(await call("/projects", { method: "POST", body: { name: "x" } }, ticket), { id: "1" });
  assert.deepEqual(asked.map(auth), ["Bearer old", "Bearer fresh"]);
  assert.equal(asked[1]!.init.body, '{"name":"x"}');

  asked = api({ status: 401, body: { detail: "log_in" } }, { status: 401, body: { detail: "log_in" } });
  await assert.rejects(call("/projects", {}, ticket), { reason: "log_in" });
  assert.equal(asked.length, 2); // and then it's over
});

test("whatever goes wrong becomes one word, and each word a sentence", async () => {
  const cases: [Reply | "down", string][] = [
    [{ status: 409, body: { detail: "too_many_projects" } }, "too_many_projects"],
    [{ status: 404, body: { detail: "not_there" } }, "not_there"],
    [{ status: 503, body: { detail: "projects_down" } }, "projects_down"],
    [{ status: 422, body: "unreadable" }, "unreadable"],
    [{ status: 502, body: "a page of somebody else" }, "broken"],
    ["down", "offline"],
  ];
  const said = new Set<string>();
  for (const [reply, reason] of cases) {
    api(reply);
    await assert.rejects(call("/projects", {}, ticket), (error) => error instanceof Trouble && error.reason === reason);
    said.add(troubleText(reason));
  }
  assert.equal(said.size, cases.length);
  api({ status: 204 });
  assert.equal(await call("/projects/1", { method: "DELETE" }, ticket), undefined);
});

test("Firebase's own words become ours", () => {
  const error = (code?: string) => Object.assign(new Error("Firebase: a long text"), code && { code });
  assert.equal(reasonOf(error("auth/invalid-credential")), "invalid-credential");
  assert.equal(reasonOf(error()), "offline");
  assert.equal(reasonOf("?"), "offline");
  // Nobody learns whether an address has an account here.
  const wrong = ["invalid-credential", "user-not-found", "wrong-password"].map(troubleText);
  assert.equal(new Set(wrong).size, 1);
  assert.equal(troubleText("popup-closed-by-user"), ""); // they know it themselves
  assert.match(troubleText("something-new"), /on our side/);
});

test("after the login, only a page of ours can follow", () => {
  const us = "https://ours.example";
  const goes = (next_: string) => next(`?next=${encodeURIComponent(next_)}`, us);
  assert.equal(goes("/project/?id=1"), "/project/?id=1");
  assert.equal(next("", us), "/home/");
  for (const bad of ["https://evil.example", "//evil.example", "/\\evil.example", "javascript:alert(1)", "home", "///", ""]) {
    assert.equal(goes(bad), "/home/", bad);
  }
});
