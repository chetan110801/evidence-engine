import { useEffect, useState } from "react";

import type { Shown } from "../lib/api.ts";
import type { Refused } from "../lib/lab.ts";
import { dollars, price, result, states, STEPS, trouble } from "../lib/steps.ts";

const FULL_BAR = 10; // seconds. The same for every question, so that two of them can be compared

/** The seven steps: what happens now, what came out, how long it took. `refused` is known only in
 *  the lab: a visitor reads how much the check refused and why, not what. */
export function Steps({ shown, busy, refused }: { shown: Shown | null; busy: boolean; refused?: Refused[] }) {
  const now = states(shown, busy);
  const sum = (of: "seconds" | "cost") => shown?.steps.reduce((all, step) => all + step[of], 0) ?? 0;
  return (
    <section className="steps" aria-label="Steps">
      <h2>{!shown ? "What happens when you ask" : busy ? "What happens now" : "How this answer was made"}</h2>
      {sum("seconds") > 0.05 && (
        <p className="total">
          {sum("seconds").toFixed(1)} seconds, {dollars(sum("cost"))}
        </p>
      )}
      <ol>
        {STEPS.map(({ name, title, does, fails }, index) => {
          const state = now[name];
          const step = shown?.steps.find((s) => s.name === name);
          const came = shown && result(name, shown);
          const why = step && trouble(step);
          const says = state === "failed" ? fails : (came ?? (state === "skipped" ? "Not reached." : does));
          return (
            <li key={name} className={state} aria-current={state === "running" ? "step" : undefined}>
              <details>
                <summary>
                  <span className="mark" aria-hidden="true">
                    {state === "done" ? "✓" : state === "failed" ? "!" : index + 1}
                  </span>
                  <strong>{title}</strong>
                  <span className="hidden">{state}</span>
                  {state === "running" ? <Clock /> : step && <Took seconds={step.seconds} />}
                  <span className={name === "query" && came ? "says code" : "says"}>{says}</span>
                  {why && <span className="trouble">{why}</span>}
                </summary>
                {says !== does && <p>{does}</p>}
                {step && price(step) && <p>{price(step)}</p>}
                {step?.out.refused?.map((row, n) => (
                  <p key={n} className="trouble">
                    Refused: a {row.what === "row" ? `quote for paper ${row.paper}` : "sentence"}, because {row.why}.
                    {refused?.[n] && <s>{refused[n].text}</s>}
                  </p>
                ))}
                {name === "record" && shown?.answer && (
                  <p>
                    {shown.answer.model}, release {shown.answer.release}
                  </p>
                )}
                {state !== "failed" && <p className="note">{fails}</p>}
              </details>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

function Took({ seconds }: { seconds: number }) {
  if (seconds < 0.05) return null; // our own code needs a few thousandths
  return (
    <>
      <span className="time">{seconds.toFixed(1)} s</span>
      <span className="bar">
        <span style={{ width: `${Math.min(100, (seconds / FULL_BAR) * 100)}%` }} />
      </span>
    </>
  );
}

/** Counts while a step is running. */
function Clock() {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const start = performance.now();
    const timer = setInterval(() => setSeconds((performance.now() - start) / 1000), 100);
    return () => clearInterval(timer);
  }, []);
  return <Took seconds={seconds} />;
}
