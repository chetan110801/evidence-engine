import { type Judged as Given, value } from "../lib/lab.ts";

/** What the evals say about the answer above: the same judge that runs before every release. */
export function Judged({ judged }: { judged: Given }) {
  const { rules_broken: broken, expected, fails_today: known } = judged;
  return (
    <section className="judged" aria-label="What the evals say">
      <h3>What the evals say</h3>
      {broken.length === 0 ? (
        <p>
          ✓ No rule is broken: every sentence has a quote, every quote stands in its paper, nothing retracted or
          copied counts.
        </p>
      ) : (
        broken.map((rule) => (
          <p key={rule} className="trouble">
            ✗ {rule}
          </p>
        ))
      )}
      {expected.map(({ field, right, got }) => (
        <p key={field}>
          {value(right) === value(got) ? "✓" : "✗"} {field}: {value(got)}
          {value(right) !== value(got) && `. This case expects: ${value(right)}`}
          {value(right) !== value(got) && known[field] && `. We know: ${known[field]}`}
        </p>
      ))}
    </section>
  );
}
