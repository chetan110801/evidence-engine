"use client";

import { type ReactNode, useEffect, useRef, useState } from "react";

import { ask, type Event, type Shown, wake } from "../lib/api.ts";
import { EXAMPLES, play } from "../lib/examples.ts";
import type { Case, Judged as Verdicts } from "../lib/lab.ts";
import { AskBox } from "./AskBox.tsx";
import { Result } from "./Result.tsx";
import { Timeline } from "./Steps.tsx";

type Question = Pick<Shown, "text" | "by" | "case">;
type Props = {
  intro?: ReactNode; // what this is, until somebody has asked something
  // All the others are only for the lab.
  children?: ReactNode; // its switches
  before?: (question: Question) => Promise<unknown>; // sets them on the server, right before a question
  after?: (shown: Shown) => Promise<Verdicts | undefined>; // what the evals say
  cases?: Case[]; // questions whose answers are saved
  hint?: (free: boolean) => string; // what a question will cost
};

/** Ask a question, watch the steps, read the answer. The visitor's page and the lab both show it. */
export function Engine({ intro, children, before, after, cases, hint }: Props) {
  const [text, setText] = useState("");
  const [shown, setShown] = useState<Shown>();
  const [judged, setJudged] = useState<Verdicts>();
  const [running, setRunning] = useState<AbortController>(); // what "Stop" ends
  const [turn, setTurn] = useState(0); // a new question begins with nothing opened
  const [awake, setAwake] = useState(false);
  const [chosen, setChosen] = useState<string>();
  const box = useRef<HTMLFormElement>(null);
  // Two cases can ask the same question. Then the one that was chosen last counts.
  const same = cases?.filter((one) => one.text === text.trim()) ?? [];
  const saved = same.find((one) => one.id === chosen) ?? same[0];

  useEffect(() => {
    wake().then(
      () => setAwake(true),
      () => undefined, // the visitor learns it when they ask
    );
  }, []);

  async function follow(question: Question, events: (stop: AbortSignal) => AsyncGenerator<Event>) {
    if (running) return;
    const stop = new AbortController();
    let now: Shown = { ...question, steps: [], since: performance.now() };
    setText(question.text);
    setChosen(question.case);
    setRunning(stop);
    setTurn(turn + 1);
    setJudged(undefined);
    setShown(now);
    box.current?.scrollIntoView({ block: "nearest" }); // whoever pressed something far below it
    for await (const { name, data } of events(stop.signal)) {
      now =
        name === "step"
          ? { ...now, steps: [...now.steps, data], since: performance.now() }
          : { ...now, [name]: data };
      setShown(now);
    }
    setRunning(undefined);
    setJudged(await after?.(now).catch(() => undefined));
  }

  function live(question: Question) {
    void follow(question, async function* (stop) {
      await before?.(question).catch(() => undefined); // if the lab is gone, the question says so
      yield* ask(question.text, stop);
    });
  }

  return (
    <>
      {!shown && intro}
      {children}
      <div className="part">
        <AskBox
          text={text}
          busy={!!running}
          small={!!shown}
          box={box}
          onText={setText}
          onAsk={() => live({ text, case: saved?.id })}
          onStop={() => running?.abort()}
        />
        {hint && text.trim() && !running && <p className="small quiet">{hint(!!saved)}</p>}
        {cases && (
          <section className="part" aria-label="Examples">
            <h2>Free questions: their answers are saved</h2>
            <ul className="chips">
              {cases.map((one) => (
                <li key={one.id}>
                  <button
                    className="button"
                    title={one.why}
                    aria-pressed={one === saved}
                    disabled={!!running}
                    onClick={() => live({ text: one.text, case: one.id })}
                  >
                    {one.text}
                    {cases.some((other) => other !== one && other.text === one.text) && ` (${one.id})`}
                  </button>
                </li>
              ))}
            </ul>
            {saved && <p className="small quiet">{saved.why}</p>}
          </section>
        )}
      </div>

      {shown && (
        <Result
          key={turn}
          shown={shown}
          busy={!!running}
          awake={awake}
          first={cases && "steps"}
          judged={judged}
        />
      )}

      {!cases && (!shown || shown.problem) && (
        <section className="part" aria-label="Examples">
          <h2>Already answered</h2>
          <ul className="examples">
            {EXAMPLES.map((one) => (
              <li key={one.text}>
                <button
                  className="link"
                  disabled={!!running}
                  onClick={() => follow({ text: one.text, by: one.by }, (stop) => play(one, stop))}
                >
                  {one.text}
                </button>
                <span className="small quiet">{one.answer.label ?? "A question: it gets no label"}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {!shown && (
        <section className="part">
          <h2>What happens when you ask</h2>
          <Timeline />
        </section>
      )}
    </>
  );
}
