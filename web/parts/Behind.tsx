import type { Answer, Papers, Shown, Stance } from "../lib/api.ts";
import type { Refused } from "../lib/lab.ts";
import { sideOf } from "../lib/papers.ts";
import { PaperItem } from "./Papers.tsx";
import { Timeline } from "./Steps.tsx";

export type Tab = "evidence" | "steps" | "rest";

const SIDES: [Stance, string][] = [
  ["supports", "Supports the claim"],
  ["contradicts", "Contradicts it"],
  ["answers", "Answers the question"],
];

type Props = {
  shown: Shown;
  papers: Papers;
  answer: Answer;
  tab?: Tab;
  all: boolean; // every paper, not only the first ones
  refused?: Refused[];
  open: (tab: Tab) => void;
  goTo: (paper: number, scroll?: boolean) => void;
};

/** What's behind an answer, one thing at a time: the checked sentences, the seven steps, and the
 *  papers that count for neither side. */
export function Behind({ shown, papers, answer, tab, all, refused, open, goTo }: Props) {
  const rest = papers.papers.filter((paper) => sideOf(shown, paper.n) === "rest");
  const quoted = answer.judgements.length > 0;
  const others = rest.length + papers.retracted.length;
  const seen = tab ?? (quoted ? "evidence" : others ? "rest" : "steps");
  const tabs: [Tab, string, boolean][] = [
    ["evidence", "Evidence", quoted],
    ["steps", "How it was made", true],
    ["rest", `${quoted ? "Also read" : "Papers that we read"} (${others})`, others > 0],
  ];
  return (
    <section className="part" aria-label="Behind the answer">
      <div className="tabs" role="group" aria-label="What to show">
        {tabs.map(
          ([name, title, there]) =>
            there && (
              <button key={name} aria-pressed={seen === name} onClick={() => open(name)}>
                {title}
              </button>
            ),
        )}
      </div>
      {seen === "evidence" && <Evidence papers={papers} answer={answer} all={all} goTo={goTo} />}
      {seen === "steps" && <Timeline shown={shown} refused={refused} />}
      {seen === "rest" && <Rest papers={{ ...papers, papers: rest }} />}
    </section>
  );
}

/** Every checked sentence, with its paper. The best fits come first, the others with one press. */
function Evidence({ papers, answer, all, goTo }: Pick<Props, "papers" | "answer" | "all" | "goTo">) {
  const sides = SIDES.map(([side, title]) => {
    const rows = answer.judgements.filter((row) => row.stance === side);
    return { side, title, rows: rows.sort((a, b) => a.paper - b.paper) };
  }).filter(({ rows }) => rows.length);
  const few = sides.length === 1 ? 6 : 3;
  return (
    <div className="sides">
      {sides.map(({ side, title, rows }) => {
        // A button for a single paper would take as much room as the paper.
        const first = all || rows.length <= few + 1 ? rows : rows.slice(0, few);
        const next = rows[first.length];
        return (
          <div key={side} className="part">
            <h2>
              <span className={`patch ${side}`} aria-hidden="true" />
              {title}
            </h2>
            <ol className={sides.length === 1 ? "papers two" : "papers"}>
              {first.map(({ paper: n, quote }) => {
                const paper = papers.papers.find((p) => p.n === n);
                return paper && <PaperItem key={n} paper={paper} side={side} quote={quote} />;
              })}
            </ol>
            {next && (
              <button className="button" onClick={() => goTo(next.paper, false)}>
                Show the other {rows.length - first.length}
              </button>
            )}
          </div>
        );
      })}
    </div>
  );
}

function Rest({ papers }: { papers: Papers }) {
  const one = papers.papers.length === 1;
  const from = `No checked sentence from ${one ? "this abstract" : "these abstracts"}`;
  const why =
    papers.kind === "claim"
      ? `${from} says something about the claim, so ${one ? "it counts" : "they count"} for neither side.`
      : `${from} answers the question, so ${one ? "it isn't" : "they aren't"} part of the answer.`;
  return (
    <>
      {papers.papers.length > 0 && (
        <>
          <p className="quiet">{why}</p>
          <ol className="papers two">
            {papers.papers.map((paper) => (
              <PaperItem key={paper.n} paper={paper} />
            ))}
          </ol>
        </>
      )}
      {papers.retracted.length > 0 && (
        <>
          <h2>Retracted, not counted</h2>
          <ol className="papers two retracted">
            {papers.retracted.map((paper) => (
              <PaperItem key={paper.link} paper={paper} />
            ))}
          </ol>
        </>
      )}
    </>
  );
}
