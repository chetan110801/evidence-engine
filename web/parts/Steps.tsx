import type { Shown } from "../lib/api.ts";
import type { Refused } from "../lib/lab.ts";
import { dollars, outOf, price, result, spent, states, STEPS, trouble } from "../lib/steps.ts";
import { Clock } from "./Clock.tsx";

/** The seven steps in short, beside the papers: what happens now, and how long it takes. */
export function Progress({ shown, busy }: { shown: Shown; busy: boolean }) {
  const now = states(shown, busy);
  const seconds = spent(shown, "seconds");
  return (
    <aside className="side" aria-label="Steps">
      <h2>{busy ? "What happens right now" : "It ended here"}</h2>
      <ol className="progress">
        {STEPS.map(({ name, title, does }) => {
          const state = now[name];
          const step = shown.steps.find((s) => s.name === name);
          return (
            <li key={name} className={state} aria-current={state === "running" ? "step" : undefined}>
              <span className={`dot ${state}`} aria-hidden="true" />
              <span>
                {title}
                <span className="hidden">, {state}</span>
              </span>
              <span className="small time">
                {state === "running" ? <Clock shown={shown} /> : step?.seconds.toFixed(1)}
                {(state === "running" || step) && " s"}
              </span>
              {state === "running" && <p className="small">{does}</p>}
            </li>
          );
        })}
      </ol>
      <p className="foot small time">
        {busy ? <Clock shown={shown} plus={seconds} /> : seconds.toFixed(1)} seconds
        {busy ? " so far" : `, ${dollars(spent(shown, "cost"))}`}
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
    <ol className="timeline" id="every-step" tabIndex={-1}>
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
          <li key={name} className={state}>
            <div>
              <strong>
                {index + 1}. {title}
              </strong>
              <span className="small quiet">{out.by === "code" ? "plain code" : who}</span>
            </div>
            <div>
              <p>{came ?? otherwise}</p>
              {!shown && <p className="small quiet">{fails}</p>}
              {out.query && <code>{out.query}</code>}
              {why && <p className="trouble">{why}</p>}
              {out.refused?.map((row, n) => (
                <p key={n} className="trouble">
                  Refused: a {row.what === "row" ? `quote for paper ${row.paper}` : "sentence"}, because {row.why}.
                  {refused?.[n] && <s>{refused[n].text}</s>}
                </p>
              ))}
              {cost && <p className="small quiet">{cost}</p>}
              {name === "record" && shown?.answer && (
                <p className="small quiet">
                  Request {shown.answer.request_id}, {shown.answer.model}, release {shown.answer.release}
                </p>
              )}
              {name === "record" && shown?.problem?.request_id && (
                <p className="small quiet">Request {shown.problem.request_id}</p>
              )}
            </div>
            {step && whole > 0 && (
              <div className="when">
                <span className="bar" aria-hidden="true">
                  <span
                    className={step.calls ? undefined : "own"}
                    style={{ left: `${(from / whole) * 99}%`, width: `${(step.seconds / whole) * 99}%` }}
                  />
                </span>
                <span className="time">{step.seconds.toFixed(1)} s</span>
              </div>
            )}
          </li>
        );
      })}
    </ol>
  );
}
