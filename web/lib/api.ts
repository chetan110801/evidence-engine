// The API as the page sees it. The fields are those of src/evidence_engine/records.py.

export type Kind = "claim" | "question";
export type Stance = "supports" | "contradicts" | "answers";

/** What came out of a step. Each step has a few of these, and one that failed has none. */
export type Out = {
  characters?: number;
  query?: string;
  by?: string;
  found?: number;
  best?: number;
  kept?: number;
  retracted?: number;
  left_out?: Record<string, number | undefined>;
  supports?: number;
  contradicts?: number;
  answers?: number;
  doesnt_say?: number;
  sentences?: number;
  quotes?: number;
  refused?: { what: string; why: string; paper: number | null }[];
};

export type Step = {
  name: string;
  seconds: number;
  calls: number;
  tokens_read: number;
  tokens_written: number;
  cost: number;
  problem: string | null;
  out: Out;
};

export type Paper = {
  title: string;
  year: number | null;
  journal: string | null;
  type: string;
  link: string;
};

export type Papers = {
  kind: Kind;
  papers: (Paper & { n: number })[];
  retracted: Paper[];
  incomplete: boolean;
};

export type Answer = {
  request_id: string;
  label: string | null;
  supports: number;
  contradicts: number;
  judgements: { paper: number; stance: Stance; quote: string }[];
  sentences: { text: string; papers: number[] }[];
  release: string;
  model: string;
};

export type Problem = { reason: string; until: string | null; request_id?: string };

export type Event =
  | { name: "step"; data: Step }
  | { name: "papers"; data: Papers }
  | { name: "answer"; data: Answer }
  | { name: "problem"; data: Problem };

/** Everything the page knows about one question: what the events have brought so far. Whatever ends
 *  without an answer and without a problem was stopped by the visitor. */
export type Shown = {
  text: string;
  steps: Step[];
  asked: number; // when the visitor pressed, on the clock of the browser
  since: number; // when the step began that is running now, on the same clock
  papers?: Papers;
  answer?: Answer;
  problem?: Problem;
  by?: string; // only for an example: who wrote its answer
  case?: string; // only in the lab: the case whose saved answers are used
};

/** Why somebody says that an answer is wrong. */
export type Doubt = "quote_doesnt_fit" | "wrong_side" | "says_more" | "papers_missing" | "something_else";

export const API = process.env.NEXT_PUBLIC_API ?? "http://localhost:8000";

/** Wake the API while the visitor is still typing. Resolves when it's awake. */
export async function wake(): Promise<void> {
  await fetch(`${API}/health`);
}

/** Say that an answer is wrong. Resolves with false if that didn't arrive, or was too often. */
export async function report(answer: string, reason: Doubt): Promise<boolean> {
  try {
    const response = await fetch(`${API}/v1/wrong`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ request_id: answer, reason }),
    });
    return response.ok;
  } catch {
    return false;
  }
}

/** Ask, and get the events as they arrive. Ends with an answer or a problem, or without a word when
 *  the visitor stops it. Then the connection closes, and that tells the API to stop its work, too.
 *  After an answer the API keeps it open for a moment longer, to send its trace. Nobody waits. */
export async function* ask(text: string, stop: AbortSignal): AsyncGenerator<Event> {
  try {
    // Not EventSource: that can only GET, and a question doesn't belong in an address.
    const response = await fetch(`${API}/v1/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
      signal: stop,
    });
    if (response.ok && response.body) {
      for await (const event of read(response.body)) {
        if (stop.aborted) return; // several events can arrive at once
        yield event;
        if (event.name === "answer" || event.name === "problem") return;
      }
    }
    yield { name: "problem", data: { reason: "broken", until: null } }; // it ended without a word
  } catch {
    if (!stop.aborted) yield { name: "problem", data: { reason: "offline", until: null } };
  }
}

/** Server-Sent Events: lines `event: NAME` and `data: JSON`, and an empty line after each event.
 *  The network cuts the text anywhere, so an event is read only once its empty line is there. */
export async function* read(body: ReadableStream<Uint8Array>): AsyncGenerator<Event> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let text = "";
  for (;;) {
    const { done, value } = await reader.read();
    text += decoder.decode(value, { stream: !done });
    const parts = text.split("\n\n");
    text = parts.pop() ?? "";
    for (const part of parts) {
      const lines = part.split("\n");
      const field = (name: string) =>
        lines.find((line) => line.startsWith(`${name}: `))?.slice(name.length + 2);
      const name = field("event");
      const data = field("data");
      if (name && data) yield { name, data: JSON.parse(data) } as Event;
    }
    if (done) return;
  }
}
