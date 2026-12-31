"use client";

import { cn } from "cn";
import { type ReactNode, useEffect, useRef, useState } from "react";

import { ask, type Event, type Shown, wake } from "../lib/api.ts";
import { carriedText } from "../lib/carry.ts";
import { savedAt } from "../lib/examples.ts";
import type { Case, Judged as Verdicts } from "../lib/lab.ts";
import { watch } from "../lib/place.ts";
import { Button } from "../ui/button.tsx";
import { AskBox } from "./AskBox.tsx";
import { Examples } from "./Examples.tsx";
import { Result } from "./Result.tsx";

// The address of an answer to somebody's own question. The question never stands in it.
const ANSWER = "#answer";

type Question = Pick<Shown, "text" | "case">;
type Props = {
  below: ReactNode; // how it works, until somebody has asked something
  // Only for visitors, until then:
  intro?: ReactNode; // what this is
  note?: string; // what a question costs them
  beside?: ReactNode; // what an answer is made of
  // Only for the lab:
  children?: ReactNode; // its switches
  before?: (question: Question) => Promise<unknown>; // sets them on the server, right before a question
  after?: (shown: Shown) => Promise<Verdicts | undefined>; // what the evals say
  cases?: Case[]; // questions whose answers are saved
  hint?: (free: boolean) => string; // what a question will cost
};

/** Ask a question, watch the steps, read the answer. The visitor's page and the lab both show it. */
export function Engine({ below, intro, note, beside, children, before, after, cases, hint }: Props) {
  const [text, setText] = useState("");
  const [shown, setShown] = useState<Shown>();
  const [judged, setJudged] = useState<Verdicts>();
  const [running, setRunning] = useState(false);
  const [turn, setTurn] = useState(0); // a new question begins with nothing opened
  const [awake, setAwake] = useState(false);
  const [chosen, setChosen] = useState<string>();
  const box = useRef<HTMLFormElement>(null);
  const work = useRef<AbortController>(undefined); // what "Stop" ends
  const last = useRef<Shown>(undefined); // what came last, for whoever goes back and forward again
  // Two cases can ask the same question. Then the one that was chosen last counts.
  const same = cases?.filter((one) => one.text === text.trim()) ?? [];
  const saved = same.find((one) => one.id === chosen) ?? same[0];

  useEffect(() => {
    const brought = carriedText();
    if (brought) setText(brought);
  }, []);

  useEffect(() => {
    wake().then(
      () => setAwake(true),
      () => undefined, // the visitor learns it when they ask
    );
  }, []);

  useEffect(() => {
    // The address says what is shown: after Back and Forward, and with a link to a saved answer.
    function open(place: string) {
      work.current?.abort(); // whoever goes back doesn't wait any more
      work.current = undefined;
      const found = savedAt(place) ?? (place === ANSWER ? last.current : undefined);
      setRunning(false);
      setShown(found);
      setText(found?.text ?? "");
      setJudged(undefined);
      setTurn((turn) => turn + 1);
    }
    return watch(open);
  }, []);

  async function follow(question: Question, events: (stop: AbortSignal) => AsyncGenerator<Event>) {
    if (work.current) return;
    const stop = new AbortController();
    const asked = performance.now();
    let now: Shown = { ...question, steps: [], asked, since: asked };
    work.current = stop;
    if (location.hash !== ANSWER) history.pushState(null, "", ANSWER); // so that Back leads here
    setText(question.text);
    setChosen(question.case);
    setRunning(true);
    setTurn((turn) => turn + 1);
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
    last.current = now;
    if (work.current !== stop) return; // the visitor has gone somewhere else
    work.current = undefined;
    setRunning(false);
    const verdicts = await after?.(now).catch(() => undefined);
    if (last.current === now && !work.current) setJudged(verdicts);
  }

  function live(question: Question) {
    void follow(question, async function* (stop) {
      await before?.(question).catch(() => undefined); // if the lab is gone, the question says so
      yield* ask(question.text, stop);
    });
  }

  return (
    <>
      {children}
      <div className={cn("grid items-center gap-x-14 gap-y-10", !shown && beside && "lg:grid-cols-[minmax(0,1fr)_25rem]")}>
        <div className="flex flex-col gap-7">
          {!shown && intro}
          <AskBox
            label="A question or a claim"
            quiet={!!shown}
            placeholder="Speaking two languages delays dementia"
            note={shown ? undefined : note}
            text={text}
            busy={running}
            box={box}
            onText={setText}
            onAsk={() => live({ text, case: saved?.id })}
            onStop={() => work.current?.abort()}
          />
          {hint && text.trim() && !running && <p className="text-sm text-muted-foreground">{hint(!!saved)}</p>}
          {cases && (
            <section className="flex flex-col gap-4" aria-label="Examples">
              <h2>Free questions: their answers are saved</h2>
              <ul className="flex flex-wrap gap-2">
                {cases.map((one) => (
                  <li key={one.id}>
                    <Button
                      variant="outline"
                      size="wrap"
                      title={one.why}
                      aria-pressed={one === saved}
                      disabled={running}
                      onClick={() => live({ text: one.text, case: one.id })}
                    >
                      {one.text}
                      {cases.some((other) => other !== one && other.text === one.text) && ` (${one.id})`}
                    </Button>
                  </li>
                ))}
              </ul>
              {saved && <p className="text-sm text-muted-foreground">{saved.why}</p>}
            </section>
          )}
        </div>
        {!shown && beside}
      </div>

      {shown && (
        <Result
          key={turn}
          shown={shown}
          busy={running}
          awake={awake}
          first={cases && "steps"}
          judged={judged}
        />
      )}

      {!cases && (!shown || shown.problem) && <Examples />}
      {!shown && below}
    </>
  );
}
