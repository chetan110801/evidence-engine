import { cn } from "cn";
import { useEffect, useRef, useState } from "react";

import type { Answer, Shown } from "../lib/api.ts";
import type { Judged as Verdicts } from "../lib/lab.ts";
import { funnel, groups, pieces, sideOf } from "../lib/papers.ts";
import { dollars, large, spent } from "../lib/steps.ts";
import { caption, headline, savedText, WARNING } from "../lib/texts.ts";
import { Button } from "../ui/button.tsx";
import { card } from "../ui/card.tsx";
import { Notice } from "../ui/notice.tsx";
import { Behind, type Tab } from "./Behind.tsx";
import { Clock } from "./Clock.tsx";
import { Judged } from "./Judged.tsx";
import { EmptySquares, PaperItem, Squares, ToPaper } from "./Papers.tsx";
import { Progress, Timeline } from "./Steps.tsx";
import { Traced } from "./Traced.tsx";
import { Wrong } from "./Wrong.tsx";

type Props = {
  shown: Shown;
  busy: boolean;
  awake: boolean; // the API has said that it's there
  first?: Tab; // which tab is open at the start
  judged?: Verdicts; // only in the lab
};

/** One question: first what happens, then the conclusion, its reasons, and what's behind them.
 *  React writes every word as text, so no paper and no model can bring its own HTML. */
export function Result({ shown, busy, awake, first, judged }: Props) {
  const { papers, answer, problem } = shown;
  const [tab, setTab] = useState<Tab | undefined>(first);
  const [all, setAll] = useState(false); // also the papers that are folded away at first
  const [place, setPlace] = useState<{ id: string; scroll: boolean }>();
  const title = useRef<HTMLHeadingElement>(null);
  const saved = !!shown.by;

  useEffect(() => {
    // The link to a saved answer may stand far below. The answer begins at the top.
    if (!saved) return;
    window.scrollTo(0, 0);
    title.current?.focus({ preventScroll: true });
  }, [saved]);

  useEffect(() => {
    // Only now is it drawn. Before the press, it may have been folded away.
    const part = place && document.getElementById(place.id);
    part?.focus({ preventScroll: true });
    if (place?.scroll) part?.scrollIntoView({ block: "center" });
  }, [place]);

  function goTo(paper: number, scroll = true) {
    setTab(sideOf(shown, paper) === "rest" ? "rest" : "evidence");
    setAll(true);
    setPlace({ id: `paper-${paper}`, scroll });
  }

  function goToSteps() {
    setTab("steps");
    setPlace({ id: "every-step", scroll: true });
  }

  return (
    <>
      <section
        className="grid items-start gap-x-14 gap-y-8 lg:grid-cols-[minmax(0,1fr)_19rem]"
        aria-label="Result"
      >
        <div className="flex flex-col gap-6">
          <div>
            <h1
              className="text-xl leading-snug font-medium tracking-normal text-wrap text-soft outline-none"
              ref={title}
              tabIndex={-1}
            >
              {shown.text}
            </h1>
            <p role="status" className="mt-1 mb-1.5 text-[clamp(2.125rem,5vw,3.125rem)]/[1.12] font-semibold tracking-tight">
              <span className={cn(busy && "shimmer")}>{headline(shown, busy, awake)}</span>
            </p>
            {busy && (
              // On a phone, the steps stand far below. So the time stands here as well.
              <p className="text-sm text-muted-foreground tabular-nums lg:hidden">
                Step {Math.min(7, shown.steps.length + 1)} of 7, <Clock shown={shown} plus={spent(shown, "seconds")} />{" "}
                seconds so far
              </p>
            )}
            {shown.by && <p className="text-sm text-muted-foreground">{savedText(shown.by)}</p>}
          </div>
          {busy && !papers && <EmptySquares />}
          {papers && <Squares groups={groups(shown, busy)} shown={shown} go={answer && goTo} />}
          <p className={cn(!problem && "text-sm text-muted-foreground")}>{caption(shown, busy)}</p>
          {papers?.incomplete && (
            <p className="text-sm text-muted-foreground">The search ran out of time: some papers may be missing.</p>
          )}
          {answer && <Sentences shown={shown} answer={answer} go={goTo} />}
          {!answer && papers && (
            <ol className="grid items-start gap-4 md:grid-cols-2">
              {papers.papers.map((paper) => (
                <PaperItem key={paper.n} paper={paper} />
              ))}
            </ol>
          )}
        </div>
        {answer ? <Funnel shown={shown} goToSteps={goToSteps} /> : <Progress shown={shown} busy={busy} />}
      </section>

      {judged && <Judged judged={judged} />}
      {judged && <Traced trace={judged.trace} leaves={judged.leaves} />}
      {papers && answer && (
        <Behind
          shown={shown}
          papers={papers}
          answer={answer}
          tab={tab}
          all={all}
          refused={judged?.dropped}
          open={setTab}
          goTo={goTo}
        />
      )}
      {answer && <Wrong shown={shown} answer={answer.request_id} />}
      {problem && shown.steps.length > 0 && (
        <section className="flex flex-col gap-5">
          <h2>How far it got</h2>
          <Timeline shown={shown} />
        </section>
      )}
    </>
  );
}

/** The answer in a few sentences, with the numbers of the papers behind them. */
function Sentences({ shown, answer, go }: { shown: Shown; answer: Answer; go: (paper: number) => void }) {
  return (
    <>
      {answer.sentences.length > 0 && (
        <div data-slot="sentences" className="flex max-w-[66ch] flex-col gap-4 text-xl/8.5">
          {answer.sentences.map((sentence) => (
            <p key={sentence.text}>
              {pieces(sentence).map((piece, at) =>
                typeof piece === "string" ? (
                  piece
                ) : (
                  <span key={at} className="inline-flex flex-wrap gap-0.75 align-[2px]">
                    {piece.map((n) => (
                      <ToPaper key={n} n={n} shown={shown} kind="source" go={go} />
                    ))}
                  </span>
                ),
              )}
            </p>
          ))}
        </div>
      )}
      <Notice variant="warn" className="max-w-[72ch]">
        {WARNING}
      </Notice>
    </>
  );
}

/** From many papers to a few quotes, in numbers. */
function Funnel({ shown, goToSteps }: { shown: Shown; goToSteps: () => void }) {
  const { title, rows } = funnel(shown);
  const seconds = spent(shown, "seconds"); // a sample written by hand took no time
  return (
    <aside className={card()} aria-label="From papers to quotes">
      <h2 className="text-lg text-balance">{title}</h2>
      {rows.length > 0 && (
        <dl className="grid grid-cols-[auto_minmax(0,1fr)] items-baseline gap-x-3.5 gap-y-2.5">
          {rows.map(([n, text]) => (
            <div key={text} className="col-span-2 grid grid-cols-subgrid items-baseline">
              <dt className="text-right text-xl font-semibold tabular-nums">{large(n)}</dt>
              <dd className="text-soft">{text}</dd>
            </div>
          ))}
        </dl>
      )}
      <div className="flex flex-wrap items-center justify-between gap-x-4 border-t pt-2">
        {seconds > 0 && (
          <span className="text-sm text-muted-foreground tabular-nums">
            {seconds.toFixed(1)} seconds, {dollars(spent(shown, "cost"))}
          </span>
        )}
        <Button variant="link" onClick={goToSteps}>
          See every step
        </Button>
      </div>
    </aside>
  );
}
