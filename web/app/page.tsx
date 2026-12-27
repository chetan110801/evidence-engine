"use client";

import { type FormEvent, useEffect, useState } from "react";

import { type Answer, ask, type Papers, type Problem, wake } from "../lib/api.ts";
import saved from "../lib/examples.json";
import { problemText } from "../lib/texts.ts";
import { AnswerView } from "../parts/AnswerView.tsx";
import { PaperList } from "../parts/PaperList.tsx";

type Shown = { text: string; papers?: Papers; answer?: Answer; problem?: Problem; by?: string };

// The type check compares the API's real events with what this page expects of them.
const EXAMPLES = saved as (Shown & { papers: Papers; answer: Answer })[];

export default function Page() {
  const [text, setText] = useState("");
  const [shown, setShown] = useState<Shown | null>(null);
  const [busy, setBusy] = useState(false);
  const [awake, setAwake] = useState(false);

  useEffect(() => {
    wake().then(
      () => setAwake(true),
      () => undefined, // the visitor learns it when they ask
    );
  }, []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setShown({ text });
    for await (const { name, data } of ask(text)) {
      setShown((before) => ({ ...before, text, [name]: data }));
      if (name !== "papers") setAwake(true);
    }
    setBusy(false);
  }

  return (
    <main>
      <h1>Evidence Engine</h1>
      <p>What do research papers say about it? You get a short answer and the exact sentence from each paper.</p>

      <form onSubmit={submit}>
        <label htmlFor="text">A question or a claim</label>
        <textarea
          id="text"
          rows={2}
          maxLength={500}
          placeholder="Power posing increases testosterone"
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
        <button disabled={busy}>{busy ? "Asking…" : "Ask"}</button>
      </form>

      <p role="status" className="status">
        {busy && status(shown, awake)}
      </p>

      {shown && (
        <section aria-label="Result">
          <h2>{shown.text}</h2>
          {shown.by && <p className="note">{byText(shown.by)}</p>}
          {shown.problem && <p className="problem">{problemText(shown.problem)}</p>}
          {shown.papers && shown.answer && <AnswerView papers={shown.papers} answer={shown.answer} />}
          {shown.papers && !shown.answer && <PaperList papers={shown.papers} />}
        </section>
      )}

      <section>
        <h2>Examples</h2>
        <ul className="examples">
          {EXAMPLES.map((example) => (
            <li key={example.text}>
              <button className="link" disabled={busy} onClick={() => setShown(example)}>
                {example.text}
              </button>
            </li>
          ))}
        </ul>
      </section>

      <footer>
        <h2>Your question</h2>
        <p>
          We keep the question and the answer for 30 days, without your name or address. OpenRouter and the
          company that runs the language model get the question, OpenAlex gets the search made from it. Please
          don&apos;t type anything personal.
        </p>
        <p>
          Papers: <a href="https://openalex.org">OpenAlex</a>. This is not medical advice.
        </p>
      </footer>
    </main>
  );
}

function status(shown: Shown | null, awake: boolean): string {
  if (shown?.papers) return `Reading ${shown.papers.papers.length} papers…`;
  return awake ? "Searching for papers…" : "Waking up, then searching for papers…";
}

function byText(by: string): string {
  return by === "hand"
    ? "A sample: the papers and quotes are real, the answer was written by a person to build this page."
    : "An answer that we saved.";
}
