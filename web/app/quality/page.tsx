import { cn } from "cn";
import { Check } from "lucide-react";
import type { Metadata } from "next";

import { date, type Pairs, QUALITY, type Tried } from "../../lib/quality.ts";
import { Bottom } from "../../parts/Bottom.tsx";
import { Top } from "../../parts/Top.tsx";
import { Badge } from "../../ui/badge.tsx";
import { card } from "../../ui/card.tsx";
import { Fold } from "../../ui/fold.tsx";
import { Numbers, Range, Value } from "../../ui/stat.tsx";
import { Table, TableCell, TableHead, TableRow } from "../../ui/table.tsx";

export const metadata: Metadata = { title: "How good is it? · Evidence engine" };

const LIMITS = [
  [
    "See every paper",
    "Only 156 of 302 million works have an abstract that we can read. “Not enough evidence” can also mean that.",
  ],
  [
    "Weigh the papers",
    "It counts them. One small study counts as much as a large review, so year and kind stand next to every paper.",
  ],
  [
    "Read whole papers",
    "It reads abstracts. A quote can be real and still leave something out that stands further down in the paper.",
  ],
];

/** Everything here comes from the cases and the runs: `python -m evals.quality` writes it. */
export default function Page() {
  const { answers, pairs, requests, cases } = QUALITY;
  const sameVersion = pairs.filter((run) => run.set === "exam" && run.todays);
  const exam = sameVersion.at(-1);
  return (
    <>
      <Top here="Quality" />
      <main className="wide">
        <div className="flex flex-col gap-3">
          <h1>How good is it?</h1>
          <p className="max-w-[46ch] text-xl/8 text-soft">
            Every number here was measured. Where one is missing, the page says so.
          </p>
        </div>

        <section
          className={cn(card(), "grid items-center gap-x-14 gap-y-4 p-[clamp(1.25rem,3vw,2rem)] shadow-lifted lg:grid-cols-[1fr_2fr]")}
          aria-label="The number that counts most"
        >
          <div>
            <h2 className="text-lg">How often is an answer wrong?</h2>
            <Value className="mt-1.5 text-[clamp(1.875rem,4vw,2.5rem)]">
              {answers ? `${answers.wrong} of ${answers.of}` : "Not measured yet"}
            </Value>
          </div>
          {answers ? (
            <div className="flex flex-col gap-3">
              <p className="text-soft">
                So often the label said something that the papers don&apos;t say. Few cases prove little: the true share
                is {certain(answers.between)}. {date(answers.day)}, with {answers.model}.
              </p>
              <Range low={answers.between[0]!} high={answers.between[1]!} />
            </div>
          ) : (
            <p className="text-soft">
              This number counts most. It needs test runs with the real model, and a person who reads the answers without
              knowing what the app thinks of them.
            </p>
          )}
        </section>

        {exam && (
          <section className="flex flex-col gap-5">
            <h2>How well it reads one paper</h2>
            <p className="max-w-[76ch] text-soft">
              For {exam.pairs} pairs of a claim and an abstract, experts have said whether the paper supports the claim,
              contradicts it or doesn&apos;t say. The app got the same task.
            </p>
            <Numbers
              of={[
                [`${exam.right} of ${exam.pairs}`, "papers stand where the experts see them"],
                [`${exam.wrong_side} of ${exam.pairs}`, `stand on a wrong side. The true share is ${certain(exam.between)}`],
                [`${exam.says_less} of ${exam.pairs}`, "say something, and the app says that they don't"],
                [percent(exam.marked), "of the right quotes are sentences that the experts marked, too"],
              ]}
            />
            <p className="max-w-[84ch] text-sm text-muted-foreground">
              {date(exam.day)}, with {exam.model}, after our check of the quotes. The pairs come from{" "}
              <a href="https://github.com/allenai/scifact">SciFact</a>, a data set about biology and medicine.
              {sameVersion.length > 1 && (
                <>
                  {" "}
                  This version has read them {sameVersion.length} times, and got{" "}
                  {sameVersion.map((run) => run.right).join(" and ")} of {exam.pairs} right: a model doesn&apos;t
                  answer the same way twice.
                </>
              )}
            </p>
            <Compared runs={pairs} />
          </section>
        )}

        <section className="flex flex-col gap-5">
          <h2>The first ten real requests</h2>
          <Numbers
            of={[
              [`${requests.quotes_refused} of ${requests.quotes}`, "quotes were not in their paper"],
              [`${requests.seconds} s`, `until the checked answer. The papers are there after ${requests.papers_after} s`],
              [
                `$${(requests.cost_model + requests.cost_search).toFixed(4)}`,
                `for one answer: $${requests.cost_model.toFixed(4)} for the model, $${requests.cost_search.toFixed(4)} for the search`,
              ],
              [`${requests.answered} of ${requests.asked}`, "got an answer. None ended with an error"],
            ]}
          />
          <p className="max-w-[84ch] text-sm text-muted-foreground">
            {date(requests.day)}, from a laptop, with {requests.model}. Half of the answers took less time. Whether they
            are right wasn&apos;t judged.
          </p>
        </section>

        <section className="flex flex-col gap-5">
          <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
            <h2>Test cases</h2>
            <p className="text-sm text-muted-foreground">
              They run on every change, with saved answers. That tests our code, not the model.
            </p>
          </div>
          <ul data-slot="cases" className={cn(card(), "gap-0 px-5 py-1")}>
            {[...cases]
              .sort((a, b) => Number(!!b.mistake) - Number(!!a.mistake))
              .map((one) => (
                <Case key={one.id} {...one} />
              ))}
          </ul>
        </section>

        <section className="flex flex-col gap-5">
          <h2>What it can&apos;t do</h2>
          <ul className="grid gap-x-10 gap-y-6 md:grid-cols-3">
            {LIMITS.map(([title, text]) => (
              <li key={title}>
                <h3>{title}</h3>
                <p className="mt-1 text-soft">{text}</p>
              </li>
            ))}
          </ul>
        </section>
      </main>
      <Bottom />
    </>
  );
}

