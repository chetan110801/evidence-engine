// My projects, as the API gives them (src/evidence_engine/documents/api.py). Every request brings the
// login token along: nothing else says who is asking.

import { API } from "./api.ts";
import { token } from "./login.ts";

export type Project = { id: string; name: string; since: string; changed: string };

/** Something couldn't be done. `reason` is one word, and lib/texts.ts has the sentence for it. */
export class Trouble extends Error {
  readonly reason: string;

  constructor(reason: string) {
    super(reason);
    this.reason = reason;
  }
}

type Asked = { method?: string; body?: object };

/** `ticket` gives the token. If the API refuses it, a fresh one is tried, once. */
export async function call<T>(path: string, { method = "GET", body }: Asked = {}, ticket = token): Promise<T> {
  let answer: Response;
  try {
    const send = async (fresh: boolean) =>
      fetch(`${API}/v1${path}`, {
        method,
        headers: {
          Authorization: `Bearer ${await ticket(fresh)}`,
          ...(body && { "Content-Type": "application/json" }),
        },
        body: body && JSON.stringify(body),
      });
    answer = await send(false);
    if (answer.status === 401) answer = await send(true);
  } catch {
    throw new Trouble("offline");
  }
  if (answer.ok) return (answer.status === 204 ? undefined : await answer.json()) as T;
  if (answer.status === 422) throw new Trouble("unreadable");
  const said = await answer.json().catch(() => ({}));
  throw new Trouble(typeof said.detail === "string" ? said.detail : "broken");
}

export const myProjects = () => call<Project[]>("/projects");
export const oneProject = (id: string) => call<Project>(`/projects/${encodeURIComponent(id)}`);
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
