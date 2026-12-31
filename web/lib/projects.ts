// My projects, as the API gives them (src/evidence_engine/documents/api.py). Every request brings the
// login token along: nothing else says who is asking.

import { API, json, outcome, Trouble } from "./api.ts";
import type { Document } from "./documents.ts";
import { token } from "./login.ts";

export type Project = { id: string; name: string; since: string; changed: string; documents: number };
export type OpenProject = Omit<Project, "documents"> & { documents: Document[] };

type Asked = { method?: string; body?: object; signal?: AbortSignal };

/** `ticket` gives the token. If the API refuses it, a fresh one is tried, once. */
export async function send(path: string, { method = "GET", body, signal }: Asked, ticket: typeof token) {
  const go = async (fresh: boolean) =>
    fetch(`${API}/v1${path}`, {
      method,
      headers: {
        Authorization: `Bearer ${await ticket(fresh)}`,
        ...(body && { "Content-Type": "application/json" }),
      },
      body: body && JSON.stringify(body),
      signal,
    });
  const answer = await go(false);
  return answer.status === 401 ? go(true) : answer;
}

export async function call<T>(path: string, asked: Asked = {}, ticket = token): Promise<T> {
  let status: number;
  let text: string;
  try {
    const answer = await send(path, asked, ticket);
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