const percent = (share: number) => `${Math.round(100 * share)}%`;
const certain = ([low, high]: number[]) => `between ${low}% and ${high}%, with 95% certainty`;

/** For those who want to know why it's this model. */
function Compared({ runs }: { runs: Pairs[] }) {
  const tried = runs.filter(({ set }) => set === "choosing");
  const others = runs.filter(({ set, todays }) => set === "exam" && !todays);
  return (
    <Fold title="Compared with other models">
      <p className="max-w-[76ch] text-soft">
        {tried.length} versions, on {tried[0]?.pairs} other pairs. The best of several is always a bit lucky, too, so what
        counts are the pairs from above.{" "}
        {others.map(({ model, wrong_side, pairs }) => (
          <strong key={model}>
            There, {model} puts {wrong_side} of {pairs} papers on a wrong side. The app doesn&apos;t use it yet.
          </strong>
        ))}
      </p>
      <Table label="All versions">
        <thead>
          <TableRow>
            {["Version", "Right", "Wrong side", "Says less", "Time"].map((name) => (
              <TableHead key={name}>{name}</TableHead>
            ))}
          </TableRow>
        </thead>
        <tbody>
          {tried.map(({ model, thinking, todays, pairs, right, wrong_side, says_less, seconds }) => (
            <TableRow key={`${model} ${thinking}`} className={cn(todays && "bg-muted")}>
              <TableCell>
                {model}
                {thinking && ", thinking first"}
                {todays && <strong className="text-sm text-muted-foreground"> · today</strong>}
              </TableCell>
              {[right, wrong_side, says_less].map((some, n) => (
                <TableCell key={n} className="tabular-nums">
                  {percent(some / pairs)}
                </TableCell>
              ))}
              <TableCell className="tabular-nums">{seconds?.toFixed(1)}&nbsp;s</TableCell>
            </TableRow>
          ))}
        </tbody>
      </Table>
    </Fold>
  );
}

// On a phone, only "Passes" is short enough to stand beside something.
function Case({ text, why, label, needs_a_paper, mistake }: Tried) {
  return (
    <li className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-8 gap-y-2 border-b py-4 last:border-b-0 md:grid-cols-[minmax(0,1fr)_13rem_13rem]">
      <div className="col-span-2 md:col-span-1">
        <h3>{text}</h3>
        <p className="text-sm text-muted-foreground">{why}</p>
      </div>
      <p className="max-md:has-[+div]:col-span-2">
        <span className="text-sm text-muted-foreground md:block">Has to say</span> {label ?? "An answer without a label"}
        {needs_a_paper && ", with that study"}
      </p>
      {mistake ? (
        <div className="col-span-2 flex flex-col items-start gap-1.5 md:col-span-1">
          <Badge variant="bad">Open mistake</Badge>
          <p className="text-sm">{mistake}</p>
        </div>
      ) : (
        <Badge variant="good" className="self-start">
          <Check aria-hidden="true" />
          Passes
        </Badge>
      )}
    </li>
  );
}
