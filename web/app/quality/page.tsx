import type { Metadata } from "next";

import { date, type Pairs, QUALITY, type Tried } from "../../lib/quality.ts";
import { Bottom } from "../../parts/Bottom.tsx";
import { Top } from "../../parts/Top.tsx";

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
  const exam = pairs.findLast((run) => run.set === "exam" && run.todays);
  return (
    <>
      <Top here="Quality" />
      <main className="wide">
        <div className="part">
          <h1>How good is it?</h1>
          <p className="lead">Every number here was measured. Where one is missing, the page says so.</p>
        </div>

        <section className="counts-most" aria-label="The number that counts most">
          <div>
            <h2>How often is an answer wrong?</h2>
            <p className="value">{answers ? `${answers.wrong} of ${answers.of}` : "Not measured yet"}</p>
          </div>
          {answers ? (
            <div>
              <p>
                So often the label said something that the papers don&apos;t say. Few cases prove little: the true share
                is {certain(answers.between)}. {date(answers.day)}, with {answers.model}.
              </p>
              <div className="could-be" aria-hidden="true">
                <span style={{ marginLeft: `${answers.between[0]}%`, marginRight: `${100 - answers.between[1]!}%` }} />
              </div>
            </div>
          ) : (
            <p>
              This number counts most. It needs test runs with the real model, and a person who reads the answers without
              knowing what the app thinks of them.
            </p>
          )}
        </section>

        {exam && (
          <section className="part">
            <h2>How well it reads one paper</h2>
            <p className="soft">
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
            <p className="small quiet">
              {date(exam.day)}, with {exam.model}, after our check of the quotes. The pairs come from{" "}
              <a href="https://github.com/allenai/scifact">SciFact</a>, a data set about biology and medicine.
            </p>
            <Compared runs={pairs} />
          </section>
        )}

        <section className="part">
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
          <p className="small quiet">
            {date(requests.day)}, from a laptop, with {requests.model}. Half of the answers took less time. Whether they
            are right wasn&apos;t judged.
          </p>
        </section>

        <section className="part">
          <div className="heading">
            <h2>Test cases</h2>
            <p className="small quiet">They run on every change, with saved answers. That tests our code, not the model.</p>
          </div>
          <ul className="tried">
            {[...cases]
              .sort((a, b) => Number(!!b.mistake) - Number(!!a.mistake))
              .map((one) => (
                <Case key={one.id} {...one} />
              ))}
          </ul>
        </section>

        <section className="part">
          <h2>What it can&apos;t do</h2>
          <ul className="thirds">
            {LIMITS.map(([title, text]) => (
              <li key={title}>
                <h3>{title}</h3>
                <p>{text}</p>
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

function Numbers({ of }: { of: [string, string][] }) {
  return (
    <ul className="numbers">
      {of.map(([value, text]) => (
        <li key={text}>
          <p className="value">{value}</p>
          <p>{text}</p>
        </li>
      ))}
    </ul>
  );
}

/** For those who want to know why it's this model. */
function Compared({ runs }: { runs: Pairs[] }) {
  const tried = runs.filter(({ set }) => set === "choosing");
  const others = runs.filter(({ set, todays }) => set === "exam" && !todays);
  return (
    <details>
      <summary>Compared with other models</summary>
      <div className="part">
        <p className="soft">
          {tried.length} versions, on {tried[0]?.pairs} other pairs. The best of several is always a bit lucky, too, so what
          counts are the pairs from above.{" "}
          {others.map(({ model, wrong_side, pairs }) => (
            <strong key={model}>
              There, {model} puts {wrong_side} of {pairs} papers on a wrong side. The app doesn&apos;t use it yet.
            </strong>
          ))}
        </p>
        <div className="scroll" tabIndex={0} role="group" aria-label="All versions">
          <table>
            <thead>
              <tr>
                {["Version", "Right", "Wrong side", "Says less", "Time"].map((name) => (
                  <th key={name} scope="col">
                    {name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {tried.map(({ model, thinking, todays, pairs, right, wrong_side, says_less, seconds }) => (
                <tr key={`${model} ${thinking}`}>
                  <td>
                    {model}
                    {thinking && ", thinking first"}
                    {todays && <strong className="small quiet"> · today</strong>}
                  </td>
                  {[right, wrong_side, says_less].map((some, n) => (
                    <td key={n}>{percent(some / pairs)}</td>
                  ))}
                  <td>{seconds?.toFixed(1)}&nbsp;s</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </details>
  );
}

function Case({ text, why, label, needs_a_paper, mistake }: Tried) {
  return (
    <li>
      <div>
        <h3>{text}</h3>
        <p className="small quiet">{why}</p>
      </div>
      <p>
        <span className="small quiet">Has to say</span> {label ?? "An answer without a label"}
        {needs_a_paper && ", with that study"}
      </p>
      {mistake ? (
        <div>
          <strong className="tag bad">Open mistake</strong>
          <p className="small">{mistake}</p>
        </div>
      ) : (
        <strong className="good">Passes</strong>
      )}
    </li>
  );
}
