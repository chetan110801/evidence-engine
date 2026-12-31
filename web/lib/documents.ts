// My documents, as the API gives them (src/evidence_engine/documents/api.py), and how a file gets there.

import { API, json, outcome, Trouble } from "./api.ts";
import { token } from "./login.ts";
import { call } from "./projects.ts";

export type Document = {
  id: string;
  name: string;
  state: "waiting" | "reading" | "ready" | "failed";
  problem: string | null; // why nobody can ask it, in one word
  pages: number;
  pictures: number; // so many of its pages hold no text, only a picture
};

/** A passage as it stands in its document. `marks`: at which letter of its text a page, a heading (of
 *  this level) or a table begins, or that its paragraph has begun in the passage before ("on"). */
export type Piece = {
  place: number;
  page: number | null;
  heading: string;
  text: string;
  marks: [number, "page" | "heading" | "table" | "on", number][];
};

/** Its text, or a part of it. `length`: so many pieces it has in all. */
export type OpenDocument = {
  id: string;
  name: string;
  kind: "pdf" | "word" | "text";
  pages: number;
  length: number;
  pieces: Piece[];
};

const MOST_BYTES = 20_000_000;

/** What a file picker offers. */
export const KINDS = ".pdf,.docx,.txt,.md";

/** What can be known about a file before it travels, in one word. The API decides, but it speaks only
 *  after a file has arrived: nobody should send a film for minutes to hear that we can't read films. */
export async function wrongWith(file: Blob): Promise<string | undefined> {
  if (file.size > MOST_BYTES) return "too_big";
  let start: Uint8Array;
  try {
    start = new Uint8Array(await file.slice(0, 1024).arrayBuffer());
  } catch {
    return "not_here"; // a folder, or a file that has gone since they chose it
  }
  const text = String.fromCharCode(...start);
  const known = text.includes("%PDF-") || /^(PK|\xff\xfe|\xfe\xff)/.test(text); // also a zip, and UTF-16
  return !known && text.includes("\0") ? "wrong_kind" : undefined; // no other text has a zero in it
}

export type Sent = (share: number) => void;

/** `sent` hears how much of it has left, from 0 to 1. */
export async function upload(
  project: string,
  file: File,
  sent: Sent,
  stop: AbortSignal,
  ticket = token,
): Promise<Document> {
  const send = async (fresh: boolean) => post(`/projects/${project}/documents`, file, await ticket(fresh), sent, stop);
  let answer = await send(false);
  if (answer.status === 401) answer = await send(true);
  return outcome<Document>(answer.status, answer.said);
}

/** With XMLHttpRequest, because `fetch` can't say how much of a file has left. */
function post(path: string, file: File, ticket: string, sent: Sent, stop: AbortSignal) {
  return new Promise<{ status: number; said: unknown }>((resolve, reject) => {
    stop.throwIfAborted();
    const way = new XMLHttpRequest();
    way.open("POST", `${API}/v1${path}`);
    way.setRequestHeader("Authorization", `Bearer ${ticket}`);
    way.setRequestHeader("X-File-Name", encodeURIComponent(file.name.toWellFormed())); // a header has plain letters only
    way.upload.onprogress = ({ loaded, total }) => sent(total ? loaded / total : 1);
    way.onload = () => resolve({ status: way.status, said: json(way.responseText) });
    way.onerror = () => reject(new Trouble("offline"));
    way.onabort = () => reject(new Trouble("stopped"));
    stop.addEventListener("abort", () => way.abort());
    way.send(file);
  });
}

export const deleteDocument = (id: string) => call<void>(`/documents/${id}`, { method: "DELETE" });

/** What stands around this place, or everything. */
export const oneDocument = (id: string, at?: number) =>
  call<OpenDocument>(`/documents/${id}${at === undefined ? "" : `?at=${at}`}`);

/** People know their files without the ending. It stays only where two would look the same. */
export function shownNames(names: string[]): string[] {
  const short = names.map((name) => name.replace(/(?<=.)\.(pdf|docx|txt|md)$/i, ""));
  return short.map((name, n) => (short.indexOf(name) === short.lastIndexOf(name) ? name : names[n]!));
}
