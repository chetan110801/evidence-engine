import type { ReactNode } from "react";

import type { Answer, Papers, Shown, Stance } from "../lib/api.ts";
import type { Refused } from "../lib/lab.ts";
import { sideOf } from "../lib/papers.ts";
import { Button } from "../ui/button.tsx";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../ui/tabs.tsx";
import { PaperItem, Patch } from "./Papers.tsx";
import { Timeline } from "./Steps.tsx";

export type Tab = "evidence" | "steps" | "rest";

const SIDES: [Stance, string][] = [
  ["supports", "Supports the claim"],
  ["contradicts", "Contradicts it"],
  ["answers", "Answers the question"],
];

// Never more than two beside each other: 40% of the room for each leaves none for a third
const TWO = "grid items-start gap-4 grid-cols-[repeat(auto-fit,minmax(min(max(20rem,40%),100%),1fr))]";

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
  const tabs: [Tab, string, ReactNode][] = [["steps", "How it was made", <Timeline shown={shown} refused={refused} />]];
  if (quoted) tabs.unshift(["evidence", "Evidence", <Evidence papers={papers} answer={answer} all={all} goTo={goTo} />]);
  if (others) {
    const title = `${quoted ? "Also read" : "Papers that we read"} (${others})`;
    tabs.push(["rest", title, <Rest papers={{ ...papers, papers: rest }} />]);
  }
  return (
    <section aria-label="Behind the answer">
      <Tabs value={seen} onValueChange={(name) => open(name as Tab)}>
        <TabsList aria-label="What to show">
          {tabs.map(([name, title]) => (
            <TabsTrigger key={name} value={name}>
              {title}
            </TabsTrigger>
          ))}
        </TabsList>
        {tabs.map(([name, , content]) => (
          <TabsContent key={name} value={name}>
            {content}
          </TabsContent>
        ))}
      </Tabs>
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
    <div className="grid grid-cols-[repeat(auto-fit,minmax(min(26rem,100%),1fr))] items-start gap-x-6 gap-y-9">
      {sides.map(({ side, title, rows }) => {
        // A button for a single paper would take as much room as the paper.
        const first = all || rows.length <= few + 1 ? rows : rows.slice(0, few);
        const next = rows[first.length];
        return (
          <div key={side} className="flex flex-col items-start gap-4">
            <h2 className="flex items-center gap-2.5">
              <Patch side={side} />
              {title}
            </h2>
            <ol className={sides.length === 1 ? TWO : "grid gap-4"}>
              {first.map(({ paper: n, quote }) => {
                const paper = papers.papers.find((p) => p.n === n);
                return paper && <PaperItem key={n} paper={paper} side={side} quote={quote} />;
              })}
            </ol>
            {next && (
              <Button variant="outline" onClick={() => goTo(next.paper, false)}>
                Show the other {rows.length - first.length}
              </Button>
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
    <div className="flex flex-col gap-5">
      {papers.papers.length > 0 && (
        <>
          <p className="text-soft">{why}</p>
          <ol className={TWO}>
            {papers.papers.map((paper) => (
              <PaperItem key={paper.n} paper={paper} />
            ))}
          </ol>
        </>
      )}
      {papers.retracted.length > 0 && (
        <>
          <h2>Retracted, not counted</h2>
          <ol className={TWO}>
            {papers.retracted.map((paper) => (
              <PaperItem key={paper.link} paper={paper} retracted />
            ))}
          </ol>
        </>
      )}
    </div>
  );
}
