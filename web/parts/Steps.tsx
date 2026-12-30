import { cn } from "cn";
import type { ReactNode } from "react";

import type { Shown } from "../lib/api.ts";
import type { Refused } from "../lib/lab.ts";
import { dollars, outOf, price, result, spent, states, STEPS, trouble } from "../lib/steps.ts";
import { card } from "../ui/card.tsx";
import { TraceIcon, TraceTitle } from "../ui/trace.tsx";
import { Clock } from "./Clock.tsx";

/** The seven steps in short, beside the papers: what happens now, and how long it takes. */
export function Progress({ shown, busy }: { shown: Shown; busy: boolean }) {
  const now = states(shown, busy);
  const seconds = spent(shown, "seconds");
  return (
    <aside className={card()} aria-label="Steps">
      <h2 className="text-lg">{busy ? "What happens right now" : "It ended here"}</h2>
      <ol className="flex flex-col gap-3">
        {STEPS.map(({ name, title, does }) => {
          const state = now[name];
          const step = shown.steps.find((s) => s.name === name);
          return (
            <li
              key={name}
              data-state={state}
              aria-current={state === "running" ? "step" : undefined}
              className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-x-3 gap-y-0.5 data-[state=skipped]:text-muted-foreground data-[state=waiting]:text-muted-foreground"
            >
              <TraceIcon state={state} />
              <span>
                <TraceTitle state={state}>{title}</TraceTitle>
                <span className="sr-only">, {state}</span>
              </span>
              <span className="text-sm text-muted-foreground tabular-nums">
                {state === "running" ? <Clock from={shown.since} /> : step?.seconds.toFixed(1)}
                {(state === "running" || step) && " s"}
              </span>
              {state === "running" && <p className="col-start-2 text-sm text-soft">{does}</p>}
            </li>
          );
        })}
      </ol>
      <p className="border-t pt-3.5 text-sm text-soft tabular-nums">
        {/* First what the visitor has waited, with the way there and an app that had to wake up. Then the work alone */}
        {busy ? <Clock from={shown.asked} /> : seconds.toFixed(1)}
        {busy ? " seconds so far" : ` s of work, ${dollars(spent(shown, "cost"))}`}
      </p>
    </aside>
  );
}

/** The seven steps in full: who did it, what came out, what it cost, and when it happened.
 *  Without a question: what each of them is there for. `refused` is known only in the lab: a visitor
 *  reads how much the check refused and why, not what. */
export function Timeline({ shown, refused }: { shown?: Shown; refused?: Refused[] }) {
  const now = shown && states(shown, false);
  const whole = shown ? spent(shown, "seconds") : 0; // a sample written by hand took no time
  let before = 0;
  return (
    <ol
      id="every-step"
      tabIndex={-1}
      className={cn(card(), "gap-0 px-5 py-1 focus:outline-3 focus:outline-offset-2 focus:outline-primary")}
    >
      {STEPS.map(({ name, title, who, does, fails }, index) => {
        const step = shown?.steps.find((s) => s.name === name);
        const out = shown ? outOf(shown, name) : {};
        const state = now?.[name];
        const why = step && trouble(step);
        const cost = step && price(step);
        const came = shown && result(name, shown);
        const otherwise = state === "failed" ? fails : state === "skipped" ? "Not reached." : does;
        const from = before;
        before += step?.seconds ?? 0;
        return (
          <li
            key={name}
            data-state={state}
            className="grid gap-x-8 gap-y-2 border-b py-4 last:border-b-0 data-[state=skipped]:text-muted-foreground md:grid-cols-[10.5rem_minmax(0,1fr)_14rem]"
          >
            <div className="flex items-start gap-2.5">
              {state && <TraceIcon state={state} className="mt-0.5" />}
              <div className="flex flex-wrap items-baseline gap-x-2.5 md:flex-col">
                <strong>
                  {index + 1}. {title}
                </strong>
                <span className="text-sm text-muted-foreground">{out.by === "code" ? "plain code" : who}</span>
              </div>
            </div>
            <div className="flex flex-col items-start gap-1.5">
              <p>{came ?? otherwise}</p>
              {!shown && <Small>{fails}</Small>}
              {out.query && <code className="rounded-md bg-muted px-2 py-1 text-soft">{out.query}</code>}
              {why && <p className="text-warn">{why}</p>}
              {out.refused?.map((row, n) => (
                <p key={n} className="text-warn">
                  Refused: a {row.what === "row" ? `quote for paper ${row.paper}` : "sentence"}, because {row.why}.
                  {refused?.[n] && <s className="block text-muted-foreground">{refused[n].text}</s>}
                </p>
              ))}
              {cost && <Small>{cost}</Small>}
              {name === "record" && shown?.answer && (
                <Small>
                  Request {shown.answer.request_id}, {shown.answer.model}, release {shown.answer.release}
                </Small>
              )}
              {name === "record" && shown?.problem?.request_id && <Small>Request {shown.problem.request_id}</Small>}
            </div>
            {step && whole > 0 && (
              <div className="grid grid-cols-[minmax(0,1fr)_3rem] items-center gap-3 self-start">
                <span className="relative block h-2 rounded-full bg-track" aria-hidden="true">
                  <span
                    // Our own code is grey: only the others are somebody whom we wait for
                    className={cn("absolute inset-y-0 min-w-0.75 rounded-full", step.calls ? "bg-primary" : "bg-input")}
                    style={{ left: `${(from / whole) * 99}%`, width: `${(step.seconds / whole) * 99}%` }}
                  />
                </span>
                <span className="text-right tabular-nums">{step.seconds.toFixed(1)} s</span>
              </div>
            )}
          </li>
        );
      })}
    </ol>
  );
}

function Small({ children }: { children: ReactNode }) {
  return <p className="text-sm text-muted-foreground">{children}</p>;
}
