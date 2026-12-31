// Files on their way to the API. They go on travelling while somebody looks at another page of the app,
// so they belong to none of the pages: each that wants to show them watches this list.

import { type Document, upload, wrongWith } from "./documents.ts";
import { Trouble } from "./projects.ts";

export type Upload = {
  readonly key: number;
  readonly project: string;
  readonly file: File;
  readonly sent: number; // how much of it has left, from 0 to 1
  readonly reason?: string; // why it didn't get there, in one word
  readonly document?: Document; // it's there, and this is what the API has made of it
};

const AT_ONCE = 2; // the API takes four, from all people together

export class Uploads {
  #all: readonly Upload[] = [];
  #last = 0;
  readonly #watchers = new Set<() => void>();
  readonly #travelling = new Map<number, AbortController>();
  readonly #send: typeof upload;

  constructor(send = upload) {
    this.#send = send;
  }

  readonly now = () => this.#all;

  readonly watch = (watcher: () => void) => {
    this.#watchers.add(watcher);
    return () => void this.#watchers.delete(watcher);
  };

  add(project: string, files: readonly File[]) {
    this.#set([...this.#all, ...files.map((file) => ({ key: ++this.#last, project, file, sent: 0 }))]);
    this.#go();
  }

  /** Once more, after something that may have passed. */
  again(key: number) {
    this.#change(key, { sent: 0, reason: undefined });
    this.#go();
  }

  /** Out of the list. If it's still on its way, it stops. */
  drop(key: number) {
    this.#travelling.get(key)?.abort();
    this.#ended(key);
    this.#set(this.#all.filter((one) => one.key !== key));
  }

  clear() {
    for (const { key } of this.#all) this.drop(key);
  }

  /** It isn't on its way any more. After a `drop` that has to count at once: whoever logs out leaves the
   *  page in the same moment, and shouldn't be asked whether they really want to. */
  #ended(key: number) {
    this.#travelling.delete(key);
    if (!this.#travelling.size) globalThis.removeEventListener?.("beforeunload", stay);
  }

  #go() {
    for (const one of this.#all) {
      if (this.#travelling.size >= AT_ONCE) return;
      if (!one.reason && !one.document && !this.#travelling.has(one.key)) void this.#travel(one);
    }
  }

  async #travel({ key, project, file }: Upload) {
    const stop = new AbortController();
    this.#travelling.set(key, stop);
    globalThis.addEventListener?.("beforeunload", stay);
    try {
      const reason = await wrongWith(file);
      if (reason) throw new Trouble(reason);
      const document = await this.#send(project, file, (sent) => this.#change(key, { sent }), stop.signal);
      this.#change(key, { document });
    } catch (error) {
      this.#change(key, { reason: error instanceof Trouble ? error.reason : "broken" });
    }
    this.#ended(key);
    this.#go();
  }

  /** Of one that has been dropped, nobody hears any more. */
  #change(key: number, news: Partial<Upload>) {
    this.#set(this.#all.map((one) => (one.key === key ? { ...one, ...news } : one)));
  }

  #set(all: readonly Upload[]) {
    this.#all = all;
    for (const watcher of this.#watchers) watcher();
  }
}

/** Whoever closes the page now is asked whether they mean it. The browser has its own words for that. */
const stay = (event: Event) => event.preventDefault();

export const uploads = new Uploads();
