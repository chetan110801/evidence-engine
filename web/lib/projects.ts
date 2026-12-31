// My projects, as the API gives them (src/evidence_engine/documents/api.py). Every request brings the
// login token along: nothing else says who is asking.

import { API } from "./api.ts";
import type { Document } from "./documents.ts";
import { token } from "./login.ts";

export type Project = { id: string; name: string; since: string; changed: string; documents: number };
export type OpenProject = Omit<Project, "documents"> & { documents: Document[] };

/** Something couldn't be done. `reason` is one word, and lib/texts.ts has the sentence for it. */
export class Trouble extends Error {
  readonly reason: string;

  constructor(reason: string) {
    super(reason);
    this.reason = reason;
  }
}

type Asked = { method?: string; body?: object };

/** Undefined if it's something else, for example a page of a server in between. */
export function json(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return undefined;
  }
}

/** What the API has said: what it was asked for, or why not. */
export function outcome<T>(status: number, said: unknown): T {
  if (status >= 200 && status < 300) return said as T;
  const { detail } = (said ?? {}) as { detail?: unknown };
  throw new Trouble(typeof detail === "string" ? detail : status === 422 ? "unreadable" : "broken");
}

/** `ticket` gives the token. If the API refuses it, a fresh one is tried, once. */
export async function call<T>(path: string, { method = "GET", body }: Asked = {}, ticket = token): Promise<T> {
  const send = async (fresh: boolean) =>
    fetch(`${API}/v1${path}`, {
      method,
      headers: {
        Authorization: `Bearer ${await ticket(fresh)}`,
        ...(body && { "Content-Type": "application/json" }),
      },
      body: body && JSON.stringify(body),
    });
  let status: number;
  let text: string;
  try {
    let answer = await send(false);
    if (answer.status === 401) answer = await send(true);
    status = answer.status;
    text = await answer.text();
  } catch {
    throw new Trouble("offline");
  }
  return outcome<T>(status, json(text));
}

export const myProjects = () => call<Project[]>("/projects");
export const oneProject = (id: string) => call<OpenProject>(`/projects/${encodeURIComponent(id)}`);
export const newProject = (name: string) => call<Project>("/projects", { method: "POST", body: { name } });
export const renameProject = (id: string, name: string) =>
  call<Project>(`/projects/${id}`, { method: "PATCH", body: { name } });
export const deleteProject = (id: string) => call<void>(`/projects/${id}`, { method: "DELETE" });

/** Where somebody wanted to go before they had to log in. Only a page of ours counts: with any other
 *  address, a link of a stranger could lead from our login to a copy of it. */
export function next(search: string, origin: string): string {
  const wanted = new URLSearchParams(search).get("next") ?? "";
  try {
    const place = new URL(wanted, origin);
    if (wanted.startsWith("/") && place.origin === origin) return place.pathname + place.search;
  } catch {
    // no address at all
  }
  return "/home/";
}
