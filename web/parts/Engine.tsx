"use client";

import { type FormEvent, type ReactNode, useEffect, useState } from "react";

import { ask, type Event, type Shown, wake } from "../lib/api.ts";
import { type Example, EXAMPLES, play } from "../lib/examples.ts";
import type { Case, Judged as Verdicts } from "../lib/lab.ts";
import { problemText, savedText, statusText } from "../lib/texts.ts";
import { AnswerView } from "./AnswerView.tsx";
import { Judged } from "./Judged.tsx";
import { PaperList } from "./PaperList.tsx";
import { Steps } from "./Steps.tsx";

type Props = {
  // All five are only for the lab.
  children?: ReactNode; // its switches
  before?: (shown: Shown) => Promise<unknown>; // sets them on the server, right before a question
  after?: (shown: Shown) => Promise<Verdicts | undefined>; // what the evals say
  cases?: Case[]; // questions whose answers are saved
  hint?: (free: boolean) => string; // what a question will cost
};

/** Ask a question, watch the steps, read the answer. The visitor's page and the lab both show it. */
export function Engine({ children, before, after, cases, hint }: Props) {
  const [text, setText] = useState("");
  const [shown, setShown] = useState<Shown | null>(null);
  const [judged, setJudged] = useState<Verdicts>();
  const [busy, setBusy] = useState(false);
  const [awake, setAwake] = useState(false);
  const [chosen, setChosen] = useState<string>();
  // Two cases can ask the same question. Then the one that was chosen last counts.
  const same = cases?.filter((one) => one.text === text.trim()) ?? [];
  const saved = same.find((one) => one.id === chosen) ?? same[0];

  useEffect(() => {
    wake().then(
      () => setAwake(true),
      () => undefined, // the visitor learns it when they ask
    );
  }, []);

  async function follow(events: AsyncGenerator<Event>, start: Shown) {
    if (busy) return;
    let now = start;
    setBusy(true);
    setJudged(undefined);
    setShown(now);
    for await (const { name, data } of events) {
      now = name === "step" ? { ...now, steps: [...now.steps, data] } : { ...now, [name]: data };
      setShown(now);
    }
    setBusy(false);
    setJudged(await after?.(now).catch(() => undefined));
  }

  async function* prepared(start: Shown) {
    await before?.(start).catch(() => undefined); // if the lab is gone, the question says so
    yield* ask(start.text);
  }

  function live(question: string, id?: string) {
    const start = { text: question, steps: [], case: id };
    setText(question);
    setChosen(id);
    void follow(prepared(start), start);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    live(text, saved?.id);
  }

  function example(one: Example) {
    void follow(play(one), { text: one.text, steps: [], by: one.by });
  }

  return (
    <div className={shown ? "engine" : "engine idle"}>
      <div>
        {children}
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
          {hint && text.trim() && <span className="note"> {hint(!!saved)}</span>}
        </form>

        <p role="status" className="status">
          {busy && statusText(shown, awake)}
        </p>

        {shown && (
          <section aria-label="Result">
            <h2 className="asked">{shown.text}</h2>
            {shown.by && <p className="note">{savedText(shown.by)}</p>}
            {shown.problem && <p className="problem">{problemText(shown.problem)}</p>}
            {shown.papers && shown.answer && <AnswerView papers={shown.papers} answer={shown.answer} />}
            {shown.papers && !shown.answer && <PaperList papers={shown.papers} />}
          </section>
        )}
        {judged && <Judged judged={judged} />}
      </div>

      <Steps shown={shown} busy={busy} refused={judged?.dropped} />

      <section className="others" aria-label="Examples">
        <h2>{cases ? "Free questions: their answers are saved" : "Watch one of these"}</h2>
        <ul className="examples">
          {cases?.map((one) => (
            <li key={one.id}>
              <button className="link" disabled={busy} onClick={() => live(one.text, one.id)}>
                {one.text}
              </button>
              <span className="note">{one.why}</span>
            </li>
          )) ??
            EXAMPLES.map((one) => (
              <li key={one.text}>
                <button className="link" disabled={busy} onClick={() => example(one)}>
                  {one.text}
                </button>
                <span className="note">{one.answer.label ?? "A question: it gets no label"}</span>
              </li>
            ))}
        </ul>
      </section>
    </div>
  );
}
