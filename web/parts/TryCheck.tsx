import { type FormEvent, useState } from "react";

import { tryCheck, type Verdict } from "../lib/lab.ts";

// Our own words, not those of a paper.
const ABSTRACT =
  "We asked 200 adults to stand in a powerful or a modest pose for two minutes. " +
  "We found no evidence that power posing increases testosterone in healthy adults. " +
  "Participants in the powerful pose reported feeling slightly more in charge.";

const QUOTES: [string, string][] = [
  ["Word for word", "Participants in the powerful pose reported feeling slightly more in charge"],
  ["Without its “no”", "power posing increases testosterone in healthy adults"],
  ["One word changed", "power posing strongly increases testosterone in healthy adults"],
  ["Too short", "increases testosterone"],
];

/** Step 6 alone: the same code that checks every quote of every answer. */
export function TryCheck() {
  const [abstract, setAbstract] = useState(ABSTRACT);
  const [quote, setQuote] = useState(QUOTES[1]?.[1] ?? "");
  const [verdict, setVerdict] = useState<Verdict | null>(null);

  async function look(given: string) {
    setQuote(given);
    setVerdict(await tryCheck(abstract, given));
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void look(quote);
  }

  return (
    <section className="part try" aria-label="Try the check">
      <h2>Try step 6 alone: does this quote count?</h2>
      <form className="part" onSubmit={submit}>
        <div>
          <label htmlFor="abstract">What the paper says</label>
          <textarea id="abstract" rows={4} value={abstract} onChange={(e) => setAbstract(e.target.value)} />
        </div>
        <div>
          <label htmlFor="quote">What the model quotes</label>
          <input id="quote" type="text" value={quote} onChange={(e) => setQuote(e.target.value)} />
        </div>
        <div className="row">
          <button className="button first">Check it</button>
          {QUOTES.map(([name, text]) => (
            <button key={name} type="button" className="link" onClick={() => look(text)}>
              {name}
            </button>
          ))}
        </div>
      </form>
      {verdict && (
        <p role="status" className="box">
          {verdict.counts ? (
            <>
              <span>✓ It counts. The visitor reads the whole sentence:</span>
              <span className="serif">
                <mark>{verdict.sentence}</mark>
              </span>
            </>
          ) : (
            <>✗ Refused: {verdict.why}.</>
          )}
        </p>
      )}
    </section>
  );
}
