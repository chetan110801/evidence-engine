import { cn } from "cn";
import { type FormEvent, useState } from "react";

import { tryCheck, type Verdict } from "../lib/lab.ts";
import { Button } from "../ui/button.tsx";
import { card } from "../ui/card.tsx";
import { Input, Label, Textarea } from "../ui/field.tsx";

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
    <section className="flex max-w-3xl flex-col gap-5" aria-label="Try the check">
      <h2>Try step 6 alone: does this quote count?</h2>
      <form className="flex flex-col gap-4" onSubmit={submit}>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="abstract">What the paper says</Label>
          <Textarea id="abstract" rows={4} value={abstract} onChange={(e) => setAbstract(e.target.value)} />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="quote">What the model quotes</Label>
          <Input id="quote" type="text" value={quote} onChange={(e) => setQuote(e.target.value)} />
        </div>
        <div className="flex flex-wrap items-center gap-x-6 gap-y-1">
          <Button type="submit">Check it</Button>
          {QUOTES.map(([name, text]) => (
            <Button key={name} variant="link" onClick={() => look(text)}>
              {name}
            </Button>
          ))}
        </div>
      </form>
      {verdict && (
        <div role="status" className={cn(card({ variant: "quiet" }), "gap-2")}>
          {verdict.counts ? (
            <>
              <p>
                <span className="font-semibold text-good">✓</span> It counts. The visitor reads the whole sentence:
              </p>
              <blockquote>
                <mark>{verdict.sentence}</mark>
              </blockquote>
            </>
          ) : (
            <p>
              <span className="font-semibold text-destructive">✗</span> Refused: {verdict.why}.
            </p>
          )}
        </div>
      )}
    </section>
  );
}
