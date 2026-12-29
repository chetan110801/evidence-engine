import { cn } from "cn";

import { type Judged as Given, value } from "../lib/lab.ts";
import { card } from "../ui/card.tsx";

/** What the evals say about the answer above: the same judge that runs before every release. */
export function Judged({ judged }: { judged: Given }) {
  const { rules_broken: broken, expected, fails_today: known } = judged;
  return (
    <section className={cn(card({ variant: "quiet" }), "gap-2")} aria-label="What the evals say">
      <h2 className="text-lg">What the evals say</h2>
      {broken.length === 0 ? (
        <p>
          <span className="font-semibold text-good">✓</span> No rule is broken: every sentence has a quote, every quote
          stands in its paper, nothing retracted or copied counts.
        </p>
      ) : (
        broken.map((rule) => (
          <p key={rule} className="text-destructive">
            ✗ {rule}
          </p>
        ))
      )}
      {expected.map(({ field, right, got }) => (
        <p key={field} className={cn(value(right) !== value(got) && "text-destructive")}>
          {value(right) === value(got) ? <span className="font-semibold text-good">✓</span> : "✗"} {field}: {value(got)}
          {value(right) !== value(got) && `. This case expects: ${value(right)}`}
          {value(right) !== value(got) && known[field] && `. We know: ${known[field]}`}
        </p>
      ))}
    </section>
  );
}
