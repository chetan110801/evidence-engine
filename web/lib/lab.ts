// The lab's own addresses (evals/lab.py). They answer only on a laptop where the lab is running.

import { API, type Shown } from "./api.ts";

export type Break = { name: string; title: string; expect: string };
export type Case = { id: string; text: string; why: string };
export type Lab = { breaks: Break[]; cases: Case[] };
export type Verdict = { counts: boolean; sentence: string | null; why: string | null };

export type Refused = { what: string; text: string; why: string };
/** What the evals say about one answer, and what the check refused, word for word. */
export type Judged = {
  rules_broken: string[];
  expected: { field: string; right: unknown; got: unknown }[];
  /** Fields that come out wrong because of a mistake that we know, and why. */
  fails_today: Record<string, string>;
  dropped: Refused[];
};

/** A case after its run. Its other fields are those of the record. */
export type Ran = {
  case: string;
  text: string;
  passed: boolean;
  /** It fails, but only because of a mistake that we know. */
  known: boolean;
  fails_today: Record<string, string>;
  rules_broken: string[];
  expected: Record<string, unknown>;
  [field: string]: unknown;
};

async function call<T>(path: string, body?: object): Promise<T> {
  const response = await fetch(`${API}/v1/lab${path}`, {
    method: body ? "POST" : "GET",
    headers: body && { "Content-Type": "application/json" },
    body: body && JSON.stringify(body),
  });
  if (!response.ok) throw new Error(`the lab answers with ${response.status}`);
  return response.json();
}

export const openLab = () => call<Lab>("");
export const set = (broken: string, asked: { case?: string }) => call("/switch", { broken, case: asked.case });
export const tryCheck = (abstract: string, quote: string) => call<Verdict>("/check", { abstract, quote });
export const runCases = () => call<{ cases: Ran[]; scores: Record<string, unknown> }>("/cases", {});

/** A visitor's page never gets this. */
export async function judge(shown: Shown): Promise<Judged | undefined> {
  const id = shown.answer?.request_id ?? shown.problem?.request_id;
  return id ? call<Judged>(`/records/${id}`) : undefined;
}

/** A value of a record as a person reads it. */
export function value(given: unknown): string {
  if (given === null || (Array.isArray(given) && given.length === 0)) return "none";
  return Array.isArray(given) ? `${given.length}` : String(given);
}
